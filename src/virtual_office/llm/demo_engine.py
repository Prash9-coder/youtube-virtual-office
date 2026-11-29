"""Rich offline course & code curriculum generator when Ollama is not yet running."""

from __future__ import annotations

import re
from typing import Any


def _localize(language: str, en_text: str, te_text: str, tenglish_text: str) -> str:
    if language == "te":
        return te_text
    if language == "tenglish":
        return tenglish_text
    return en_text


def build_demo_course_outline(
    topic: str,
    language: str,
    niche: str,
    target_minutes: int,
    module_count: int = 5,
) -> dict[str, Any]:
    """Generate a realistic multi-module long-form course outline for any tech topic."""
    per_mod = round(max(2.5, target_minutes / max(1, module_count)), 1)
    title_suffix = _localize(
        language,
        "Complete Hands-On Deep Dive",
        "పూర్తి ప్రాక్టికల్ కోర్స్",
        "Complete Practical Masterclass",
    )
    subtitle = _localize(
        language,
        f"From Core Internals to Verified Production Code ({target_minutes} min Course)",
        f"బేసిక్స్ నుండి ప్రొడక్షన్ కోడ్ వరకు ({target_minutes} నిమిషాల కోర్స్)",
        f"Core Concepts nundi Verified Production Code Varaku ({target_minutes} min Course)",
    )

    topic_lower = topic.lower()
    if "python" in topic_lower or "decorator" in topic_lower or "async" in topic_lower:
        templates = [
            ("Why & Mental Model: First-Class Functions", "Understand how functions behave as objects and closures in memory.", "architecture_diagram"),
            ("Building Your First Wrapper Step-by-Step", "Write a clean timing and logging wrapper from scratch and verify runtime output.", "code_walkthrough"),
            ("Production Patterns: functools.wraps & Retry Logic", "Preserve metadata and implement resilient exponential backoff retries.", "code_walkthrough"),
            ("Live Terminal Benchmarking & Edge Cases", "Inspect real stdout profiling, exception propagation, and common pitfalls.", "terminal_demo"),
            ("Real-World Mini Project & Interview Recap", "Combine auth + caching wrappers in an API handler and test everything.", "quiz_recap"),
        ]
    elif "docker" in topic_lower or "kubernetes" in topic_lower or "devops" in topic_lower:
        templates = [
            ("Containers vs VMs: Under the Hood", "Visualize Linux namespaces, cgroups, and layered filesystems cleanly.", "architecture_diagram"),
            ("Writing Clean Configuration & Automation Scripts", "Build reproducible environment specs in Python/Shell and validate outputs.", "code_walkthrough"),
            ("Multi-Stage Optimization & Caching Internals", "Cut build sizes dramatically with smart layer ordering.", "code_walkthrough"),
            ("Live CLI Inspection & Troubleshooting", "Run diagnostics, inspect logs, and verify health check behavior.", "terminal_demo"),
            ("Production Checklist & Recap Quiz", "Review security non-root rules, resource caps, and key takeaways.", "quiz_recap"),
        ]
    else:
        templates = [
            (f"Core Architecture & Why {topic} Matters", f"Build a rock-solid mental model of {topic} internals and data flow.", "architecture_diagram"),
            (f"Hands-On Implementation: Building {topic} Basics", f"Write clean, runnable code demonstrating {topic} fundamentals.", "code_walkthrough"),
            (f"Real-World Patterns & Error Handling in {topic}", f"Upgrade starter code with validation, caching, and clean abstractions.", "code_walkthrough"),
            (f"Live Terminal Profiling & Edge-Case Testing", f"Execute stress tests in the terminal and analyze actual runtime output.", "terminal_demo"),
            (f"Capstone Walkthrough & Course Recap", f"Review production best practices and interview takeaways for {topic}.", "quiz_recap"),
        ]

    modules: list[dict[str, Any]] = []
    for idx in range(module_count):
        tpl_title, tpl_obj, focus_type = templates[idx % len(templates)]
        if idx >= len(templates):
            tpl_title = f"Deep Dive Part {idx + 1}: {topic} Applied"
        modules.append(
            {
                "module_index": idx + 1,
                "title": f"Module {idx + 1}: {tpl_title}",
                "learning_objective": tpl_obj,
                "target_minutes": per_mod,
                "focus_type": focus_type,
            }
        )

    return {
        "title": f"{topic} — {title_suffix}",
        "subtitle": subtitle,
        "niche": niche,
        "modules": modules,
    }


def build_demo_module_scenes(
    topic: str,
    module_index: int,
    module_title: str,
    learning_objective: str,
    language: str,
    compact_mode: bool = False,
) -> list[dict[str, Any]]:
    """Build scenes for one module with real runnable Python code and dual-language narration."""
    code_1 = (
        "import functools\n"
        "import time\n\n"
        "def trace_latency(fn):\n"
        "    @functools.wraps(fn)\n"
        "    def wrapper(*args, **kwargs):\n"
        "        start = time.perf_counter()\n"
        "        result = fn(*args, **kwargs)\n"
        "        elapsed_ms = (time.perf_counter() - start) * 1000\n"
        "        print(f'[TRACE] {fn.__name__} ran in {elapsed_ms:.2f} ms')\n"
        "        return result\n"
        "    return wrapper\n\n"
        "@trace_latency\n"
        "def process_batch(items):\n"
        "    total = sum(x * x for x in items)\n"
        "    return total\n\n"
        "output = process_batch([2, 4, 6, 8])\n"
        "print('Batch Sum of Squares:', output)\n"
    )
    code_2 = (
        "import functools\n\n"
        "def retry(max_attempts=3):\n"
        "    def decorator(fn):\n"
        "        @functools.wraps(fn)\n"
        "        def wrapper(*args, **kwargs):\n"
        "            for attempt in range(1, max_attempts + 1):\n"
        "                try:\n"
        "                    return fn(*args, **kwargs)\n"
        "                except RuntimeError as exc:\n"
        "                    print(f'Attempt {attempt} failed: {exc}')\n"
        "                    if attempt == max_attempts:\n"
        "                        raise\n"
        "        return wrapper\n"
        "    return decorator\n\n"
        "state = {'tries': 0}\n\n"
        "@retry(max_attempts=3)\n"
        "def fetch_course_data():\n"
        "    state['tries'] += 1\n"
        "    if state['tries'] < 2:\n"
        "        raise RuntimeError('Temporary timeout')\n"
        "    return {'status': 'ok', 'topic': " + repr(topic) + "}\n\n"
        "print('Final Result:', fetch_course_data())\n"
    )

    intro_narration = _localize(
        language,
        f"Welcome to {module_title}. In this section we focus on: {learning_objective} Let's inspect how the architecture connects end to end.",
        f"{module_title} కి స్వాగతం. ఈ భాగంలో మనం {learning_objective} గురించి వివరంగా మరియు ప్రాక్టికల్ కోడ్ తో నేర్చుకుందాం.",
        f"{module_title} ki welcome mama! Ee module lo manam {learning_objective} ni clear diagram and live verified code tho step by step chuddham.",
    )
    walkthrough_narration = _localize(
        language,
        f"Now look at the IDE on the left. We define a clean wrapper pattern for {topic}, preserve function metadata using functools wraps, and measure execution latency safely. Look at the terminal pane below as we verify the real output.",
        f"ఇప్పుడు ఎడమ వైపు ఉన్న కోడ్ ఎడిటర్ చూడండి. మనం ఫంక్షన్ మెటాడేటాను కాపాడుతూ లాగ్ మరియు టైమింగ్ రేపర్ రాశాము. కింద టెర్మినల్ లో లైవ్ అవుట్పుట్ కూడా చూడవచ్చు.",
        f"Ippudu left side IDE chudandi: manam clean wrapper function rasi functools wraps tho metadata preserve chesam. Below terminal lo real Python execution output verify cheddham.",
    )
    terminal_narration = _localize(
        language,
        "Let's push this pattern to production quality by adding bounded retry handling. Notice how the first simulated timeout recovers cleanly on attempt two without crashing the pipeline.",
        "ఇప్పుడు రియల్ వరల్డ్ ఎర్రర్ హ్యాండ్లింగ్ కోసం రీట్రై లాజిక్ యాడ్ చేద్దాం. మొదటిసారి ఎర్రర్ వచ్చినా రెండో ప్రయత్నంలో కోడ్ సురక్షితంగా పాస్ అవుతుంది.",
        "Ippudu production-ready retry pattern chuddham: first try lo timeout vachina kuda second attempt lo crash kakunda clean ga recover avuthundhi!",
    )
    recap_narration = _localize(
        language,
        f"Quick recap for {module_title}: keep functions single-purpose, always verify outputs with automated tests, and avoid hidden side effects. Let's move to the next module!",
        f"{module_title} ముఖ్య అంశాలు: కోడ్ ఎప్పుడూ క్లీన్ గా ఉంచండి, ఆటోమేటెడ్ టెస్టులతో వెరిఫై చేయండి. తర్వాతి మోడ్యూల్ లో కలుద్దాం!",
        f"{module_title} quick recap: functions clean ga unchandi, prathi code snippet sandbox lo test cheyyandi. Next module lo inka deep ga velladham!",
    )

    scenes: list[dict[str, Any]] = [
        {
            "title": f"{module_title} — Blueprint",
            "visual_type": "architecture_diagram" if module_index % 2 == 1 else "title_card",
            "narration_script": intro_narration,
            "code_filename": f"module_{module_index}_overview.py",
            "code_language": "python",
            "code_content": "",
            "terminal_command": "",
            "expected_output": "",
            "diagram_spec": {
                "heading": module_title,
                "subheading": learning_objective,
                "nodes": [
                    {"title": "1. Input Request", "detail": f"{topic} caller invokes clean interface"},
                    {"title": "2. Core Wrapper", "detail": "Validates, logs & instruments execution"},
                    {"title": "3. Sandbox Run", "detail": "Real Python/Node execution checks output"},
                    {"title": "4. Verified Output", "detail": "Deterministic result ready for production"},
                ],
            },
            "key_points": [
                learning_objective,
                "Zero hidden side effects",
                "Verified before publishing",
            ],
        },
        {
            "title": "Live IDE Walkthrough & Execution",
            "visual_type": "code_walkthrough",
            "narration_script": walkthrough_narration,
            "code_filename": f"module_{module_index}_trace.py",
            "code_language": "python",
            "code_content": code_1,
            "terminal_command": f"python3 module_{module_index}_trace.py",
            "expected_output": "Batch Sum of Squares: 120",
            "diagram_spec": {},
            "key_points": [
                "Use functools.wraps to keep __name__ & __doc__",
                "Measure timing with time.perf_counter()",
            ],
        },
    ]

    if not compact_mode:
        scenes.extend(
            [
                {
                    "title": "Production Error Handling & Terminal Test",
                    "visual_type": "terminal_demo",
                    "narration_script": terminal_narration,
                    "code_filename": f"module_{module_index}_retry.py",
                    "code_language": "python",
                    "code_content": code_2,
                    "terminal_command": f"python3 module_{module_index}_retry.py",
                    "expected_output": "Final Result:",
                    "diagram_spec": {},
                    "key_points": [
                        "Bounded retries prevent infinite loops",
                        "Re-raise on final attempt for observability",
                    ],
                },
                {
                    "title": f"{module_title} — Recap & Takeaways",
                    "visual_type": "quiz_recap",
                    "narration_script": recap_narration,
                    "code_filename": "",
                    "code_language": "python",
                    "code_content": "",
                    "terminal_command": "",
                    "expected_output": "",
                    "diagram_spec": {},
                    "key_points": [
                        f"Mastered: {learning_objective}",
                        "Every line verified inside local sandbox",
                        "Check: Why do we use @functools.wraps(fn)?",
                    ],
                },
            ]
        )
    return scenes


def build_demo_youtube_metadata(
    topic: str, title: str, language: str, chapters_text: str
) -> dict[str, Any]:
    """Generate YouTube SEO title, description, tags, and thumbnail headline."""
    lang_label = {"en": "English", "te": "Telugu", "tenglish": "Telugu + English"}.get(
        language, "English"
    )
    topic_tag = re.sub(r"[^a-z0-9]", "", topic.lower()) or "programming"
    return {
        "title": title[:95],
        "thumbnail_badge": f"{lang_label.upper()} COURSE",
        "thumbnail_headline": topic.upper()[:36],
        "thumbnail_subline": "Verified Live Code + Deep Architecture",
        "description": (
            f"{title}\n\n"
            f"Learn {topic} from core architecture to verified production code.\n"
            f"All code examples in this course were executed and verified in a sandbox.\n\n"
            f"Chapters:\n{chapters_text}\n\n"
            f"#coding #{topic_tag} #programming #softwareengineering"
        ),
        "tags": [
            topic,
            f"{topic} tutorial",
            f"{topic} full course",
            "coding walkthrough",
            "software engineering",
            lang_label,
        ],
    }
