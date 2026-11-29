"""Safe isolated local code sandbox for Python, JavaScript (Node), and Bash."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from ..models import SandboxResult

_BLOCKED_PATTERNS = [
    r"\brm\s+-rf\s+/",
    r"\bsudo\b",
    r"\bmkfs\b",
    r"\bdd\s+if=",
    r":\(\)\s*\{\s*:\|\s*:&\s*\}\s*;",
    r"\bshutdown\b",
    r"\breboot\b",
    r"!\s*pip\b",
    r"\bpip3?\s+install\b",
    r"nltk\.download\(",
]


def strip_code_fences(code: str) -> str:
    """Remove accidental markdown code fences (e.g. ```python ... ```) around code."""
    text = code.strip()
    m = re.match(r"^```[A-Za-z0-9_-]*\s*\n(.*?)\n?```\s*$", text, flags=re.DOTALL)
    if m:
        return m.group(1).strip() + "\n"
    return code


class CodeSandbox:
    """Executes tutorial snippets inside an isolated temporary directory with timeout."""

    def __init__(self, timeout_sec: int = 15) -> None:
        self.timeout_sec = timeout_sec

    @staticmethod
    def _safety_check(code: str) -> str | None:
        for pat in _BLOCKED_PATTERNS:
            if re.search(pat, code):
                return f"Blocked unsafe pattern matching: {pat}"
        return None

    def execute(
        self,
        code: str,
        language: str = "python",
        filename: str = "lesson.py",
        expected_output: str = "",
    ) -> SandboxResult:
        """Run code in an isolated temp folder and verify exit status + optional output."""
        code = strip_code_fences(code)
        if not code.strip():
            return SandboxResult(
                passed=True,
                language=language,
                command="",
                exit_code=0,
                stdout="",
                stderr="",
                duration_ms=0,
            )

        unsafe_reason = self._safety_check(code)
        if unsafe_reason:
            return SandboxResult(
                passed=False,
                language=language,
                command="",
                exit_code=1,
                stdout="",
                stderr=unsafe_reason,
                duration_ms=0,
                error_summary=unsafe_reason,
            )

        lang = language.lower().strip()
        with tempfile.TemporaryDirectory(prefix="voffice_sandbox_") as tmpdir:
            tmp_path = Path(tmpdir)
            safe_name = Path(filename or "lesson.py").name
            script_path = tmp_path / safe_name
            script_path.write_text(code, encoding="utf-8")

            if lang in ("html", "web"):
                return self._execute_html_in_browser(code, safe_name, expected_output)

            if lang in ("python", "py"):
                cmd = [sys.executable, str(script_path)]
            elif lang in ("javascript", "js", "node"):
                node_bin = shutil.which("node") or "node"
                cmd = [node_bin, str(script_path)]
            elif lang in ("bash", "sh", "shell"):
                cmd = ["bash", str(script_path)]
            else:
                return SandboxResult(
                    passed=False,
                    language=language,
                    command="",
                    exit_code=1,
                    stdout="",
                    stderr=f"Unsupported sandbox language: {language}",
                    duration_ms=0,
                    error_summary=f"Unsupported language: {language}",
                )

            env = {
                "PATH": os.environ.get("PATH", "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"),
                "HOME": str(tmp_path),
                "TMPDIR": str(tmp_path),
                "PYTHONDONTWRITEBYTECODE": "1",
                "PYTHONUNBUFFERED": "1",
            }
            cmd_str = " ".join(cmd)
            started = time.perf_counter()
            try:
                proc = subprocess.run(
                    cmd,
                    cwd=str(tmp_path),
                    env=env,
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                    timeout=self.timeout_sec,
                )
                elapsed_ms = int((time.perf_counter() - started) * 1000)
                stdout = (proc.stdout or "").strip()
                stderr = (proc.stderr or "").strip()
                passed = proc.returncode == 0
                err_summary = ""
                if not passed:
                    err_summary = stderr or f"Exited with non-zero code {proc.returncode}"
                elif expected_output and expected_output.strip() not in stdout:
                    passed = False
                    err_summary = (
                        f"Expected output containing {expected_output!r}, got {stdout!r}"
                    )
                return SandboxResult(
                    passed=passed,
                    language=lang,
                    command=cmd_str,
                    exit_code=proc.returncode,
                    stdout=stdout,
                    stderr=stderr,
                    duration_ms=elapsed_ms,
                    error_summary=err_summary,
                )
            except subprocess.TimeoutExpired:
                elapsed_ms = int((time.perf_counter() - started) * 1000)
                msg = f"Execution timed out after {self.timeout_sec}s"
                return SandboxResult(
                    passed=False,
                    language=lang,
                    command=cmd_str,
                    exit_code=124,
                    stdout="",
                    stderr=msg,
                    duration_ms=elapsed_ms,
                    error_summary=msg,
                )
            except FileNotFoundError as exc:
                elapsed_ms = int((time.perf_counter() - started) * 1000)
                return SandboxResult(
                    passed=False,
                    language=lang,
                    command=cmd_str,
                    exit_code=127,
                    stdout="",
                    stderr=str(exc),
                    duration_ms=elapsed_ms,
                    error_summary=str(exc),
                )

    def _execute_html_in_browser(
        self, code: str, filename: str, expected_output: str
    ) -> SandboxResult:
        """Render HTML/CSS/JS inside headless Chromium and capture console logs & runtime errors."""
        from playwright.sync_api import sync_playwright

        started = time.perf_counter()
        logs: list[str] = []
        errors: list[str] = []
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch()
                page = browser.new_page(viewport={"width": 800, "height": 600})
                page.on("console", lambda msg: logs.append(f"[{msg.type}] {msg.text}"))
                page.on("pageerror", lambda err: errors.append(str(err)))
                page.set_content(code, wait_until="load")
                # Trigger click on first interactive button if present to verify event handlers
                btn = page.locator("button").first
                if btn.count() > 0:
                    try:
                        btn.click(timeout=1000)
                    except Exception:
                        pass
                body_text = (page.locator("body").inner_text() or "").strip()
                browser.close()
        except Exception as exc:
            elapsed_ms = int((time.perf_counter() - started) * 1000)
            return SandboxResult(
                passed=False,
                language="html",
                command=f"chromium {filename}",
                exit_code=1,
                stdout="",
                stderr=str(exc),
                duration_ms=elapsed_ms,
                error_summary=str(exc),
            )

        elapsed_ms = int((time.perf_counter() - started) * 1000)
        stdout = "\n".join(logs) if logs else body_text[:300]
        stderr = "\n".join(errors)
        passed = len(errors) == 0
        err_summary = stderr
        if passed and expected_output and expected_output.strip() not in (stdout + "\n" + body_text):
            passed = False
            err_summary = f"Expected output containing {expected_output!r}, got {stdout!r}"
        return SandboxResult(
            passed=passed,
            language="html",
            command=f"open {filename} (Chrome DevTools)",
            exit_code=0 if passed else 1,
            stdout=stdout,
            stderr=stderr,
            duration_ms=elapsed_ms,
            error_summary=err_summary,
        )
