"""Configuration loader and runtime path resolution."""

from __future__ import annotations

import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


def _load_dotenv(env_path: Path) -> None:
    """Populate os.environ from a .env file without overriding explicit env vars."""
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


@dataclass
class OfficeConfig:
    """Central runtime configuration for the Virtual AI YouTube Office."""

    project_root: Path = field(
        default_factory=lambda: Path(__file__).resolve().parents[2]
    )
    workspace_dir: Path | None = None

    # LLM settings (100% local Ollama by default)
    llm_provider: str = "auto"  # auto | ollama | demo
    ollama_base_url: str = "http://localhost:11434"
    strategist_model: str = "qwen2.5:7b"
    tutor_model: str = "qwen2.5-coder:7b"
    editor_model: str = "qwen2.5:7b"
    ollama_timeout_sec: int = 300

    # Course & Language settings
    default_language: str = "tenglish"  # en | te | tenglish
    target_duration_minutes: int = 18
    default_module_count: int = 5

    # Audio & TTS settings
    tts_provider: str = "auto"  # auto | edge_tts | kokoro | macos_say | synthetic
    selected_voice: str = "te-IN-MohanNeural"
    en_voice: str = "Rishi"
    te_voice: str = "Geeta"
    edge_en_voice: str = "en-IN-PrabhatNeural"
    edge_te_voice: str = "te-IN-MohanNeural"
    kokoro_model_path: str = ""
    kokoro_voices_path: str = ""
    bg_music_volume: float = 0.025
    typing_sfx_volume: float = 0.14

    # Video rendering settings
    video_width: int = 1920
    video_height: int = 1080
    fps: int = 24
    video_codec: str = "auto"  # auto | h264_videotoolbox | libx264
    show_captions: bool = True
    presentation_style: str = "telugu_tutor"  # telugu_tutor | dark_studio

    # Sandbox settings
    sandbox_timeout_sec: int = 15
    max_code_fix_attempts: int = 3

    # Web server settings
    host: str = "127.0.0.1"
    port: int = 8765

    # YouTube Data API v3 settings
    youtube_client_secret_path: str = "./client_secret.json"
    youtube_token_path: str = "./workspace_data/youtube_token.json"

    def __post_init__(self) -> None:
        self.project_root = Path(self.project_root).resolve()
        if self.workspace_dir is None:
            self.workspace_dir = self.project_root / "workspace_data"
        else:
            self.workspace_dir = Path(self.workspace_dir).resolve()

    @property
    def db_path(self) -> Path:
        return self.workspace_dir / "virtual_office.db"

    @property
    def courses_dir(self) -> Path:
        return self.workspace_dir / "courses"

    @property
    def cache_dir(self) -> Path:
        return self.workspace_dir / "scene_cache"

    def ensure_dirs(self) -> None:
        self.workspace_dir.mkdir(parents=True, exist_ok=True)
        self.courses_dir.mkdir(parents=True, exist_ok=True)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def resolve_youtube_client_secret(self) -> Path:
        p = Path(self.youtube_client_secret_path)
        return p if p.is_absolute() else (self.project_root / p).resolve()

    def resolve_youtube_token(self) -> Path:
        p = Path(self.youtube_token_path)
        return p if p.is_absolute() else (self.project_root / p).resolve()

    def to_public_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["project_root"] = str(self.project_root)
        data["workspace_dir"] = str(self.workspace_dir)
        return data

    @classmethod
    def from_env(cls, project_root: Path | None = None) -> "OfficeConfig":
        root = (
            Path(project_root).resolve()
            if project_root
            else Path(__file__).resolve().parents[2]
        )
        _load_dotenv(root / ".env")
        workspace = os.environ.get("VOFFICE_WORKSPACE_DIR")
        return cls(
            project_root=root,
            workspace_dir=Path(workspace) if workspace else None,
            llm_provider=os.environ.get("VOFFICE_LLM_PROVIDER", "auto"),
            ollama_base_url=os.environ.get("VOFFICE_OLLAMA_URL", "http://localhost:11434"),
            strategist_model=os.environ.get("VOFFICE_STRATEGIST_MODEL", "qwen2.5:7b"),
            tutor_model=os.environ.get("VOFFICE_TUTOR_MODEL", "qwen2.5-coder:7b"),
            editor_model=os.environ.get("VOFFICE_EDITOR_MODEL", "qwen2.5:7b"),
            default_language=os.environ.get("VOFFICE_DEFAULT_LANGUAGE", "tenglish"),
            target_duration_minutes=int(os.environ.get("VOFFICE_TARGET_MINUTES", "18")),
            tts_provider=os.environ.get("VOFFICE_TTS_PROVIDER", "auto"),
            selected_voice=os.environ.get("VOFFICE_SELECTED_VOICE", "te-IN-MohanNeural"),
            en_voice=os.environ.get("VOFFICE_EN_VOICE", "Rishi"),
            te_voice=os.environ.get("VOFFICE_TE_VOICE", "Geeta"),
            kokoro_model_path=os.environ.get("VOFFICE_KOKORO_MODEL", ""),
            kokoro_voices_path=os.environ.get("VOFFICE_KOKORO_VOICES", ""),
            host=os.environ.get("VOFFICE_HOST", "127.0.0.1"),
            port=int(os.environ.get("VOFFICE_PORT", "8765")),
            youtube_client_secret_path=os.environ.get(
                "VOFFICE_YOUTUBE_CLIENT_SECRET", "./client_secret.json"
            ),
            youtube_token_path=os.environ.get(
                "VOFFICE_YOUTUBE_TOKEN", "./workspace_data/youtube_token.json"
            ),
        )
