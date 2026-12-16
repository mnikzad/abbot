#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
scratch_dir="$repo_root/.scratch"
days=7
dry_run=0

while (($# > 0)); do
  case "$1" in
    --days)
      days="${2:?Usage: $0 [--days N] [--dry-run]}"
      shift 2
      ;;
    --dry-run|-n)
      dry_run=1
      shift
      ;;
    -h|--help)
      echo "Usage: $0 [--days N] [--dry-run]"
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      exit 2
      ;;
  esac
done

if [[ ! -d "$scratch_dir" ]]; then
  echo "No .scratch directory found."
  exit 0
fi

matches=()
while IFS= read -r -d '' file; do
  matches+=("$file")
done < <(find "$scratch_dir" -path "$scratch_dir/examples" -prune -o -type f -mtime +"$days" -print0)

if ((${#matches[@]} == 0)); then
  echo "No .scratch files older than $days days (excluding examples/)."
  exit 0
fi

if ((dry_run)); then
  printf 'Would remove %d file(s) from .scratch (older than %s days):\n' "${#matches[@]}" "$days"
  printf '  %s\n' "${matches[@]}"
  exit 0
fi

rm -f -- "${matches[@]}"
find "$scratch_dir" -mindepth 1 -path "$scratch_dir/examples" -prune -o -type d -empty -delete
printf 'Removed %d file(s) from .scratch (older than %s days).\n' "${#matches[@]}" "$days"
