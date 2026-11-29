"""Employee 1 (Priya): Content Strategist & Course Architect."""

from __future__ import annotations

import re
import uuid
from typing import Any

from ..config import OfficeConfig
from ..db import OfficeDatabase
from ..llm.demo_engine import build_demo_course_outline, build_demo_module_scenes
from ..llm.router import LLMRouter
from ..models import CourseProject, ModulePlan, SceneSpec
from ..sandbox.executor import strip_code_fences


def _safe_float(val: Any, default: float) -> float:
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, str):
        m = re.search(r"\d+(?:\.\d+)?", val)
        if m:
            return float(m.group(0))
    return default


def _safe_str_list(val: Any) -> list[str]:
    if isinstance(val, list):
        return [str(x).strip() for x in val if str(x).strip()]
    if isinstance(val, str) and val.strip():
        return [s.strip() for s in re.split(r"[\n,;]+", val) if s.strip()]
    return []


def _classify_sentence_theme(sent: str) -> str:
    """Identify the primary visual/conceptual theme of one narration sentence."""
    low = sent.lower()
    if any(
        k in low
        for k in (
            "modern car", "car metal", "chassis", "wheels", "glossy paint",
            "leather seats", "interior lighting", "accelerator", "steering control",
            "showroom", "showpiece", "lifeless", "dynamic logic",
        )
    ):
        return "car_analogy"
    if any(
        k in low
        for k in (
            "real power", "use chese apps", "amazon", "add to cart",
            "netflix", "trailer", "swiggy", "delivery partner", "bike icon", "real-time actions",
        )
    ):
        return "live_apps"
    if any(k in low for k in ("common doubt", "mundu python", "100 percent", "beginners", "first coding")):
        return "beginner_ready"
    if any(k in low for k in ("rust", "webassembly", "back-support", "prathi element", "asalaina raju")):
        return "wasm_king"
    if any(
        k in low
        for k in (
            "google chrome", "safari", "edge browser", "ardham kadu",
            "human-readable", "default native", "native programming",
        )
    ):
        return "browser_engine"
    if any(
        k in low
        for k in ("artificial intelligence", "banking systems", "high-speed games", "mind-blowing")
    ):
        return "lang_compare"
    if any(
        k in low
        for k in ("ikka meelo okka doubt", "meelo okka doubt", "compulsory", "next lesson", "miss avvakunda", "assalu website")
    ):
        return "outro_hook"
    if any(k in low for k in ("previous courses", "welcome to", "pranam pose", "journey start")):
        return "web_trio"
    return "neutral"


def _split_narrative_chunks(text: str, max_words: int = 85) -> list[str]:
    """Split long narration at semantic topic boundaries so analogies never bleed across scenes."""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]
    if not sentences:
        return [text.strip()] if text.strip() else []

    chunks: list[str] = []
    cur: list[str] = []
    cur_words = 0
    cur_theme = "neutral"

    for sent in sentences:
        w_cnt = len(sent.split())
        theme = _classify_sentence_theme(sent)
        theme_switch = (
            bool(cur)
            and theme != "neutral"
            and cur_theme != "neutral"
            and theme != cur_theme
        )
        # Do not orphan single neutral follow-ups unless chunk grows very large
        size_overflow = bool(cur) and (cur_words + w_cnt > max_words) and (theme != "neutral" or cur_words >= 68)

        if theme_switch or size_overflow:
            chunks.append(" ".join(cur))
            cur = [sent]
            cur_words = w_cnt
            cur_theme = theme
        else:
            cur.append(sent)
            cur_words += w_cnt
            if theme != "neutral":
                cur_theme = theme

    if cur:
        if len(cur) == 1 and cur_words < 14 and chunks:
            chunks[-1] = f"{chunks[-1]} {' '.join(cur)}"
        else:
            chunks.append(" ".join(cur))
    return chunks


def _build_visual_slide_spec(
    chunk_text: str,
    fallback_title: str,
    llm: Any = None,
) -> dict[str, Any]:
    """Generate a cohesive cinematic visual blueprint + audio trigger terms for a scene."""
    low = chunk_text.lower()

    if ("html" in low and "css" in low) and ("car" in low or "chassis" in low or "paint" in low or "engine" in low):
        return {
            "heading": "Car Analogy: Structure vs Style vs Life",
            "subheading": "Why JavaScript Powers Modern Websites",
            "metaphor": "car_analogy",
            "nodes": [
                {
                    "icon": "🏗️", "title": "HTML = Chassis & Wheels", "detail": "Metal frame, wheels & structural skeleton",
                    "trigger_terms": ["example", "modern", "car", "metal", "chassis", "wheels"],
                },
                {
                    "icon": "🎨", "title": "CSS = Glossy Paint & Cabin", "detail": "Metallic paint, leather seats & interior LEDs",
                    "trigger_terms": ["paint", "glossy", "leather", "seats", "interior", "lighting", "css"],
                },
                {
                    "icon": "⚡", "title": "JS = Engine, Sensors & Drive", "detail": "Accelerator logic, steering & motion",
                    "trigger_terms": ["engine", "accelerator", "logic", "sensors", "steering"],
                },
                {
                    "icon": "🏛️", "title": "No JS = Static Showpiece", "detail": "Lifeless without dynamic logic",
                    "trigger_terms": ["showroom", "kadalaledu", "showpiece", "lifeless", "capacity"],
                },
            ],
        }
    if "amazon" in low or "netflix" in low or "swiggy" in low:
        return {
            "heading": "Real-World JavaScript in Action",
            "subheading": "Instant Interactive UI — Zero Page Reload",
            "metaphor": "live_apps",
            "nodes": [
                {
                    "icon": "🛒", "title": "Amazon Cart", "detail": "Add to Cart updates 0 → 1 without reload",
                    "trigger_terms": ["power", "imagine", "amazon", "shopping", "cart", "reload"],
                },
                {
                    "icon": "🎬", "title": "Netflix Preview", "detail": "Cursor hover triggers instant video stream",
                    "trigger_terms": ["netflix", "movie", "cursor", "trailer", "preview"],
                },
                {
                    "icon": "🛵", "title": "Swiggy Live GPS", "detail": "Delivery bike icon glides live on your street",
                    "trigger_terms": ["swiggy", "delivery", "street", "bike", "actions", "coordinate"],
                },
            ],
        }
    if "artificial intelligence" in low or "banking" in low or ("chrome" in low and "python" in low):
        return {
            "heading": "Servers vs Browser Engine",
            "subheading": "Why Chrome, Safari & Edge Speak JavaScript",
            "metaphor": "lang_compare",
            "nodes": [
                {
                    "icon": "🖥️", "title": "Python / Java / C++", "detail": "AI, Banking & Games — not browser DOM native",
                    "trigger_terms": ["python", "artificial", "banking", "games", "mind-blowing"],
                },
                {
                    "icon": "🚫", "title": "Chrome / Safari / Edge", "detail": "Cannot execute raw Python or Java directly",
                    "trigger_terms": ["chrome", "safari", "edge", "ardham", "direct"],
                },
                {
                    "icon": "⚡", "title": "JavaScript Native King", "detail": "Default browser language controlling every webpage",
                    "trigger_terms": ["human-readable", "default", "native", "control", "javascript"],
                },
            ],
        }
    if "webassembly" in low and ("back-support" in low or "raju" in low or "element" in low or "vinnanu" in low):
        return {
            "heading": "WebAssembly vs JavaScript DOM King",
            "subheading": "Binary Helper vs Direct Webpage Control",
            "metaphor": "wasm_king",
            "nodes": [
                {
                    "icon": "⚙️", "title": "Rust & C++ in Browser", "detail": "Run strictly as compiled WebAssembly",
                    "trigger_terms": ["rust", "browser", "webassembly", "question"],
                },
                {
                    "icon": "🔧", "title": "Binary Back-Support", "detail": "Assists heavy compute inside background sandboxes",
                    "trigger_terms": ["binary", "roopam", "back-support"],
                },
                {
                    "icon": "👑", "title": "JavaScript = True King", "detail": "Directly touches & updates every HTML element",
                    "trigger_terms": ["element", "touch", "react", "raju", "javascript"],
                },
            ],
        }
    if ("chrome" in low or "safari" in low or "browser" in low) and ("native" in low or "binary" in low):
        return {
            "heading": "What Browsers Actually Understand",
            "subheading": "Native Language vs Compiled Helpers",
            "metaphor": "browser_engine",
            "nodes": [
                {"icon": "⚡", "title": "JavaScript (Native)", "detail": "Runs directly inside every browser", "trigger_terms": ["javascript", "native", "browser"]},
                {"icon": "⚙️", "title": "Rust / C++ (WASM)", "detail": "Runs only as binary WebAssembly", "trigger_terms": ["rust", "webassembly", "binary"]},
                {"icon": "🖥️", "title": "Python / Java", "detail": "Backend servers, not native DOM", "trigger_terms": ["python", "java"]},
            ],
        }
    if "100 percent" in low or "beginners" in low or ("mundu" in low and "python" in low):
        return {
            "heading": "Zero Prerequisites: Start With JavaScript",
            "subheading": "Instant Code Output Right Inside Your Browser",
            "metaphor": "beginner_ready",
            "nodes": [
                {
                    "icon": "🔓", "title": "No C or Python Needed", "detail": "Jump straight into JavaScript from day one",
                    "trigger_terms": ["common", "doubt", "mundu", "python", "100", "percent"],
                },
                {
                    "icon": "🎓", "title": "#1 Beginner Language", "detail": "Clear syntax with zero complex setup required",
                    "trigger_terms": ["beginners", "first", "coding", "best"],
                },
                {
                    "icon": "✨", "title": "Instant Visual Feedback", "detail": "Run code and see results immediately in browser",
                    "trigger_terms": ["output", "browser", "screen", "instant"],
                },
            ],
        }
    if ("next lesson" in low and "doubt" in low) or ("compulsory" in low and "html" in low):
        return {
            "heading": "Static Web vs Living Web",
            "subheading": "Next Lesson Preview: Why JS Is Mandatory",
            "metaphor": "outro_hook",
            "nodes": [
                {
                    "icon": "🖼️", "title": "HTML + CSS Only", "detail": "Pages open visually — like a static poster",
                    "trigger_terms": ["html", "css", "already", "open"],
                },
                {
                    "icon": "🤔", "title": "Why Is JS Compulsory?", "detail": "Interactivity, logic, APIs & real-time state",
                    "trigger_terms": ["lekunda", "assalu", "compulsory"],
                },
                {
                    "icon": "🚀", "title": "Up Next: Deep Dive", "detail": "Subscribe & continue to Lesson 02",
                    "trigger_terms": ["next", "lesson", "depth", "follow"],
                },
            ],
        }
    if "html" in low and "css" in low and ("javascript" in low or "js" in low):
        return {
            "heading": "The 3 Core Pillars of the Web",
            "subheading": "Structure + Style + Interactive Life",
            "metaphor": "web_trio",
            "nodes": [
                {"icon": "🧱", "title": "HTML", "detail": "Webpage structure & semantic tags", "trigger_terms": ["previous", "html", "structure"]},
                {"icon": "🎨", "title": "CSS", "detail": "Colors, fonts & visual layout", "trigger_terms": ["css", "design", "websites"]},
                {"icon": "⚡", "title": "JavaScript", "detail": "Interactive logic & real-time life", "trigger_terms": ["pranam", "javascript", "journey", "start"]},
            ],
        }

    # 2. Ask Ollama (short English slide bullets only — never Telugu transliteration!)
    if llm is not None and getattr(llm, "should_use_ollama", lambda: False)():
        try:
            res, backend = llm.chat_json(
                role="strategist",
                system_prompt=(
                    "You design clean PowerPoint slide bullets in crisp English (3-6 words each) for a coding course. "
                    "NEVER copy raw sentences verbatim. Return strict JSON: "
                    "{'heading': str, 'subheading': str, 'bullets': [{'icon': str, 'title': str, 'detail': str}]} "
                    "with exactly 3 concise bullets."
                ),
                user_prompt=f"Summarize key concepts from this narration into short English slide bullets:\n{chunk_text}",
                fallback_fn=lambda: {},
                temperature=0.2,
            )
            if backend.startswith("ollama:") and isinstance(res.get("bullets"), list) and res["bullets"]:
                nodes = []
                for idx, b in enumerate(res["bullets"][:4], start=1):
                    if isinstance(b, dict):
                        nodes.append(
                            {
                                "icon": str(b.get("icon") or "▸"),
                                "title": str(b.get("title") or f"Key Point {idx}")[:32],
                                "detail": str(b.get("detail") or "")[:64],
                            }
                        )
                if nodes:
                    return {
                        "heading": str(res.get("heading") or fallback_title)[:52],
                        "subheading": str(res.get("subheading") or "Core Concept Breakdown")[:64],
                        "metaphor": "concept_pillars",
                        "nodes": nodes,
                    }
        except Exception:
            pass

    # 3. Clean deterministic keyword extraction fallback (short titles, never duplicating subtitle!)
    keywords = re.findall(
        r"\b(?:JavaScript|HTML|CSS|Python|Java|C\+\+|Rust|WebAssembly|Chrome|Safari|Edge|Amazon|Netflix|Swiggy|DOM|Browser|API|React|Node|Console|Functions?|Variables?|Beginners?)\b",
        chunk_text,
        flags=re.IGNORECASE,
    )
    uniq_kw: list[str] = []
    for k in keywords:
        kl = k.lower()
        if not any(u.lower() == kl for u in uniq_kw):
            uniq_kw.append(k)

    if len(uniq_kw) >= 2:
        nodes = [
            {"icon": "💡", "title": kw, "detail": "Key concept covered in this step"}
            for kw in uniq_kw[:3]
        ]
        heading = " • ".join(uniq_kw[:3])
    else:
        nodes = [
            {"icon": "🎯", "title": "Core Concept", "detail": "Understand the why before coding"},
            {"icon": "🧠", "title": "Mental Model", "detail": "Real-world intuition & clarity"},
            {"icon": "🚀", "title": "Next Step", "detail": "Applying this in real browsers"},
        ]
        heading = fallback_title
    return {
        "heading": heading[:54],
        "subheading": "Visual Concept Breakdown",
        "metaphor": "concept_pillars",
        "nodes": nodes,
    }


class StrategistAgent:
    """Researches tech topics and designs 15-30 minute modular course outlines & storyboards."""

    agent_id = "strategist"

    def __init__(self, config: OfficeConfig, db: OfficeDatabase, llm: LLMRouter) -> None:
        self.config = config
        self.db = db
        self.llm = llm

    def suggest_course_topics(self, niche: str = "Python & AI Systems") -> list[dict[str, str]]:
        """Propose high-retention long-form YouTube tech course ideas."""
        analytics = self.db.list_analytics(limit=5)
        perf_hint = ""
        if analytics:
            top = max(analytics, key=lambda a: a.get("avg_view_percentage", 0))
            perf_hint = f"Best retention so far: {top.get('avg_view_percentage', 0)}% on {top.get('youtube_video_id', '')}."

        def _fallback() -> dict[str, Any]:
            return {
                "ideas": [
                    {
                        "topic": "Python Decorators & Closures",
                        "angle": "18-min zero-to-production course with live timing & retry wrappers",
                        "difficulty": "Intermediate",
                    },
                    {
                        "topic": "AsyncIO & Event Loops Internals",
                        "angle": "22-min visual walkthrough + concurrent API scraper benchmark",
                        "difficulty": "Intermediate",
                    },
                    {
                        "topic": "Build a Rate Limiter from Scratch",
                        "angle": "20-min System Design + verified Token Bucket & Sliding Window code",
                        "difficulty": "Intermediate-Advanced",
                    },
                    {
                        "topic": "FastAPI Production Architecture",
                        "angle": "25-min clean DI, middleware, SQLite WAL & testing walkthrough",
                        "difficulty": "Beginner-Intermediate",
                    },
                ]
            }

        result, _ = self.llm.chat_json(
            role="strategist",
            system_prompt=(
                "You are Priya, a senior YouTube tech curriculum strategist. "
                "Return JSON with key 'ideas': list of 4 objects having 'topic', 'angle', 'difficulty'."
            ),
            user_prompt=(
                f"Suggest 4 high-retention 15-30 minute coding course topics for niche '{niche}'. "
                f"{perf_hint}"
            ),
            fallback_fn=_fallback,
        )
        raw_ideas = result.get("ideas") or _fallback()["ideas"]
        if not isinstance(raw_ideas, list):
            raw_ideas = _fallback()["ideas"]
        ideas: list[dict[str, str]] = []
        for item in raw_ideas[:6]:
            if isinstance(item, dict) and item.get("topic"):
                ideas.append(
                    {
                        "topic": str(item.get("topic", "")).strip(),
                        "angle": str(item.get("angle", "")).strip(),
                        "difficulty": str(item.get("difficulty", "Intermediate")).strip(),
                    }
                )
            elif isinstance(item, str) and item.strip():
                ideas.append({"topic": item.strip(), "angle": "Practical coding course", "difficulty": "Intermediate"})
        return ideas or _fallback()["ideas"]

    def design_course(
        self,
        topic: str,
        language: str,
        niche: str,
        target_minutes: int,
        module_count: int = 5,
        compact_mode: bool = False,
        course_id: str | None = None,
        voice_id: str = "",
        show_captions: bool = True,
        presentation_style: str = "telugu_tutor",
    ) -> CourseProject:
        """Create a complete multi-module CourseProject with scene-by-scene storyboards."""
        course_id = course_id or f"course_{uuid.uuid4().hex[:10]}"
        self.db.update_desk(
            self.agent_id,
            status="working",
            current_task=f"Designing {target_minutes}m syllabus for '{topic}'",
            progress_pct=15,
        )
        self.db.add_log(
            self.agent_id,
            f"Priya started architecting {target_minutes}-minute course on '{topic}' ({language}).",
            course_id=course_id,
        )

        outline_data, backend = self.llm.chat_json(
            role="strategist",
            system_prompt=(
                "You are Priya, Content Strategist for a technical YouTube channel. "
                "Design a deeply practical 15-30 minute coding course outline. "
                "Return strict JSON: "
                "{'title': str, 'subtitle': str, 'niche': str, 'modules': "
                "[{'module_index': int, 'title': str, 'learning_objective': str, 'target_minutes': float}]}"
            ),
            user_prompt=(
                f"Topic: {topic}\nLanguage style: {language}\nNiche: {niche}\n"
                f"Target duration: {target_minutes} minutes across {module_count} modules."
            ),
            fallback_fn=lambda: build_demo_course_outline(
                topic=topic,
                language=language,
                niche=niche,
                target_minutes=target_minutes,
                module_count=module_count,
            ),
        )

        raw_modules = outline_data.get("modules") or build_demo_course_outline(
            topic, language, niche, target_minutes, module_count
        )["modules"]
        raw_modules = raw_modules[:module_count]

        modules: list[ModulePlan] = []
        for idx, raw_mod in enumerate(raw_modules, start=1):
            if not isinstance(raw_mod, dict):
                raw_mod = {"title": str(raw_mod)}
            mod_title = str(raw_mod.get("title") or f"Module {idx}: {topic}")
            mod_obj = str(raw_mod.get("learning_objective") or f"Master part {idx} of {topic}")
            mod_mins = _safe_float(
                raw_mod.get("target_minutes"),
                round(target_minutes / max(1, len(raw_modules)), 1),
            )

            self.db.update_desk(
                self.agent_id,
                status="working",
                current_task=f"Storyboarding Module {idx}/{len(raw_modules)}: {mod_title[:42]}",
                progress_pct=20 + int((idx / max(1, len(raw_modules))) * 65),
            )

            scenes_data, _ = self.llm.chat_json(
                role="strategist",
                system_prompt=(
                    "You are Priya, storyboarding one coding course module. "
                    "Return strict JSON: {'scenes': [{'title': str, 'visual_type': "
                    "'title_card'|'architecture_diagram'|'code_walkthrough'|'terminal_demo'|'quiz_recap', "
                    "'narration_script': str, 'code_filename': str, 'code_language': 'python'|'javascript'|'bash', "
                    "'code_content': str, 'terminal_command': str, 'expected_output': str, "
                    "'diagram_spec': {'heading': str, 'subheading': str, 'nodes': [{'title': str, 'detail': str}]}, "
                    "'key_points': [str]}]}. "
                    "CRITICAL CODE RULES: For code_walkthrough and terminal_demo, put plain runnable code in code_content "
                    "WITHOUT markdown backticks (no ```). Use ONLY Python standard library (re, json, collections, math, etc.) "
                    "or built-in syntax—NEVER use pip install, !pip, flask, nltk.download, external web APIs, or interactive input(). "
                    "Simulate user inputs with a list in code and print clear output. Leave expected_output as '' or an exact printed word."
                ),
                user_prompt=(
                    f"Course: {topic}\nModule {idx}: {mod_title}\nObjective: {mod_obj}\n"
                    f"Narration language: {language} "
                    f"(if tenglish: write natural Telugu+English conversational mix in Roman script like "
                    f"'Ippudu manam chatbot architecture chuddham mama, first input text ni tokenize cheddham.'; "
                    f"if te: write clear Telugu script with English technical terms; if en: write crisp developer English).\n"
                    f"Generate {'2' if compact_mode else '4'} cohesive scenes."
                ),
                fallback_fn=lambda i=idx, mt=mod_title, mo=mod_obj: {
                    "scenes": build_demo_module_scenes(
                        topic=topic,
                        module_index=i,
                        module_title=mt,
                        learning_objective=mo,
                        language=language,
                        compact_mode=compact_mode,
                    )
                },
            )

            raw_scenes = scenes_data.get("scenes") or build_demo_module_scenes(
                topic, idx, mod_title, mod_obj, language, compact_mode=compact_mode
            )
            if not isinstance(raw_scenes, list):
                raw_scenes = build_demo_module_scenes(
                    topic, idx, mod_title, mod_obj, language, compact_mode=compact_mode
                )

            scene_objs: list[SceneSpec] = []
            for s_idx, rs in enumerate(raw_scenes, start=1):
                if not isinstance(rs, dict):
                    continue
                raw_diag = rs.get("diagram_spec")
                diag = dict(raw_diag) if isinstance(raw_diag, dict) else {}
                raw_code = rs.get("code_content")
                if isinstance(raw_code, list):
                    code_str = "\n".join(str(line) for line in raw_code)
                else:
                    code_str = strip_code_fences(str(raw_code or ""))
                sc_title = str(rs.get("title") or f"Scene {s_idx}")
                narration = str(rs.get("narration_script") or sc_title).strip()
                scene_objs.append(
                    SceneSpec(
                        scene_id=f"{course_id}_m{idx}_s{s_idx}",
                        module_index=idx,
                        scene_index=s_idx,
                        title=sc_title,
                        visual_type=str(rs.get("visual_type") or "code_walkthrough"),
                        language=language,
                        narration_script=narration,
                        code_filename=str(rs.get("code_filename") or f"module_{idx}.py"),
                        code_language=str(rs.get("code_language") or "python"),
                        code_content=code_str,
                        terminal_command=str(rs.get("terminal_command") or ""),
                        expected_output=str(rs.get("expected_output") or ""),
                        diagram_spec=diag,
                        key_points=_safe_str_list(rs.get("key_points")),
                    )
                )
            if not scene_objs:
                fallback_scenes = build_demo_module_scenes(
                    topic, idx, mod_title, mod_obj, language, compact_mode=compact_mode
                )
                for s_idx, rs in enumerate(fallback_scenes, start=1):
                    scene_objs.append(
                        SceneSpec(
                            scene_id=f"{course_id}_m{idx}_s{s_idx}",
                            module_index=idx,
                            scene_index=s_idx,
                            title=str(rs["title"]),
                            visual_type=str(rs["visual_type"]),
                            language=language,
                            narration_script=str(rs["narration_script"]),
                            code_filename=str(rs["code_filename"]),
                            code_language=str(rs["code_language"]),
                            code_content=str(rs["code_content"]),
                            terminal_command=str(rs["terminal_command"]),
                            expected_output=str(rs["expected_output"]),
                            diagram_spec=dict(rs.get("diagram_spec") or {}),
                            key_points=list(rs.get("key_points") or []),
                        )
                    )

            modules.append(
                ModulePlan(
                    module_index=idx,
                    title=mod_title,
                    learning_objective=mod_obj,
                    target_minutes=mod_mins,
                    scenes=scene_objs,
                )
            )

        course = CourseProject(
            course_id=course_id,
            topic=topic,
            title=str(outline_data.get("title") or f"{topic} Full Course"),
            subtitle=str(outline_data.get("subtitle") or "Practical Course"),
            language=language,
            niche=niche,
            target_minutes=target_minutes,
            voice_id=voice_id,
            show_captions=show_captions,
            presentation_style=presentation_style,
            status="tutoring",
            current_stage="strategist_done",
            progress_pct=20,
            llm_backend_used=backend,
            modules=modules,
        )
        self.db.save_course(course)
        self.db.update_desk(
            self.agent_id,
            status="idle",
            current_task="Syllabus handed off to Arjun (Tutor)",
            progress_pct=100,
            last_output=f"{len(modules)} modules storyboarded ({backend})",
        )
        self.db.add_log(
            self.agent_id,
            f"Priya completed {len(modules)} modules ({sum(len(m.scenes) for m in modules)} scenes) via {backend}. Handing off to Arjun.",
            course_id=course_id,
        )
        return course

    def build_course_from_custom_content(
        self,
        topic: str,
        raw_content: str,
        language: str,
        voice_id: str = "",
        adapt_with_ai: bool = False,
        course_id: str | None = None,
        show_captions: bool = True,
        presentation_style: str = "telugu_tutor",
    ) -> CourseProject:
        """Parse user-supplied Markdown/text/code lessons into a CourseProject without losing user code."""
        course_id = course_id or f"course_{uuid.uuid4().hex[:10]}"
        self.db.update_desk(
            self.agent_id,
            status="working",
            current_task=f"Structuring your custom content for '{topic[:34]}'",
            progress_pct=25,
        )
        self.db.add_log(
            self.agent_id,
            f"Priya started importing user-provided content for '{topic}' (adapt_with_ai={adapt_with_ai}).",
            course_id=course_id,
        )

        lines = raw_content.replace("\r\n", "\n").splitlines()
        course_title = f"{topic} — Custom Course"
        sections: list[tuple[str, str]] = []
        cur_title = f"Module 1: {topic}"
        buf: list[str] = []

        for line in lines:
            if line.startswith("# ") and not sections and not buf:
                course_title = line[2:].strip() or course_title
                continue
            if line.startswith("## "):
                if "\n".join(buf).strip():
                    sections.append((cur_title, "\n".join(buf).strip()))
                cur_title = line[3:].strip() or f"Module {len(sections) + 1}"
                buf = []
                continue
            buf.append(line)
        if "\n".join(buf).strip() or not sections:
            sections.append((cur_title, "\n".join(buf).strip()))

        code_fence_re = re.compile(r"```([A-Za-z0-9_-]*)\s*\n(.*?)```", flags=re.DOTALL)
        modules: list[ModulePlan] = []
        backend_label = "custom-user-content"

        for m_idx, (sec_title, sec_body) in enumerate(sections, start=1):
            # Split by '---' horizontal rule into scenes if present, else by code blocks
            raw_blocks = [b.strip() for b in re.split(r"(?m)^---\s*$", sec_body) if b.strip()]
            if not raw_blocks:
                raw_blocks = [sec_body]

            scenes: list[SceneSpec] = []
            s_counter = 0

            for block in raw_blocks:
                matches = list(code_fence_re.finditer(block))
                if not matches:
                    narration = block.strip()
                    if not narration:
                        continue
                    bullets = [
                        ln.lstrip("-* ").strip()
                        for ln in narration.splitlines()
                        if ln.lstrip().startswith(("-", "*"))
                    ]
                    clean_narr = " ".join(
                        ln.lstrip("-* ").strip() for ln in narration.splitlines() if ln.strip()
                    )
                    if adapt_with_ai:
                        clean_narr, b_used = self._adapt_narration(clean_narr, topic, sec_title, language)
                        backend_label = b_used

                    narr_chunks = _split_narrative_chunks(clean_narr)
                    total_chunks = len(narr_chunks)
                    for c_idx, chunk in enumerate(narr_chunks, start=1):
                        s_counter += 1
                        if total_chunks == 1 and bullets:
                            diag_spec = {
                                "heading": sec_title,
                                "subheading": course_title,
                                "metaphor": "concept_pillars",
                                "nodes": [
                                    {"icon": "▸", "title": f"Step {i + 1}", "detail": b}
                                    for i, b in enumerate(bullets[:4])
                                ],
                            }
                        else:
                            diag_spec = _build_visual_slide_spec(chunk, sec_title, llm=self.llm)
                        nodes = diag_spec.get("nodes", [])
                        scene_title = (
                            str(diag_spec.get("heading") or sec_title)
                            if total_chunks == 1
                            else f"{diag_spec.get('heading', sec_title)} ({c_idx}/{total_chunks})"
                        )
                        vtype = (
                            "quiz_recap"
                            if (total_chunks > 1 and c_idx == total_chunks)
                            else ("architecture_diagram" if nodes else "title_card")
                        )
                        scenes.append(
                            SceneSpec(
                                scene_id=f"{course_id}_m{m_idx}_s{s_counter}",
                                module_index=m_idx,
                                scene_index=s_counter,
                                title=scene_title,
                                visual_type=vtype,
                                language=language,
                                narration_script=chunk,
                                diagram_spec=diag_spec,
                                key_points=[n.get("detail", "") for n in nodes[:3]] or [sec_title],
                            )
                        )
                else:
                    # Pair preceding narration text with each code block
                    cursor = 0
                    for match in matches:
                        pre_text = block[cursor : match.start()].strip()
                        cursor = match.end()
                        code_lang = (match.group(1) or "python").lower()
                        if code_lang in ("py", "python3"):
                            code_lang = "python"
                        elif code_lang in ("js", "node"):
                            code_lang = "javascript"
                        elif code_lang in ("html", "web"):
                            code_lang = "html"
                        elif code_lang in ("sh", "shell"):
                            code_lang = "bash"
                        code_body = match.group(2).strip()
                        s_counter += 1
                        narration = " ".join(ln.strip() for ln in pre_text.splitlines() if ln.strip())
                        if not narration:
                            narration = (
                                f"Ippudu {sec_title} lo ee {code_lang} code step by step type chesthu chuddham."
                                if language == "tenglish"
                                else f"Let's walk through this {code_lang} implementation for {sec_title}."
                            )
                        elif adapt_with_ai:
                            narration, b_used = self._adapt_narration(narration, topic, sec_title, language)
                            backend_label = b_used
                        ext = (
                            "html"
                            if code_lang == "html"
                            else ("js" if code_lang == "javascript" else ("sh" if code_lang == "bash" else "py"))
                        )
                        term_cmd = (
                            f"open module_{m_idx}_step_{s_counter}.html (Chrome)"
                            if code_lang == "html"
                            else f"{'node' if code_lang == 'javascript' else ('bash' if code_lang == 'bash' else 'python3')} module_{m_idx}_step_{s_counter}.{ext}"
                        )
                        scenes.append(
                            SceneSpec(
                                scene_id=f"{course_id}_m{m_idx}_s{s_counter}",
                                module_index=m_idx,
                                scene_index=s_counter,
                                title=f"{sec_title} — Live Code",
                                visual_type="code_walkthrough",
                                language=language,
                                narration_script=narration,
                                code_filename=f"module_{m_idx}_step_{s_counter}.{ext}",
                                code_language=code_lang,
                                code_content=code_body,
                                terminal_command=term_cmd,
                                key_points=[f"Walkthrough: {sec_title}", f"Verified {code_lang} execution"],
                            )
                        )
                    trailing = block[cursor:].strip()
                    if trailing:
                        s_counter += 1
                        clean_trail = " ".join(ln.strip() for ln in trailing.splitlines() if ln.strip())
                        if adapt_with_ai:
                            clean_trail, b_used = self._adapt_narration(clean_trail, topic, sec_title, language)
                            backend_label = b_used
                        scenes.append(
                            SceneSpec(
                                scene_id=f"{course_id}_m{m_idx}_s{s_counter}",
                                module_index=m_idx,
                                scene_index=s_counter,
                                title=f"{sec_title} — Summary",
                                visual_type="quiz_recap",
                                language=language,
                                narration_script=clean_trail,
                                key_points=[sec_title, "Key takeaways"],
                            )
                        )

            modules.append(
                ModulePlan(
                    module_index=m_idx,
                    title=sec_title,
                    learning_objective=f"Master {sec_title}",
                    target_minutes=3.0,
                    scenes=scenes,
                )
            )

        course = CourseProject(
            course_id=course_id,
            topic=topic,
            title=course_title,
            subtitle="Custom User Content & Verified Walkthrough",
            language=language,
            niche="Custom Curriculum",
            target_minutes=max(3, len(modules) * 3),
            voice_id=voice_id,
            show_captions=show_captions,
            presentation_style=presentation_style,
            status="tutoring",
            current_stage="strategist_done",
            progress_pct=20,
            llm_backend_used=backend_label,
            modules=modules,
        )
        self.db.save_course(course)
        self.db.update_desk(
            self.agent_id,
            status="idle",
            current_task="Custom script & code handed off to Arjun (Tutor)",
            progress_pct=100,
            last_output=f"{len(modules)} custom modules structured",
        )
        self.db.add_log(
            self.agent_id,
            f"Priya imported {len(modules)} custom modules ({sum(len(m.scenes) for m in modules)} scenes). Handing off to Arjun.",
            course_id=course_id,
        )
        return course

    def _adapt_narration(
        self, raw_notes: str, topic: str, section_title: str, language: str
    ) -> tuple[str, str]:
        """Optionally polish rough notes into conversational teaching script while keeping facts."""
        res, backend = self.llm.chat_json(
            role="strategist",
            system_prompt=(
                "Convert these lesson notes into a natural spoken tutorial narration script. "
                "Return strict JSON: {'narration': str}."
            ),
            user_prompt=(
                f"Course: {topic}\nSection: {section_title}\nLanguage: {language} "
                f"(if tenglish: conversational Romanized Telugu + English mix like "
                f"'Ippudu manam decorator ela work avthundho chuddham mama.').\nNotes:\n{raw_notes}"
            ),
            fallback_fn=lambda: {"narration": raw_notes},
            temperature=0.25,
        )
        return str(res.get("narration") or raw_notes), f"custom+{backend}"
