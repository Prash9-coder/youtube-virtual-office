"""Command-line interface for Virtual AI YouTube Office."""

from __future__ import annotations

import argparse
import json
import sys

from .config import OfficeConfig
from .pipeline.orchestrator import VirtualOfficeOrchestrator
from .web.server import run_server


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="virtual-office",
        description="100% Local AI Virtual Office for Tech Course YouTube Channels",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    serve_p = sub.add_parser("serve", help="Start the Virtual Office web dashboard")
    serve_p.add_argument("--host", default=None)
    serve_p.add_argument("--port", type=int, default=None)

    create_p = sub.add_parser("create", help="Run full 5-agent pipeline for a course topic")
    create_p.add_argument("topic", help="Course topic, e.g. 'Python Decorators & Closures'")
    create_p.add_argument("--language", choices=["en", "te", "tenglish"], default=None)
    create_p.add_argument("--voice", default="", help="Voice ID (e.g. te-IN-MohanNeural, en-IN-PrabhatNeural)")
    create_p.add_argument("--content-file", default="", help="Path to Markdown/Text file with your own script & code")
    create_p.add_argument("--adapt-ai", action="store_true", help="Convert custom notes into conversational script")
    create_p.add_argument("--minutes", type=int, default=18)
    create_p.add_argument("--modules", type=int, default=5)
    create_p.add_argument("--compact", action="store_true", help="Fast preview with 2 scenes/module")
    create_p.add_argument("--export", action="store_true", help="Package YouTube export bundle after edit")

    sub.add_parser("status", help="Inspect Ollama, TTS, YouTube, and desk readiness")

    args = parser.parse_args(argv)
    config = OfficeConfig.from_env()
    if getattr(args, "host", None):
        config.host = args.host
    if getattr(args, "port", None):
        config.port = args.port

    if args.command == "serve":
        run_server(config)
        return 0

    orch = VirtualOfficeOrchestrator(config)
    if args.command == "status":
        print(json.dumps(orch.system_status(), indent=2))
        return 0

    if args.command == "create":
        if args.content_file:
            from pathlib import Path
            raw_content = Path(args.content_file).read_text(encoding="utf-8")
            course = orch.produce_custom_course(
                topic=args.topic,
                raw_content=raw_content,
                language=args.language,
                voice_id=args.voice,
                adapt_with_ai=args.adapt_ai,
            )
        else:
            course = orch.produce_course(
                topic=args.topic,
                language=args.language,
                target_minutes=args.minutes,
                module_count=args.modules,
                compact_mode=args.compact,
                voice_id=args.voice,
            )
        print(f"Course ready for CEO review: {course.course_id}")
        print(f"Master MP4: {course.final_video_path} ({course.total_duration_sec}s)")
        print(f"Thumbnail:  {course.thumbnail_path}")
        print(f"Shorts:     {course.shorts_paths}")
        if args.export:
            res = orch.approve_and_publish(course.course_id, dry_run=True)
            print("Export bundle:", res["export_dir"])
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
