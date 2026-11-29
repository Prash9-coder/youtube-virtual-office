"""Zero-dependency HTTP REST API, Range video streaming server, and Virtual Office SPA host."""

from __future__ import annotations

import base64
import json
import mimetypes
import re
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from ..config import OfficeConfig
from ..pipeline.orchestrator import VirtualOfficeOrchestrator

_STATIC_DIR = Path(__file__).resolve().parent / "static"


class VirtualOfficeHTTPServer(ThreadingHTTPServer):
    """ThreadingHTTPServer carrying shared VirtualOfficeOrchestrator state."""

    daemon_threads = True

    def __init__(
        self,
        server_address: tuple[str, int],
        handler_cls: type[BaseHTTPRequestHandler],
        orchestrator: VirtualOfficeOrchestrator,
    ) -> None:
        self.orchestrator = orchestrator
        super().__init__(server_address, handler_cls)


class OfficeRequestHandler(BaseHTTPRequestHandler):
    """Handles SPA assets, REST API endpoints, OAuth callback, and Range video streaming."""

    protocol_version = "HTTP/1.1"

    @property
    def orch(self) -> VirtualOfficeOrchestrator:
        return self.server.orchestrator  # type: ignore[attr-defined]

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        # Keep console output clean unless debugging
        return

    def _safe_write(self, data: bytes) -> bool:
        try:
            self.wfile.write(data)
            return True
        except (BrokenPipeError, ConnectionResetError, OSError):
            return False

    def _send_json(self, payload: Any, status: int = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self._safe_write(body)

    def _send_html(self, html_text: str, status: int = HTTPStatus.OK) -> None:
        body = html_text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self._safe_write(body)

    def _read_json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw) if raw.strip() else {}

    def _serve_file_with_range(
        self, file_path: Path, content_type: str, head_only: bool = False, cache_seconds: int = 0
    ) -> None:
        if not file_path.exists() or not file_path.is_file():
            self._send_json({"error": "File not found"}, status=HTTPStatus.NOT_FOUND)
            return

        total_size = file_path.stat().st_size
        cache_hdr = f"public, max-age={cache_seconds}" if cache_seconds > 0 else "no-cache"
        range_header = self.headers.get("Range")
        if range_header:
            m = re.match(r"bytes=(\d+)-(\d*)", range_header.strip())
            if m:
                start = int(m.group(1))
                end = int(m.group(2)) if m.group(2) else total_size - 1
                end = min(end, total_size - 1)
                if start <= end < total_size:
                    chunk_len = end - start + 1
                    self.send_response(HTTPStatus.PARTIAL_CONTENT)
                    self.send_header("Content-Type", content_type)
                    self.send_header("Accept-Ranges", "bytes")
                    self.send_header("Content-Range", f"bytes {start}-{end}/{total_size}")
                    self.send_header("Content-Length", str(chunk_len))
                    self.send_header("Cache-Control", cache_hdr)
                    self.end_headers()
                    if head_only:
                        return
                    with file_path.open("rb") as f:
                        f.seek(start)
                        remaining = chunk_len
                        while remaining > 0:
                            buf = f.read(min(65536, remaining))
                            if not buf:
                                break
                            if not self._safe_write(buf):
                                return
                            remaining -= len(buf)
                    return

        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(total_size))
        self.send_header("Cache-Control", cache_hdr)
        self.end_headers()
        if head_only:
            return
        with file_path.open("rb") as f:
            while True:
                buf = f.read(65536)
                if not buf:
                    break
                if not self._safe_write(buf):
                    return

    def do_GET(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path == "/" or path == "/index.html":
            self._serve_static("index.html")
            return
        if path.startswith("/static/"):
            rel = path[len("/static/") :]
            self._serve_static(rel)
            return

        if path == "/api/status":
            self._send_json(self.orch.system_status())
            return

        if path == "/api/suggestions":
            niche = (qs.get("niche") or ["Python & AI Systems"])[0]
            ideas = self.orch.strategist.suggest_course_topics(niche=niche)
            self._send_json({"ideas": ideas})
            return

        if path == "/api/courses":
            courses = [c.to_dict() for c in self.orch.db.list_courses()]
            self._send_json({"courses": courses})
            return

        if path.startswith("/api/courses/"):
            course_id = path[len("/api/courses/") :].strip("/")
            course = self.orch.db.get_course(course_id)
            if not course:
                self._send_json({"error": "Course not found"}, status=HTTPStatus.NOT_FOUND)
                return
            self._send_json({"course": course.to_dict()})
            return

        if path == "/api/logs":
            cid = (qs.get("course_id") or [""])[0]
            limit = int((qs.get("limit") or ["80"])[0])
            self._send_json({"logs": self.orch.db.list_logs(limit=limit, course_id=cid)})
            return

        if path == "/api/analytics":
            self._send_json({"snapshots": self.orch.db.list_analytics(limit=20)})
            return

        if path == "/api/youtube/oauth/start":
            host = self.headers.get("Host") or f"{self.orch.config.host}:{self.orch.config.port}"
            redirect_uri = f"http://{host}/api/youtube/oauth/callback"
            try:
                auth_url = self.orch.channel_manager.build_oauth_authorize_url(redirect_uri)
                self._send_json({"auth_url": auth_url, "redirect_uri": redirect_uri})
            except FileNotFoundError as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/youtube/oauth/callback":
            code = (qs.get("code") or [""])[0]
            if not code:
                self._send_html("<h2>Missing OAuth authorization code.</h2>", HTTPStatus.BAD_REQUEST)
                return
            host = self.headers.get("Host") or f"{self.orch.config.host}:{self.orch.config.port}"
            redirect_uri = f"http://{host}/api/youtube/oauth/callback"
            try:
                self.orch.channel_manager.exchange_oauth_code(code, redirect_uri)
                self._send_html(
                    "<html><body style='background:#0f172a;color:#f8fafc;font-family:sans-serif;padding:40px;'>"
                    "<h2>✅ YouTube Channel Connected!</h2>"
                    "<p>You can close this tab and return to Virtual Office Dashboard.</p>"
                    "<script>setTimeout(()=>window.location='/', 1500);</script></body></html>"
                )
            except Exception as exc:
                self._send_html(f"<h2>OAuth exchange failed: {exc}</h2>", HTTPStatus.BAD_REQUEST)
            return

        if self._serve_media(path, head_only=False):
            return

        self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

    def _serve_media(self, path: str, head_only: bool = False) -> bool:
        if not path.startswith("/media/"):
            return False
        parts = [p for p in path[len("/media/") :].split("/") if p]
        if len(parts) == 2:
            course_id, asset = parts
            course = self.orch.db.get_course(course_id)
            if not course:
                self._send_json({"error": "Course not found"}, status=HTTPStatus.NOT_FOUND)
                return True
            if asset == "master.mp4" and course.final_video_path:
                self._serve_file_with_range(
                    Path(course.final_video_path), "video/mp4", head_only=head_only, cache_seconds=3600
                )
                return True
            if asset == "short.mp4" and course.shorts_paths:
                self._serve_file_with_range(
                    Path(course.shorts_paths[0]), "video/mp4", head_only=head_only, cache_seconds=3600
                )
                return True
            if asset == "thumbnail.png" and course.thumbnail_path:
                self._serve_file_with_range(
                    Path(course.thumbnail_path), "image/png", head_only=head_only, cache_seconds=3600
                )
                return True
        self._send_json({"error": "Media asset not found"}, status=HTTPStatus.NOT_FOUND)
        return True

    def do_HEAD(self) -> None:  # noqa: N802
        path = urllib.parse.urlparse(self.path).path
        if self._serve_media(path, head_only=True):
            return
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_POST(self) -> None:  # noqa: N802
        path = urllib.parse.urlparse(self.path).path
        try:
            body = self._read_json_body()
        except json.JSONDecodeError:
            self._send_json({"error": "Invalid JSON body"}, status=HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/courses":
            topic = str(body.get("topic") or "").strip()
            if not topic:
                self._send_json({"error": "topic is required"}, status=HTTPStatus.BAD_REQUEST)
                return
            # If user pasted a full multi-sentence lesson script into the short Topic box, route to BYOC automatically
            if len(topic) > 180 and " " in topic:
                first_chunk = re.split(r"[.!?\n]", topic, maxsplit=1)[0].strip()
                short_title = (first_chunk[:72].rstrip() or topic[:72].rstrip())
                course = self.orch.start_custom_course_async(
                    topic=short_title,
                    raw_content=topic,
                    language=body.get("language") or None,
                    voice_id=str(body.get("voice_id") or ""),
                    adapt_with_ai=False,
                    show_captions=body.get("show_captions"),
                    presentation_style=str(body.get("presentation_style") or ""),
                )
            else:
                course = self.orch.start_course_async(
                    topic=topic,
                    language=body.get("language") or None,
                    niche=str(body.get("niche") or "Software Engineering & AI"),
                    target_minutes=int(body.get("target_minutes") or 18),
                    module_count=int(body.get("module_count") or 5),
                    compact_mode=bool(body.get("compact_mode", False)),
                    voice_id=str(body.get("voice_id") or ""),
                    show_captions=body.get("show_captions"),
                    presentation_style=str(body.get("presentation_style") or ""),
                )
            self._send_json({"course": course.to_dict()}, status=HTTPStatus.ACCEPTED)
            return

        if path == "/api/courses/custom":
            topic = str(body.get("topic") or "").strip()
            raw_content = str(body.get("raw_content") or "").strip()
            if not topic or not raw_content:
                self._send_json(
                    {"error": "Both topic and raw_content are required"},
                    status=HTTPStatus.BAD_REQUEST,
                )
                return
            course = self.orch.start_custom_course_async(
                topic=topic,
                raw_content=raw_content,
                language=body.get("language") or None,
                voice_id=str(body.get("voice_id") or ""),
                adapt_with_ai=bool(body.get("adapt_with_ai", False)),
                show_captions=body.get("show_captions"),
                presentation_style=str(body.get("presentation_style") or ""),
            )
            self._send_json({"course": course.to_dict()}, status=HTTPStatus.ACCEPTED)
            return

        m_scene_upd = re.match(r"^/api/courses/([^/]+)/scenes/([^/]+)/update$", path)
        if m_scene_upd:
            course_id, scene_id = m_scene_upd.group(1), m_scene_upd.group(2)
            try:
                course = self.orch.update_scene_and_rerender(
                    course_id=course_id,
                    scene_id=scene_id,
                    narration_script=body.get("narration_script"),
                    code_content=body.get("code_content"),
                    title=body.get("title"),
                )
                self._send_json({"course": course.to_dict()})
            except KeyError as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.NOT_FOUND)
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        m_scene_vo = re.match(r"^/api/courses/([^/]+)/scenes/([^/]+)/voiceover$", path)
        if m_scene_vo:
            course_id, scene_id = m_scene_vo.group(1), m_scene_vo.group(2)
            b64 = str(body.get("audio_base64") or "")
            fname = str(body.get("filename") or "voice.webm")
            if not b64:
                self._send_json({"error": "audio_base64 is required"}, status=HTTPStatus.BAD_REQUEST)
                return
            if "," in b64 and b64.startswith("data:"):
                b64 = b64.split(",", 1)[1]
            try:
                audio_bytes = base64.b64decode(b64)
                course = self.orch.upload_scene_voiceover(
                    course_id=course_id,
                    scene_id=scene_id,
                    filename=fname,
                    audio_bytes=audio_bytes,
                )
                self._send_json({"course": course.to_dict()})
            except KeyError as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.NOT_FOUND)
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        m_pub = re.match(r"^/api/courses/([^/]+)/publish$", path)
        if m_pub:
            course_id = m_pub.group(1)
            privacy = str(body.get("privacy") or "private")
            dry_run = bool(body.get("dry_run", False))
            try:
                result = self.orch.approve_and_publish(
                    course_id=course_id, privacy=privacy, dry_run=dry_run
                )
                self._send_json({"result": result})
            except KeyError as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.NOT_FOUND)
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        m_res = re.match(r"^/api/courses/([^/]+)/resume$", path)
        if m_res:
            course_id = m_res.group(1)
            try:
                course = self.orch.resume_course_async(course_id)
                self._send_json({"course": course.to_dict()}, status=HTTPStatus.ACCEPTED)
            except KeyError as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.NOT_FOUND)
            return

        if path == "/api/settings":
            status_payload = self.orch.update_settings(body)
            self._send_json(status_payload)
            return

        self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

    def do_DELETE(self) -> None:  # noqa: N802
        path = urllib.parse.urlparse(self.path).path
        if path.startswith("/api/courses/"):
            course_id = path[len("/api/courses/") :].strip("/")
            deleted = self.orch.db.delete_course(course_id)
            if not deleted:
                self._send_json({"error": "Course not found"}, status=HTTPStatus.NOT_FOUND)
                return
            self._send_json({"deleted": True, "course_id": course_id})
            return

        self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

    def _serve_static(self, rel_path: str) -> None:
        safe = (_STATIC_DIR / rel_path).resolve()
        if not str(safe).startswith(str(_STATIC_DIR.resolve())) or not safe.exists():
            self._send_json({"error": "Static asset not found"}, status=HTTPStatus.NOT_FOUND)
            return
        ctype, _ = mimetypes.guess_type(str(safe))
        self._serve_file_with_range(safe, ctype or "application/octet-stream")


def create_server(config: OfficeConfig) -> VirtualOfficeHTTPServer:
    orch = VirtualOfficeOrchestrator(config)
    return VirtualOfficeHTTPServer((config.host, config.port), OfficeRequestHandler, orch)


def run_server(config: OfficeConfig) -> None:
    server = create_server(config)
    print(f"Virtual AI YouTube Office running at http://{config.host}:{config.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Virtual Office server...")
    finally:
        server.server_close()
        server.orchestrator.db.close()
