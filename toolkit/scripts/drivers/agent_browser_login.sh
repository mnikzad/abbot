#!/usr/bin/env bash
# Runs inside the toolkit container as the agent-browser login driver.
# Usage: <check|login> <profile_dir> <chromium_bin> <check_url> <login_url> <max_wait_seconds>
# In 'login' mode, reads EMAIL then PASSWORD on stdin and saves form refs/submission.

set -euo pipefail

MODE="$1"
PROFILE_DIR="$2"
CHROMIUM_BIN="$3"
CHECK_URL="$4"
LOGIN_URL="$5"
MAX_WAIT_SECONDS="$6"

is_authenticated_url() {
  local url="$1"
  [[ -n "$url" && "$url" != *"/login"* && "$url" != *"/uas/login"* && "$url" != *"/authwall"* && "$url" != *"/checkpoint"* && "$url" != *"/challenge"* ]]
}

ab() {
  agent-browser --profile "$PROFILE_DIR" --executable-path "$CHROMIUM_BIN" "$@"
}

if [[ "$MODE" == "check" ]]; then
  echo "Checking current LinkedIn session..."
  ab open "$CHECK_URL" >/dev/null
  ab wait --load domcontentloaded >/dev/null
  sleep 3

  current_url="$(ab get url | tail -n 1 | tr -d '\r')"
  if is_authenticated_url "$current_url"; then
    echo "Profile is already authenticated (current URL: $current_url)."
    echo "Run with --fresh if you want to clear the profile and sign in again."
    ab close >/dev/null 2>&1 || true
    exit 0
  fi

  echo "Not logged in (redirected to: $current_url). Opening $LOGIN_URL..."
  ab open "$LOGIN_URL" >/dev/null
  ab wait --load domcontentloaded >/dev/null

  for _ in 1 2 3 4 5; do
    sleep 2
    current_url="$(ab get url | tail -n 1 | tr -d '\r')"
    if is_authenticated_url "$current_url"; then
      echo "Profile is already authenticated (current URL: $current_url)."
      ab close >/dev/null 2>&1 || true
      exit 0
    fi

    snapshot="$(ab snapshot -i)"
    email_ref="$(printf '%s\n' "$snapshot" | sed -n 's/.*textbox "Email or phone".*\[ref=\(e[0-9]*\)\].*/\1/p' | head -n 1)"
    pass_ref="$(printf '%s\n' "$snapshot" | sed -n 's/.*textbox "Password".*\[ref=\(e[0-9]*\)\].*/\1/p' | head -n 1)"
    if [[ -n "$email_ref" && -n "$pass_ref" ]]; then
      exit 10
    fi
  done

  echo "Error: could not locate Email or Password fields on $current_url." >&2
  printf '%s\n' "${snapshot:-}" >&2
  ab close >/dev/null 2>&1 || true
  exit 1
fi

if [[ "$MODE" == "login" ]]; then
  IFS= read -r email_val
  IFS= read -r pass_val
  trap 'ab close >/dev/null 2>&1 || true' EXIT

  snapshot="$(ab snapshot -i)"
  email_ref="$(printf '%s\n' "$snapshot" | sed -n 's/.*textbox "Email or phone".*\[ref=\(e[0-9]*\)\].*/\1/p' | head -n 1)"
  pass_ref="$(printf '%s\n' "$snapshot" | sed -n 's/.*textbox "Password".*\[ref=\(e[0-9]*\)\].*/\1/p' | head -n 1)"
  if [[ -z "$email_ref" || -z "$pass_ref" ]]; then
    echo "Error: could not locate Email or Password fields." >&2
    printf '%s\n' "$snapshot" >&2
    exit 1
  fi

  ab fill "@$email_ref" "$email_val" >/dev/null
  ab fill "@$pass_ref" "$pass_val" >/dev/null
  ab press Enter >/dev/null

  echo "Waiting for login / 2FA approval (up to ${MAX_WAIT_SECONDS}s)..."
  elapsed=0
  notified=false
  current_url=""
  while (( elapsed < MAX_WAIT_SECONDS )); do
    sleep 3
    elapsed=$((elapsed + 3))
    current_url="$(ab get url | tail -n 1 | tr -d '\r')"

    if is_authenticated_url "$current_url"; then
      echo
      echo "LinkedIn login succeeded! (URL: $current_url)"
      echo "Profile saved to '$PROFILE_DIR' in container."
      exit 0
    fi

    if [[ "$notified" == false ]]; then
      echo -n "If LinkedIn sent a notification to your phone/app, approve it now"
      notified=true
    fi
    echo -n "."
  done

  echo
  echo "Error: login did not complete within ${MAX_WAIT_SECONDS}s (current URL: $current_url)." >&2
  ab snapshot -i >&2 || true
  exit 1
fi

echo "Unknown mode: $MODE" >&2
exit 1
