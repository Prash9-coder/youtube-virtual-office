"""Tests for TTS audio generation, ambient pad synthesis, and audio-first beat alignment."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from virtual_office.config import OfficeConfig
from virtual_office.models import SceneSpec
from virtual_office.tts.aligner import build_scene_beats, clean_text_for_tts, measure_wav_duration
from virtual_office.tts.providers import TTSManager, generate_ambient_pad, generate_typing_sfx
from virtual_office.tts.tenglish import transliterate_tenglish_words


class TestTTSAndAligner(unittest.TestCase):
    def test_tts_synthesize_and_beat_alignment(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = OfficeConfig(
                project_root=Path(tmp),
                workspace_dir=Path(tmp) / "ws",
                tts_provider="auto",
            )
            tts = TTSManager(cfg)
            wav_path = Path(tmp) / "voice.wav"
            out_wav, dur, provider = tts.synthesize(
                "Ippudu manam Python decorator step by step chuddham.",
                language="tenglish",
                out_wav=wav_path,
            )
            self.assertTrue(out_wav.exists())
            self.assertGreater(dur, 1.5)
            self.assertAlmostEqual(measure_wav_duration(out_wav), dur, places=1)
            self.assertTrue(bool(provider))

            ambient = generate_ambient_pad(dur, Path(tmp) / "ambient.wav")
            self.assertTrue(ambient.exists())
            self.assertGreater(measure_wav_duration(ambient), 1.0)

            scene = SceneSpec(
                scene_id="s1",
                module_index=1,
                scene_index=1,
                title="Decorators",
                visual_type="code_walkthrough",
                language="tenglish",
                narration_script="Line one defines the wrapper. Line two calls functools wraps cleanly. Terminal shows output.",
                code_content="import functools\ndef wrap(fn):\n    return fn\nprint('ok')",
                verified_stdout="ok",
                key_points=["Keep metadata clean"],
            )
            beats = build_scene_beats(scene, dur)
            self.assertGreaterEqual(len(beats), 2)
            self.assertEqual(beats[0].start_sec, 0.0)
            self.assertAlmostEqual(beats[-1].end_sec, dur, places=2)
            self.assertTrue(beats[-1].show_terminal)

    def test_clean_text_for_tts(self) -> None:
        cleaned = clean_text_for_tts("Use `functools.wraps` so __name__ == original")
        self.assertIn("functools wraps", cleaned)
        self.assertIn("dunder name", cleaned)
        self.assertIn("equals", cleaned)

    def test_romanized_tenglish_transliteration_and_typing_sfx(self) -> None:
        converted = transliterate_tenglish_words(
            "Ippudu manam Python decorator step by step chuddham mama."
        )
        self.assertIn("ఇప్పుడు", converted)
        self.assertIn("మనం", converted)
        self.assertIn("Python", converted)
        self.assertIn("decorator", converted)
        self.assertIn("చూద్దాం", converted)

        with tempfile.TemporaryDirectory() as tmp:
            sfx = generate_typing_sfx(4.0, 2.5, Path(tmp) / "typing.wav")
            self.assertTrue(sfx.exists())
            self.assertAlmostEqual(measure_wav_duration(sfx), 4.0, places=1)

    def test_tenglish_preserves_cpp_and_wordboundary_cues(self) -> None:
        txt = transliterate_tenglish_words(
            "Websites ki pranam pose JavaScript, C++ & C tho games, cart 0 nunchi 1 ki chese browser loki."
        )
        self.assertIn("ప్రాణం పోసే", txt)
        self.assertIn("C++", txt)
        self.assertNotIn("చ++", txt)
        self.assertIn("zero నుంచి one కు", txt)
        self.assertIn("చేసే", txt)
        self.assertIn("లోకి", txt)

        with tempfile.TemporaryDirectory() as tmp:
            wav_p = Path(tmp) / "scene.wav"
            wav_p.write_bytes(b"RIFF")
            words_p = wav_p.with_suffix(".words.json")
            import json
            words_p.write_text(
                json.dumps(
                    [
                        {"t": 0.2, "d": 0.5, "w": "car"},
                        {"t": 1.0, "d": 0.5, "w": "chassis"},
                        {"t": 8.5, "d": 0.6, "w": "paint"},
                        {"t": 14.0, "d": 0.7, "w": "engine"},
                    ]
                ),
                encoding="utf-8",
            )
            scene = SceneSpec(
                scene_id="s_wb",
                module_index=1,
                scene_index=1,
                title="Car",
                visual_type="architecture_diagram",
                language="tenglish",
                narration_script="Car chassis is HTML. Glossy paint is CSS. Engine is JavaScript.",
                audio_path=str(wav_p),
                diagram_spec={
                    "metaphor": "car_analogy",
                    "nodes": [
                        {"title": "HTML", "detail": "Chassis", "trigger_terms": ["chassis"]},
                        {"title": "CSS", "detail": "Paint", "trigger_terms": ["paint"]},
                        {"title": "JS", "detail": "Engine", "trigger_terms": ["engine"]},
                    ],
                },
            )
            beats = build_scene_beats(scene, duration_sec=20.0)
            cues = scene.diagram_spec.get("cues") or []
            self.assertEqual(len(cues), 3)
            self.assertAlmostEqual(cues[0]["t"], 0.0, places=2)
            self.assertGreater(cues[1]["t"], 7.5)
            self.assertGreater(cues[2]["t"], 13.0)
            self.assertGreaterEqual(len(beats), 2)
            # Beats must be strictly contiguous with zero gap at breath pauses
            for idx in range(len(beats) - 1):
                self.assertEqual(beats[idx].end_sec, beats[idx + 1].start_sec)
            self.assertAlmostEqual(beats[-1].end_sec, 20.0, places=2)


if __name__ == "__main__":
    unittest.main()
