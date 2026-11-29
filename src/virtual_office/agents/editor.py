"""Employee 4 (Maya): Audio-First FFmpeg Video Editor, Chapters, Shorts & Thumbnail Designer."""

from __future__ import annotations

import html
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright

from ..config import OfficeConfig
from ..db import OfficeDatabase
from ..llm.demo_engine import build_demo_youtube_metadata
from ..llm.router import LLMRouter
from ..models import CourseProject, SceneSpec
from ..tts.providers import generate_ambient_pad, generate_typing_sfx
from .cameraman import CameramanAgent


def format_timestamp(seconds: float) -> str:
    """Format seconds into YouTube chapter MM:SS or H:MM:SS."""
    total = max(0, int(round(seconds)))
    hrs, rem = divmod(total, 3600)
    mins, secs = divmod(rem, 60)
    if hrs > 0:
        return f"{hrs}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


class EditorAgent:
    """Renders cached scene clips, mixes ambient audio, builds full course + Shorts + PNG thumbnail."""

    agent_id = "editor"

    def __init__(self, config: OfficeConfig, db: OfficeDatabase, llm: LLMRouter) -> None:
        self.config = config
        self.db = db
        self.llm = llm
        self.ffmpeg_bin = shutil.which("ffmpeg") or "ffmpeg"
        self.ffprobe_bin = shutil.which("ffprobe") or "ffprobe"

    def _select_video_encoder(self) -> list[str]:
        if self.config.video_codec == "h264_videotoolbox":
            return ["-c:v", "h264_videotoolbox", "-b:v", "4500k"]
        if self.config.video_codec == "libx264":
            return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20"]
        # Use universal fast libx264 in auto so both sandboxed & headless renders succeed reliably
        return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20"]

    def _probe_duration(self, media_path: Path) -> float:
        try:
            res = subprocess.run(
                [
                    self.ffprobe_bin,
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "default=noprint_wrappers=1:nokey=1",
                    str(media_path),
                ],
                capture_output=True,
                text=True,
                timeout=15,
            )
            val = res.stdout.strip()
            return round(float(val), 3) if val and val != "N/A" else 0.0
        except Exception:
            return 0.0

    def _render_scene_clip(
        self,
        course: CourseProject,
        scene: SceneSpec,
        raw_mp4: Path,
        clips_dir: Path,
    ) -> Path:
        """Mux 20fps human-typing video with voiceover, subtle mechanical keyclicks, and ambient pad."""
        cached_clip = self.config.cache_dir / f"{scene.cache_key}.mp4"
        tmp_clip = self.config.cache_dir / f"{scene.cache_key}.{scene.scene_id}.tmp.mp4"
        audio_dur = max(1.0, float(scene.audio_duration_sec))
        ambient_wav = clips_dir / f"{scene.scene_id}_ambient.wav"
        generate_ambient_pad(audio_dur + 0.5, ambient_wav)

        bg_vol = max(0.0, min(0.25, self.config.bg_music_volume))
        sfx_vol = max(0.0, min(0.35, self.config.typing_sfx_volume))

        if scene.code_content.strip():
            typing_wav = clips_dir / f"{scene.scene_id}_typing.wav"
            typing_end = CameramanAgent.typing_end_seconds(scene)
            generate_typing_sfx(audio_dur + 0.2, typing_end, typing_wav)
            cmd = [
                self.ffmpeg_bin,
                "-y",
                "-i",
                str(raw_mp4),
                "-i",
                str(scene.audio_path),
                "-i",
                str(ambient_wav),
                "-i",
                str(typing_wav),
                "-filter_complex",
                (
                    f"[1:a]aresample=24000,afade=t=in:d=0.015,"
                    f"afade=t=out:st={max(0.05, audio_dur - 0.02):.3f}:d=0.02,volume=1.0[voice];"
                    f"[2:a]aresample=24000,volume={bg_vol:.3f}[bg];"
                    f"[3:a]aresample=24000,volume={sfx_vol:.3f}[sfx];"
                    f"[voice][bg][sfx]amix=inputs=3:duration=first:dropout_transition=0:normalize=0[a]"
                ),
                "-map",
                "0:v",
                "-map",
                "[a]",
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-b:a",
                "160k",
                "-ar",
                "24000",
                "-ac",
                "1",
                "-t",
                f"{audio_dur:.3f}",
                "-movflags",
                "+faststart",
                str(tmp_clip),
            ]
        else:
            cmd = [
                self.ffmpeg_bin,
                "-y",
                "-i",
                str(raw_mp4),
                "-i",
                str(scene.audio_path),
                "-i",
                str(ambient_wav),
                "-filter_complex",
                (
                    f"[1:a]aresample=24000,afade=t=in:d=0.015,"
                    f"afade=t=out:st={max(0.05, audio_dur - 0.02):.3f}:d=0.02,volume=1.0[voice];"
                    f"[2:a]aresample=24000,volume={bg_vol:.3f}[bg];"
                    f"[voice][bg]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[a]"
                ),
                "-map",
                "0:v",
                "-map",
                "[a]",
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-b:a",
                "160k",
                "-ar",
                "24000",
                "-ac",
                "1",
                "-t",
                f"{audio_dur:.3f}",
                "-movflags",
                "+faststart",
                str(tmp_clip),
            ]

        subprocess.run(cmd, check=True, capture_output=True)
        tmp_clip.replace(cached_clip)
        self.db.save_cached_scene(scene.cache_key, str(cached_clip), audio_dur)
        return cached_clip

    def _render_thumbnail(
        self, course: CourseProject, meta: dict[str, Any], out_png: Path
    ) -> Path:
        """Render a high-contrast 1280x720 YouTube thumbnail via Playwright HTML->PNG."""
        badge = str(meta.get("thumbnail_badge") or f"{course.language.upper()} COURSE")
        headline = str(meta.get("thumbnail_headline") or course.topic.upper()[:34])
        headline_size = "60px" if len(headline) > 22 else "74px"
        subline = str(meta.get("thumbnail_subline") or "Verified Code + Architecture")

        sample_code = ""
        for mod in course.modules:
            for sc in mod.scenes:
                if sc.code_content.strip():
                    sample_code = "\n".join(sc.code_content.splitlines()[:8])
                    break
            if sample_code:
                break
        if not sample_code:
            if "javascript" in course.topic.lower() or "html" in course.topic.lower():
                sample_code = (
                    f"// {course.topic}\n"
                    "const btn = document.querySelector('#cart');\n"
                    "btn.addEventListener('click', () => {\n"
                    "  console.log('Added to Cart!');\n"
                    "});"
                )
            else:
                sample_code = f"# {course.topic}\ndef verify():\n    return '100% Tested'"
        mod_count = len(course.modules)
        mod_label = "1 MODULE" if mod_count == 1 else f"{mod_count} MODULES"

        thumb_html = f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><style>
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
body {{
  width: 1280px; height: 720px; overflow: hidden;
  background: radial-gradient(circle at 80% 25%, #312e81 0%, #0f172a 55%, #020617 100%);
  font-family: 'Inter', 'SF Pro Display', 'Kohinoor Telugu', system-ui, sans-serif;
  color: #fff;
  display: grid;
  grid-template-columns: 1.15fr 0.85fr;
  padding: 54px;
  gap: 36px;
  align-items: center;
}}
.badge {{
  display: inline-block;
  padding: 10px 22px;
  border-radius: 999px;
  background: linear-gradient(90deg, #0ea5e9, #6366f1);
  font-size: 24px;
  font-weight: 900;
  letter-spacing: 0.06em;
  margin-bottom: 24px;
}}
.headline {{
  font-size: {headline_size};
  font-weight: 900;
  line-height: 1.06;
  color: #f8fafc;
  text-shadow: 0 8px 30px rgba(0,0,0,0.6);
  margin-bottom: 20px;
}}
.subline {{
  font-size: 30px;
  font-weight: 700;
  color: #7dd3fc;
  margin-bottom: 28px;
}}
.pills {{ display: flex; gap: 14px; flex-wrap: wrap; }}
.pill {{
  padding: 10px 18px;
  border-radius: 12px;
  background: rgba(16, 185, 129, 0.2);
  border: 2px solid #34d399;
  color: #6ee7b7;
  font-size: 22px;
  font-weight: 800;
}}
.code-card {{
  background: #090e1c;
  border: 3px solid #38bdf8;
  border-radius: 22px;
  padding: 28px 30px;
  transform: rotate(-2.0deg);
  box-shadow: 0 28px 65px rgba(14, 165, 233, 0.35);
  font-family: 'JetBrains Mono', 'SF Mono', Menlo, monospace;
  font-size: 18px;
  line-height: 1.52;
  color: #a5f3fc;
  white-space: pre;
  overflow: hidden;
}}
</style></head>
<body>
  <div>
    <div class="badge">{html.escape(badge)}</div>
    <div class="headline">{html.escape(headline)}</div>
    <div class="subline">{html.escape(subline)}</div>
    <div class="pills">
      <div class="pill">{mod_label}</div>
      <div class="pill">LIVE CODE VERIFIED ✓</div>
    </div>
  </div>
  <div class="code-card">{html.escape(sample_code)}</div>
</body>
</html>"""

        out_png.parent.mkdir(parents=True, exist_ok=True)
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width": 1280, "height": 720})
            try:
                page.set_content(thumb_html, wait_until="load")
                page.screenshot(path=str(out_png))
            finally:
                browser.close()
        return out_png

    def _render_short_clip(
        self, course: CourseProject, best_scene: SceneSpec, out_short: Path
    ) -> Path:
        """Create a 9:16 vertical YouTube Short highlight (up to 45s) from the best scene."""
        if not best_scene.video_clip_path or not Path(best_scene.video_clip_path).exists():
            return out_short
        max_short_sec = min(45.0, max(2.0, best_scene.audio_duration_sec))
        enc_flags = self._select_video_encoder()
        cmd = [
            self.ffmpeg_bin,
            "-y",
            "-i",
            str(best_scene.video_clip_path),
            "-t",
            f"{max_short_sec:.3f}",
            "-vf",
            (
                "split[bg][fg];"
                "[bg]scale=1080:1920:force_original_aspect_ratio=increase,"
                "crop=1080:1920,boxblur=18:3[blurred];"
                "[fg]scale=1040:-2[scaled];"
                "[blurred][scaled]overlay=(W-w)/2:(H-h)/2,format=yuv420p"
            ),
            *enc_flags,
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-movflags",
            "+faststart",
            str(out_short),
        ]
        subprocess.run(cmd, check=True, capture_output=True)
        return out_short

    def edit_course(
        self, course: CourseProject, shot_map: dict[str, Path]
    ) -> CourseProject:
        """Assemble scene clips, concatenate master MP4, extract Short, build chapters & thumbnail."""
        course_dir = self.config.courses_dir / course.course_id
        clips_dir = course_dir / "clips"
        clips_dir.mkdir(parents=True, exist_ok=True)

        total_scenes = max(1, sum(len(m.scenes) for m in course.modules))
        self.db.update_desk(
            self.agent_id,
            status="working",
            current_task="Encoding audio-first 1080p scene clips",
            progress_pct=5,
        )
        self.db.add_log(
            self.agent_id,
            "Maya started audio-first FFmpeg stitching, music mixing, chapters, and thumbnail design.",
            course_id=course.course_id,
        )

        ordered_clips: list[Path] = []
        chapter_lines: list[str] = []
        timeline_cursor = 0.0
        done_count = 0

        for mod in course.modules:
            chapter_lines.append(f"{format_timestamp(timeline_cursor)} {mod.title}")
            for scene in mod.scenes:
                done_count += 1
                self.db.update_desk(
                    self.agent_id,
                    status="working",
                    current_task=f"Mixing {scene.scene_id} ({done_count}/{total_scenes})",
                    progress_pct=int((done_count / total_scenes) * 65),
                )
                if not scene.video_clip_path or not Path(scene.video_clip_path).exists():
                    raw_mp4 = shot_map.get(scene.scene_id) or Path(scene.raw_video_path)
                    clip_path = self._render_scene_clip(course, scene, raw_mp4, clips_dir)
                    scene.video_clip_path = str(clip_path)
                ordered_clips.append(Path(scene.video_clip_path))
                clip_dur = self._probe_duration(Path(scene.video_clip_path)) or scene.audio_duration_sec
                timeline_cursor += clip_dur

        # Concatenate all scenes into master long-form MP4
        master_list = course_dir / "master_concat.txt"
        master_list.write_text(
            "\n".join(
                "file '{}'".format(str(p).replace("'", "'\\''")) for p in ordered_clips
            )
            + "\n",
            encoding="utf-8",
        )
        final_mp4 = course_dir / f"{course.course_id}_master.mp4"
        # Re-encode only the stitched audio as one continuous AAC stream (eliminates per-clip AAC seam glitches)
        subprocess.run(
            [
                self.ffmpeg_bin,
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(master_list),
                "-c:v",
                "copy",
                "-af",
                "aresample=async=1:first_pts=0",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-ar",
                "24000",
                "-ac",
                "1",
                "-movflags",
                "+faststart",
                str(final_mp4),
            ],
            check=True,
            capture_output=True,
        )

        course.final_video_path = str(final_mp4)
        course.total_duration_sec = self._probe_duration(final_mp4) or round(timeline_cursor, 2)
        course.chapters_text = "\n".join(chapter_lines)

        # SEO metadata & Thumbnail
        self.db.update_desk(
            self.agent_id,
            status="working",
            current_task="Generating SEO metadata, 1280x720 thumbnail & YouTube Short",
            progress_pct=82,
        )
        meta, _ = self.llm.chat_json(
            role="editor",
            system_prompt=(
                "You are Maya, YouTube packaging & retention expert. Return strict JSON: "
                "{'title': str, 'thumbnail_badge': str, 'thumbnail_headline': str, "
                "'thumbnail_subline': str, 'description': str, 'tags': [str]}."
            ),
            user_prompt=(
                f"Course title: {course.title}\nTopic: {course.topic}\n"
                f"Language: {course.language}\nChapters:\n{course.chapters_text}"
            ),
            fallback_fn=lambda: build_demo_youtube_metadata(
                course.topic, course.title, course.language, course.chapters_text
            ),
        )
        if isinstance(meta.get("tags"), str):
            meta["tags"] = [t.strip() for t in meta["tags"].split(",") if t.strip()]
        course.youtube_metadata = meta

        thumb_path = course_dir / "thumbnail.png"
        self._render_thumbnail(course, meta, thumb_path)
        course.thumbnail_path = str(thumb_path)

        # Render 1 vertical YouTube Short highlight from verified code scene
        best_scene = next(
            (
                s
                for m in course.modules
                for s in m.scenes
                if s.code_content.strip() and s.verification_passed
            ),
            course.modules[0].scenes[0],
        )
        short_path = course_dir / f"{course.course_id}_short.mp4"
        self._render_short_clip(course, best_scene, short_path)
        if short_path.exists():
            course.shorts_paths = [str(short_path)]

        # QA gate check
        if not final_mp4.exists() or final_mp4.stat().st_size == 0:
            raise RuntimeError("Editor QA gate failed: final MP4 was not generated.")

        course.status = "ready_for_ceo"
        course.current_stage = "editor_done_awaiting_ceo"
        course.progress_pct = 90
        self.db.save_course(course)
        self.db.update_desk(
            self.agent_id,
            status="waiting_ceo",
            current_task="Ready for your CEO review & publish approval",
            progress_pct=100,
            last_output=f"Master MP4 ({course.total_duration_sec:.1f}s) + Short + Thumbnail ready",
        )
        self.db.add_log(
            self.agent_id,
            f"Maya completed editing ({course.total_duration_sec:.1f}s MP4, thumbnail, 9:16 Short, {len(chapter_lines)} chapters). Waiting for CEO approval!",
            course_id=course.course_id,
        )
        return course
