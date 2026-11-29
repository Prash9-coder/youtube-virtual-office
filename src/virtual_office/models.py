"""Typed domain schemas for courses, scenes, sandbox verification, and agent desks."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class SandboxResult:
    """Result of executing tutorial code inside the isolated code sandbox."""

    passed: bool
    language: str
    command: str
    exit_code: int
    stdout: str
    stderr: str
    duration_ms: int
    error_summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SandboxResult":
        return cls(**data)


@dataclass
class SceneBeat:
    """A timed visual beat inside a single scene (synced to narration audio)."""

    beat_index: int
    start_sec: float
    end_sec: float
    caption_text: str
    code_upto_line: int = 0
    highlight_lines: list[int] = field(default_factory=list)
    show_terminal: bool = False
    callout_title: str = ""
    callout_text: str = ""
    active_diagram_node: int = -1

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SceneBeat":
        return cls(**data)


@dataclass
class SceneSpec:
    """Complete blueprint and generated artifacts for one video scene."""

    scene_id: str
    module_index: int
    scene_index: int
    title: str
    visual_type: str  # title_card | code_walkthrough | terminal_demo | architecture_diagram | quiz_recap
    language: str  # en | te | tenglish
    narration_script: str
    tts_text: str = ""
    code_filename: str = "lesson.py"
    code_language: str = "python"
    code_content: str = ""
    terminal_command: str = ""
    expected_output: str = ""
    verified_stdout: str = ""
    verified_stderr: str = ""
    verification_passed: bool = False
    diagram_spec: dict[str, Any] = field(default_factory=dict)
    key_points: list[str] = field(default_factory=list)
    beats: list[SceneBeat] = field(default_factory=list)
    audio_path: str = ""
    audio_duration_sec: float = 0.0
    tts_provider_used: str = ""
    custom_audio: bool = False
    raw_video_path: str = ""
    video_clip_path: str = ""
    cache_key: str = ""

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["beats"] = [b.to_dict() for b in self.beats]
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SceneSpec":
        raw = dict(data)
        raw["beats"] = [SceneBeat.from_dict(b) for b in raw.get("beats", [])]
        return cls(**raw)


@dataclass
class ModulePlan:
    """One course module (chapter) consisting of multiple scenes."""

    module_index: int
    title: str
    learning_objective: str
    target_minutes: float
    scenes: list[SceneSpec] = field(default_factory=list)
    duration_sec: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["scenes"] = [s.to_dict() for s in self.scenes]
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ModulePlan":
        raw = dict(data)
        raw["scenes"] = [SceneSpec.from_dict(s) for s in raw.get("scenes", [])]
        return cls(**raw)


@dataclass
class CourseProject:
    """Top-level long-form YouTube course project managed by the Virtual Office."""

    course_id: str
    topic: str
    title: str
    subtitle: str
    language: str
    niche: str
    target_minutes: int
    voice_id: str = ""
    show_captions: bool = True
    presentation_style: str = "telugu_tutor"
    status: str = "queued"
    current_stage: str = "queued"
    progress_pct: int = 0
    error_message: str = ""
    llm_backend_used: str = ""
    modules: list[ModulePlan] = field(default_factory=list)
    final_video_path: str = ""
    total_duration_sec: float = 0.0
    shorts_paths: list[str] = field(default_factory=list)
    thumbnail_path: str = ""
    chapters_text: str = ""
    youtube_metadata: dict[str, Any] = field(default_factory=dict)
    youtube_video_id: str = ""
    youtube_privacy: str = "private"
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["modules"] = [m.to_dict() for m in self.modules]
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CourseProject":
        raw = dict(data)
        raw["modules"] = [ModulePlan.from_dict(m) for m in raw.get("modules", [])]
        return cls(**raw)


DEFAULT_AGENT_DESKS: list[dict[str, str]] = [
    {
        "agent_id": "strategist",
        "employee_name": "Priya",
        "role_title": "Content Strategist & Architect",
        "avatar_emoji": "🧠",
        "specialty": "Topics, 15-30m Syllabus & Storyboards",
    },
    {
        "agent_id": "tutor",
        "employee_name": "Arjun",
        "role_title": "Tech Tutor & Code Verifier",
        "avatar_emoji": "👨‍💻",
        "specialty": "Code Sandbox Testing, Dual-Language Scripts & TTS",
    },
    {
        "agent_id": "cameraman",
        "employee_name": "Karthik",
        "role_title": "Virtual Cameraman",
        "avatar_emoji": "🎥",
        "specialty": "1080p IDE Walkthroughs, Terminal & Architecture Visuals",
    },
    {
        "agent_id": "editor",
        "employee_name": "Maya",
        "role_title": "Video Editor & Thumbnail Designer",
        "avatar_emoji": "🎬",
        "specialty": "Audio-First Stitching, Captions, Shorts & Thumbnails",
    },
    {
        "agent_id": "channel_manager",
        "employee_name": "Vikram",
        "role_title": "Channel Manager & Analyst",
        "avatar_emoji": "📈",
        "specialty": "YouTube SEO, Draft Uploads & Retention Monitoring",
    },
]
