#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 3 || $# -gt 4 ]]; then
  echo 'Usage: bash ci/make-catalogue.sh SOURCE-BUNDLE.zip OVERLAY.json OUTPUT.enc [REVISION]' >&2
  exit 2
fi

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
bundle=$(realpath -- "$1")
overlay=$(realpath -- "$2")
output=$(realpath -m -- "$3")
if [[ "$output" == "$bundle" || "$output" == "$overlay" ]]; then
  echo 'Choose a feed output path distinct from the input files.' >&2
  exit 2
fi

printf '%s  %s\n' 1e837ce8c8dff2d0b72f9642a7685da089cb87e560c8f39cfec15f39812ca5d0 "$bundle" |
  sha256sum --check
work=$(mktemp -d)
temporary=
trap 'rm -rf -- "$work"; if [[ -n "$temporary" ]]; then rm -f -- "$temporary"; fi' EXIT
unzip -p "$bundle" orbit-store-1.9.7-source.tar.gz | tar -xz -C "$work"
cd "$work/orbit-store-1.9.7"
args=("$overlay")
if [[ $# -eq 4 ]]; then args+=(--revision "$4"); fi
PYTHONPATH=tools python3 -B "$root/ci/apply-catalogue.py" "${args[@]}"
python3 -B tools/catalog.py check
directory=$(dirname -- "$output")
mkdir -p -- "$directory"
temporary=$(mktemp "$directory/.catalogue.XXXXXX")
install -m 0644 catalog/catalog.enc "$temporary"
mv -f -- "$temporary" "$output"
temporary=
sha256sum "$output"
