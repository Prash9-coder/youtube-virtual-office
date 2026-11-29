"""End-to-end Virtual Office pipeline coordinator across all 5 AI employees."""

from __future__ import annotations

import threading
import uuid
from pathlib import Path
from typing import Any

from ..agents import (
    CameramanAgent,
    ChannelManagerAgent,
    EditorAgent,
    StrategistAgent,
    TutorAgent,
)
from ..config import OfficeConfig
from ..db import OfficeDatabase
from ..llm.router import LLMRouter
from ..models import CourseProject
from ..sandbox.executor import CodeSandbox
from ..tts.providers import TTSManager


class VirtualOfficeOrchestrator:
    """Runs the 5-employee workflow from course idea to CEO review and YouTube upload."""

    def __init__(self, config: OfficeConfig) -> None:
        self.config = config
        self.config.ensure_dirs()
        self.db = OfficeDatabase(self.config.db_path)
        self._apply_saved_settings()

        self.llm = LLMRouter(self.config)
        self.sandbox = CodeSandbox(timeout_sec=self.config.sandbox_timeout_sec)
        self.tts = TTSManager(self.config)

        self.strategist = StrategistAgent(self.config, self.db, self.llm)
        self.tutor = TutorAgent(self.config, self.db, self.llm, self.sandbox, self.tts)
        self.cameraman = CameramanAgent(self.config, self.db)
        self.editor = EditorAgent(self.config, self.db, self.llm)
        self.channel_manager = ChannelManagerAgent(self.config, self.db, self.llm)

        self._active_threads: dict[str, threading.Thread] = {}
        self._lock = threading.Lock()
        self.db.recover_interrupted_jobs()

    def _apply_saved_settings(self) -> None:
        saved = self.db.get_all_settings()
        for key in (
            "llm_provider",
            "ollama_base_url",
            "strategist_model",
            "tutor_model",
            "editor_model",
            "default_language",
            "tts_provider",
            "selected_voice",
            "en_voice",
            "te_voice",
            "target_duration_minutes",
            "show_captions",
            "presentation_style",
        ):
            if key in saved and hasattr(self.config, key):
                setattr(self.config, key, saved[key])

    def update_settings(self, updates: dict[str, Any]) -> dict[str, Any]:
        allowed = {
            "llm_provider",
            "ollama_base_url",
            "strategist_model",
            "tutor_model",
            "editor_model",
            "default_language",
            "tts_provider",
            "selected_voice",
            "en_voice",
            "te_voice",
            "target_duration_minutes",
            "show_captions",
            "presentation_style",
        }
        for key, value in updates.items():
            if key in allowed and hasattr(self.config, key):
                setattr(self.config, key, value)
                self.db.set_setting(key, value)
        # Refresh LLM client URL if changed
        self.llm.ollama.base_url = self.config.ollama_base_url.rstrip("/")
        return self.system_status()

    def system_status(self) -> dict[str, Any]:
        return {
            "config": self.config.to_public_dict(),
            "llm": self.llm.status_snapshot(),
            "tts": self.tts.available_providers(),
            "youtube": self.channel_manager.youtube_auth_status(),
            "desks": self.db.list_desks(),
        }

    def produce_course(
        self,
        topic: str,
        language: str | None = None,
        niche: str = "Software Engineering & AI",
        target_minutes: int | None = None,
        module_count: int | None = None,
        compact_mode: bool = False,
        voice_id: str = "",
        show_captions: bool | None = None,
        presentation_style: str = "",
    ) -> CourseProject:
        """Execute Strategist -> Tutor -> Cameraman -> Editor synchronously until CEO approval gate."""
        lang = language or self.config.default_language
        mins = int(target_minutes or self.config.target_duration_minutes)
        mods = int(module_count or self.config.default_module_count)
        chosen_voice = voice_id or self.config.selected_voice
        captions = self.config.show_captions if show_captions is None else bool(show_captions)
        style = presentation_style or self.config.presentation_style

        course = self.strategist.design_course(
            topic=topic,
            language=lang,
            niche=niche,
            target_minutes=mins,
            module_count=mods,
            compact_mode=compact_mode,
            voice_id=chosen_voice,
            show_captions=captions,
            presentation_style=style,
        )
        try:
            course = self.tutor.process_course(course)
            shot_map = self.cameraman.shoot_course(course)
            course = self.editor.edit_course(course, shot_map)
            self.channel_manager.audit_and_monitor(course)
            return course
        except Exception as exc:
            course.status = "failed"
            course.error_message = str(exc)
            self.db.save_course(course)
            self.db.add_log(
                "editor",
                f"Pipeline error on {course.course_id}: {exc}",
                course_id=course.course_id,
                level="error",
            )
            self.db.reset_desks_idle()
            raise

    def produce_custom_course(
        self,
        topic: str,
        raw_content: str,
        language: str | None = None,
        voice_id: str = "",
        adapt_with_ai: bool = False,
        show_captions: bool | None = None,
        presentation_style: str = "",
    ) -> CourseProject:
        """Build a complete course from user-supplied notes/scripts/code."""
        lang = language or self.config.default_language
        chosen_voice = voice_id or self.config.selected_voice
        captions = self.config.show_captions if show_captions is None else bool(show_captions)
        style = presentation_style or self.config.presentation_style
        course = self.strategist.build_course_from_custom_content(
            topic=topic,
            raw_content=raw_content,
            language=lang,
            voice_id=chosen_voice,
            adapt_with_ai=adapt_with_ai,
            show_captions=captions,
            presentation_style=style,
        )
        course = self.tutor.process_course(course)
        shot_map = self.cameraman.shoot_course(course)
        course = self.editor.edit_course(course, shot_map)
        self.channel_manager.audit_and_monitor(course)
        return course

    def _run_background_pipeline(
        self,
        course_id: str,
        fn: Any,
    ) -> None:
        with self._lock:
            existing = self._active_threads.get(course_id)
            if existing and existing.is_alive():
                raise RuntimeError(f"Course {course_id} is already running in a background worker.")

        def _worker() -> None:
            try:
                fn()
            except Exception as exc:
                latest = self.db.get_course(course_id)
                if latest:
                    latest.status = "failed"
                    latest.error_message = str(exc)
                    self.db.save_course(latest)
                self.db.add_log(
                    "editor",
                    f"Background pipeline failed: {exc}",
                    course_id=course_id,
                    level="error",
                )
                self.db.reset_desks_idle()

        t = threading.Thread(target=_worker, name=f"job-{course_id}", daemon=True)
        with self._lock:
            self._active_threads[course_id] = t
        t.start()

    def start_course_async(
        self,
        topic: str,
        language: str | None = None,
        niche: str = "Software Engineering & AI",
        target_minutes: int | None = None,
        module_count: int | None = None,
        compact_mode: bool = False,
        voice_id: str = "",
        show_captions: bool | None = None,
        presentation_style: str = "",
    ) -> CourseProject:
        """Create course record immediately and run all 5 agents in a background worker thread."""
        lang = language or self.config.default_language
        mins = int(target_minutes or self.config.target_duration_minutes)
        mods = int(module_count or self.config.default_module_count)
        chosen_voice = voice_id or self.config.selected_voice
        captions = self.config.show_captions if show_captions is None else bool(show_captions)
        style = presentation_style or self.config.presentation_style
        course_id = f"course_{uuid.uuid4().hex[:10]}"

        initial = CourseProject(
            course_id=course_id,
            topic=topic,
            title=f"{topic} (Designing syllabus...)",
            subtitle="Priya is designing course outline",
            language=lang,
            niche=niche,
            target_minutes=mins,
            voice_id=chosen_voice,
            show_captions=captions,
            presentation_style=style,
            status="strategizing",
            current_stage="strategist_running",
            progress_pct=5,
        )
        self.db.save_course(initial)
        self.db.update_desk(
            "strategist",
            status="working",
            current_task=f"Starting syllabus for '{topic[:36]}'",
            progress_pct=5,
        )

        def _job() -> None:
            course = self.strategist.design_course(
                topic=topic,
                language=lang,
                niche=niche,
                target_minutes=mins,
                module_count=mods,
                compact_mode=compact_mode,
                course_id=course_id,
                voice_id=chosen_voice,
                show_captions=captions,
                presentation_style=style,
            )
            course = self.tutor.process_course(course)
            shot_map = self.cameraman.shoot_course(course)
            course = self.editor.edit_course(course, shot_map)
            self.channel_manager.audit_and_monitor(course)

        self._run_background_pipeline(course_id, _job)
        return initial

    def start_custom_course_async(
        self,
        topic: str,
        raw_content: str,
        language: str | None = None,
        voice_id: str = "",
        adapt_with_ai: bool = False,
        show_captions: bool | None = None,
        presentation_style: str = "",
    ) -> CourseProject:
        """Launch background production from user-supplied notes, scripts, and code."""
        lang = language or self.config.default_language
        chosen_voice = voice_id or self.config.selected_voice
        captions = self.config.show_captions if show_captions is None else bool(show_captions)
        style = presentation_style or self.config.presentation_style
        course_id = f"course_{uuid.uuid4().hex[:10]}"

        initial = CourseProject(
            course_id=course_id,
            topic=topic,
            title=f"{topic} (Importing custom content...)",
            subtitle="Priya is structuring your script & code",
            language=lang,
            niche="Custom Curriculum",
            target_minutes=15,
            voice_id=chosen_voice,
            show_captions=captions,
            presentation_style=style,
            status="strategizing",
            current_stage="importing_custom_content",
            progress_pct=5,
        )
        self.db.save_course(initial)

        def _job() -> None:
            course = self.strategist.build_course_from_custom_content(
                topic=topic,
                raw_content=raw_content,
                language=lang,
                voice_id=chosen_voice,
                adapt_with_ai=adapt_with_ai,
                course_id=course_id,
                show_captions=captions,
                presentation_style=style,
            )
            course = self.tutor.process_course(course)
            shot_map = self.cameraman.shoot_course(course)
            course = self.editor.edit_course(course, shot_map)
            self.channel_manager.audit_and_monitor(course)

        self._run_background_pipeline(course_id, _job)
        return initial

    def _rerender_course_from_scene(self, course: CourseProject) -> CourseProject:
        """Re-shoot uncached scenes and re-assemble Master MP4 quickly using SQLite scene cache."""
        for mod in course.modules:
            mod.duration_sec = round(sum(s.audio_duration_sec for s in mod.scenes), 2)
        shot_map = self.cameraman.shoot_course(course)
        course = self.editor.edit_course(course, shot_map)
        self.channel_manager.audit_and_monitor(course)
        return course

    def update_scene_and_rerender(
        self,
        course_id: str,
        scene_id: str,
        narration_script: str | None = None,
        code_content: str | None = None,
        title: str | None = None,
    ) -> CourseProject:
        """Edit one scene's script/code and re-render only that scene + re-concat master MP4."""
        course = self.db.get_course(course_id)
        if not course:
            raise KeyError(f"Course not found: {course_id}")

        target_scene = next(
            (s for m in course.modules for s in m.scenes if s.scene_id == scene_id), None
        )
        if not target_scene:
            raise KeyError(f"Scene not found: {scene_id}")

        if title is not None and title.strip():
            target_scene.title = title.strip()
        if narration_script is not None and narration_script.strip() != target_scene.narration_script:
            target_scene.narration_script = narration_script.strip()
            # Re-synthesize voice only if not keeping an explicitly uploaded mic audio unless user clears it
            if not target_scene.custom_audio:
                target_scene.audio_path = ""
        if code_content is not None:
            target_scene.code_content = code_content

        target_scene.video_clip_path = ""
        target_scene.raw_video_path = ""
        audio_dir = self.config.courses_dir / course.course_id / "audio"
        audio_dir.mkdir(parents=True, exist_ok=True)
        self.tutor.process_scene(course, target_scene, audio_dir)
        self.db.save_course(course)
        return self._rerender_course_from_scene(course)

    def upload_scene_voiceover(
        self,
        course_id: str,
        scene_id: str,
        filename: str,
        audio_bytes: bytes,
    ) -> CourseProject:
        """Attach user-uploaded or browser-recorded voiceover to a scene and re-render that scene."""
        course = self.db.get_course(course_id)
        if not course:
            raise KeyError(f"Course not found: {course_id}")

        target_scene = next(
            (s for m in course.modules for s in m.scenes if s.scene_id == scene_id), None
        )
        if not target_scene:
            raise KeyError(f"Scene not found: {scene_id}")

        audio_dir = self.config.courses_dir / course.course_id / "audio"
        audio_dir.mkdir(parents=True, exist_ok=True)
        ext = Path(filename or "mic.webm").suffix or ".webm"
        raw_upload = audio_dir / f"{scene_id}_upload{ext}"
        raw_upload.write_bytes(audio_bytes)

        out_wav = audio_dir / f"{scene_id}_custom.wav"
        final_wav, dur_sec = self.tts.import_custom_audio(raw_upload, out_wav)
        target_scene.audio_path = str(final_wav)
        target_scene.audio_duration_sec = dur_sec
        target_scene.tts_provider_used = "custom-user-voice"
        target_scene.custom_audio = True
        target_scene.video_clip_path = ""
        target_scene.raw_video_path = ""

        self.tutor.process_scene(course, target_scene, audio_dir)
        self.db.save_course(course)
        return self._rerender_course_from_scene(course)

    def resume_course_async(self, course_id: str) -> CourseProject:
        """Resume an interrupted or failed course from its latest completed stage."""
        course = self.db.get_course(course_id)
        if not course:
            raise KeyError(f"Course not found: {course_id}")

        course.error_message = ""
        has_modules = len(course.modules) > 0
        needs_tutor = (not has_modules) or any(
            s.audio_duration_sec <= 0.0 for m in course.modules for s in m.scenes
        )
        course.status = "tutoring" if needs_tutor else "shooting"
        self.db.save_course(course)
        self.db.add_log("editor", f"Resuming course {course_id} from {course.current_stage}.", course_id=course_id)

        def _job() -> None:
            cur = self.db.get_course(course_id) or course
            if not cur.modules:
                cur = self.strategist.design_course(
                    topic=cur.topic,
                    language=cur.language,
                    niche=cur.niche,
                    target_minutes=cur.target_minutes,
                    module_count=self.config.default_module_count,
                    course_id=cur.course_id,
                )
            if any(s.audio_duration_sec <= 0.0 for m in cur.modules for s in m.scenes):
                cur = self.tutor.process_course(cur)
            shot_map = self.cameraman.shoot_course(cur)
            cur = self.editor.edit_course(cur, shot_map)
            self.channel_manager.audit_and_monitor(cur)

        self._run_background_pipeline(course_id, _job)
        return course

    def approve_and_publish(
        self, course_id: str, privacy: str = "private", dry_run: bool = False
    ) -> dict[str, Any]:
        course = self.db.get_course(course_id)
        if not course:
            raise KeyError(f"Course not found: {course_id}")
        return self.channel_manager.publish_course(course, privacy=privacy, dry_run=dry_run)
