#!/bin/bash
# Double-click launcher for Primary Birthdays on macOS.
# Sets up a local virtual environment, checks .env, runs the report, and opens it.

set -u

PLACEHOLDER_EMAIL="your@email.com"
PLACEHOLDER_PASSWORD="your-church-account-password"
PLACEHOLDER_UNIT="123456"

pause_before_close() {
  echo
  echo "Press any key to close this window."
  # Works when double-clicked (Terminal) and when a test pipes a key.
  if [ -t 0 ]; then
    read -r -n 1 -s _ || true
  else
    read -r -n 1 _ || true
  fi
  echo
}

fail() {
  echo
  printf '%s\n' "$@"
  pause_before_close
  exit 1
}

trim() {
  local value="$1"
  value="${value#"${value%%[![:space:]]*}"}"
  value="${value%"${value##*[![:space:]]}"}"
  printf '%s' "$value"
}

env_get() {
  local key="$1"
  local line value
  [ -f .env ] || return 0
  line="$(grep -E "^[[:space:]]*${key}[[:space:]]*=" .env | tail -n 1 || true)"
  [ -n "$line" ] || return 0
  value="${line#*=}"
  value="${value%$'\r'}"
  value="$(trim "$value")"
  case "$value" in
    \"*\")
      value="${value#\"}"
      value="${value%\"}"
      ;;
    \'*\')
      value="${value#\'}"
      value="${value%\'}"
      ;;
  esac
  printf '%s' "$value"
}

python_is_usable() {
  local candidate="$1"
  [ -n "$candidate" ] || return 1
  "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 9) else 1)' >/dev/null 2>&1
}

find_python() {
  local name resolved
  for name in \
    python3 \
    python \
    /usr/bin/python3 \
    /usr/local/bin/python3 \
    /opt/homebrew/bin/python3 \
    /Library/Frameworks/Python.framework/Versions/Current/bin/python3 \
    /Library/Frameworks/Python.framework/Versions/3.13/bin/python3 \
    /Library/Frameworks/Python.framework/Versions/3.12/bin/python3 \
    /Library/Frameworks/Python.framework/Versions/3.11/bin/python3 \
    /Library/Frameworks/Python.framework/Versions/3.10/bin/python3 \
    /Library/Frameworks/Python.framework/Versions/3.9/bin/python3
  do
    resolved=""
    if [ -x "$name" ]; then
      resolved="$name"
    elif command -v "$name" >/dev/null 2>&1; then
      resolved="$(command -v "$name")"
    fi
    if python_is_usable "$resolved"; then
      printf '%s' "$resolved"
      return 0
    fi
  done
  return 1
}

chrome_found() {
  local chrome_bin
  chrome_bin="$(env_get CHROME_BIN)"
  if [ -z "$chrome_bin" ]; then
    chrome_bin="${CHROME_BIN:-}"
  fi
  if [ -n "$chrome_bin" ] && [ -f "$chrome_bin" ]; then
    return 0
  fi
  if [ -f "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" ]; then
    return 0
  fi
  if [ -n "${HOME:-}" ] && [ -f "$HOME/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" ]; then
    return 0
  fi
  # Lets this macOS launcher be exercised with bash on Linux during tests.
  local candidate
  for candidate in google-chrome google-chrome-stable chromium chromium-browser chrome; do
    if command -v "$candidate" >/dev/null 2>&1; then
      return 0
    fi
  done
  return 1
}

env_needs_setup() {
  local username password unit
  [ -f .env ] || return 0
  username="$(env_get LCR_USERNAME)"
  password="$(env_get LCR_PASSWORD)"
  unit="$(env_get LCR_UNIT)"
  if [ -z "$username" ] || [ -z "$password" ] || [ -z "$unit" ]; then
    return 0
  fi
  if [ "$username" = "$PLACEHOLDER_EMAIL" ] \
    || [ "$password" = "$PLACEHOLDER_PASSWORD" ] \
    || [ "$unit" = "$PLACEHOLDER_UNIT" ]; then
    return 0
  fi
  if grep -F -q "$PLACEHOLDER_EMAIL" .env \
    || grep -F -q "$PLACEHOLDER_PASSWORD" .env \
    || grep -E -q "^[[:space:]]*LCR_UNIT[[:space:]]*=[[:space:]]*${PLACEHOLDER_UNIT}[[:space:]]*$" .env; then
    return 0
  fi
  return 1
}

tell_leader_to_fill_env() {
  fail \
    "Primary Birthdays needs your Church Account details before it can make the report." \
    "" \
    "A settings file named .env is in this same folder." \
    "Open .env in a text editor (TextEdit is fine) and fill in:" \
    "" \
    "  1. LCR_USERNAME  — your Church Account email (replace your@email.com)" \
    "  2. LCR_PASSWORD  — your Church Account password (replace your-church-account-password)" \
    "  3. LCR_UNIT      — your ward unit number (replace 123456)" \
    "" \
    "Your ward unit number is the number in parentheses next to your ward name" \
    "on the LCR home page." \
    "" \
    "Save .env, then double-click Run Primary Birthdays again." \
    "" \
    "These details stay on this computer. They are used only to sign in to LCR."
}

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)" || {
  echo "Could not open the Primary Birthdays folder."
  pause_before_close
  exit 1
}
cd "$SCRIPT_DIR" || {
  echo "Could not open the Primary Birthdays folder."
  pause_before_close
  exit 1
}

echo "Primary Birthdays"
echo

PYTHON="$(find_python)" || fail \
  "Python was not found on this computer." \
  "" \
  "Install Python 3.9 or newer from https://www.python.org/downloads/" \
  "Then double-click Run Primary Birthdays again."

VENV_PY="$SCRIPT_DIR/.venv/bin/python"

if [ ! -x "$VENV_PY" ]; then
  echo "Setting up Primary Birthdays for the first time."
  echo "This can take a few minutes. Please leave this window open."
  echo
  if ! "$PYTHON" -m venv "$SCRIPT_DIR/.venv"; then
    fail \
      "Primary Birthdays could not create its private Python folder." \
      "Check that Python 3.9 or newer is installed, then try again."
  fi
fi

if [ ! -x "$VENV_PY" ]; then
  fail \
    "Primary Birthdays could not create its private Python folder." \
    "Check that Python 3.9 or newer is installed, then try again."
fi

if ! "$VENV_PY" -c "import lcr, dotenv, jinja2" >/dev/null 2>&1; then
  echo "Installing the programs Primary Birthdays needs..."
  echo
  if [ ! -f "$SCRIPT_DIR/requirements.txt" ]; then
    fail "The file requirements.txt is missing from this folder."
  fi
  if ! "$VENV_PY" -m pip install -r "$SCRIPT_DIR/requirements.txt"; then
    fail \
      "Primary Birthdays could not install the programs it needs." \
      "Check your internet connection, then double-click Run Primary Birthdays again."
  fi
  echo
fi

if [ ! -f .env ]; then
  if [ ! -f .env.example ]; then
    fail "The sample settings file .env.example is missing from this folder."
  fi
  cp .env.example .env
fi

if env_needs_setup; then
  tell_leader_to_fill_env
fi

if ! chrome_found; then
  fail \
    "Google Chrome was not found on this computer." \
    "" \
    "Primary Birthdays uses Chrome to sign in to LCR." \
    "Install Chrome from https://www.google.com/chrome/" \
    "Then double-click Run Primary Birthdays again."
fi

echo "Creating the birthday report. A Chrome window may open so you can sign in."
echo

if ! "$VENV_PY" "$SCRIPT_DIR/main.py"; then
  fail \
    "The birthday report could not be created." \
    "Read the messages above, fix the problem if you can, then try again."
fi

HTML_PATH="$SCRIPT_DIR/output/primary-birthdays.html"
if [ ! -f "$HTML_PATH" ]; then
  fail \
    "The report finished, but the file output/primary-birthdays.html was not found."
fi

if ! open "$HTML_PATH"; then
  fail \
    "The report was saved, but it could not be opened automatically." \
    "Open this file yourself:" \
    "$HTML_PATH"
fi

echo
echo "The birthday report is open in your browser."
exit 0
