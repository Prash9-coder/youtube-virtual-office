# Virtual AI YouTube Office ⚡

A **100% local, zero-subscription AI Virtual Office** built for creating, verifying, rendering, and managing **long-form (15–30 min) YouTube tech courses** in **English, Telugu, and Tenglish**.

## The 5 Virtual Employees

| Employee | Role | Responsibilities |
| :--- | :--- | :--- |
| **Priya** (`strategist`) | Content Strategist & Architect | Suggests trending topics, builds 15–30m modular syllabi, designs scene-by-scene storyboards |
| **Arjun** (`tutor`) | Tech Tutor & Code Verifier | Runs every code snippet inside an isolated sandbox, auto-repairs bugs, generates Audio-First narration & beats |
| **Karthik** (`cameraman`) | Virtual Cameraman | Captures 1920×1080 IDE walkthroughs, terminal output panes, architecture node diagrams, and synced subtitles |
| **Maya** (`editor`) | Video Editor & Designer | Audio-first FFmpeg rendering, scene caching, copyright-free ambient lo-fi mix, 9:16 Shorts extractor, 1280×720 thumbnail |
| **Vikram** (`channel_manager`) | Channel Manager & Analyst | YouTube Data API v3 OAuth resumable uploads, chapters, export bundle packaging, and analytics audit |

## Quick Start

### 1. Start the Virtual Office Dashboard
```bash
chmod +x scripts/setup_local.sh scripts/run_office.sh
./scripts/run_office.sh
```
Open `http://127.0.0.1:8765` in your browser!

*(Works immediately even before installing Ollama using the built-in Offline Curriculum Engine for testing & previews.)*

### 2. Enable Full Local AI Generation (Ollama — Free & Unlimited)
```bash
./scripts/setup_local.sh
```
This installs `ollama` via Homebrew and pulls `qwen2.5:7b` + `qwen2.5-coder:7b` (tuned for 16 GB Apple Silicon Macs).

### 3. CLI Usage
```bash
PYTHONPATH=src python3 -m virtual_office.cli status
PYTHONPATH=src python3 -m virtual_office.cli create "Python Decorators & Closures" --language tenglish --modules 5 --compact --export
```

### 4. Connect Your YouTube Channel (Optional for Direct Upload)
1. In Google Cloud Console, enable **YouTube Data API v3** and **YouTube Analytics API**.
2. Create an **OAuth 2.0 Client ID** (Desktop or Web app with redirect URI `http://127.0.0.1:8765/api/youtube/oauth/callback`).
3. Save the downloaded file as `./client_secret.json` in the project root.
4. Click **Connect YouTube Channel** inside the Virtual Office Dashboard Settings.
   - *Note:* Google Cloud OAuth apps in Testing (unverified) mode lock API uploads to **Private** until verified — ideal for reviewing before making courses Public.

## Running Tests
```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```
