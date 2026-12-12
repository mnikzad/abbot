#!/usr/bin/env bash
# Interactive LinkedIn login helper for the toolkit container's Chromium profile.
# Auto-selects the browser driver installed inside abbot-toolkit-1 (Playwright
# preferred, agent-browser fallback), prompts locally for credentials (never
# stored on disk), and persists the authenticated session to /profiles/default.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONTAINER="${TOOLKIT_CONTAINER:-abbot-toolkit-1}"
PROFILE_DIR="${TOOLKIT_PROFILE_DIR:-/profiles/default}"
CHROMIUM_BIN="${TOOLKIT_CHROMIUM_BIN:-/usr/bin/chromium}"
CHECK_URL="https://www.linkedin.com/profile/"
LOGIN_URL="https://www.linkedin.com/login"
MAX_WAIT_SECONDS="${LINKEDIN_2FA_TIMEOUT:-120}"
DRIVER="${LINKEDIN_LOGIN_DRIVER:-auto}"
FRESH=false

usage() {
  cat <<EOF
Usage: $0 [--fresh] [--driver auto|playwright|agent-browser]
  --fresh                Clear existing profile directory before logging in
  --driver <name>        Driver inside '$CONTAINER': auto (default), playwright, or agent-browser
EOF
}

while (( $# > 0 )); do
  case "$1" in
    --fresh)
      FRESH=true
      shift
      ;;
    --driver)
      [[ $# -ge 2 ]] || { echo "Error: --driver requires a value." >&2; exit 1; }
      DRIVER="$2"
      shift 2
      ;;
    --driver=*)
      DRIVER="${1#*=}"
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

has_playwright() {
  docker exec "$CONTAINER" python3 -c "import playwright" >/dev/null 2>&1
}

has_agent_browser() {
  docker exec "$CONTAINER" sh -c 'command -v agent-browser >/dev/null 2>&1'
}

resolve_driver() {
  case "$DRIVER" in
    auto)
      if has_playwright; then
        DRIVER="playwright"
      elif has_agent_browser; then
        DRIVER="agent-browser"
      else
        echo "Error: neither playwright nor agent-browser is available in '$CONTAINER'." >&2
        exit 1
      fi
      ;;
    playwright)
      has_playwright || { echo "Error: playwright is not installed in '$CONTAINER'." >&2; exit 1; }
      ;;
    agent-browser|agent_browser)
      DRIVER="agent-browser"
      has_agent_browser || { echo "Error: agent-browser is not installed in '$CONTAINER'." >&2; exit 1; }
      ;;
    *)
      echo "Error: unsupported driver '$DRIVER' (expected auto, playwright, or agent-browser)." >&2
      exit 1
      ;;
  esac
}

run_driver() {
  local mode="$1"
  if [[ "$DRIVER" == "playwright" ]]; then
    docker exec -i "$CONTAINER" python3 \
      -c "$(<"$SCRIPT_DIR/drivers/playwright_login.py")" \
      "$mode" "$PROFILE_DIR" "$CHROMIUM_BIN" "$CHECK_URL" "$LOGIN_URL" "$MAX_WAIT_SECONDS"
  else
    docker exec -i "$CONTAINER" bash \
      -c "$(<"$SCRIPT_DIR/drivers/agent_browser_login.sh")" _ \
      "$mode" "$PROFILE_DIR" "$CHROMIUM_BIN" "$CHECK_URL" "$LOGIN_URL" "$MAX_WAIT_SECONDS"
  fi
}

cleanup() {
  if [[ "$DRIVER" == "agent-browser" ]]; then
    docker exec "$CONTAINER" agent-browser --profile "$PROFILE_DIR" close >/dev/null 2>&1 || true
  fi
}

if ! docker inspect -f '{{.State.Running}}' "$CONTAINER" 2>/dev/null | grep -q '^true$'; then
  echo "Error: container '$CONTAINER' is not running. Start it with: docker compose up -d toolkit" >&2
  exit 1
fi

resolve_driver
trap cleanup EXIT

echo "Preparing browser profile '$PROFILE_DIR' in '$CONTAINER' (driver: $DRIVER)..."
# Release an idle agent-browser daemon if one is holding the profile.
docker exec "$CONTAINER" agent-browser --profile "$PROFILE_DIR" close >/dev/null 2>&1 || true

# Refuse to clobber a profile actively held open by the running toolkit service.
if docker exec "$CONTAINER" pgrep -f "user-data-dir=${PROFILE_DIR}" >/dev/null 2>&1; then
  echo "Error: Chromium is currently using '$PROFILE_DIR' inside '$CONTAINER' (held by the running toolkit server)." >&2
  echo "Restart toolkit to release the profile lock, then re-run this script:" >&2
  echo "  docker compose restart toolkit" >&2
  exit 1
fi

if [[ "$FRESH" == true ]]; then
  echo "Clearing profile '$PROFILE_DIR'..."
  docker exec "$CONTAINER" bash -c 'rm -rf "$1"/* "$1"/.[!.]* "$1"/..?* 2>/dev/null || true' _ "$PROFILE_DIR"
else
  docker exec "$CONTAINER" rm -f \
    "$PROFILE_DIR/SingletonLock" \
    "$PROFILE_DIR/SingletonSocket" \
    "$PROFILE_DIR/SingletonCookie"
fi

set +e
run_driver check </dev/null
check_status=$?
set -e

if [[ "$check_status" -eq 0 ]]; then
  exit 0
elif [[ "$check_status" -ne 10 ]]; then
  exit "$check_status"
fi

read -r -p "LinkedIn email or phone: " EMAIL
read -r -s -p "LinkedIn password: " PASSWORD
echo

if [[ -z "$EMAIL" || -z "$PASSWORD" ]]; then
  echo "Error: email and password are required." >&2
  exit 1
fi

echo "Submitting credentials..."
printf '%s\n%s\n' "$EMAIL" "$PASSWORD" | run_driver login
unset PASSWORD
