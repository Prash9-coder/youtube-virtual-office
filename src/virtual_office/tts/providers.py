"""Layered TTS providers, voice picker catalog, custom audio import, and SFX/ambient generators."""

from __future__ import annotations

import asyncio
import importlib.util
import math
import re
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Any

import numpy as np

from ..config import OfficeConfig

VOICE_PRESETS: list[dict[str, str]] = [
    {
        "id": "te-IN-MohanNeural",
        "label": "Mohan — Telugu + English Male (Neural)",
        "provider": "edge_tts",
        "lang": "te",
    },
    {
        "id": "te-IN-ShrutiNeural",
        "label": "Shruti — Telugu + English Female (Neural)",
        "provider": "edge_tts",
        "lang": "te",
    },
    {
        "id": "en-IN-PrabhatNeural",
        "label": "Prabhat — Indian English Male (Neural)",
        "provider": "edge_tts",
        "lang": "en",
    },
    {
        "id": "en-IN-NeerjaNeural",
        "label": "Neerja — Indian English Female (Neural)",
        "provider": "edge_tts",
        "lang": "en",
    },
    {
        "id": "en-US-AndrewNeural",
        "label": "Andrew — US English Male (Neural)",
        "provider": "edge_tts",
        "lang": "en",
    },
    {
        "id": "en-US-AriaNeural",
        "label": "Aria — US English Female (Neural)",
        "provider": "edge_tts",
        "lang": "en",
    },
    {
        "id": "macos:Rishi",
        "label": "Rishi — Indian English (100% Offline macOS)",
        "provider": "macos_say",
        "lang": "en",
    },
    {
        "id": "macos:Geeta",
        "label": "Geeta — Telugu (100% Offline macOS)",
        "provider": "macos_say",
        "lang": "te",
    },
    {
        "id": "macos:Daniel",
        "label": "Daniel — UK English (100% Offline macOS)",
        "provider": "macos_say",
        "lang": "en",
    },
    {
        "id": "macos:Samantha",
        "label": "Samantha — US English (100% Offline macOS)",
        "provider": "macos_say",
        "lang": "en",
    },
]


def is_telugu_voice(voice_id: str) -> bool:
    vid = (voice_id or "").lower()
    return vid.startswith("te-") or vid.endswith(":geeta") or vid == "geeta"


def _wav_has_audio(wav_path: Path, min_duration_sec: float = 0.25) -> tuple[bool, float]:
    """Verify a WAV file exists, has valid duration, and is not pure digital silence."""
    if not wav_path.exists() or wav_path.stat().st_size <= 44:
        return False, 0.0
    try:
        with wave.open(str(wav_path), "rb") as w:
            frames = w.getnframes()
            rate = w.getframerate()
            if frames <= 0 or rate <= 0:
                return False, 0.0
            dur = frames / float(rate)
            if dur < min_duration_sec:
                return False, dur
            raw = w.readframes(min(frames, rate * 3))
            samples = np.frombuffer(raw, dtype=np.int16)
            if samples.size == 0 or int(np.max(np.abs(samples))) < 12:
                return False, dur
            return True, dur
    except Exception:
        return False, 0.0


def generate_ambient_pad(duration_sec: float, out_wav: Path, sample_rate: int = 24000) -> Path:
    """Synthesize a soft royalty-free lo-fi harmonic pad using pure NumPy."""
    dur = max(1.0, float(duration_sec))
    total_samples = int(dur * sample_rate)
    t = np.linspace(0.0, dur, total_samples, endpoint=False, dtype=np.float32)

    chords = [
        (130.81, 196.00, 233.08, 293.66),
        (116.54, 174.61, 207.65, 261.63),
        (103.83, 155.56, 196.00, 233.08),
        (98.00, 146.83, 174.61, 233.08),
    ]
    signal = np.zeros(total_samples, dtype=np.float32)
    chord_len = 4.0
    for idx, freqs in enumerate(chords):
        mask = ((t % (chord_len * len(chords))) >= idx * chord_len) & (
            (t % (chord_len * len(chords))) < (idx + 1) * chord_len
        )
        if not np.any(mask):
            continue
        chord_wave = np.zeros_like(t)
        for f in freqs:
            chord_wave += np.sin(2.0 * math.pi * f * t) * 0.18
        local_t = (t % chord_len) / chord_len
        env = np.sin(math.pi * local_t) ** 0.75
        signal += np.where(mask, chord_wave * env, 0.0)

    fade_samples = min(total_samples // 4, int(1.0 * sample_rate))
    if fade_samples > 0:
        signal[:fade_samples] *= np.linspace(0.0, 1.0, fade_samples, dtype=np.float32)
        signal[-fade_samples:] *= np.linspace(1.0, 0.0, fade_samples, dtype=np.float32)

    pcm = np.clip(signal * 4200.0, -32767, 32767).astype(np.int16)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(pcm.tobytes())
    return out_wav


def generate_typing_sfx(
    total_duration_sec: float,
    typing_end_sec: float,
    out_wav: Path,
    sample_rate: int = 24000,
) -> Path:
    """Generate subtle realistic mechanical keystroke thocks ONLY during active code typing."""
    dur = max(1.0, float(total_duration_sec))
    total_samples = int(dur * sample_rate)
    signal = np.zeros(total_samples, dtype=np.float32)

    end_t = min(dur, max(0.0, float(typing_end_sec)))
    if end_t > 0.3:
        rng = np.random.default_rng(42)
        t_cursor = 0.12
        click_len = int(0.022 * sample_rate)
        click_t = np.linspace(0.0, 0.022, click_len, endpoint=False, dtype=np.float32)
        while t_cursor < end_t - 0.05:
            start_idx = int(t_cursor * sample_rate)
            if start_idx + click_len < total_samples:
                pitch = float(rng.uniform(180.0, 290.0))
                thock = (
                    np.sin(2.0 * math.pi * pitch * click_t)
                    + 0.4 * rng.normal(0.0, 0.25, click_len).astype(np.float32)
                ) * np.exp(-click_t * 170.0)
                signal[start_idx : start_idx + click_len] += thock * float(rng.uniform(0.35, 0.7))
            # Natural human typing cadence (occasional brief pause)
            step = float(rng.uniform(0.065, 0.13))
            if rng.random() < 0.09:
                step += float(rng.uniform(0.12, 0.25))
            t_cursor += step

    pcm = np.clip(signal * 15000.0, -32767, 32767).astype(np.int16)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(pcm.tobytes())
    return out_wav


def _synthesize_spoken_cadence_wav(text: str, out_wav: Path, sample_rate: int = 24000) -> float:
    """Offline deterministic spoken-cadence audio fallback for headless/sandboxed verification."""
    words = [w for w in re.split(r"\s+", text.strip()) if w]
    duration_sec = max(2.8, round(len(words) / 2.45 + 0.6, 2))
    total_samples = int(duration_sec * sample_rate)
    t = np.linspace(0.0, duration_sec, total_samples, endpoint=False, dtype=np.float32)

    signal = np.zeros(total_samples, dtype=np.float32)
    step = duration_sec / max(1, len(words))
    for i, word in enumerate(words):
        start_s = i * step
        end_s = min(duration_sec, start_s + step * 0.72)
        s_idx = int(start_s * sample_rate)
        e_idx = int(end_s * sample_rate)
        if e_idx <= s_idx:
            continue
        seg_t = t[s_idx:e_idx] - start_s
        base_pitch = 165.0 + (hash(word) % 55)
        tone = (
            0.50 * np.sin(2.0 * math.pi * base_pitch * seg_t)
            + 0.25 * np.sin(2.0 * math.pi * (base_pitch * 2.0) * seg_t)
            + 0.12 * np.sin(2.0 * math.pi * (base_pitch * 3.0) * seg_t)
        )
        env = np.sin(math.pi * np.linspace(0.0, 1.0, e_idx - s_idx, dtype=np.float32))
        signal[s_idx:e_idx] = tone * env * 0.22

    pcm = np.clip(signal * 24000.0, -32767, 32767).astype(np.int16)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(pcm.tobytes())
    return duration_sec


class TTSManager:
    """Synthesizes voiceover WAV files for English, Telugu, and Tenglish scripts."""

    def __init__(self, config: OfficeConfig) -> None:
        self.config = config
        self.ffmpeg_bin = shutil.which("ffmpeg") or "ffmpeg"

    def available_providers(self) -> dict[str, Any]:
        return {
            "kokoro_onnx": importlib.util.find_spec("kokoro_onnx") is not None
            and bool(self.config.kokoro_model_path),
            "edge_tts": importlib.util.find_spec("edge_tts") is not None,
            "macos_say": shutil.which("say") is not None,
            "synthetic": True,
            "voices": VOICE_PRESETS,
        }

    def resolve_voice_id(self, language: str, voice_override: str = "") -> str:
        if voice_override:
            return voice_override
        if self.config.selected_voice:
            # If user asked for English course and selected_voice is default Telugu, pick edge_en_voice
            if language == "en" and is_telugu_voice(self.config.selected_voice):
                return self.config.edge_en_voice
            return self.config.selected_voice
        if language == "en":
            return self.config.edge_en_voice
        return self.config.edge_te_voice

    def import_custom_audio(self, src_path: Path, out_wav: Path) -> tuple[Path, float]:
        """Convert user-uploaded or mic-recorded audio into normalized 24kHz mono WAV."""
        out_wav = Path(out_wav)
        out_wav.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                self.ffmpeg_bin,
                "-y",
                "-i",
                str(src_path),
                "-ar",
                "24000",
                "-ac",
                "1",
                "-c:a",
                "pcm_s16le",
                str(out_wav),
            ],
            check=True,
            capture_output=True,
        )
        ok, dur = _wav_has_audio(out_wav, min_duration_sec=0.1)
        if not ok:
            raise ValueError("Uploaded voiceover audio appears empty or unreadable.")
        return out_wav, dur

    def synthesize(
        self,
        text: str,
        language: str,
        out_wav: Path,
        voice_override: str = "",
    ) -> tuple[Path, float, str]:
        """Generate 24kHz mono PCM WAV and return (path, duration_sec, provider_used)."""
        out_wav = Path(out_wav)
        out_wav.parent.mkdir(parents=True, exist_ok=True)
        pref = self.config.tts_provider
        chosen_voice = self.resolve_voice_id(language, voice_override)

        if pref == "synthetic" and not voice_override:
            chain = ["synthetic"]
        elif pref not in ("auto", "synthetic"):
            chain = [pref, "synthetic"]
        elif chosen_voice.startswith("macos:"):
            chain = ["macos_say", "edge_tts", "synthetic"]
        else:
            chain = ["edge_tts", "kokoro", "macos_say", "synthetic"]

        for provider in chain:
            try:
                if provider == "edge_tts" and self._try_edge_tts(text, language, out_wav, chosen_voice):
                    ok, dur = _wav_has_audio(out_wav)
                    if ok:
                        return out_wav, dur, f"edge-tts:{chosen_voice}"
                elif provider == "kokoro" and self._try_kokoro(text, out_wav):
                    ok, dur = _wav_has_audio(out_wav)
                    if ok:
                        return out_wav, dur, "kokoro-onnx"
                elif provider == "macos_say" and self._try_macos_say(text, language, out_wav, chosen_voice):
                    ok, dur = _wav_has_audio(out_wav)
                    if ok:
                        v_label = chosen_voice.split(":", 1)[1] if chosen_voice.startswith("macos:") else (
                            self.config.te_voice if language == "te" else self.config.en_voice
                        )
                        return out_wav, dur, f"macos-say:{v_label}"
                elif provider == "synthetic":
                    dur = _synthesize_spoken_cadence_wav(text, out_wav)
                    return out_wav, dur, "offline-cadence-synth"
            except Exception:
                continue

        dur = _synthesize_spoken_cadence_wav(text, out_wav)
        return out_wav, dur, "offline-cadence-synth"

    def _try_kokoro(self, text: str, out_wav: Path) -> bool:
        if importlib.util.find_spec("kokoro_onnx") is None:
            return False
        if not self.config.kokoro_model_path or not Path(self.config.kokoro_model_path).exists():
            return False
        from kokoro_onnx import Kokoro  # type: ignore

        kokoro = Kokoro(self.config.kokoro_model_path, self.config.kokoro_voices_path)
        samples, sample_rate = kokoro.create(text, voice="af_heart", speed=1.0, lang="en-us")
        pcm = np.clip(samples * 32767.0, -32767, 32767).astype(np.int16)
        with wave.open(str(out_wav), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(int(sample_rate))
            w.writeframes(pcm.tobytes())
        return True

    def _try_edge_tts(
        self, text: str, language: str, out_wav: Path, chosen_voice: str
    ) -> bool:
        if importlib.util.find_spec("edge_tts") is None:
            return False
        import json as _json
        import edge_tts  # type: ignore

        if chosen_voice.startswith("macos:") or not chosen_voice:
            voice = self.config.edge_en_voice if language == "en" else self.config.edge_te_voice
        else:
            voice = chosen_voice

        rate = "-4%" if voice.startswith("te-") else "-1%"

        with tempfile.TemporaryDirectory(prefix="voffice_edge_") as tmp:
            mp3_path = Path(tmp) / "voice.mp3"
            bounds: list[dict[str, Any]] = []

            async def _run() -> None:
                comm = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
                with open(mp3_path, "wb") as f:
                    async for chunk in comm.stream():
                        if chunk.get("type") == "audio":
                            f.write(chunk["data"])
                        elif chunk.get("type") == "WordBoundary":
                            bounds.append(
                                {
                                    "t": round(chunk["offset"] / 10_000_000.0, 3),
                                    "d": round(chunk["duration"] / 10_000_000.0, 3),
                                    "w": str(chunk.get("text") or ""),
                                }
                            )

            asyncio.run(_run())
            if not mp3_path.exists() or mp3_path.stat().st_size == 0:
                return False
            if bounds:
                words_json = out_wav.with_suffix(".words.json")
                words_json.write_text(_json.dumps(bounds, ensure_ascii=False), encoding="utf-8")
            subprocess.run(
                [
                    self.ffmpeg_bin,
                    "-y",
                    "-i",
                    str(mp3_path),
                    "-ar",
                    "24000",
                    "-ac",
                    "1",
                    "-c:a",
                    "pcm_s16le",
                    str(out_wav),
                ],
                check=True,
                capture_output=True,
            )
        return True

    def _try_macos_say(
        self, text: str, language: str, out_wav: Path, chosen_voice: str
    ) -> bool:
        say_bin = shutil.which("say")
        if not say_bin:
            return False
        if chosen_voice.startswith("macos:"):
            voice = chosen_voice.split(":", 1)[1]
        elif is_telugu_voice(chosen_voice) or language == "te":
            voice = self.config.te_voice
        else:
            voice = self.config.en_voice

        with tempfile.TemporaryDirectory(prefix="voffice_say_") as tmp:
            aiff_path = Path(tmp) / "voice.aiff"
            proc = subprocess.run(
                [say_bin, "-v", voice, "-r", "175", "-o", str(aiff_path), text],
                capture_output=True,
                text=True,
                timeout=90,
            )
            if proc.returncode != 0 or not aiff_path.exists() or aiff_path.stat().st_size <= 4096:
                return False
            subprocess.run(
                [
                    self.ffmpeg_bin,
                    "-y",
                    "-i",
                    str(aiff_path),
                    "-ar",
                    "24000",
                    "-ac",
                    "1",
                    "-c:a",
                    "pcm_s16le",
                    str(out_wav),
                ],
                check=True,
                capture_output=True,
            )
        ok, _ = _wav_has_audio(out_wav)
        return ok
