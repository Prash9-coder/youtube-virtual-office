"""Tests for isolated CodeSandbox and Ollama JSON extraction."""

from __future__ import annotations

import unittest

from virtual_office.llm.ollama_client import extract_json_payload
from virtual_office.sandbox.executor import CodeSandbox, strip_code_fences


class TestSandboxAndLLMHelpers(unittest.TestCase):
    def test_python_execution_success_and_expected_match(self) -> None:
        sb = CodeSandbox(timeout_sec=5)
        res = sb.execute(
            code="print('sum=', sum([1, 2, 3, 4]))",
            language="python",
            filename="ok.py",
            expected_output="sum= 10",
        )
        self.assertTrue(res.passed)
        self.assertEqual(res.exit_code, 0)
        self.assertIn("sum= 10", res.stdout)

    def test_python_execution_failure_and_mismatch(self) -> None:
        sb = CodeSandbox(timeout_sec=5)
        bad = sb.execute(code="raise ValueError('boom')", language="python")
        self.assertFalse(bad.passed)
        self.assertNotEqual(bad.exit_code, 0)
        self.assertIn("ValueError", bad.stderr)

        mismatch = sb.execute(
            code="print('hello')",
            language="python",
            expected_output="goodbye",
        )
        self.assertFalse(mismatch.passed)
        self.assertIn("Expected output", mismatch.error_summary)

    def test_unsafe_pattern_blocked(self) -> None:
        sb = CodeSandbox(timeout_sec=5)
        blocked = sb.execute(code="rm -rf /", language="bash")
        self.assertFalse(blocked.passed)
        self.assertIn("Blocked unsafe", blocked.error_summary)

    def test_timeout_enforced(self) -> None:
        sb = CodeSandbox(timeout_sec=1)
        timed_out = sb.execute(code="import time; time.sleep(3)", language="python")
        self.assertFalse(timed_out.passed)
        self.assertEqual(timed_out.exit_code, 124)

    def test_javascript_execution(self) -> None:
        sb = CodeSandbox(timeout_sec=5)
        res = sb.execute(
            code="console.log([1,2,3].reduce((a,b)=>a+b, 0));",
            language="javascript",
            filename="app.js",
            expected_output="6",
        )
        self.assertTrue(res.passed)

    def test_extract_json_payload_with_fences(self) -> None:
        raw = 'Here is the plan:\n```json\n{"title": "Decorators", "count": 5}\n```'
        parsed = extract_json_payload(raw)
        self.assertEqual(parsed["title"], "Decorators")
        self.assertEqual(parsed["count"], 5)

    def test_strip_code_fences_and_stdin_non_blocking(self) -> None:
        sb = CodeSandbox(timeout_sec=3)
        fenced = "```python\nprint('clean_ok')\n```"
        self.assertEqual(strip_code_fences(fenced).strip(), "print('clean_ok')")
        res = sb.execute(code=fenced, language="python", expected_output="clean_ok")
        self.assertTrue(res.passed)

        # input() must fail immediately with EOFError rather than blocking until timeout
        inp_res = sb.execute(code="x = input('name: ')", language="python")
        self.assertFalse(inp_res.passed)
        self.assertIn("EOFError", inp_res.stderr)

        pip_res = sb.execute(code="!pip install flask", language="python")
        self.assertFalse(pip_res.passed)
        self.assertIn("Blocked", pip_res.error_summary)

    def test_html_browser_execution_click_console_and_pageerror(self) -> None:
        sb = CodeSandbox(timeout_sec=10)
        ok_html = (
            "<!DOCTYPE html><html><body>"
            "<p id='out'>Before</p>"
            "<button onclick=\"document.getElementById('out').textContent='AfterClick'; "
            "console.log('ClickedBtn');\">Run</button>"
            "</body></html>"
        )
        ok_res = sb.execute(
            code=ok_html,
            language="html",
            filename="demo.html",
            expected_output="AfterClick",
        )
        self.assertTrue(ok_res.passed, ok_res.error_summary)
        self.assertEqual(ok_res.language, "html")
        self.assertIn("ClickedBtn", ok_res.stdout)

        bad_html = "<html><body><script>throw new Error('dom_boom');</script></body></html>"
        bad_res = sb.execute(code=bad_html, language="html", filename="broken.html")
        self.assertFalse(bad_res.passed)
        self.assertNotEqual(bad_res.exit_code, 0)
        self.assertIn("dom_boom", bad_res.stderr)


if __name__ == "__main__":
    unittest.main()
