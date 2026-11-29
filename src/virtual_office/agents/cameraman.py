"""Employee 3 (Karthik): 24fps Cinematic Motion Graphics & Live Split-Screen Cameraman."""

from __future__ import annotations

import hashlib
import html
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from playwright.sync_api import Page, sync_playwright

from ..config import OfficeConfig
from ..db import OfficeDatabase
from ..models import CourseProject, SceneSpec

_PY_KEYWORDS = {
    "import", "from", "def", "class", "return", "for", "in", "if", "elif", "else",
    "try", "except", "raise", "while", "with", "as", "pass", "break", "continue",
    "True", "False", "None", "and", "or", "not", "async", "await", "yield", "lambda",
}
_JS_KEYWORDS = {
    "import", "from", "export", "const", "let", "var", "function", "return", "async",
    "await", "if", "else", "for", "of", "in", "try", "catch", "throw", "new",
    "true", "false", "null", "undefined", "class", "document", "window", "console",
}


def tokenize_code_line(line: str, language: str = "python") -> list[list[str]]:
    """Tokenize one source line into [[text, css_class], ...] for character-accurate live typing."""
    if not line:
        return []
    lang = language.lower()
    keywords = _JS_KEYWORDS if lang in ("javascript", "js", "node", "html", "web") else _PY_KEYWORDS

    stripped = line.lstrip()
    if stripped.startswith("#") or (lang in ("javascript", "js", "node") and stripped.startswith("//")):
        return [[line, "tok-comment"]]
    if stripped.startswith("@"):
        return [[line, "tok-decorator"]]
    if lang in ("html", "web") and (stripped.startswith("<") or "</" in line):
        tag_re = re.compile(r"(</?[A-Za-z0-9-]+|\s[a-zA-Z-]+=\"[^\"]*\"|>|\"[^\"]*\")")
        tokens: list[list[str]] = []
        pos = 0
        for m in tag_re.finditer(line):
            if m.start() > pos:
                tokens.append([line[pos : m.start()], ""])
            tok = m.group(0)
            if tok.startswith("<") or tok == ">":
                tokens.append([tok, "tok-kw"])
            elif tok.startswith('"'):
                tokens.append([tok, "tok-str"])
            else:
                tokens.append([tok, "tok-fn"])
            pos = m.end()
        if pos < len(line):
            tokens.append([line[pos:], ""])
        return tokens

    token_re = re.compile(
        r"(\"(?:\\.|[^\"])*\"|'(?:\\.|[^'])*'|\b\d+(?:\.\d+)?\b|\b[A-Za-z_]\w*\b)"
    )
    tokens = []
    pos = 0
    for m in token_re.finditer(line):
        if m.start() > pos:
            tokens.append([line[pos : m.start()], ""])
        tok = m.group(0)
        if tok.startswith(("'", '"')):
            tokens.append([tok, "tok-str"])
        elif tok in keywords:
            tokens.append([tok, "tok-kw"])
        elif tok[0].isdigit():
            tokens.append([tok, "tok-num"])
        elif m.end() < len(line) and line[m.end() : m.end() + 1] == "(":
            tokens.append([tok, "tok-fn"])
        else:
            tokens.append([tok, ""])
        pos = m.end()
    if pos < len(line):
        tokens.append([line[pos:], ""])
    return tokens


def highlight_code_line(line: str, language: str = "python") -> str:
    """Return syntax-highlighted HTML for a full source line."""
    toks = tokenize_code_line(line, language)
    if not toks:
        return "&nbsp;"
    out: list[str] = []
    for text, cls in toks:
        esc = html.escape(text)
        out.append(f'<span class="{cls}">{esc}</span>' if cls else esc)
    return "".join(out)


_STUDIO_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<style>
* { box-sizing: border-box; margin: 0; padding: 0; }
body {
  width: 1920px; height: 1080px; overflow: hidden; position: relative;
  background: #030712;
  color: #f1f5f9;
  font-family: 'Inter', 'SF Pro Display', 'Kohinoor Telugu', 'Telugu Sangam MN', system-ui, -apple-system, sans-serif;
  display: flex; flex-direction: column;
}
#bgFx { position: fixed; inset: 0; width: 1920px; height: 1080px; z-index: 0; pointer-events: none; }
.cinema-shell { position: relative; z-index: 2; width: 100%; height: 100%; display: flex; flex-direction: column; }
.progress-track { width: 100%; height: 6px; background: rgba(148, 163, 184, 0.12); position: relative; }
.progress-fill { height: 100%; background: linear-gradient(90deg, #06b6d4, #6366f1, #d946ef); box-shadow: 0 0 18px rgba(56, 189, 248, 0.7); }
.topbar {
  height: 70px; padding: 0 48px;
  display: flex; align-items: center; justify-content: space-between;
  border-bottom: 1px solid rgba(148, 163, 184, 0.12);
  background: rgba(6, 10, 22, 0.72); backdrop-filter: blur(14px);
}
.brand-pill { display: flex; align-items: center; gap: 14px; font-size: 21px; font-weight: 800; letter-spacing: -0.01em; color: #f8fafc; }
.brand-dot { width: 11px; height: 11px; border-radius: 50%; background: #38bdf8; box-shadow: 0 0 14px #38bdf8; }
.badge {
  padding: 6px 15px; border-radius: 999px; font-size: 14px; font-weight: 800;
  letter-spacing: 0.06em; background: rgba(56, 189, 248, 0.14); color: #7dd3fc;
  border: 1px solid rgba(56, 189, 248, 0.35);
}
.badge-verified { background: rgba(16, 185, 129, 0.15); color: #6ee7b7; border: 1px solid rgba(16, 185, 129, 0.45); }
.badge-typing { background: rgba(251, 191, 36, 0.16); color: #fcd34d; border: 1px solid rgba(251, 191, 36, 0.45); }

.stage { flex: 1; padding: 24px 52px 14px 52px; display: flex; flex-direction: column; gap: 18px; min-height: 0; }

/* Code & Split Browser Studio */
.ide-grid { flex: 1; display: grid; grid-template-columns: 1.48fr 0.72fr; gap: 26px; min-height: 0; }
.web-split { flex: 1; display: grid; grid-template-columns: 1.15fr 0.85fr; gap: 26px; min-height: 0; }
.ide-left { display: flex; flex-direction: column; gap: 16px; min-height: 0; }
.editor-window {
  flex: 1; background: rgba(11, 16, 32, 0.92); border: 1px solid rgba(148, 163, 184, 0.24);
  border-radius: 20px; box-shadow: 0 28px 70px rgba(0, 0, 0, 0.55);
  display: flex; flex-direction: column; overflow: hidden; min-height: 0;
}
.browser-window {
  flex: 1; background: #ffffff; border: 2px solid rgba(56, 189, 248, 0.45);
  border-radius: 20px; box-shadow: 0 28px 70px rgba(0, 0, 0, 0.55);
  display: flex; flex-direction: column; overflow: hidden; min-height: 0; position: relative;
}
.browser-bar {
  height: 48px; padding: 0 18px; background: #e2e8f0; color: #334155;
  display: flex; align-items: center; gap: 14px; font-size: 16px; font-weight: 600;
  border-bottom: 1px solid #cbd5e1; flex-shrink: 0;
}
.url-box { flex: 1; background: #fff; border-radius: 8px; padding: 6px 14px; font-family: monospace; color: #0f172a; font-size: 15px; }
.browser-body { flex: 1; position: relative; background: #fff; }
.browser-frame { width: 100%; height: 100%; border: none; background: #fff; }
.browser-curtain {
  position: absolute; inset: 0; background: rgba(11, 16, 32, 0.94);
  display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 14px;
  color: #94a3b8; font-size: 24px; font-weight: 700;
}
.window-header {
  height: 48px; padding: 0 20px; background: #131d36;
  border-bottom: 1px solid rgba(148, 163, 184, 0.14);
  display: flex; align-items: center; justify-content: space-between; flex-shrink: 0;
}
.dots { display: flex; gap: 9px; align-items: center; }
.dot { width: 13px; height: 13px; border-radius: 50%; }
.dot-r { background: #ef4444; } .dot-y { background: #f59e0b; } .dot-g { background: #10b981; }
.filename { font-family: 'JetBrains Mono', 'SF Mono', Menlo, monospace; font-size: 18px; color: #93c5fd; font-weight: 600; }
.code-body {
  flex: 1; padding: 18px 24px;
  font-family: 'JetBrains Mono', 'SF Mono', Menlo, monospace;
  font-size: 21px; line-height: 1.54; overflow: hidden;
}
.code-line { display: flex; gap: 20px; padding: 2px 12px; border-radius: 8px; white-space: pre; }
.code-line.active { background: rgba(56, 189, 248, 0.16); border-left: 4px solid #38bdf8; padding-left: 8px; }
.ln { width: 34px; text-align: right; color: #475569; user-select: none; flex-shrink: 0; }
.code-line.active .ln { color: #38bdf8; font-weight: 700; }
.tok-kw { color: #c084fc; font-weight: 600; }
.tok-fn { color: #60a5fa; }
.tok-str { color: #34d399; }
.tok-num { color: #fbbf24; }
.tok-comment { color: #64748b; font-style: italic; }
.tok-decorator { color: #f472b6; font-weight: 600; }
.typing-cursor {
  display: inline-block; width: 3px; height: 25px; vertical-align: -4px;
  background: #38bdf8; box-shadow: 0 0 12px #38bdf8; margin-left: 1px;
}
.typing-cursor.dim { opacity: 0.22; }
.terminal-window {
  height: 200px; background: #060a14; border: 1px solid rgba(16, 185, 129, 0.4);
  border-radius: 18px; padding: 16px 22px;
  font-family: 'JetBrains Mono', 'SF Mono', Menlo, monospace;
  font-size: 19px; line-height: 1.46; overflow: hidden; flex-shrink: 0;
}
.term-cmd { color: #38bdf8; margin-bottom: 8px; font-weight: 600; }
.term-out { color: #6ee7b7; white-space: pre-wrap; }
.side-panel { display: flex; flex-direction: column; gap: 20px; }
.card { background: rgba(15, 23, 42, 0.85); border: 1px solid rgba(148, 163, 184, 0.18); border-radius: 18px; padding: 24px; }
.card-highlight { border-color: rgba(129, 140, 248, 0.5); background: linear-gradient(145deg, rgba(30, 41, 59, 0.9), rgba(15, 23, 42, 0.95)); }
.card-title { font-size: 17px; text-transform: uppercase; letter-spacing: 0.08em; color: #818cf8; font-weight: 800; margin-bottom: 10px; }
.card-big { font-size: 28px; font-weight: 800; line-height: 1.3; color: #f8fafc; }
.point-list { display: flex; flex-direction: column; gap: 14px; margin-top: 8px; }
.point-item { display: flex; gap: 12px; font-size: 21px; line-height: 1.4; color: #cbd5e1; }
.point-bullet { color: #38bdf8; font-weight: 900; }

/* Cinematic Motion Slide Layout */
.slide-wrap { flex: 1; display: flex; flex-direction: column; justify-content: center; gap: 24px; padding: 6px 14px; }
.hero-header { display: flex; align-items: flex-end; justify-content: space-between; gap: 24px; }
.slide-title {
  font-size: 56px; font-weight: 900; line-height: 1.08; letter-spacing: -0.02em;
  background: linear-gradient(96deg, #ffffff 10%, #7dd3fc 55%, #e879f9 100%);
  -webkit-background-clip: text; -webkit-text-fill-color: transparent;
}
.slide-sub { font-size: 24px; color: #94a3b8; font-weight: 600; margin-top: 6px; }
.wave-row { display: inline-flex; align-items: flex-end; gap: 5px; height: 28px; padding: 0 13px; border-radius: 999px; background: rgba(56, 189, 248, 0.14); border: 1px solid rgba(56, 189, 248, 0.35); }
.wave-bar { width: 4px; border-radius: 3px; background: linear-gradient(180deg, #7dd3fc, #818cf8); }

.cinema-split { display: grid; grid-template-columns: 0.78fr 1.22fr; gap: 34px; align-items: center; }
.pillars-col { display: flex; flex-direction: column; gap: 14px; }
.pillar-row {
  display: flex; align-items: center; gap: 16px; position: relative; overflow: hidden;
  background: rgba(12, 18, 36, 0.78); border: 1.5px solid rgba(148, 163, 184, 0.2);
  border-radius: 18px; padding: 17px 22px; backdrop-filter: blur(12px);
}
.pillar-row.active {
  border-color: #38bdf8;
  background: linear-gradient(135deg, rgba(14, 116, 144, 0.32), rgba(30, 27, 75, 0.72));
  box-shadow: 0 12px 36px rgba(56, 189, 248, 0.24), inset 0 0 24px rgba(56, 189, 248, 0.1);
}
.pillar-icon { font-size: 34px; flex-shrink: 0; }
.pillar-title { font-size: 24px; font-weight: 800; color: #f8fafc; }
.pillar-detail { font-size: 18px; color: #94a3b8; margin-top: 3px; }
.cinema-canvas {
  background: radial-gradient(circle at 50% 45%, rgba(17, 29, 58, 0.92), rgba(6, 10, 22, 0.95));
  border: 1.5px solid rgba(125, 211, 252, 0.3);
  border-radius: 26px; padding: 26px; min-height: 495px;
  display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 16px;
  box-shadow: 0 30px 80px rgba(0, 0, 0, 0.6), inset 0 0 40px rgba(56, 189, 248, 0.08);
  position: relative; overflow: hidden;
}

.nodes-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 24px; }
.node-card {
  background: rgba(15, 23, 42, 0.85); border: 2px solid rgba(148, 163, 184, 0.22);
  border-radius: 22px; padding: 30px 26px; display: flex; flex-direction: column; gap: 12px;
  backdrop-filter: blur(12px);
}
.node-card.active {
  border-color: #38bdf8;
  background: linear-gradient(155deg, rgba(14, 116, 144, 0.32), rgba(15, 23, 42, 0.96));
  box-shadow: 0 0 40px rgba(56, 189, 248, 0.3);
}
.node-icon { font-size: 42px; }
.node-title { font-size: 28px; font-weight: 800; color: #f8fafc; }
.node-detail { font-size: 21px; color: #cbd5e1; line-height: 1.4; }

/* 3D Stacked Web Architecture */
.iso-stage { perspective: 1100px; display: flex; flex-direction: column; align-items: center; gap: 18px; width: 100%; }
.iso-slab {
  width: 78%; padding: 20px 28px; border-radius: 18px; display: flex; align-items: center; justify-content: space-between;
  border: 2px solid rgba(148,163,184,0.28); background: rgba(15,23,42,0.88);
  box-shadow: 0 20px 40px rgba(0,0,0,0.45);
}
.iso-slab.lit { border-color: #38bdf8; box-shadow: 0 0 36px rgba(56,189,248,0.4); }

/* Triple Live App Showcase */
.apps-trio { width: 100%; display: grid; grid-template-columns: repeat(3, 1fr); gap: 18px; align-items: stretch; }
.app-win {
  background: rgba(10, 16, 34, 0.96); border: 1.5px solid rgba(148, 163, 184, 0.24);
  border-radius: 20px; padding: 16px; display: flex; flex-direction: column; gap: 12px; position: relative; overflow: hidden;
}
.app-win.lit { border-color: #38bdf8; box-shadow: 0 0 36px rgba(56, 189, 248, 0.32); background: rgba(14, 24, 48, 0.98); }
.app-chrome { display: flex; align-items: center; justify-content: space-between; font-size: 13px; color: #94a3b8; border-bottom: 1px solid rgba(148,163,184,0.14); padding-bottom: 8px; }
.app-screen { flex: 1; background: rgba(6, 10, 20, 0.92); border-radius: 12px; padding: 14px; display: flex; flex-direction: column; justify-content: space-between; min-height: 250px; position: relative; overflow: hidden; }

.caption-bar { height: 106px; padding: 0 64px 18px 64px; display: flex; align-items: center; justify-content: center; }
.caption-pill {
  background: rgba(4, 7, 17, 0.92); border: 1.5px solid rgba(125, 211, 252, 0.36);
  border-radius: 18px; padding: 14px 34px; font-size: 28px; font-weight: 700;
  color: #f8fafc; text-align: center; line-height: 1.35; max-width: 1640px;
  box-shadow: 0 12px 36px rgba(0, 0, 0, 0.65); backdrop-filter: blur(10px);
}
.cap-hi { color: #38bdf8; }
</style>
</head>
<body>
<canvas id="bgFx" width="1920" height="1080"></canvas>
<div class="cinema-shell" id="shellRoot">
  <div class="progress-track"><div class="progress-fill" id="progressFill" style="width:5%"></div></div>
  <div class="topbar">
    <div class="brand-pill"><span class="brand-dot"></span><span id="courseTitle">⚡ Course</span></div>
    <div style="display:flex;gap:12px;align-items:center;">
      <span class="badge" id="moduleBadge">Module</span>
      <span class="badge" id="statusBadge">LIVE</span>
    </div>
  </div>
  <div class="stage" id="stage"></div>
  <div class="caption-bar" id="captionBar"><div class="caption-pill" id="captionPill">...</div></div>
</div>

<template id="splitBrowserTpl">
  <div class="browser-window">
    <div class="browser-bar">
      <div class="dots"><span class="dot dot-r"></span><span class="dot dot-y"></span><span class="dot dot-g"></span></div>
      <div class="url-box" id="browserUrl">http://127.0.0.1:5500/index.html</div>
    </div>
    <div class="browser-body">
      <iframe id="livePreviewFrame" class="browser-frame" sandbox="allow-scripts"></iframe>
      <div class="browser-curtain" id="browserCurtain">
        <div>⚡ Writing live code in VS Code...</div>
        <div style="font-size:17px;color:#64748b;">Browser output will appear automatically</div>
      </div>
    </div>
  </div>
</template>

<script>
let S = null;
const BG_CTX = document.getElementById('bgFx').getContext('2d');
const PARTICLES = Array.from({length: 44}, (_, i) => ({
  x: (i * 197) % 1920,
  y: (i * 113) % 1080,
  r: 1.2 + (i % 4) * 0.9,
  spd: 14 + (i % 5) * 8,
  phase: i * 0.7,
}));

function easeOutCubic(x) {
  const c = Math.max(0, Math.min(1, x));
  return 1 - Math.pow(1 - c, 3);
}

function drawAtmosphericBackdrop(t) {
  const w = 1920, h = 1080;
  BG_CTX.clearRect(0, 0, w, h);
  const grad = BG_CTX.createLinearGradient(0, 0, w, h);
  grad.addColorStop(0, '#040817');
  grad.addColorStop(0.55, '#091128');
  grad.addColorStop(1, '#030612');
  BG_CTX.fillStyle = grad;
  BG_CTX.fillRect(0, 0, w, h);

  // Volumetric animated nebula glow orbs
  const orbs = [
    {cx: 360 + Math.sin(t * 0.25) * 90, cy: 260 + Math.cos(t * 0.22) * 55, r: 440, col: 'rgba(14, 165, 233, 0.14)'},
    {cx: 1480 + Math.cos(t * 0.18) * 110, cy: 360 + Math.sin(t * 0.27) * 70, r: 520, col: 'rgba(99, 102, 241, 0.14)'},
    {cx: 1050 + Math.sin(t * 0.2) * 80, cy: 840 + Math.cos(t * 0.15) * 45, r: 460, col: 'rgba(192, 132, 252, 0.10)'},
  ];
  for (const o of orbs) {
    const g = BG_CTX.createRadialGradient(o.cx, o.cy, 10, o.cx, o.cy, o.r);
    g.addColorStop(0, o.col);
    g.addColorStop(1, 'rgba(0,0,0,0)');
    BG_CTX.fillStyle = g;
    BG_CTX.fillRect(0, 0, w, h);
  }

  // Subtle architectural grid lines
  BG_CTX.strokeStyle = 'rgba(56, 189, 248, 0.045)';
  BG_CTX.lineWidth = 1;
  const shift = (t * 16) % 80;
  for (let gx = -80; gx < w + 80; gx += 80) {
    BG_CTX.beginPath(); BG_CTX.moveTo(gx + shift * 0.4, 0); BG_CTX.lineTo(gx + shift * 0.4, h); BG_CTX.stroke();
  }
  for (let gy = 0; gy < h; gy += 80) {
    BG_CTX.beginPath(); BG_CTX.moveTo(0, gy); BG_CTX.lineTo(w, gy); BG_CTX.stroke();
  }

  // Soft depth particles
  for (const p of PARTICLES) {
    const py = (p.y - t * p.spd % h + h) % h;
    const px = p.x + Math.sin(t * 0.8 + p.phase) * 18;
    const alpha = 0.22 + 0.32 * (0.5 + 0.5 * Math.sin(t * 1.9 + p.phase));
    BG_CTX.fillStyle = `rgba(125, 211, 252, ${alpha.toFixed(2)})`;
    BG_CTX.beginPath(); BG_CTX.arc(px, py, p.r, 0, Math.PI * 2); BG_CTX.fill();
  }
}

function esc(str) {
  return String(str).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
}

function activeBeat(t) {
  if (!S.beats || S.beats.length === 0) {
    return {
      beat_index: 0, start_sec: 0, end_sec: 3, caption_text: S.title,
      highlight_lines: [], callout_title: 'Focus', callout_text: S.title, active_diagram_node: 0,
    };
  }
  let chosen = S.beats[0];
  for (let i = 0; i < S.beats.length; i++) {
    const b = S.beats[i];
    if (t >= b.start_sec) {
      chosen = b;
    }
  }
  return chosen;
}

function resolveCueState(t, nodeCount, beat) {
  const cues = S.cues || [];
  if (cues.length > 0) {
    let idx = 0;
    let cueStart = 0;
    for (let i = 0; i < cues.length; i++) {
      if (t >= cues[i].t) {
        idx = Math.min(nodeCount - 1, Math.max(0, Number(cues[i].node)));
        cueStart = Number(cues[i].t);
      }
    }
    return {activeIdx: idx, localT: Math.max(0, t - cueStart)};
  }
  if (beat && typeof beat.active_diagram_node === 'number' && beat.active_diagram_node >= 0) {
    return {activeIdx: Math.min(nodeCount - 1, beat.active_diagram_node), localT: Math.max(0, t - (beat.start_sec || 0))};
  }
  const dur = Math.max(1.0, S.audioDuration);
  return {activeIdx: Math.min(nodeCount - 1, Math.floor((t / dur) * nodeCount)), localT: t};
}

function renderKineticCaption(beat, t) {
  const txt = beat.caption_text || S.title;
  const words = txt.trim().split(/\\s+/);
  if (words.length <= 1) return esc(txt);
  const bStart = Number(beat.start_sec || 0);
  const bEnd = Math.max(bStart + 0.3, Number(beat.end_sec || bStart + 1));
  const frac = Math.max(0, Math.min(1, (t - bStart) / (bEnd - bStart)));
  const hiIdx = Math.min(words.length - 1, Math.floor(frac * words.length));
  return words.map((w, i) => i === hiIdx ? `<span class="cap-hi">${esc(w)}</span>` : esc(w)).join(' ');
}

function sliceLineTokens(tokens, maxChars) {
  let rem = maxChars;
  let html = '';
  for (let i = 0; i < tokens.length && rem > 0; i++) {
    const txt = tokens[i][0];
    const cls = tokens[i][1];
    const take = txt.slice(0, rem);
    rem -= take.length;
    const e = esc(take);
    html += cls ? `<span class="${cls}">${e}</span>` : e;
  }
  return html;
}

function renderCarAnalogySVG(activeIdx, t, localT) {
  const isShowroom = activeIdx >= 3;
  const paintSweep = activeIdx >= 1 ? easeOutCubic((activeIdx === 1 ? localT : 3.0) / 1.4) : 0;
  const bodyClipW = Math.round(paintSweep * 720);
  const isDriving = activeIdx === 2;
  const speedNorm = isDriving ? easeOutCubic(localT / 1.1) : (isShowroom ? Math.max(0, 1 - easeOutCubic(localT / 0.8)) : 0);
  const wheelRot = (isDriving ? t * 420 : (activeIdx === 0 ? t * 40 : 0)).toFixed(1);
  const roadOffset = (isDriving ? (t * 280) % 72 : 0).toFixed(1);
  const pulse = 0.55 + 0.45 * Math.sin(t * 7.5);
  const dashOffset = Math.max(0, 1600 - easeOutCubic(t / 1.4) * 1600).toFixed(1);
  const radarR = (t * 58) % 68;
  const rpmFrac = (0.12 + 0.78 * speedNorm + 0.05 * Math.sin(t * 9) * speedNorm);
  const needleDeg = (-125 + rpmFrac * 240).toFixed(1);
  const kmh = Math.round(speedNorm * 124);
  const badgeText = activeIdx === 0 ? 'CAD CHASSIS BUILD' : (activeIdx === 1 ? 'CSS PAINT & LED' : (activeIdx === 2 ? '⚡ JS ENGINE LIVE' : '🏛️ NO JS: SHOWPIECE'));

  return `<svg viewBox="0 0 700 380" width="100%" height="415">
    <defs>
      <linearGradient id="carPaintGrad" x1="0%" y1="0%" x2="100%" y2="0%">
        <stop offset="0%" stop-color="#0ea5e9"/>
        <stop offset="52%" stop-color="#6366f1"/>
        <stop offset="100%" stop-color="#d946ef"/>
      </linearGradient>
      <linearGradient id="headBeam" x1="0%" y1="50%" x2="100%" y2="50%">
        <stop offset="0%" stop-color="rgba(56,189,248,0.65)"/>
        <stop offset="100%" stop-color="rgba(56,189,248,0)"/>
      </linearGradient>
      <linearGradient id="showSpot" x1="50%" y1="0%" x2="50%" y2="100%">
        <stop offset="0%" stop-color="rgba(226,232,240,0.22)"/>
        <stop offset="100%" stop-color="rgba(226,232,240,0)"/>
      </linearGradient>
      <clipPath id="paintClip"><rect x="40" y="70" width="${bodyClipW}" height="240"/></clipPath>
    </defs>

    <!-- HUD Telemetry Header -->
    <g transform="translate(24,22)">
      <rect width="190" height="44" rx="10" fill="rgba(15,23,42,0.85)" stroke="${activeIdx === 0 ? '#38bdf8' : 'rgba(148,163,184,0.25)'}"/>
      <text x="16" y="28" fill="#7dd3fc" font-size="16" font-weight="800">${badgeText}</text>
    </g>

    <!-- Digital RPM / Speed Gauge -->
    <g transform="translate(598, 68)">
      <circle r="48" fill="rgba(10,16,32,0.9)" stroke="rgba(125,211,252,0.35)" stroke-width="3"/>
      <path d="M -34 24 A 40 40 0 1 1 34 24" fill="none" stroke="#1e293b" stroke-width="6" stroke-linecap="round"/>
      <path d="M -34 24 A 40 40 0 1 1 34 24" fill="none" stroke="${speedNorm > 0.2 ? '#34d399' : '#64748b'}" stroke-width="6" stroke-dasharray="${Math.round(rpmFrac * 188)} 200" stroke-linecap="round"/>
      <line x1="0" y1="0" x2="0" y2="-30" stroke="#f43f5e" stroke-width="3" stroke-linecap="round" transform="rotate(${needleDeg})"/>
      <circle r="5" fill="#f8fafc"/>
      <text x="0" y="28" text-anchor="middle" fill="#e2e8f0" font-size="14" font-weight="800">${kmh} km/h</text>
    </g>

    <!-- Showroom Glass Spotlight when JS inactive -->
    ${isShowroom ? `<polygon points="320,10 110,305 560,305" fill="url(#showSpot)"/>` : ''}

    <!-- Parallax Animated Road -->
    <line x1="25" y1="298" x2="675" y2="298" stroke="#1e293b" stroke-width="6" stroke-linecap="round"/>
    <line x1="25" y1="312" x2="675" y2="312" stroke="${speedNorm > 0.1 ? '#38bdf8' : '#334155'}" stroke-width="4" stroke-dasharray="36 36" stroke-dashoffset="${roadOffset}" stroke-linecap="round"/>

    <!-- Speed Streaks when JS Driving -->
    <g opacity="${speedNorm.toFixed(2)}">
      <line x1="40" y1="168" x2="112" y2="168" stroke="#34d399" stroke-width="4" stroke-linecap="round"/>
      <line x1="20" y1="202" x2="96" y2="202" stroke="#38bdf8" stroke-width="3" stroke-linecap="round"/>
      <line x1="55" y1="234" x2="118" y2="234" stroke="#c084fc" stroke-width="3" stroke-linecap="round"/>
    </g>

    <!-- HTML Blueprint Structural Frame -->
    <path d="M110 238 L135 190 L225 142 L385 138 L475 186 L565 198 L576 238 Z"
          fill="rgba(15,23,42,0.55)" stroke="#38bdf8" stroke-width="3.5" stroke-dasharray="1600" stroke-dashoffset="${dashOffset}" stroke-linejoin="round"/>
    <rect x="115" y="242" width="460" height="14" rx="7" fill="${activeIdx === 0 ? '#38bdf8' : '#475569'}"/>

    <!-- CSS Glossy Metallic Paint Sweep -->
    <g clip-path="url(#paintClip)">
      <path d="M110 238 L135 190 L225 142 L385 138 L475 186 L565 198 L576 238 Z"
            fill="url(#carPaintGrad)" opacity="0.88"/>
      <!-- Cabin glass & stitched leather seats -->
      <path d="M236 148 L374 146 L448 186 L205 186 Z" fill="#0f172a" stroke="#e2e8f0" stroke-width="2" opacity="0.9"/>
      <rect x="248" y="160" width="24" height="24" rx="5" fill="#d97706" opacity="0.85"/>
      <rect x="336" y="160" width="24" height="24" rx="5" fill="#d97706" opacity="0.85"/>
      <!-- Glowing interior LED strip & Headlight beam -->
      <line x1="215" y1="186" x2="442" y2="186" stroke="#38bdf8" stroke-width="3"/>
      <polygon points="572,208 690,175 690,248" fill="url(#headBeam)" opacity="${activeIdx >= 1 ? 0.9 : 0}"/>
      <ellipse cx="566" cy="212" rx="10" ry="6" fill="#e0f2fe"/>
      <rect x="108" y="206" width="12" height="16" rx="4" fill="#f43f5e"/>
    </g>

    <!-- JS Glowing Engine Core & Pistons -->
    <g transform="translate(465, 198)" opacity="${activeIdx >= 2 ? (isShowroom ? 0.25 : 0.95) : 0.15}">
      <rect x="0" y="0" width="68" height="36" rx="8" fill="#064e3b" stroke="#34d399" stroke-width="2.5"/>
      <rect x="10" y="${8 + Math.round(Math.sin(t * 14) * 4)}" width="10" height="18" rx="3" fill="#34d399" opacity="${pulse}"/>
      <rect x="26" y="${8 + Math.round(Math.cos(t * 14) * 4)}" width="10" height="18" rx="3" fill="#38bdf8" opacity="${pulse}"/>
      <rect x="42" y="${8 + Math.round(Math.sin(t * 14) * 4)}" width="10" height="18" rx="3" fill="#34d399" opacity="${pulse}"/>
    </g>

    <!-- Ultrasonic Sensor Waves when JS Active -->
    ${speedNorm > 0.25 ? `
      <g transform="translate(578, 220)" fill="none" stroke="#34d399" stroke-width="2.5">
        <path d="M 10 -16 A 24 24 0 0 1 10 16" opacity="${(1 - radarR/75).toFixed(2)}" transform="scale(${(0.5 + radarR/50).toFixed(2)})"/>
        <path d="M 18 -26 A 36 36 0 0 1 18 26" opacity="${(0.9 - radarR/80).toFixed(2)}" transform="scale(${(0.65 + radarR/45).toFixed(2)})"/>
      </g>` : ''}

    <!-- Spinning Alloy Spoke Wheels -->
    ${[198, 492].map(wx => `
      <g transform="translate(${wx}, 256)">
        <circle r="39" fill="#030712" stroke="#94a3b8" stroke-width="6"/>
        <circle r="24" fill="#0f172a" stroke="${activeIdx === 0 ? '#38bdf8' : '#64748b'}" stroke-width="2.5"/>
        <g transform="rotate(${wheelRot})">
          <line x1="-22" y1="0" x2="22" y2="0" stroke="#e2e8f0" stroke-width="3"/>
          <line x1="0" y1="-22" x2="0" y2="22" stroke="#e2e8f0" stroke-width="3"/>
          <line x1="-16" y1="-16" x2="16" y2="16" stroke="#94a3b8" stroke-width="2.5"/>
          <line x1="-16" y1="16" x2="16" y2="-16" stroke="#94a3b8" stroke-width="2.5"/>
        </g>
        <circle r="7" fill="#38bdf8"/>
      </g>
    `).join('')}

    <!-- Stage Label -->
    <text x="350" y="354" text-anchor="middle" fill="#cbd5e1" font-size="18" font-weight="700">
      ${activeIdx === 0 ? 'HTML Skeleton Frame & Suspension Geometry'
        : (activeIdx === 1 ? 'CSS Metallic Gradient Shader, Cabin Glass & DRLs'
        : (activeIdx === 2 ? 'JS Reactive Pistons, Ultrasonic Sensors & Motion Loop'
        : 'Without JavaScript: Zero Dynamic Logic Inside Browser'))}
    </text>
  </svg>`;
}

function renderLiveAppsCinema(activeIdx, t, localT) {
  const amLit = activeIdx === 0;
  const nfLit = activeIdx === 1;
  const swLit = activeIdx === 2;

  const amClick = amLit ? Math.min(1, localT / 1.5) : (activeIdx > 0 ? 1 : 0);
  const amCartCount = amClick > 0.55 ? 1 : 0;
  const cursorX = amLit ? Math.round(35 + easeOutCubic(amClick / 0.55) * 95) : 130;
  const cursorY = amLit ? Math.round(48 + easeOutCubic(amClick / 0.55) * 95) : 143;

  const nfHover = nfLit ? easeOutCubic(localT / 1.0) : (swLit ? 1 : 0);
  const nfProg = nfLit ? Math.min(100, Math.round((localT * 18) % 100)) : 45;

  const swProg = swLit ? ((localT * 0.24) % 1.0) : ((t * 0.14) % 1.0);
  const scooterX = Math.round(28 + swProg * 168);
  const scooterY = Math.round(140 - Math.sin(swProg * Math.PI) * 56);
  const etaMins = swLit ? Math.max(1, 4 - Math.floor(swProg * 3)) : 3;

  return `<div class="apps-trio">
    <!-- 1. Amazon Cart Live Update -->
    <div class="app-win ${amLit ? 'lit' : ''}" style="transform:scale(${amLit ? '1.04' : '0.96'})">
      <div class="app-chrome"><span>🛒 Amazon</span><span class="badge badge-verified" style="padding:3px 10px;font-size:12px;">Cart: ${amCartCount}</span></div>
      <div class="app-screen">
        <div style="display:flex;gap:10px;align-items:center;">
          <div style="width:46px;height:46px;border-radius:10px;background:linear-gradient(135deg,#38bdf8,#6366f1);display:flex;align-items:center;justify-content:center;font-size:22px;">🎧</div>
          <div><div style="font-weight:800;font-size:16px;">Studio ANC</div><div style="color:#94a3b8;font-size:13px;">₹2,499 • In Stock</div></div>
        </div>
        <div style="margin-top:16px;text-align:center;">
          <div style="display:inline-block;padding:10px 18px;border-radius:10px;font-weight:800;font-size:14px;background:${amCartCount ? '#10b981' : '#f59e0b'};color:#040817;box-shadow:0 0 18px ${amCartCount ? 'rgba(16,185,129,0.5)' : 'rgba(245,158,11,0.4)'};">
            ${amCartCount ? '✓ Added (0ms Reload)' : 'Add to Cart'}
          </div>
        </div>
        <div style="position:absolute;left:${cursorX}px;top:${cursorY}px;font-size:22px;filter:drop-shadow(0 0 6px #fff);">🖱️</div>
        <div style="font-size:13px;color:#6ee7b7;text-align:center;font-weight:700;">DOM Count Updated Live</div>
      </div>
    </div>

    <!-- 2. Netflix Hover Trailer -->
    <div class="app-win ${nfLit ? 'lit' : ''}" style="transform:scale(${nfLit ? '1.04' : '0.96'})">
      <div class="app-chrome"><span>🎬 Netflix</span><span class="badge" style="padding:3px 10px;font-size:12px;color:#f472b6;border-color:#f472b6;">${nfHover > 0.3 ? '▶ PREVIEW' : 'HOVER'}</span></div>
      <div class="app-screen">
        <div style="height:128px;border-radius:12px;background:linear-gradient(135deg,#be123c,#311042);padding:12px;display:flex;flex-direction:column;justify-content:space-between;transform:scale(${(1 + nfHover * 0.05).toFixed(2)});border:1px solid #f43f5e;">
          <div style="font-size:14px;font-weight:900;letter-spacing:0.06em;">SILENT PREVIEW</div>
          <div style="display:flex;align-items:flex-end;gap:4px;height:28px;">
            ${[0,1,2,3,4,5,6,7].map(b => `<span style="width:6px;border-radius:3px;background:#fda4af;height:${Math.round(6 + 18 * Math.abs(Math.sin(t * 9 + b)))}px;"></span>`).join('')}
          </div>
        </div>
        <div style="margin-top:10px;">
          <div style="height:6px;background:#1e293b;border-radius:4px;overflow:hidden;"><div style="width:${nfProg}%;height:100%;background:#f43f5e;"></div></div>
          <div style="display:flex;justify-content:space-between;font-size:12px;color:#94a3b8;margin-top:6px;"><span>onMouseEnter</span><span>Auto-Play Stream</span></div>
        </div>
      </div>
    </div>

    <!-- 3. Swiggy Live Delivery Vector Map -->
    <div class="app-win ${swLit ? 'lit' : ''}" style="transform:scale(${swLit ? '1.04' : '0.96'})">
      <div class="app-chrome"><span>🛵 Swiggy GPS</span><span class="badge badge-verified" style="padding:3px 10px;font-size:12px;">${etaMins} min</span></div>
      <div class="app-screen" style="padding:8px;">
        <svg viewBox="0 0 220 185" width="100%" height="195">
          <path d="M 10 40 H 210 M 10 95 H 210 M 10 150 H 210 M 55 10 V 175 M 115 10 V 175 M 175 10 V 175" stroke="#1e293b" stroke-width="2"/>
          <path d="M 28 140 Q 112 36 196 140" fill="none" stroke="#f97316" stroke-width="4" stroke-dasharray="8 6"/>
          <circle cx="196" cy="140" r="${10 + ((t * 14) % 14)}" fill="none" stroke="#34d399" stroke-width="2" opacity="0.6"/>
          <circle cx="196" cy="140" r="7" fill="#34d399"/>
          <text x="196" y="165" text-anchor="middle" fill="#6ee7b7" font-size="11" font-weight="800">YOU</text>
          <text x="${scooterX}" y="${scooterY}" text-anchor="middle" font-size="22">🛵</text>
        </svg>
        <div style="font-size:13px;color:#fdba74;text-align:center;font-weight:700;">WebSocket Coordinate Loop</div>
      </div>
    </div>
  </div>`;
}

function renderLangCompareSVG(activeIdx, t) {
  const pkt1 = ((t * 110) % 240);
  const pyFail = pkt1 > 190 ? 1 : 0;
  return `<svg viewBox="0 0 680 380" width="100%" height="415">
    <!-- Left Source Languages -->
    ${[
      {y: 52, title: 'Python (AI Models)', sub: 'Backend Runtime', col: '#a78bfa', pass: false},
      {y: 138, title: 'Java (Banking)', sub: 'JVM Enterprise', col: '#fbbf24', pass: false},
      {y: 224, title: 'C++ (High-Speed Games)', sub: 'Native Machine Code', col: '#f472b6', pass: false},
      {y: 312, title: 'JavaScript (Web Native)', sub: 'Human-Readable Browser Code', col: '#34d399', pass: true},
    ].map((item, idx) => `
      <g transform="translate(20, ${item.y - 30})">
        <rect width="230" height="58" rx="14" fill="rgba(15,23,42,0.9)" stroke="${item.pass ? '#34d399' : item.col}" stroke-width="${item.pass ? 3 : 1.8}"/>
        <text x="18" y="25" fill="#f8fafc" font-size="17" font-weight="800">${item.title}</text>
        <text x="18" y="45" fill="#94a3b8" font-size="13">${item.sub}</text>
        <path d="M 230 29 C 295 29, 315 186, 405 186" fill="none" stroke="${item.pass ? '#34d399' : 'rgba(248,113,113,0.45)'}" stroke-width="${item.pass ? 3.5 : 2}" stroke-dasharray="${item.pass ? 'none' : '6 6'}"/>
        ${item.pass
          ? `<circle cx="${230 + ((t * 170) % 175)}" cy="${29 + (((t * 170) % 175)/175) * (186 - 29)}" r="6" fill="#34d399"/>`
          : `<circle cx="${230 + Math.min(135, pkt1 * 0.72)}" cy="${29 + (Math.min(135, pkt1 * 0.72)/185)*(186-29)}" r="5" fill="${pyFail ? '#ef4444' : item.col}"/>`
        }
      </g>
    `).join('')}

    <!-- Firewall Shield blocking raw Py/Java/C++ -->
    <g transform="translate(376, 84)">
      <rect x="0" y="0" width="12" height="145" rx="6" fill="rgba(239,68,68,0.65)"/>
      <text x="6" y="-12" text-anchor="middle" fill="#fca5a5" font-size="13" font-weight="800">BLOCKED ✕</text>
    </g>

    <!-- Rotating Browser V8 Core -->
    <g transform="translate(530, 186)">
      <circle r="96" fill="rgba(14,165,233,0.12)" stroke="#38bdf8" stroke-width="2.5" stroke-dasharray="14 8" transform="rotate(${(t * 24).toFixed(1)})"/>
      <circle r="72" fill="rgba(16,185,129,0.14)" stroke="#34d399" stroke-width="3"/>
      <text x="0" y="-14" text-anchor="middle" fill="#f8fafc" font-size="18" font-weight="900">Chrome / Safari</text>
      <text x="0" y="10" text-anchor="middle" fill="#7dd3fc" font-size="16" font-weight="800">&amp; Edge DOM</text>
      <text x="0" y="34" text-anchor="middle" fill="#6ee7b7" font-size="14" font-weight="800">⚡ JS NATIVE</text>
    </g>
  </svg>`;
}

function renderWasmKingSVG(activeIdx, t) {
  const g1 = (t * 48).toFixed(1);
  const g2 = (-t * 64).toFixed(1);
  const kingGlow = activeIdx >= 2 ? 1.0 : 0.6;
  return `<svg viewBox="0 0 680 380" width="100%" height="415">
    <!-- Left WASM Co-Processor Chamber -->
    <rect x="24" y="46" width="230" height="288" rx="22" fill="rgba(15,23,42,0.85)" stroke="${activeIdx <= 1 ? '#fbbf24' : 'rgba(148,163,184,0.3)'}" stroke-width="2.5"/>
    <text x="139" y="84" text-anchor="middle" fill="#fcd34d" font-size="18" font-weight="800">Rust / C++ (WASM)</text>
    <text x="139" y="108" text-anchor="middle" fill="#94a3b8" font-size="14">Binary Back-Support Only</text>
    <g transform="translate(105, 198) rotate(${g1})">
      <circle r="44" fill="none" stroke="#fbbf24" stroke-width="10" stroke-dasharray="14 10"/>
      <circle r="22" fill="#0f172a" stroke="#fbbf24" stroke-width="3"/>
    </g>
    <g transform="translate(182, 245) rotate(${g2})">
      <circle r="30" fill="none" stroke="#f59e0b" stroke-width="8" stroke-dasharray="10 8"/>
      <circle r="13" fill="#0f172a"/>
    </g>
    <text x="139" y="314" text-anchor="middle" fill="#fde68a" font-size="14" font-family="monospace">01001011 10110010</text>

    <!-- Connector Helper Line -->
    <line x1="254" y1="190" x2="328" y2="190" stroke="#94a3b8" stroke-width="3" stroke-dasharray="6 6"/>

    <!-- Center JS King Reactor -> Direct DOM Control -->
    <g opacity="${kingGlow}">
      <rect x="328" y="46" width="328" height="288" rx="22" fill="rgba(16,185,129,0.1)" stroke="#34d399" stroke-width="3"/>
      <text x="492" y="86" text-anchor="middle" fill="#6ee7b7" font-size="22" font-weight="900">👑 JavaScript Engine</text>
      <text x="492" y="110" text-anchor="middle" fill="#a7f3d0" font-size="14">Direct DOM Tree Controller</text>
      ${[
        {y: 146, txt: '&lt;header&gt; Live Styling'},
        {y: 206, txt: '&lt;button&gt; onClick() Events'},
        {y: 266, txt: '&lt;div id="app"&gt; Instant Render'},
      ].map((nd, idx) => `
        <rect x="358" y="${nd.y}" width="268" height="44" rx="12" fill="rgba(6,10,20,0.9)" stroke="${(Math.floor(t * 2.5) % 3 === idx) ? '#38bdf8' : '#34d399'}" stroke-width="2"/>
        <text x="492" y="${nd.y + 28}" text-anchor="middle" fill="#f8fafc" font-size="16" font-family="monospace">${nd.txt}</text>
      `).join('')}
    </g>
  </svg>`;
}

function renderWebTrio3D(activeIdx, t) {
  const pulse = 0.7 + 0.3 * Math.sin(t * 5);
  return `<div class="iso-stage">
    <div style="font-size:16px;font-weight:800;letter-spacing:0.08em;color:#7dd3fc;">3D LAYERED WEB STACK</div>
    <div class="iso-slab ${activeIdx === 0 ? 'lit' : ''}" style="transform:rotateX(12deg) rotateY(-6deg) translateY(${activeIdx === 0 ? -4 : 0}px);border-color:${activeIdx === 0 ? '#38bdf8' : 'rgba(56,189,248,0.35)'};">
      <div><div style="font-size:24px;font-weight:900;color:#38bdf8;">🧱 Layer 1: HTML</div><div style="font-size:15px;color:#94a3b8;">&lt;header&gt;, &lt;section&gt;, &lt;button&gt; skeleton</div></div>
      <span class="badge">STRUCTURE</span>
    </div>
    <div class="iso-slab ${activeIdx === 1 ? 'lit' : ''}" style="transform:rotateX(12deg) rotateY(-6deg) translateY(${activeIdx === 1 ? -4 : 0}px);border-color:${activeIdx === 1 ? '#c084fc' : 'rgba(192,132,252,0.35)'};background:linear-gradient(120deg,rgba(88,28,135,0.35),rgba(15,23,42,0.92));">
      <div><div style="font-size:24px;font-weight:900;color:#e879f9;">🎨 Layer 2: CSS</div><div style="font-size:15px;color:#cbd5e1;">Gradients, Flexbox, Shadows &amp; Colors</div></div>
      <span class="badge" style="color:#e879f9;border-color:#c084fc;">DESIGN</span>
    </div>
    <div class="iso-slab ${activeIdx === 2 ? 'lit' : ''}" style="transform:rotateX(12deg) rotateY(-6deg) translateY(${activeIdx === 2 ? -4 : 0}px);border-color:${activeIdx === 2 ? '#34d399' : 'rgba(52,211,153,0.35)'};box-shadow:0 0 ${Math.round(28 * pulse)}px rgba(52,211,153,0.35);">
      <div><div style="font-size:24px;font-weight:900;color:#34d399;">⚡ Layer 3: JavaScript</div><div style="font-size:15px;color:#a7f3d0;">Interactive Logic, Events &amp; Dynamic Life!</div></div>
      <span class="badge badge-verified">LIVE ENGINE</span>
    </div>
  </div>`;
}

function renderBeginnerSandbox(activeIdx, t) {
  const sample = 'console.log("Welcome to JS!");';
  const shown = sample.slice(0, Math.min(sample.length, Math.max(1, Math.floor(t * 14))));
  return `<div style="width:100%;display:flex;flex-direction:column;gap:18px;">
    <div style="display:flex;justify-content:space-between;align-items:center;">
      <span class="badge badge-verified">✓ No Python / C Required</span>
      <span class="badge">Zero Setup • Built Into Every Browser</span>
    </div>
    <div style="background:#060a14;border:1.5px solid #38bdf8;border-radius:16px;padding:20px;font-family:monospace;font-size:20px;color:#60a5fa;">
      <div style="color:#64748b;font-size:14px;margin-bottom:8px;">Chrome DevTools Console</div>
      <div>&gt; ${esc(shown)}<span class="typing-cursor"></span></div>
      ${t > 2.4 ? '<div style="color:#34d399;margin-top:12px;">➜ Welcome to JS!</div>' : ''}
    </div>
    <div style="text-align:center;color:#94a3b8;font-size:18px;font-weight:700;">Instant visual output on screen — Best #1 Beginner Language</div>
  </div>`;
}

function renderOutroPortal(activeIdx, t) {
  const glow = (0.65 + 0.35 * Math.sin(t * 4)).toFixed(2);
  return `<div style="width:100%;display:grid;grid-template-columns:1fr 1fr;gap:20px;align-items:stretch;">
    <div style="background:rgba(15,23,42,0.8);border:1.5px solid rgba(148,163,184,0.28);border-radius:18px;padding:24px;text-align:center;display:flex;flex-direction:column;justify-content:center;gap:10px;">
      <div style="font-size:40px;">🖼️</div>
      <div style="font-size:24px;font-weight:800;color:#94a3b8;">HTML + CSS Only</div>
      <div style="font-size:16px;color:#64748b;">Opens in browser — static &amp; non-reactive</div>
    </div>
    <div style="background:linear-gradient(145deg,rgba(14,165,233,0.22),rgba(139,92,246,0.22));border:2px solid #38bdf8;border-radius:18px;padding:24px;text-align:center;display:flex;flex-direction:column;justify-content:center;gap:10px;box-shadow:0 0 36px rgba(56,189,248,${(0.35 * glow).toFixed(2)});">
      <div style="font-size:40px;">🚀</div>
      <div style="font-size:24px;font-weight:900;color:#f8fafc;">Next Lesson (02)</div>
      <div style="font-size:16px;color:#7dd3fc;">Why JavaScript Is 100% Mandatory!</div>
    </div>
  </div>`;
}

function renderMetaphorVisual(metaphor, activeIdx, t, localT) {
  if (metaphor === 'car_analogy') return renderCarAnalogySVG(activeIdx, t, localT);
  if (metaphor === 'live_apps') return renderLiveAppsCinema(activeIdx, t, localT);
  if (metaphor === 'lang_compare') return renderLangCompareSVG(activeIdx, t);
  if (metaphor === 'wasm_king') return renderWasmKingSVG(activeIdx, t);
  if (metaphor === 'beginner_ready') return renderBeginnerSandbox(activeIdx, t);
  if (metaphor === 'outro_hook') return renderOutroPortal(activeIdx, t);
  if (metaphor === 'web_trio') return renderWebTrio3D(activeIdx, t);
  if (metaphor === 'browser_engine') {
    const rows = [
      {label: 'JavaScript', tag: 'NATIVE IN BROWSER ✓', col: '#34d399', bg: 'rgba(16,185,129,0.16)'},
      {label: 'Rust / C++', tag: 'WASM BINARY ONLY ⚙️', col: '#fbbf24', bg: 'rgba(251,191,36,0.14)'},
      {label: 'Python / Java', tag: 'SERVER SIDE ONLY 🖥️', col: '#f87171', bg: 'rgba(248,113,113,0.14)'},
    ];
    return `<div style="width:100%;display:flex;flex-direction:column;gap:16px;">
      <div style="font-size:20px;font-weight:800;color:#7dd3fc;">🌐 Inside Chrome / Safari / Edge</div>
      ${rows.map((r, i) => `
        <div style="display:flex;align-items:center;justify-content:space-between;background:#111a33;border:2px solid ${i === activeIdx ? '#38bdf8' : 'rgba(148,163,184,0.22)'};border-radius:16px;padding:18px 24px;">
          <span style="font-size:24px;font-weight:800;">${r.label}</span>
          <span class="badge" style="color:${r.col};background:${r.bg};border-color:${r.col};font-size:16px;">${r.tag}</span>
        </div>
      `).join('')}
    </div>`;
  }
  return '';
}

window.initScene = function(data) {
  S = data;
  document.getElementById('courseTitle').textContent = S.courseTitle;
  document.getElementById('moduleBadge').textContent = S.moduleTitle;
  document.getElementById('captionBar').style.display = S.showCaptions ? 'flex' : 'none';
  window.renderAt(0);
};

window.renderAt = function(t) {
  drawAtmosphericBackdrop(t);
  const dur = Math.max(1.0, S.audioDuration);
  const frac = Math.min(1.0, Math.max(0.0, t / dur));
  const pct = S.basePct + frac * (S.nextPct - S.basePct);
  document.getElementById('progressFill').style.width = Math.max(2, Math.min(100, pct)).toFixed(2) + '%';

  // Smooth cinema fade-in / fade-out envelope per scene
  const fadeIn = Math.min(1.0, t / 0.35);
  const fadeOut = Math.min(1.0, Math.max(0.0, (dur - t) / 0.25));
  document.getElementById('shellRoot').style.opacity = Math.min(fadeIn, fadeOut).toFixed(3);

  const beat = activeBeat(t);
  if (S.showCaptions) {
    document.getElementById('captionPill').innerHTML = renderKineticCaption(beat, t);
  }

  const badge = document.getElementById('statusBadge');
  const stage = document.getElementById('stage');

  if (!S.hasCode) {
    badge.className = 'badge badge-verified';
    badge.textContent = S.visualTypeLabel;
    const nodes = S.nodes || [];
    const nodeCount = Math.max(1, nodes.length);
    const {activeIdx, localT} = resolveCueState(t, nodeCount, beat);

    const bars = [0,1,2,3,4,5,6].map(i => {
      const h = Math.round(7 + 15 * Math.abs(Math.sin(t * 7.2 + i * 0.85)));
      return `<span class="wave-bar" style="height:${h}px"></span>`;
    }).join('');

    const cinemaMetaphors = [
      'car_analogy', 'live_apps', 'lang_compare', 'wasm_king',
      'browser_engine', 'beginner_ready', 'web_trio', 'outro_hook'
    ];
    const hasCinemaStage = cinemaMetaphors.includes(S.metaphor);
    const headEnter = easeOutCubic(t / 0.55);
    const camZoom = (1.0 + frac * 0.018).toFixed(4);

    if (hasCinemaStage) {
      const rowsHtml = nodes.slice(0, 4).map((nd, idx) => {
        const revealT = idx * 0.22;
        const alpha = easeOutCubic((t - revealT) / 0.45);
        const shiftX = idx === activeIdx ? 10 : 0;
        const act = idx === activeIdx ? 'active' : '';
        return `<div class="pillar-row ${act}" style="opacity:${alpha.toFixed(2)};transform:translateX(${shiftX}px)">
          <div class="pillar-icon">${esc(nd.icon || '▸')}</div>
          <div><div class="pillar-title">${esc(nd.title)}</div><div class="pillar-detail">${esc(nd.detail)}</div></div>
        </div>`;
      }).join('');
      const visHtml = renderMetaphorVisual(S.metaphor, activeIdx, t, localT);
      stage.innerHTML = `<div class="slide-wrap">
        <div class="hero-header" style="opacity:${headEnter.toFixed(2)};transform:translateY(${((1 - headEnter) * 14).toFixed(1)}px)">
          <div>
            <div style="display:flex;gap:12px;align-items:center;margin-bottom:8px;">
              <span class="badge">${esc(S.moduleTitle)}</span>
              <span class="badge">${esc(S.langLabel)}</span>
              <div class="wave-row">${bars}</div>
            </div>
            <div class="slide-title">${esc(S.diagHeading)}</div>
            <div class="slide-sub">${esc(S.diagSubheading)}</div>
          </div>
        </div>
        <div class="cinema-split">
          <div class="pillars-col">${rowsHtml}</div>
          <div class="cinema-canvas" style="transform:scale(${camZoom})">${visHtml}</div>
        </div>
      </div>`;
    } else {
      const cards = nodes.slice(0, 3).map((nd, idx) => {
        const alpha = easeOutCubic((t - idx * 0.25) / 0.45);
        const yShift = (1.0 - alpha) * 20 + (idx === activeIdx ? -8 : 0);
        const act = idx === activeIdx ? 'active' : '';
        return `<div class="node-card ${act}" style="opacity:${alpha.toFixed(2)};transform:translateY(${yShift.toFixed(1)}px)">
          <div class="node-icon">${esc(nd.icon || '💡')}</div>
          <div class="node-title">${esc(nd.title)}</div>
          <div class="node-detail">${esc(nd.detail)}</div>
        </div>`;
      }).join('');
      stage.innerHTML = `<div class="slide-wrap">
        <div style="display:flex;gap:14px;align-items:center;">
          <span class="badge">${esc(S.moduleTitle)}</span>
          <span class="badge">${esc(S.langLabel)}</span>
          <div class="wave-row">${bars}</div>
        </div>
        <div>
          <div class="slide-title">${esc(S.diagHeading)}</div>
          <div class="slide-sub">${esc(S.diagSubheading)}</div>
        </div>
        <div class="nodes-grid">${cards}</div>
      </div>`;
    }
    return;
  }

  // Live Character-by-Character Human Typing Mode
  const typeEnd = S.typingEndSec;
  const isTyping = t < typeEnd;
  const cursorBlink = Math.floor(t * 3.2) % 2 === 0;
  const cursorHtml = `<span class="typing-cursor ${cursorBlink ? '' : 'dim'}"></span>`;

  if (isTyping) {
    badge.className = 'badge badge-typing';
    badge.textContent = 'LIVE CODING...';
  } else if (S.verificationPassed) {
    badge.className = 'badge badge-verified';
    badge.textContent = 'VERIFIED ✓';
  } else {
    badge.className = 'badge';
    badge.textContent = S.visualTypeLabel;
  }

  const totalChars = S.totalCodeChars;
  const typeProgress = Math.min(1.0, Math.max(0.0, (t - 0.15) / Math.max(0.5, typeEnd - 0.15)));
  const typedChars = isTyping ? Math.max(1, Math.floor(totalChars * typeProgress)) : totalChars;

  let remaining = typedChars;
  const renderedLines = [];
  for (let i = 0; i < S.lineTokens.length; i++) {
    const lineLen = S.lineLengths[i];
    if (remaining <= 0 && i > 0) break;
    const isLineTip = isTyping && remaining <= lineLen;
    const takeChars = isTyping ? Math.min(lineLen, Math.max(0, remaining)) : lineLen;
    let inner = sliceLineTokens(S.lineTokens[i], takeChars);
    if (!inner && !isLineTip) inner = '&nbsp;';
    if (isLineTip) inner += cursorHtml;
    renderedLines.push({ln: i + 1, html: inner, isTip: isLineTip});
    remaining -= (lineLen + 1);
  }
  if (!isTyping && renderedLines.length > 0 && (t - typeEnd) < 0.8) {
    renderedLines[renderedLines.length - 1].html += cursorHtml;
  }

  const showTerm = S.hasTerminal && t >= typeEnd;
  const maxVisible = showTerm ? 14 : 19;
  let visibleSlice = renderedLines;
  if (renderedLines.length > maxVisible) {
    visibleSlice = renderedLines.slice(renderedLines.length - maxVisible);
  }

  const hlSet = new Set(beat.highlight_lines || []);
  const rowsHtml = visibleSlice.map(row => {
    const active = isTyping ? row.isTip : hlSet.has(row.ln);
    return `<div class="code-line ${active ? 'active' : ''}">
      <span class="ln">${row.ln}</span><span>${row.html}</span>
    </div>`;
  }).join('');

  if (S.isHtmlPreview) {
    let split = stage.querySelector('.web-split');
    if (!split) {
      stage.innerHTML = `<div class="web-split">
        <div class="ide-left">
          <div class="editor-window">
            <div class="window-header">
              <div class="dots"><span class="dot dot-r"></span><span class="dot dot-y"></span><span class="dot dot-g"></span></div>
              <div class="filename">${esc(S.codeFilename)}</div>
              <span class="badge badge-verified">VS CODE</span>
            </div>
            <div class="code-body" id="splitCodeBody"></div>
          </div>
          <div class="terminal-window" id="splitConsoleBox" style="height:155px;display:none;">
            <div class="term-cmd">Chrome DevTools Console</div>
            <div class="term-out" id="splitConsoleOut"></div>
          </div>
        </div>
        <div class="ide-left" id="splitRightCol"></div>
      </div>`;
      const tpl = document.getElementById('splitBrowserTpl').content.cloneNode(true);
      document.getElementById('splitRightCol').appendChild(tpl);
      document.getElementById('livePreviewFrame').srcdoc = S.rawCodeContent;
    }
    document.getElementById('splitCodeBody').innerHTML = rowsHtml;
    const curtain = document.getElementById('browserCurtain');
    const cBox = document.getElementById('splitConsoleBox');
    if (t >= typeEnd) {
      curtain.style.display = 'none';
      cBox.style.display = 'block';
      document.getElementById('splitConsoleOut').textContent = S.terminalOutLines.join('\\n');
    } else {
      curtain.style.display = 'flex';
      cBox.style.display = 'none';
    }
    return;
  }

  let termHtml = '';
  if (showTerm) {
    const termElapsed = t - typeEnd;
    const cmdText = '$ ' + S.terminalCommand;
    const cmdChars = Math.min(cmdText.length, Math.floor((termElapsed / 0.35) * cmdText.length));
    const shownCmd = cmdText.slice(0, cmdChars) + (cmdChars < cmdText.length ? cursorHtml : '');
    let outHtml = '';
    if (termElapsed > 0.35) {
      const outLines = S.terminalOutLines;
      const lineRate = Math.max(1, Math.floor((termElapsed - 0.35) * 6.0));
      outHtml = esc(outLines.slice(0, lineRate).join('\\n'));
    }
    termHtml = `<div class="terminal-window">
      <div class="term-cmd">${esc(shownCmd)}</div>
      <div class="term-out">${outHtml}</div>
    </div>`;
  }

  const pointsHtml = (S.keyPoints || []).slice(0, 4).map(kp =>
    `<div class="point-item"><span class="point-bullet">▸</span><span>${esc(kp)}</span></div>`
  ).join('') || '<div class="point-item"><span class="point-bullet">▸</span><span>Verified live code walkthrough</span></div>';

  stage.innerHTML = `<div class="ide-grid">
    <div class="ide-left">
      <div class="editor-window">
        <div class="window-header">
          <div class="dots"><span class="dot dot-r"></span><span class="dot dot-y"></span><span class="dot dot-g"></span></div>
          <div class="filename">${esc(S.codeFilename)}</div>
          <span class="badge ${S.verificationPassed ? 'badge-verified' : ''}">${S.verificationPassed ? 'VERIFIED ✓' : esc(S.codeLanguage.toUpperCase())}</span>
        </div>
        <div class="code-body">${rowsHtml}</div>
      </div>
      ${termHtml}
    </div>
    <div class="side-panel">
      <div class="card card-highlight">
        <div class="card-title">${esc(beat.callout_title || 'Current Focus')}</div>
        <div class="card-big">${esc(beat.callout_text || S.title)}</div>
      </div>
      <div class="card" style="flex:1;">
        <div class="card-title">Module Takeaways</div>
        <div class="point-list">${pointsHtml}</div>
      </div>
    </div>
  </div>`;
};
</script>
</body>
</html>"""


class CameramanAgent:
    """Renders 24fps cinematic motion graphics, live IDE typing & Browser Split videos."""

    agent_id = "cameraman"

    def __init__(self, config: OfficeConfig, db: OfficeDatabase) -> None:
        self.config = config
        self.db = db
        self.ffmpeg_bin = shutil.which("ffmpeg") or "ffmpeg"

    @staticmethod
    def typing_end_seconds(scene: SceneSpec) -> float:
        dur = max(1.0, float(scene.audio_duration_sec))
        has_term = bool(scene.terminal_command or scene.verified_stdout)
        return round(dur * (0.68 if has_term else 0.88), 3)

    @staticmethod
    def compute_scene_cache_key(course: CourseProject, scene: SceneSpec, fps: int) -> str:
        payload = {
            "v": 4,
            "fps": fps,
            "show_captions": course.show_captions,
            "presentation_style": course.presentation_style,
            "title": scene.title,
            "visual_type": scene.visual_type,
            "language": course.language,
            "code_filename": scene.code_filename,
            "code_language": scene.code_language,
            "code_content": scene.code_content,
            "verified_stdout": scene.verified_stdout,
            "verification_passed": scene.verification_passed,
            "diagram_spec": scene.diagram_spec,
            "key_points": scene.key_points,
            "audio_duration_sec": scene.audio_duration_sec,
            "audio_path": scene.audio_path,
            "custom_audio": scene.custom_audio,
            "tts_provider_used": scene.tts_provider_used,
            "beats": [b.to_dict() for b in scene.beats],
            "res": [1920, 1080],
        }
        digest = hashlib.sha256(
            json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()
        return digest[:24]

    @staticmethod
    def _build_scene_js_payload(
        course: CourseProject,
        module_title: str,
        scene: SceneSpec,
        base_pct: float,
        next_pct: float,
    ) -> dict[str, Any]:
        code_lines = scene.code_content.splitlines() if scene.code_content.strip() else []
        line_tokens = [tokenize_code_line(line, scene.code_language) for line in code_lines]
        line_lengths = [len(line) for line in code_lines]
        total_chars = sum(line_lengths) + max(0, len(code_lines) - 1)

        diag = scene.diagram_spec if isinstance(scene.diagram_spec, dict) else {}
        raw_nodes = diag.get("nodes") or [
            {"icon": "💡", "title": f"Step {i + 1}", "detail": kp}
            for i, kp in enumerate(scene.key_points[:3])
        ]
        nodes = []
        for idx, n in enumerate(raw_nodes[:4]):
            if isinstance(n, dict):
                nodes.append(
                    {
                        "icon": str(n.get("icon", "▸")),
                        "title": str(n.get("title", f"Step {idx + 1}")),
                        "detail": str(n.get("detail", "")),
                    }
                )
            else:
                nodes.append({"icon": "▸", "title": f"Step {idx + 1}", "detail": str(n)})

        has_term = bool(scene.terminal_command or scene.verified_stdout)
        out_text = scene.verified_stdout or scene.expected_output or "Execution succeeded (exit code 0)"

        return {
            "courseTitle": course.title if len(course.title) <= 66 else course.title[:63].rstrip() + "...",
            "moduleTitle": module_title if len(module_title) <= 44 else module_title[:41].rstrip() + "...",
            "title": scene.title,
            "langLabel": course.language.upper(),
            "showCaptions": bool(course.show_captions),
            "presentationStyle": course.presentation_style,
            "visualTypeLabel": scene.visual_type.replace("_", " ").upper(),
            "verificationPassed": scene.verification_passed,
            "hasCode": len(code_lines) > 0,
            "isHtmlPreview": scene.code_language.lower() in ("html", "web") and len(code_lines) > 0,
            "rawCodeContent": scene.code_content,
            "codeFilename": scene.code_filename,
            "codeLanguage": scene.code_language,
            "lineTokens": line_tokens,
            "lineLengths": line_lengths,
            "totalCodeChars": total_chars,
            "hasTerminal": has_term,
            "terminalCommand": scene.terminal_command or f"python3 {scene.code_filename}",
            "terminalOutLines": out_text[:500].splitlines(),
            "typingEndSec": CameramanAgent.typing_end_seconds(scene),
            "audioDuration": max(1.0, float(scene.audio_duration_sec)),
            "keyPoints": scene.key_points[:4],
            "metaphor": str(diag.get("metaphor") or "concept_pillars"),
            "diagHeading": str(diag.get("heading") or scene.title),
            "diagSubheading": str(diag.get("subheading") or module_title),
            "cues": list(diag.get("cues") or []),
            "nodes": nodes,
            "beats": [b.to_dict() for b in scene.beats],
            "basePct": base_pct,
            "nextPct": next_pct,
        }

    def _shoot_scene_stream(
        self,
        page: Page,
        course: CourseProject,
        module_title: str,
        scene: SceneSpec,
        raw_mp4: Path,
        base_pct: float,
        next_pct: float,
    ) -> Path:
        """Render animated frame stream into FFmpeg pipe -> silent H.264 MP4."""
        fps = max(8, int(self.config.fps))
        dur = max(1.0, float(scene.audio_duration_sec))
        total_frames = max(1, int(round(dur * fps)))

        payload = self._build_scene_js_payload(course, module_title, scene, base_pct, next_pct)
        page.evaluate("data => window.initScene(data)", payload)

        raw_mp4.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            self.ffmpeg_bin,
            "-y",
            "-f",
            "image2pipe",
            "-vcodec",
            "mjpeg",
            "-framerate",
            str(fps),
            "-i",
            "-",
            "-vf",
            f"scale={self.config.video_width}:{self.config.video_height},format=yuv420p",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "19",
            "-t",
            f"{dur:.3f}",
            str(raw_mp4),
        ]
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        assert proc.stdin is not None
        try:
            for f_idx in range(total_frames):
                t_sec = f_idx / float(fps)
                page.evaluate("t => window.renderAt(t)", t_sec)
                jpg = page.screenshot(type="jpeg", quality=92)
                proc.stdin.write(jpg)
        finally:
            if proc.stdin:
                proc.stdin.close()

        stderr_bytes = proc.stderr.read() if proc.stderr else b""
        if proc.stderr:
            proc.stderr.close()
        ret = proc.wait()
        if ret != 0:
            raise RuntimeError(
                f"FFmpeg video stream render failed for {scene.scene_id}: {stderr_bytes.decode('utf-8', 'ignore')}"
            )
        scene.raw_video_path = str(raw_mp4)
        return raw_mp4

    def shoot_course(self, course: CourseProject) -> dict[str, Path]:
        """Shoot studio streams for uncached scenes, returning {scene_id: raw_mp4}."""
        course_dir = self.config.courses_dir / course.course_id
        raw_dir = course_dir / "raw_video"
        raw_dir.mkdir(parents=True, exist_ok=True)

        fps = max(8, int(self.config.fps))
        all_items = [(m.title, s) for m in course.modules for s in m.scenes]
        total_scenes = max(1, len(all_items))
        raw_map: dict[str, Path] = {}
        scenes_to_shoot: list[tuple[str, SceneSpec, float, float]] = []

        for idx_counter, (mod_title, scene) in enumerate(all_items, start=1):
            scene.cache_key = self.compute_scene_cache_key(course, scene, fps)
            cached = self.db.get_cached_scene(scene.cache_key)
            if cached:
                scene.video_clip_path = cached[0]
                continue
            scene.video_clip_path = ""
            base_pct = ((idx_counter - 1) / total_scenes) * 100.0
            next_pct = (idx_counter / total_scenes) * 100.0
            scenes_to_shoot.append((mod_title, scene, base_pct, next_pct))

        self.db.update_desk(
            self.agent_id,
            status="working",
            current_task=f"Shooting {len(scenes_to_shoot)} cinematic scenes ({fps}fps)",
            progress_pct=10,
        )
        self.db.add_log(
            self.agent_id,
            f"Karthik started {fps}fps studio capture ({len(scenes_to_shoot)} uncached, {total_scenes - len(scenes_to_shoot)} cached).",
            course_id=course.course_id,
        )

        if scenes_to_shoot:
            with sync_playwright() as p:
                browser = p.chromium.launch()
                page: Page = browser.new_page(
                    viewport={
                        "width": self.config.video_width,
                        "height": self.config.video_height,
                    },
                    device_scale_factor=1,
                )
                try:
                    page.set_content(_STUDIO_HTML, wait_until="load")
                    for idx, (mod_title, scene, base_pct, next_pct) in enumerate(scenes_to_shoot, start=1):
                        self.db.update_desk(
                            self.agent_id,
                            status="working",
                            current_task=f"Recording {scene.scene_id}: {scene.title[:34]}",
                            progress_pct=int((idx / len(scenes_to_shoot)) * 100),
                        )
                        raw_mp4 = raw_dir / f"{scene.scene_id}_raw.mp4"
                        self._shoot_scene_stream(
                            page, course, mod_title, scene, raw_mp4, base_pct, next_pct
                        )
                        raw_map[scene.scene_id] = raw_mp4
                finally:
                    browser.close()

        course.status = "editing"
        course.current_stage = "cameraman_done"
        course.progress_pct = 70
        self.db.save_course(course)
        self.db.update_desk(
            self.agent_id,
            status="idle",
            current_task="Studio streams handed off to Maya (Editor)",
            progress_pct=100,
            last_output=f"{len(scenes_to_shoot)} scenes captured at {fps}fps",
        )
        self.db.add_log(
            self.agent_id,
            f"Karthik finished {fps}fps capture. Handing off to Maya for audio mixing & packaging.",
            course_id=course.course_id,
        )
        return raw_map
