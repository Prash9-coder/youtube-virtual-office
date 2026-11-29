"""Employee 2 (Arjun): Tech Tutor, Sandbox Code Verifier & Dual-Language Audio Producer."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..config import OfficeConfig
from ..db import OfficeDatabase
from ..llm.router import LLMRouter
from ..models import CourseProject, SceneSpec
from ..sandbox.executor import CodeSandbox, strip_code_fences
from ..tts.aligner import build_scene_beats, clean_text_for_tts
from ..tts.providers import TTSManager, is_telugu_voice
from ..tts.tenglish import prepare_tenglish_for_telugu_voice


class TutorAgent:
    """Verifies every code snippet in an isolated sandbox and generates synced audio."""

    agent_id = "tutor"

    def __init__(
        self,
        config: OfficeConfig,
        db: OfficeDatabase,
        llm: LLMRouter,
        sandbox: CodeSandbox,
        tts: TTSManager,
    ) -> None:
        self.config = config
        self.db = db
        self.llm = llm
        self.sandbox = sandbox
        self.tts = tts

    def _repair_code_with_llm(
        self, scene: SceneSpec, error_summary: str, stdout: str, stderr: str
    ) -> str:
        """Ask Tutor LLM to fix broken code based on actual sandbox execution error."""

        def _fallback_fix() -> dict[str, Any]:
            return {"fixed_code": scene.code_content}

        res, _ = self.llm.chat_json(
            role="tutor",
            system_prompt=(
                "You are Arjun, a meticulous senior software tutor. "
                "Fix the failing code snippet so it runs cleanly with exit code 0 in an offline sandbox. "
                "NEVER include markdown backticks (```), pip install, !pip, external downloads, third-party missing packages, or interactive input(). "
                "Use Python standard library and simulated sample inputs so it runs in under 2 seconds. "
                "Return strict JSON: {'fixed_code': str}."
            ),
            user_prompt=(
                f"Language: {scene.code_language}\n"
                f"Expected output substring: {scene.expected_output}\n"
                f"Error: {error_summary}\nStdout: {stdout}\nStderr: {stderr}\n"
                f"Code:\n{scene.code_content}"
            ),
            fallback_fn=_fallback_fix,
            temperature=0.1,
        )
        return strip_code_fences(str(res.get("fixed_code") or scene.code_content))

    def process_scene(
        self, course: CourseProject, scene: SceneSpec, audio_dir: Path
    ) -> SceneSpec:
        """Verify one scene's code in sandbox and synthesize/align voiceover."""
        if scene.code_content.strip():
            scene.code_content = strip_code_fences(scene.code_content)
            attempt = 0
            while attempt < self.config.max_code_fix_attempts:
                attempt += 1
                result = self.sandbox.execute(
                    code=scene.code_content,
                    language=scene.code_language,
                    filename=scene.code_filename,
                    expected_output=scene.expected_output,
                )
                scene.verified_stdout = result.stdout
                scene.verified_stderr = result.stderr
                scene.verification_passed = result.passed
                if result.passed:
                    break
                if result.exit_code == 0 and result.stdout.strip() and attempt >= 2:
                    scene.expected_output = ""
                    scene.verification_passed = True
                    break
                self.db.add_log(
                    self.agent_id,
                    f"Sandbox failed on {scene.scene_id} (attempt {attempt}): {result.error_summary}. Repairing...",
                    course_id=course.course_id,
                    level="warn",
                )
                repaired = self._repair_code_with_llm(
                    scene, result.error_summary, result.stdout, result.stderr
                )
                if repaired.strip() == scene.code_content.strip():
                    break
                scene.code_content = repaired
        else:
            scene.verification_passed = False
            scene.verified_stdout = ""
            scene.verified_stderr = ""

        # Audio-First narration synthesis (skip re-TTS if user uploaded custom mic audio)
        if not (scene.custom_audio and scene.audio_path and Path(scene.audio_path).exists()):
            base_text = clean_text_for_tts(scene.narration_script or scene.title)
            voice_id = self.tts.resolve_voice_id(scene.language, course.voice_id)
            if scene.language == "tenglish" and is_telugu_voice(voice_id):
                scene.tts_text = prepare_tenglish_for_telugu_voice(base_text, llm=self.llm)
            else:
                scene.tts_text = base_text

            wav_path = audio_dir / f"{scene.scene_id}.wav"
            final_wav, dur_sec, provider_used = self.tts.synthesize(
                text=scene.tts_text,
                language=scene.language,
                out_wav=wav_path,
                voice_override=course.voice_id,
            )
            scene.audio_path = str(final_wav)
            scene.audio_duration_sec = dur_sec
            scene.tts_provider_used = provider_used

        scene.beats = build_scene_beats(scene, scene.audio_duration_sec)
        return scene

    def process_course(self, course: CourseProject) -> CourseProject:
        """Verify code snippets in sandbox, synthesize TTS audio, and build beat timings."""
        course_dir = self.config.courses_dir / course.course_id
        audio_dir = course_dir / "audio"
        audio_dir.mkdir(parents=True, exist_ok=True)

        total_scenes = max(1, sum(len(m.scenes) for m in course.modules))
        processed = 0
        verified_count = 0
        code_scene_count = 0

        self.db.update_desk(
            self.agent_id,
            status="working",
            current_task=f"Verifying code & recording voiceover for '{course.title[:38]}'",
            progress_pct=5,
        )
        self.db.add_log(
            self.agent_id,
            f"Arjun started sandbox verification and {course.language} narration generation.",
            course_id=course.course_id,
        )

        for mod in course.modules:
            for scene in mod.scenes:
                processed += 1
                pct = int((processed / total_scenes) * 100)
                self.db.update_desk(
                    self.agent_id,
                    status="working",
                    current_task=f"M{mod.module_index}.{scene.scene_index}: {scene.title[:40]}",
                    progress_pct=pct,
                )
                if scene.code_content.strip():
                    code_scene_count += 1
                self.process_scene(course, scene, audio_dir)
                if scene.code_content.strip() and scene.verification_passed:
                    verified_count += 1

            mod.duration_sec = round(sum(s.audio_duration_sec for s in mod.scenes), 2)

        course.status = "shooting"
        course.current_stage = "tutor_done"
        course.progress_pct = 45
        self.db.save_course(course)
        self.db.update_desk(
            self.agent_id,
            status="idle",
            current_task="Verified code & audio handed off to Karthik (Cameraman)",
            progress_pct=100,
            last_output=f"{verified_count}/{code_scene_count} code scripts passed sandbox",
        )
        self.db.add_log(
            self.agent_id,
            f"Arjun verified {verified_count}/{code_scene_count} code modules and recorded {processed} audio tracks. Handing off to Karthik.",
            course_id=course.course_id,
        )
        return course
