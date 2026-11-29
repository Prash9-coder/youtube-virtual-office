"""Text-to-Speech providers and audio-first beat alignment."""

from .aligner import build_scene_beats, clean_text_for_tts, measure_wav_duration
from .providers import VOICE_PRESETS, TTSManager, generate_ambient_pad, generate_typing_sfx, is_telugu_voice
from .tenglish import prepare_tenglish_for_telugu_voice, transliterate_tenglish_words

__all__ = [
    "TTSManager",
    "VOICE_PRESETS",
    "generate_ambient_pad",
    "generate_typing_sfx",
    "is_telugu_voice",
    "measure_wav_duration",
    "build_scene_beats",
    "clean_text_for_tts",
    "prepare_tenglish_for_telugu_voice",
    "transliterate_tenglish_words",
]
