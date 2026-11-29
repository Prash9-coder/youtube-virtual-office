"""Audio measurement, TTS text normalization, and WordBoundary audio-visual cue alignment."""

from __future__ import annotations

import json
import re
import wave
from pathlib import Path
from typing import Any

from ..models import SceneBeat, SceneSpec


def measure_wav_duration(wav_path: Path) -> float:
    """Measure exact WAV duration in seconds via standard-library wave module."""
    with wave.open(str(wav_path), "rb") as w:
        frames = w.getnframes()
        rate = w.getframerate()
        if rate <= 0:
            return 0.0
        return round(frames / float(rate), 3)


def clean_text_for_tts(text: str) -> str:
    """Normalize code tokens so TTS reads them naturally without spelling punctuation awkwardly."""
    cleaned = text.strip()
    replacements = [
        ("->", " to "),
        ("=>", " arrow "),
        ("==", " equals "),
        ("!=", " not equals "),
        ("__name__", "dunder name"),
        ("__doc__", "dunder doc"),
        ("__init__", "dunder init"),
        ("functools.wraps", "functools wraps"),
        ("time.perf_counter()", "time perf counter"),
        ("`", ""),
    ]
    for src, dst in replacements:
        cleaned = cleaned.replace(src, dst)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _split_caption_chunks(text: str, max_words_per_chunk: int = 8) -> list[str]:
    """Split narration into crisp subtitle chunks."""
    words = [w for w in text.strip().split() if w]
    if not words:
        return [""]
    chunks: list[str] = []
    cur: list[str] = []
    for w in words:
        cur.append(w)
        if len(cur) >= max_words_per_chunk or (len(cur) >= 4 and w.endswith((".", "!", "?", ";"))):
            chunks.append(" ".join(cur))
            cur = []
    if cur:
        if len(cur) <= 1 and chunks:
            chunks[-1] = f"{chunks[-1]} {' '.join(cur)}"
        else:
            chunks.append(" ".join(cur))
    return chunks


def _load_word_timings(scene: SceneSpec) -> list[dict[str, Any]]:
    if not scene.audio_path:
        return []
    wpath = Path(scene.audio_path).with_suffix(".words.json")
    if wpath.exists():
        try:
            data = json.loads(wpath.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return data
        except Exception:
            pass
    return []


def _resolve_node_triggers(
    nodes: list[dict[str, Any]],
    chunks: list[str],
    chunk_times: list[tuple[float, float]],
    word_timings: list[dict[str, Any]],
    total_dur: float,
) -> list[tuple[float, int]]:
    """Find the exact onset timestamp for each visual diagram node using spoken WordBoundary cues."""
    if not nodes:
        return []
    n_nodes = len(nodes)
    cues: list[tuple[float, int]] = []
    min_t = 0.0

    for n_idx, nd in enumerate(nodes):
        terms = [str(t).lower() for t in (nd.get("trigger_terms") or []) if str(t).strip()]
        matched_t: float | None = None

        if n_idx == 0:
            # First concept starts cleanly right at scene onset (unless strongly delayed)
            matched_t = 0.0
        else:
            # Prefer exact spoken word timestamps from Edge-TTS WordBoundary metadata
            if word_timings and terms:
                for wt in word_timings:
                    wt_t = float(wt.get("t", 0.0))
                    wt_w = re.sub(r"[^a-z0-9\u0c00-\u0c7f+-]", "", str(wt.get("w") or "").lower())
                    if wt_t > min_t + 0.6 and wt_w and any(term in wt_w or wt_w in term for term in terms):
                        matched_t = max(0.0, wt_t - 0.18)
                        break

            # Secondary lookup: caption chunk text timing
            if matched_t is None and terms:
                for c_idx, ch in enumerate(chunks):
                    ch_t = chunk_times[c_idx][0]
                    ch_low = ch.lower()
                    if ch_t > min_t + 0.6 and any(term in ch_low for term in terms):
                        matched_t = ch_t
                        break

        if matched_t is None:
            matched_t = round((n_idx / float(n_nodes)) * total_dur, 3)

        matched_t = max(min_t, min(total_dur - 0.4, matched_t))
        cues.append((round(matched_t, 3), n_idx))
        min_t = matched_t + 0.5

    # Add finale return cue to Live JS Driving once after showroom freeze node
    if word_timings and any(
        "showpiece" in str(t).lower() or "showroom" in str(t).lower()
        for nd in nodes
        for t in (nd.get("trigger_terms") or [])
    ):
        last_cue_t = cues[-1][0] if cues else 0.0
        for wt in word_timings:
            wt_t = float(wt.get("t", 0.0))
            wt_w = str(wt.get("w") or "").lower()
            if wt_t > last_cue_t + 1.2 and any(k in wt_w for k in ("dynamic", "capacity", "thinking", "websites")):
                cues.append((round(max(last_cue_t + 0.8, wt_t - 0.15), 3), min(2, n_nodes - 1)))
                break

    return cues


def build_scene_beats(scene: SceneSpec, duration_sec: float) -> list[SceneBeat]:
    """Construct contiguous audio-locked visual beats matching Edge-TTS WordBoundary timings."""
    dur = max(1.0, float(duration_sec))
    chunks = _split_caption_chunks(scene.narration_script or scene.title)
    n_chunks = len(chunks)
    word_timings = _load_word_timings(scene)

    chunk_times: list[tuple[float, float]] = []
    if word_timings and len(word_timings) >= n_chunks:
        total_wt = len(word_timings)
        chunk_word_counts = [max(1, len(c.split())) for c in chunks]
        total_cw = float(sum(chunk_word_counts))
        wt_idx_cursor = 0.0
        starts: list[float] = []
        for idx in range(n_chunks):
            frac_start = wt_idx_cursor / total_cw
            wt_idx_cursor += chunk_word_counts[idx]
            w_s = min(total_wt - 1, max(0, int(round(frac_start * total_wt))))
            raw_s = 0.0 if idx == 0 else float(word_timings[w_s]["t"])
            if starts:
                raw_s = max(starts[-1] + 0.18, min(dur - 0.25, raw_s))
            starts.append(round(raw_s, 3))
        for idx in range(n_chunks):
            s_t = starts[idx]
            e_t = round(dur if idx == n_chunks - 1 else starts[idx + 1], 3)
            chunk_times.append((s_t, e_t))
    else:
        weights = [max(4, len(c)) for c in chunks]
        total_weight = float(sum(weights))
        cursor = 0.0
        for idx in range(n_chunks):
            slice_dur = dur * (weights[idx] / total_weight)
            s_t = round(cursor, 3)
            e_t = round(dur if idx == n_chunks - 1 else min(dur, cursor + slice_dur), 3)
            cursor = e_t
            chunk_times.append((s_t, e_t))

    code_lines = scene.code_content.splitlines() if scene.code_content else []
    total_lines = len(code_lines)
    nodes = scene.diagram_spec.get("nodes", []) if isinstance(scene.diagram_spec, dict) else []
    cues = _resolve_node_triggers(nodes, chunks, chunk_times, word_timings, dur)
    if isinstance(scene.diagram_spec, dict):
        scene.diagram_spec["cues"] = [{"t": t, "node": nd} for t, nd in cues]
        if word_timings:
            scene.diagram_spec["word_timings"] = word_timings[:240]

    key_points = scene.key_points or []
    beats: list[SceneBeat] = []

    for idx, chunk in enumerate(chunks):
        start_sec, end_sec = chunk_times[idx]
        mid_t = 0.5 * (start_sec + end_sec)
        progress = (idx + 1) / float(n_chunks)
        code_upto = 0
        highlight: list[int] = []
        show_terminal = False

        if total_lines > 0:
            if scene.visual_type == "terminal_demo":
                code_upto = total_lines
                win_start = max(1, int((idx / max(1, n_chunks)) * total_lines) + 1)
                highlight = list(range(win_start, min(total_lines, win_start + 3) + 1))
                show_terminal = progress >= 0.45 or n_chunks == 1
            else:
                code_upto = max(1, min(total_lines, round(progress * total_lines * 1.15)))
                band_start = max(1, code_upto - 3)
                highlight = list(range(band_start, code_upto + 1))
                show_terminal = progress >= 0.65 and bool(
                    scene.verified_stdout or scene.terminal_command
                )

        callout_title = ""
        callout_text = ""
        if key_points:
            kp = key_points[idx % len(key_points)]
            callout_title = "Key Insight"
            callout_text = kp

        active_node = -1
        if cues:
            active_node = 0
            for cue_t, nd_idx in cues:
                if mid_t >= cue_t:
                    active_node = nd_idx

        beats.append(
            SceneBeat(
                beat_index=idx,
                start_sec=start_sec,
                end_sec=end_sec,
                caption_text=chunk,
                code_upto_line=code_upto,
                highlight_lines=highlight,
                show_terminal=show_terminal,
                callout_title=callout_title,
                callout_text=callout_text,
                active_diagram_node=active_node,
            )
        )

    return beats
