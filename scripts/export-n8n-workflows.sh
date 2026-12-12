#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
container="${N8N_CONTAINER:-abbot-n8n-1}"
out_dir="$repo_root/n8n/workflows"
mode="write"

if [[ "${1:-}" == "--check" ]]; then
  mode="check"
elif [[ -n "${1:-}" ]]; then
  echo "Usage: $0 [--check]" >&2
  exit 2
fi

if ! docker ps --format '{{.Names}}' 2>/dev/null | grep -qx "$container"; then
  echo "Error: container '$container' is not running." >&2
  exit 1
fi

tmp_raw="$(mktemp -d)"
tmp_norm="$(mktemp -d)"
cleanup() {
  rm -rf "$tmp_raw" "$tmp_norm"
  docker exec "$container" rm -rf /tmp/abbot_n8n_export >/dev/null 2>&1 || true
}
trap cleanup EXIT

docker exec "$container" sh -c 'rm -rf /tmp/abbot_n8n_export && mkdir -p /tmp/abbot_n8n_export && n8n export:workflow --all --separate --output=/tmp/abbot_n8n_export >/dev/null'
docker cp "$container:/tmp/abbot_n8n_export/." "$tmp_raw/"

python3 - "$tmp_raw" "$tmp_norm" <<'PY'
import json
import re
import sys
from pathlib import Path

raw_dir = Path(sys.argv[1])
norm_dir = Path(sys.argv[2])

KEEP_KEYS = (
    "id",
    "name",
    "description",
    "active",
    "isArchived",
    "tags",
    "settings",
    "nodes",
    "connections",
)

for src in sorted(raw_dir.glob("*.json")):
    wf = json.loads(src.read_text(encoding="utf-8"))
    if wf.get("isArchived"):
        continue
    cleaned = {k: wf[k] for k in KEEP_KEYS if k in wf}
    if "nodes" in cleaned and isinstance(cleaned["nodes"], list):
        cleaned["nodes"] = sorted(
            cleaned["nodes"],
            key=lambda n: (str(n.get("name", "")), str(n.get("id", ""))),
        )
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", str(wf.get("name", src.stem))).strip("_") or src.stem
    dst = norm_dir / f"{safe_name}.json"
    dst.write_text(json.dumps(cleaned, indent=2, sort_keys=True) + "\n", encoding="utf-8")
PY

if [[ "$mode" == "check" ]]; then
  if [[ ! -d "$out_dir" ]] || ! diff -ruN "$out_dir" "$tmp_norm" >/dev/null 2>&1; then
    echo "n8n workflow snapshots in n8n/workflows/ are out of date with '$container'." >&2
    diff -ru "$out_dir" "$tmp_norm" || true
    echo "Run ./scripts/export-n8n-workflows.sh and stage the updated files." >&2
    exit 1
  fi
  exit 0
fi

mkdir -p "$out_dir"
shopt -s nullglob
old_files=("$out_dir"/*.json)
if ((${#old_files[@]} > 0)); then
  rm -f "${old_files[@]}"
fi
new_files=("$tmp_norm"/*.json)
if ((${#new_files[@]} > 0)); then
  cp "${new_files[@]}" "$out_dir"/
fi
exported=("$out_dir"/*.json)
echo "Exported ${#exported[@]} normalized workflows to n8n/workflows/"
