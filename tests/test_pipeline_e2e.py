"""End-to-end Virtual Office pipeline, FFmpeg output verification, and HTTP dashboard API test."""

from __future__ import annotations

import base64
import json
import socket
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace

from PIL import Image

from virtual_office.config import OfficeConfig
from virtual_office.pipeline.orchestrator import VirtualOfficeOrchestrator
from virtual_office.web.server import OfficeRequestHandler


def _dispatch_http(
    orch: VirtualOfficeOrchestrator,
    method: str,
    path: str,
    headers: dict[str, str] | None = None,
    body_obj: dict | None = None,
) -> tuple[int, dict[str, str], bytes]:
    """Exercise the real OfficeRequestHandler HTTP parser/router over an AF_UNIX socketpair."""
    srv_sock, cli_sock = socket.socketpair()
    body_bytes = json.dumps(body_obj).encode("utf-8") if body_obj is not None else b""
    hdr_lines = [f"{method} {path} HTTP/1.1", "Host: 127.0.0.1:8765", "Connection: close"]
    if headers:
        for k, v in headers.items():
            hdr_lines.append(f"{k}: {v}")
    if body_bytes:
        hdr_lines.append("Content-Type: application/json")
        hdr_lines.append(f"Content-Length: {len(body_bytes)}")
    raw_req = ("\r\n".join(hdr_lines) + "\r\n\r\n").encode("utf-8") + body_bytes

    fake_server = SimpleNamespace(orchestrator=orch)

    def _serve_one() -> None:
        try:
            OfficeRequestHandler(srv_sock, ("127.0.0.1", 0), fake_server)
        finally:
            srv_sock.close()

    t = threading.Thread(target=_serve_one, daemon=True)
    t.start()
    cli_sock.sendall(raw_req)
    chunks: list[bytes] = []
    while True:
        buf = cli_sock.recv(65536)
        if not buf:
            break
        chunks.append(buf)
    cli_sock.close()
    t.join(timeout=5)

    raw_resp = b"".join(chunks)
    head, _, payload = raw_resp.partition(b"\r\n\r\n")
    lines = head.decode("utf-8").split("\r\n")
    status_code = int(lines[0].split()[1])
    resp_headers: dict[str, str] = {}
    for line in lines[1:]:
        if ":" in line:
            k, _, v = line.partition(":")
            resp_headers[k.strip().lower()] = v.strip()
    return status_code, resp_headers, payload


def _ffprobe_streams(path: Path) -> dict[str, dict[str, str]]:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type,width,height,codec_name",
            "-of",
            "json",
            str(path),
        ],
        text=True,
    )
    data = json.loads(out)
    return {s["codec_type"]: s for s in data.get("streams", [])}


class TestPipelineEndToEnd(unittest.TestCase):
    def test_full_office_pipeline_and_web_api(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = OfficeConfig(
                project_root=root,
                workspace_dir=root / "ws",
                llm_provider="demo",
                default_language="tenglish",
                tts_provider="synthetic",
                fps=10,
                target_duration_minutes=15,
                default_module_count=2,
            )
            orch = VirtualOfficeOrchestrator(cfg)
            try:
                course = orch.produce_course(
                    topic="Python Decorators & Closures",
                    language="tenglish",
                    target_minutes=15,
                    module_count=2,
                    compact_mode=True,
                )

                self.assertEqual(course.status, "ready_for_ceo")
                self.assertEqual(len(course.modules), 2)
                self.assertGreater(course.total_duration_sec, 6.0)
                self.assertIn("00:00", course.chapters_text)

                # Verify code scenes actually ran and passed in sandbox
                code_scenes = [
                    s for m in course.modules for s in m.scenes if s.code_content.strip()
                ]
                self.assertGreaterEqual(len(code_scenes), 2)
                for cs in code_scenes:
                    self.assertTrue(cs.verification_passed)
                    self.assertIn("Batch Sum of Squares: 120", cs.verified_stdout)

                # Verify rendered Master MP4 streams (1920x1080 video + audio)
                master = Path(course.final_video_path)
                self.assertTrue(master.exists())
                streams = _ffprobe_streams(master)
                self.assertIn("video", streams)
                self.assertIn("audio", streams)
                self.assertEqual(int(streams["video"]["width"]), 1920)
                self.assertEqual(int(streams["video"]["height"]), 1080)

                # Verify 9:16 YouTube Short
                self.assertEqual(len(course.shorts_paths), 1)
                short_p = Path(course.shorts_paths[0])
                self.assertTrue(short_p.exists())
                short_streams = _ffprobe_streams(short_p)
                self.assertEqual(int(short_streams["video"]["width"]), 1080)
                self.assertEqual(int(short_streams["video"]["height"]), 1920)

                # Verify 1280x720 Thumbnail PNG
                thumb = Path(course.thumbnail_path)
                self.assertTrue(thumb.exists())
                with Image.open(thumb) as img:
                    self.assertEqual(img.size, (1280, 720))

                # Test Export Bundle Packaging (dry_run publish)
                pub = orch.approve_and_publish(course.course_id, privacy="private", dry_run=True)
                export_dir = Path(pub["export_dir"])
                self.assertTrue((export_dir / "course_master.mp4").exists())
                self.assertTrue((export_dir / "thumbnail.png").exists())
                self.assertTrue((export_dir / "short_1.mp4").exists())
                self.assertTrue((export_dir / "metadata.json").exists())

                # Test Web Handler endpoints + Range video streaming over AF_UNIX socketpair
                st, _, body = _dispatch_http(orch, "GET", "/")
                self.assertEqual(st, 200)
                self.assertIn(b"Virtual AI YouTube Office", body)

                st, _, body = _dispatch_http(orch, "GET", "/api/status")
                self.assertEqual(st, 200)
                status_json = json.loads(body.decode("utf-8"))
                self.assertEqual(len(status_json["desks"]), 5)

                st, _, body = _dispatch_http(orch, "GET", "/api/suggestions")
                self.assertEqual(st, 200)
                self.assertGreaterEqual(len(json.loads(body.decode("utf-8"))["ideas"]), 3)

                st, _, body = _dispatch_http(orch, "GET", f"/api/courses/{course.course_id}")
                self.assertEqual(st, 200)
                self.assertEqual(json.loads(body.decode("utf-8"))["course"]["course_id"], course.course_id)

                st, hdrs, body = _dispatch_http(
                    orch,
                    "HEAD",
                    f"/media/{course.course_id}/master.mp4",
                )
                self.assertEqual(st, 200)
                self.assertEqual(len(body), 0)
                self.assertEqual(hdrs.get("accept-ranges"), "bytes")

                st, hdrs, body = _dispatch_http(
                    orch,
                    "GET",
                    f"/media/{course.course_id}/master.mp4",
                    headers={"Range": "bytes=0-1023"},
                )
                self.assertEqual(st, 206)
                self.assertEqual(len(body), 1024)
                self.assertIn("bytes 0-1023/", hdrs.get("content-range", ""))

                desks = orch.db.list_desks()
                editor_desk = next(d for d in desks if d["agent_id"] == "editor")
                self.assertEqual(editor_desk["status"], "idle")

                st, _, body = _dispatch_http(
                    orch,
                    "POST",
                    "/api/settings",
                    body_obj={"default_language": "en"},
                )
                self.assertEqual(st, 200)
                self.assertEqual(json.loads(body.decode("utf-8"))["config"]["default_language"], "en")

                st, _, body = _dispatch_http(orch, "GET", "/api/analytics")
                self.assertEqual(st, 200)
                self.assertGreaterEqual(len(json.loads(body.decode("utf-8"))["snapshots"]), 1)

                # Test BYOC (Bring Your Own Content) + per-scene edit & custom voice upload
                custom_md = (
                    "# My Tenglish Course\n\n"
                    "## Module 1: Quick Test\n"
                    "Ippudu manam custom code run chesi chuddham.\n\n"
                    "```python\n"
                    "nums = [10, 20, 30]\n"
                    "print('Custom Sum:', sum(nums))\n"
                    "```\n"
                )
                c2 = orch.produce_custom_course(
                    topic="Custom Sum Demo",
                    raw_content=custom_md,
                    language="tenglish",
                    adapt_with_ai=False,
                )
                self.assertEqual(c2.status, "ready_for_ceo")
                self.assertEqual(len(c2.modules), 1)
                sc = c2.modules[0].scenes[0]
                self.assertTrue(sc.verification_passed)
                self.assertIn("Custom Sum: 60", sc.verified_stdout)

                st, _, body = _dispatch_http(
                    orch,
                    "POST",
                    f"/api/courses/{c2.course_id}/scenes/{sc.scene_id}/update",
                    body_obj={"narration_script": "Updated Tenglish narration mama!"},
                )
                self.assertEqual(st, 200)
                upd_course = json.loads(body.decode("utf-8"))["course"]
                self.assertEqual(
                    upd_course["modules"][0]["scenes"][0]["narration_script"],
                    "Updated Tenglish narration mama!",
                )

                # Upload custom WAV voiceover to that scene
                wav_bytes = Path(sc.audio_path).read_bytes()
                st, _, body = _dispatch_http(
                    orch,
                    "POST",
                    f"/api/courses/{c2.course_id}/scenes/{sc.scene_id}/voiceover",
                    body_obj={
                        "filename": "my_mic.wav",
                        "audio_base64": base64.b64encode(wav_bytes).decode("ascii"),
                    },
                )
                self.assertEqual(st, 200)
                vo_scene = json.loads(body.decode("utf-8"))["course"]["modules"][0]["scenes"][0]
                self.assertTrue(vo_scene["custom_audio"])
                self.assertEqual(vo_scene["tts_provider_used"], "custom-user-voice")

                # Test narrative-only long script splits cleanly into multiple visual scenes
                long_narr = (
                    "LESSON 01: JavaScript Ante Enti? Hi everyone welcome to JavaScript! "
                    "Previous courses lo HTML and CSS tho structure design chesam. "
                    "Web browsers lo native programming language JavaScript okkate. "
                    "Rust and C++ WebAssembly binary lo mathrame run avuthayi. "
                    "Amazon lo Add to Cart click cheyagane reload lekunda cart update avuthundhi. "
                    "Netflix lo hover chesthe preview vasthundhi, Swiggy lo live map move avuthundhi. "
                    "Car example lo HTML chassis, CSS paint, JavaScript engine and steering control! "
                    "Next lesson lo inka depth ga chuddham mama."
                )
                c3 = orch.strategist.build_course_from_custom_content(
                    topic="LESSON 01: JavaScript Ante Enti?",
                    raw_content=long_narr,
                    language="tenglish",
                    adapt_with_ai=False,
                )
                self.assertGreaterEqual(len(c3.modules[0].scenes), 2)
                combined_narr = " ".join(s.narration_script for s in c3.modules[0].scenes)
                self.assertIn("WebAssembly", combined_narr)
                self.assertIn("Swiggy", combined_narr)
                self.assertTrue(all(s.diagram_spec.get("metaphor") for s in c3.modules[0].scenes))

                from virtual_office.agents.strategist import _build_visual_slide_spec

                self.assertEqual(
                    _build_visual_slide_spec(
                        "HTML is the car chassis, CSS is paint, and JS is the engine.", "Car"
                    )["metaphor"],
                    "car_analogy",
                )
                self.assertEqual(
                    _build_visual_slide_spec(
                        "Amazon Add to Cart, Netflix preview, and Swiggy map use JS.", "Apps"
                    )["metaphor"],
                    "live_apps",
                )
                self.assertEqual(
                    _build_visual_slide_spec(
                        "Chrome browser runs JS natively while Rust compiles to WebAssembly binary.", "Browser"
                    )["metaphor"],
                    "browser_engine",
                )
                self.assertEqual(
                    _build_visual_slide_spec(
                        "Websites combine HTML structure, CSS styling, and JavaScript behavior.", "Trio"
                    )["metaphor"],
                    "web_trio",
                )

                # Test HTML split-screen interactive code lesson + show_captions=False + presentation_style
                html_md = (
                    "# Live Browser Demo\n\n"
                    "## Module 1: Button Click Demo\n\n"
                    "HTML button click cheyagane JS text update avuthundhi chuddam mama.\n\n"
                    "```html\n"
                    "<!DOCTYPE html><html><body>\n"
                    "<h2 id='msg'>Waiting</h2>\n"
                    "<button onclick=\"document.getElementById('msg').textContent='Active'; console.log('JS Ready!');\">Go</button>\n"
                    "</body></html>\n"
                    "```\n"
                )
                c_html = orch.produce_custom_course(
                    topic="Live JS HTML Demo",
                    raw_content=html_md,
                    language="tenglish",
                    show_captions=False,
                    presentation_style="telugu_tutor",
                )
                self.assertEqual(c_html.status, "ready_for_ceo")
                self.assertFalse(c_html.show_captions)
                self.assertEqual(c_html.presentation_style, "telugu_tutor")
                html_scene = c_html.modules[0].scenes[0]
                self.assertEqual(html_scene.code_language, "html")
                self.assertTrue(html_scene.verification_passed)
                self.assertIn("JS Ready!", html_scene.verified_stdout)
                self.assertTrue(Path(c_html.final_video_path).exists())

                st, _, body = _dispatch_http(
                    orch,
                    "POST",
                    "/api/settings",
                    body_obj={"presentation_style": "dark_studio", "show_captions": False},
                )
                self.assertEqual(st, 200)
                cfg_resp = json.loads(body.decode("utf-8"))["config"]
                self.assertEqual(cfg_resp["presentation_style"], "dark_studio")
                self.assertFalse(cfg_resp["show_captions"])

                # Verify topic-coherent chunking never bleeds Swiggy into Car Analogy
                coherent_script = (
                    "Amazon lo Add to Cart click cheyagane count maruthundhi. "
                    "Swiggy lo delivery partner live ga move avuthadu. "
                    "Deeniki oka modern car ni imagine chesukondi. "
                    "Car chassis wheels idi HTML. Glossy paint leather seats idi CSS. "
                    "Mari engine accelerator sensors ade JavaScript! JS lekunte lifeless showpiece."
                )
                c_coherent = orch.strategist.build_course_from_custom_content(
                    topic="Coherent Flow",
                    raw_content=coherent_script,
                    language="tenglish",
                    adapt_with_ai=False,
                )
                c_scenes = c_coherent.modules[0].scenes
                self.assertEqual(len(c_scenes), 2)
                self.assertEqual(c_scenes[0].diagram_spec.get("metaphor"), "live_apps")
                self.assertIn("Swiggy", c_scenes[0].narration_script)
                self.assertNotIn("chassis", c_scenes[0].narration_script.lower())
                self.assertEqual(c_scenes[1].diagram_spec.get("metaphor"), "car_analogy")
                self.assertNotIn("Swiggy", c_scenes[1].narration_script)
                self.assertIn("showpiece", c_scenes[1].narration_script.lower())
            finally:
                orch.db.close()


if __name__ == "__main__":
    unittest.main()
