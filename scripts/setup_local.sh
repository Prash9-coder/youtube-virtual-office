#!/usr/bin/env bash
set -euo pipefail

echo "=== Virtual AI YouTube Office: Local Setup (macOS Apple Silicon) ==="

if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "Installing FFmpeg via Homebrew..."
  brew install ffmpeg
else
  echo "OK: FFmpeg found ($(ffmpeg -version | head -n 1))"
fi

if ! command -v ollama >/dev/null 2>&1; then
  echo "Ollama not found. Installing Ollama via Homebrew..."
  brew install ollama
else
  echo "OK: Ollama found ($(ollama --version))"
fi

echo ""
echo "Starting Ollama background service and pulling 16GB-Mac-friendly coding models..."
if ! curl -s http://localhost:11434/api/tags >/dev/null 2>&1; then
  ollama serve >/tmp/ollama_serve.log 2>&1 &
  sleep 3
fi

ollama pull qwen2.5:7b
ollama pull qwen2.5-coder:7b

if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env from .env.example"
fi

echo ""
echo "Setup complete! Start the Virtual Office dashboard with:"
echo "  ./scripts/run_office.sh"
