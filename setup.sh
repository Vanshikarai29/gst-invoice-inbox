#!/usr/bin/env sh
# One command: environment, packages, sample data, then start the app.
set -eu
cd "$(dirname "$0")"

command -v python3 >/dev/null 2>&1 || { echo "Python 3.12 or newer is required: https://www.python.org/downloads/"; exit 1; }
python3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)" || { echo "Python 3.12 or newer is required."; exit 1; }
command -v tesseract >/dev/null 2>&1 || echo "Warning: Tesseract is not installed, so photos and scans will fail. Linux: sudo apt-get install tesseract-ocr. macOS: brew install tesseract."

if [ ! -x .venv/bin/python ]; then
  echo "Creating the environment (this can take a minute; please wait)..."
  rm -rf .venv
  python3 -m venv .venv
fi
echo "Installing packages (the first run takes a minute)..."
.venv/bin/python -m pip install --quiet -r requirements.txt

if [ ! -f .env ]; then
  cp .env.example .env
  printf "Paste your Gemini API key, or press Enter to skip (sample data works without it): "
  read -r key
  if [ -n "$key" ]; then
    sed -i.bak "s|^GEMINI_API_KEY=.*|GEMINI_API_KEY=$key|" .env
    rm -f .env.bak
  fi
fi

.venv/bin/python -m tools.seed "$@"
echo "Starting at http://127.0.0.1:8000 (press Ctrl+C to stop)"
exec .venv/bin/python -m uvicorn app.main:app --env-file .env
