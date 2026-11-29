"""Thread-safe SQLite store for Virtual Office courses, agent desks, logs, cache, and analytics."""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any

from .models import DEFAULT_AGENT_DESKS, CourseProject, utc_now_iso


class OfficeDatabase:
    """Manages persistent Virtual Office state in SQLite."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()
        self._seed_desks()

    def _init_schema(self) -> None:
        with self._lock:
            cur = self._conn.cursor()
            cur.executescript(
                """
                PRAGMA journal_mode=WAL;

                CREATE TABLE IF NOT EXISTS courses (
                    course_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    language TEXT NOT NULL,
                    status TEXT NOT NULL,
                    progress_pct INTEGER NOT NULL DEFAULT 0,
                    youtube_video_id TEXT DEFAULT '',
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS agent_desks (
                    agent_id TEXT PRIMARY KEY,
                    employee_name TEXT NOT NULL,
                    role_title TEXT NOT NULL,
                    avatar_emoji TEXT NOT NULL,
                    specialty TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'idle',
                    current_task TEXT NOT NULL DEFAULT 'Waiting for next course assignment',
                    progress_pct INTEGER NOT NULL DEFAULT 0,
                    last_output TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS activity_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    course_id TEXT NOT NULL DEFAULT '',
                    agent_id TEXT NOT NULL,
                    level TEXT NOT NULL DEFAULT 'info',
                    message TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS scene_cache (
                    cache_key TEXT PRIMARY KEY,
                    clip_path TEXT NOT NULL,
                    duration_sec REAL NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS analytics_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    course_id TEXT NOT NULL DEFAULT '',
                    youtube_video_id TEXT NOT NULL DEFAULT '',
                    views INTEGER NOT NULL DEFAULT 0,
                    watch_time_minutes REAL NOT NULL DEFAULT 0,
                    avg_view_percentage REAL NOT NULL DEFAULT 0,
                    ctr_percentage REAL NOT NULL DEFAULT 0,
                    subscribers_gained INTEGER NOT NULL DEFAULT 0,
                    insights_json TEXT NOT NULL DEFAULT '{}',
                    captured_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )
            self._conn.commit()

    def _seed_desks(self) -> None:
        now = utc_now_iso()
        with self._lock:
            for desk in DEFAULT_AGENT_DESKS:
                self._conn.execute(
                    """
                    INSERT OR IGNORE INTO agent_desks (
                        agent_id, employee_name, role_title, avatar_emoji, specialty,
                        status, current_task, progress_pct, last_output, updated_at
                    ) VALUES (?, ?, ?, ?, ?, 'idle', 'Ready at desk', 0, '', ?)
                    """,
                    (
                        desk["agent_id"],
                        desk["employee_name"],
                        desk["role_title"],
                        desk["avatar_emoji"],
                        desk["specialty"],
                        now,
                    ),
                )
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # --- Courses ---

    def save_course(self, course: CourseProject) -> None:
        course.updated_at = utc_now_iso()
        payload = json.dumps(course.to_dict(), ensure_ascii=False)
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO courses (
                    course_id, title, topic, language, status, progress_pct,
                    youtube_video_id, payload_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(course_id) DO UPDATE SET
                    title=excluded.title,
                    topic=excluded.topic,
                    language=excluded.language,
                    status=excluded.status,
                    progress_pct=excluded.progress_pct,
                    youtube_video_id=excluded.youtube_video_id,
                    payload_json=excluded.payload_json,
                    updated_at=excluded.updated_at
                """,
                (
                    course.course_id,
                    course.title,
                    course.topic,
                    course.language,
                    course.status,
                    course.progress_pct,
                    course.youtube_video_id,
                    payload,
                    course.created_at,
                    course.updated_at,
                ),
            )
            self._conn.commit()

    def get_course(self, course_id: str) -> CourseProject | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT payload_json FROM courses WHERE course_id = ?", (course_id,)
            ).fetchone()
        if not row:
            return None
        return CourseProject.from_dict(json.loads(row["payload_json"]))

    def list_courses(self) -> list[CourseProject]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT payload_json FROM courses ORDER BY updated_at DESC"
            ).fetchall()
        return [CourseProject.from_dict(json.loads(r["payload_json"])) for r in rows]

    def delete_course(self, course_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM courses WHERE course_id = ?", (course_id,)
            )
            self._conn.commit()
            deleted = cur.rowcount > 0
        if deleted and not self.list_courses():
            self.reset_desks_idle()
        return deleted

    # --- Agent Desks & Office Logs ---

    def update_desk(
        self,
        agent_id: str,
        status: str,
        current_task: str,
        progress_pct: int = 0,
        last_output: str = "",
    ) -> None:
        now = utc_now_iso()
        with self._lock:
            self._conn.execute(
                """
                UPDATE agent_desks
                SET status = ?, current_task = ?, progress_pct = ?, last_output = ?, updated_at = ?
                WHERE agent_id = ?
                """,
                (status, current_task, progress_pct, last_output, now, agent_id),
            )
            self._conn.commit()

    def reset_desks_idle(self) -> None:
        now = utc_now_iso()
        with self._lock:
            self._conn.execute(
                """
                UPDATE agent_desks
                SET status = 'idle', current_task = 'Ready at desk', progress_pct = 0, updated_at = ?
                """,
                (now,),
            )
            self._conn.commit()

    def recover_interrupted_jobs(self) -> int:
        """Reset orphaned working desks and mark mid-flight courses as interrupted after server restart."""
        now = utc_now_iso()
        active_statuses = {"queued", "strategizing", "tutoring", "shooting", "editing", "uploading"}
        recovered = 0
        with self._lock:
            self._conn.execute(
                """
                UPDATE agent_desks
                SET status = 'idle', current_task = 'Ready at desk', progress_pct = 0, updated_at = ?
                WHERE status = 'working'
                """,
                (now,),
            )
            self._conn.commit()
        for course in self.list_courses():
            if course.status in active_statuses:
                course.status = "interrupted"
                course.error_message = (
                    "Server stopped while producing this course — click Resume Production to finish."
                )
                self.save_course(course)
                recovered += 1
        return recovered

    def list_desks(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM agent_desks").fetchall()
        order = [d["agent_id"] for d in DEFAULT_AGENT_DESKS]
        desks = [dict(r) for r in rows]
        desks.sort(key=lambda d: order.index(d["agent_id"]) if d["agent_id"] in order else 99)
        return desks

    def add_log(
        self, agent_id: str, message: str, course_id: str = "", level: str = "info"
    ) -> None:
        now = utc_now_iso()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO activity_logs (course_id, agent_id, level, message, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (course_id, agent_id, level, message, now),
            )
            self._conn.commit()

    def list_logs(self, limit: int = 80, course_id: str = "") -> list[dict[str, Any]]:
        with self._lock:
            if course_id:
                rows = self._conn.execute(
                    """
                    SELECT * FROM activity_logs WHERE course_id = ?
                    ORDER BY id DESC LIMIT ?
                    """,
                    (course_id, limit),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM activity_logs ORDER BY id DESC LIMIT ?", (limit,)
                ).fetchall()
        return [dict(r) for r in rows]

    # --- Scene Cache ---

    def get_cached_scene(self, cache_key: str) -> tuple[str, float] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT clip_path, duration_sec FROM scene_cache WHERE cache_key = ?",
                (cache_key,),
            ).fetchone()
        if not row:
            return None
        if not Path(row["clip_path"]).exists():
            return None
        return row["clip_path"], float(row["duration_sec"])

    def save_cached_scene(self, cache_key: str, clip_path: str, duration_sec: float) -> None:
        now = utc_now_iso()
        with self._lock:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO scene_cache (cache_key, clip_path, duration_sec, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (cache_key, clip_path, duration_sec, now),
            )
            self._conn.commit()

    # --- Analytics ---

    def save_analytics(
        self,
        course_id: str,
        youtube_video_id: str,
        views: int,
        watch_time_minutes: float,
        avg_view_percentage: float,
        ctr_percentage: float,
        subscribers_gained: int,
        insights: dict[str, Any],
    ) -> None:
        now = utc_now_iso()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO analytics_snapshots (
                    course_id, youtube_video_id, views, watch_time_minutes,
                    avg_view_percentage, ctr_percentage, subscribers_gained,
                    insights_json, captured_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    course_id,
                    youtube_video_id,
                    views,
                    watch_time_minutes,
                    avg_view_percentage,
                    ctr_percentage,
                    subscribers_gained,
                    json.dumps(insights, ensure_ascii=False),
                    now,
                ),
            )
            self._conn.commit()

    def list_analytics(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM analytics_snapshots ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        result = []
        for r in rows:
            item = dict(r)
            item["insights"] = json.loads(item.pop("insights_json", "{}") or "{}")
            result.append(item)
        return result

    # --- Runtime Settings ---

    def set_setting(self, key: str, value: Any) -> None:
        now = utc_now_iso()
        with self._lock:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO settings (key, value_json, updated_at)
                VALUES (?, ?, ?)
                """,
                (key, json.dumps(value), now),
            )
            self._conn.commit()

    def get_all_settings(self) -> dict[str, Any]:
        with self._lock:
            rows = self._conn.execute("SELECT key, value_json FROM settings").fetchall()
        return {r["key"]: json.loads(r["value_json"]) for r in rows}
