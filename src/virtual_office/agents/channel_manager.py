"""Employee 5 (Vikram): YouTube Data API v3 OAuth Uploader, Export Packager & Analytics Monitor."""

from __future__ import annotations

import json
import shutil
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from ..config import OfficeConfig
from ..db import OfficeDatabase
from ..llm.router import LLMRouter
from ..models import CourseProject

_YOUTUBE_SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]


class ChannelManagerAgent:
    """Handles YouTube OAuth 2.0, resumable video uploads, export packaging, and analytics."""

    agent_id = "channel_manager"

    def __init__(self, config: OfficeConfig, db: OfficeDatabase, llm: LLMRouter) -> None:
        self.config = config
        self.db = db
        self.llm = llm

    def _read_client_secret(self) -> dict[str, str] | None:
        path = self.config.resolve_youtube_client_secret()
        if not path.exists():
            return None
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            cfg = raw.get("installed") or raw.get("web") or raw
            if not cfg.get("client_id") or not cfg.get("client_secret"):
                return None
            return {
                "client_id": cfg["client_id"],
                "client_secret": cfg["client_secret"],
                "auth_uri": cfg.get("auth_uri", "https://accounts.google.com/o/oauth2/v2/auth"),
                "token_uri": cfg.get("token_uri", "https://oauth2.googleapis.com/token"),
            }
        except Exception:
            return None

    def _load_token(self) -> dict[str, Any] | None:
        token_path = self.config.resolve_youtube_token()
        if not token_path.exists():
            return None
        try:
            return json.loads(token_path.read_text(encoding="utf-8"))
        except Exception:
            return None

    def _save_token(self, token_data: dict[str, Any]) -> None:
        token_path = self.config.resolve_youtube_token()
        token_path.parent.mkdir(parents=True, exist_ok=True)
        if "expires_in" in token_data and "expires_at" not in token_data:
            token_data["expires_at"] = time.time() + int(token_data["expires_in"]) - 60
        token_path.write_text(json.dumps(token_data, indent=2), encoding="utf-8")

    def youtube_auth_status(self) -> dict[str, Any]:
        secret_path = self.config.resolve_youtube_client_secret()
        token = self._load_token()
        return {
            "client_secret_present": self._read_client_secret() is not None,
            "client_secret_path": str(secret_path),
            "connected": bool(token and (token.get("access_token") or token.get("refresh_token"))),
            "token_path": str(self.config.resolve_youtube_token()),
            "note": (
                "Note: Google Cloud OAuth apps in 'Testing' (unverified) mode lock API-uploaded videos to Private until verified."
            ),
        }

    def build_oauth_authorize_url(self, redirect_uri: str) -> str:
        """Create Google OAuth 2.0 consent URL for YouTube upload + analytics permissions."""
        creds = self._read_client_secret()
        if not creds:
            raise FileNotFoundError(
                f"Missing valid client_secret.json at {self.config.resolve_youtube_client_secret()}"
            )
        params = urllib.parse.urlencode(
            {
                "client_id": creds["client_id"],
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": " ".join(_YOUTUBE_SCOPES),
                "access_type": "offline",
                "prompt": "consent",
            }
        )
        return f"{creds['auth_uri']}?{params}"

    def exchange_oauth_code(self, code: str, redirect_uri: str) -> dict[str, Any]:
        """Exchange authorization code for OAuth access & refresh tokens."""
        creds = self._read_client_secret()
        if not creds:
            raise FileNotFoundError("client_secret.json not found")
        form = urllib.parse.urlencode(
            {
                "code": code,
                "client_id": creds["client_id"],
                "client_secret": creds["client_secret"],
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            creds["token_uri"],
            data=form,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            token_data = json.loads(resp.read().decode("utf-8"))
        token_data["expires_at"] = time.time() + int(token_data.get("expires_in", 3600)) - 60
        self._save_token(token_data)
        self.db.add_log(
            self.agent_id,
            "Vikram connected YouTube Channel OAuth 2.0 credentials successfully.",
        )
        return token_data

    def _get_valid_access_token(self) -> str:
        token = self._load_token()
        if not token:
            raise RuntimeError("YouTube channel is not connected yet. Connect OAuth in Settings.")
        if token.get("expires_at", 0) > time.time() and token.get("access_token"):
            return str(token["access_token"])

        refresh_tok = token.get("refresh_token")
        creds = self._read_client_secret()
        if not refresh_tok or not creds:
            if token.get("access_token"):
                return str(token["access_token"])
            raise RuntimeError("YouTube OAuth token expired and no refresh_token is available.")

        form = urllib.parse.urlencode(
            {
                "client_id": creds["client_id"],
                "client_secret": creds["client_secret"],
                "refresh_token": refresh_tok,
                "grant_type": "refresh_token",
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            creds["token_uri"],
            data=form,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            refreshed = json.loads(resp.read().decode("utf-8"))
        token["access_token"] = refreshed["access_token"]
        token["expires_at"] = time.time() + int(refreshed.get("expires_in", 3600)) - 60
        self._save_token(token)
        return str(token["access_token"])

    def package_export_bundle(self, course: CourseProject) -> Path:
        """Create a self-contained ready-to-upload folder with MP4, Short, Thumbnail, and SEO metadata."""
        course_dir = self.config.courses_dir / course.course_id
        export_dir = course_dir / "youtube_export"
        export_dir.mkdir(parents=True, exist_ok=True)

        if course.final_video_path and Path(course.final_video_path).exists():
            shutil.copy2(course.final_video_path, export_dir / "course_master.mp4")
        if course.thumbnail_path and Path(course.thumbnail_path).exists():
            shutil.copy2(course.thumbnail_path, export_dir / "thumbnail.png")
        for idx, sp in enumerate(course.shorts_paths, start=1):
            if sp and Path(sp).exists():
                shutil.copy2(sp, export_dir / f"short_{idx}.mp4")

        (export_dir / "metadata.json").write_text(
            json.dumps(
                {
                    "title": course.youtube_metadata.get("title", course.title),
                    "description": course.youtube_metadata.get("description", ""),
                    "tags": course.youtube_metadata.get("tags", []),
                    "chapters": course.chapters_text,
                    "privacy": course.youtube_privacy,
                },
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        return export_dir

    def publish_course(
        self, course: CourseProject, privacy: str = "private", dry_run: bool = False
    ) -> dict[str, Any]:
        """Upload course MP4 + thumbnail to YouTube (or package export bundle if dry_run / unconnected)."""
        self.db.update_desk(
            self.agent_id,
            status="working",
            current_task=f"Packaging & publishing '{course.title[:36]}'",
            progress_pct=20,
        )
        export_dir = self.package_export_bundle(course)
        course.youtube_privacy = privacy
        course.status = "uploading"
        self.db.save_course(course)

        auth_status = self.youtube_auth_status()
        if dry_run or not auth_status["connected"]:
            reason = (
                "Dry-run requested"
                if dry_run
                else "YouTube OAuth not connected yet — packaged ready-to-upload bundle locally"
            )
            course.status = "published" if dry_run else "ready_for_ceo"
            course.current_stage = "packaged_for_upload"
            course.progress_pct = 100
            self.db.save_course(course)
            self.db.update_desk(
                "editor",
                status="idle",
                current_task="Approved by CEO — export handed to Vikram",
                progress_pct=100,
                last_output="CEO review completed",
            )
            self.db.update_desk(
                self.agent_id,
                status="idle",
                current_task="Export bundle packaged & pre-publish audit complete",
                progress_pct=100,
                last_output=str(export_dir),
            )
            self.db.add_log(
                self.agent_id,
                f"Vikram packaged YouTube bundle at {export_dir} ({reason}).",
                course_id=course.course_id,
            )
            self.audit_and_monitor(course)
            return {
                "mode": "local_export",
                "reason": reason,
                "export_dir": str(export_dir),
                "youtube_video_id": course.youtube_video_id,
            }

        access_token = self._get_valid_access_token()
        video_path = Path(course.final_video_path)
        if not video_path.exists():
            raise FileNotFoundError(f"Master video missing: {video_path}")

        snippet = {
            "title": str(course.youtube_metadata.get("title") or course.title)[:100],
            "description": str(course.youtube_metadata.get("description") or course.chapters_text)[:5000],
            "tags": list(course.youtube_metadata.get("tags") or [course.topic])[:15],
            "categoryId": "27",  # Education
        }
        body = json.dumps(
            {
                "snippet": snippet,
                "status": {
                    "privacyStatus": privacy,
                    "selfDeclaredMadeForKids": False,
                },
            }
        ).encode("utf-8")

        file_size = video_path.stat().st_size
        init_req = urllib.request.Request(
            "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
            data=body,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json; charset=UTF-8",
                "X-Upload-Content-Length": str(file_size),
                "X-Upload-Content-Type": "video/mp4",
            },
            method="POST",
        )
        with urllib.request.urlopen(init_req, timeout=60) as init_resp:
            upload_url = init_resp.headers.get("Location")
        if not upload_url:
            raise RuntimeError("YouTube resumable upload did not return an upload Location URL.")

        self.db.update_desk(
            self.agent_id,
            status="working",
            current_task="Uploading master MP4 via YouTube Resumable API",
            progress_pct=60,
        )
        video_bytes = video_path.read_bytes()
        put_req = urllib.request.Request(
            upload_url,
            data=video_bytes,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "video/mp4",
                "Content-Length": str(len(video_bytes)),
            },
            method="PUT",
        )
        with urllib.request.urlopen(put_req, timeout=600) as put_resp:
            upload_result = json.loads(put_resp.read().decode("utf-8"))

        video_id = str(upload_result.get("id") or "")
        course.youtube_video_id = video_id

        # Upload custom thumbnail if available
        thumb_path = Path(course.thumbnail_path)
        if video_id and thumb_path.exists():
            thumb_bytes = thumb_path.read_bytes()
            t_req = urllib.request.Request(
                f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={urllib.parse.quote(video_id)}",
                data=thumb_bytes,
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": "image/png",
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(t_req, timeout=60):
                    pass
            except urllib.error.HTTPError as exc:
                self.db.add_log(
                    self.agent_id,
                    f"Video uploaded ({video_id}), but thumbnail upload requires verified YouTube phone status: {exc}",
                    course_id=course.course_id,
                    level="warn",
                )

        course.status = "published"
        course.current_stage = "published"
        course.progress_pct = 100
        self.db.save_course(course)
        self.db.update_desk(
            "editor",
            status="idle",
            current_task="Approved by CEO — uploaded by Vikram",
            progress_pct=100,
            last_output="Published to YouTube",
        )
        self.db.update_desk(
            self.agent_id,
            status="idle",
            current_task="Published & monitoring analytics",
            progress_pct=100,
            last_output=f"YouTube ID: {video_id} ({privacy})",
        )
        self.db.add_log(
            self.agent_id,
            f"Vikram uploaded course to YouTube! Video ID: {video_id} (privacy={privacy}).",
            course_id=course.course_id,
        )
        self.audit_and_monitor(course)
        return {
            "mode": "youtube_api",
            "youtube_video_id": video_id,
            "privacy": privacy,
            "export_dir": str(export_dir),
            "watch_url": f"https://www.youtube.com/watch?v={video_id}" if video_id else "",
        }

    def audit_and_monitor(self, course: CourseProject) -> dict[str, Any]:
        """Fetch live YouTube stats if uploaded, or run local pre-publish quality & SEO audit."""
        stats = {
            "views": 0,
            "watch_time_minutes": 0.0,
            "avg_view_percentage": 0.0,
            "ctr_percentage": 0.0,
            "subscribers_gained": 0,
            "source": "pre_publish_audit",
        }

        if course.youtube_video_id and self.youtube_auth_status()["connected"]:
            try:
                token = self._get_valid_access_token()
                url = (
                    "https://www.googleapis.com/youtube/v3/videos"
                    f"?part=statistics&id={urllib.parse.quote(course.youtube_video_id)}"
                )
                req = urllib.request.Request(
                    url, headers={"Authorization": f"Bearer {token}"}, method="GET"
                )
                with urllib.request.urlopen(req, timeout=20) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                items = data.get("items", [])
                if items:
                    vstats = items[0].get("statistics", {})
                    stats["views"] = int(vstats.get("viewCount", 0))
                    stats["source"] = "youtube_data_api"
            except Exception:
                pass

        total_scenes = sum(len(m.scenes) for m in course.modules)
        code_scenes = [s for m in course.modules for s in m.scenes if s.code_content.strip()]
        verified = sum(1 for s in code_scenes if s.verification_passed)

        recommendations = [
            f"Code Sandbox Verification: {verified}/{len(code_scenes)} scripts passed execution.",
            f"Course Pacing: {len(course.modules)} chapters across {total_scenes} scenes ({course.total_duration_sec:.1f}s rendered).",
            "Hook Tip: Review first 20 seconds in CEO Preview to confirm audio clarity before flipping Private -> Public.",
        ]
        insights = {
            "source": stats["source"],
            "verified_code_ratio": f"{verified}/{len(code_scenes)}",
            "chapter_count": len(course.modules),
            "has_short_funnel": len(course.shorts_paths) > 0,
            "recommendations": recommendations,
        }
        self.db.save_analytics(
            course_id=course.course_id,
            youtube_video_id=course.youtube_video_id,
            views=stats["views"],
            watch_time_minutes=stats["watch_time_minutes"],
            avg_view_percentage=stats["avg_view_percentage"],
            ctr_percentage=stats["ctr_percentage"],
            subscribers_gained=stats["subscribers_gained"],
            insights=insights,
        )
        return insights
