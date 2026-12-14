#!/usr/bin/env bash
set -euo pipefail

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
work=${1:?Supply a new build directory}
mkdir -- "$work"
work=$(cd -- "$work" && pwd)
cache="$HOME/.cache/orbit-build-inputs"
source_inputs="$work/source-inputs"
upstream=orbit-store-1.9.7
archive="$cache/$upstream-source-bundle.zip"
patched_source="$source_inputs/$upstream-source.tar.gz"
pacbrew="$cache/ps5-payload-dev-v0.40.2.tar.gz"
archive_sha=1e837ce8c8dff2d0b72f9642a7685da089cb87e560c8f39cfec15f39812ca5d0
pacbrew_sha=a85f65de418a8e6a898c6c3e3c870d50fff7618a200e4dd59ea9692af6ecec4d
patch="$root/patches/phase-1-2.patch"
source_patch="$root/patches/configurable-catalogue.patch"
personal_catalogue_patch="$root/patches/personal-catalogue.patch"
version_patch="$root/patches/catalogue-build-version.patch"
services_patch="$root/patches/services.patch"
installer_patch="$root/patches/installer.patch"
catalogue_overlay="$root/catalogue/refresh.json"

fetch() {
  local url=$1 path=$2 digest=$3
  if [[ ! -f "$path" ]]; then
    curl --fail --location --retry 3 --connect-timeout 20 --output "$path.part" "$url"
    printf '%s  %s\n' "$digest" "$path.part" | sha256sum --check
    mv -- "$path.part" "$path"
  fi
  printf '%s  %s\n' "$digest" "$path" | sha256sum --check
}

echo '::group::Check and prepare the source bundle'
mkdir -p "$cache" "$source_inputs"
fetch "https://github.com/saawant12/orbit-store-ps5/releases/download/v1.9.7/$upstream-source-bundle.zip" "$archive" "$archive_sha"
unzip -q "$archive" -d "$source_inputs"
(cd "$source_inputs" && sha256sum --check --quiet SOURCE-SHA256SUMS)
tar -xzf "$patched_source" -C "$work"
cd "$work/$upstream"
bash "$root/ci/prepare-source.sh"
PYTHONPATH=tools python3 -B "$root/ci/apply-catalogue.py" "$catalogue_overlay"
tar --exclude="$upstream/build" -czf "$patched_source" -C "$work" "$upstream"
revision=${GITHUB_SHA:-$(git -C "$root" rev-parse HEAD)}
python3 - "$source_inputs/SOURCES.json" "$revision" "$archive_sha" "$patch" "$catalogue_overlay" "$version_patch" "$source_patch" "$personal_catalogue_patch" "$services_patch" "$installer_patch" "$root/patches/usb-auto.patch" "$root/patches/catalogue-capacity.patch" <<'PY'
import hashlib
import json
from pathlib import Path
import sys

manifest_path = Path(sys.argv[1])
manifest = json.loads(manifest_path.read_text())
manifest["upstreamSourceCommit"] = manifest["sourceCommit"]
manifest["sourceCommit"] = sys.argv[2]
manifest["upstreamSourceBundleSha256"] = sys.argv[3]
manifest["phasePatchSha256"] = hashlib.sha256(Path(sys.argv[4]).read_bytes()).hexdigest()
manifest["catalogueOverlaySha256"] = hashlib.sha256(Path(sys.argv[5]).read_bytes()).hexdigest()
manifest["buildVersionPatchSha256"] = hashlib.sha256(Path(sys.argv[6]).read_bytes()).hexdigest()
manifest["catalogueSourcePatchSha256"] = hashlib.sha256(Path(sys.argv[7]).read_bytes()).hexdigest()
manifest["personalCataloguePatchSha256"] = hashlib.sha256(Path(sys.argv[8]).read_bytes()).hexdigest()
manifest["servicesPatchSha256"] = hashlib.sha256(Path(sys.argv[9]).read_bytes()).hexdigest()
manifest["installerPatchSha256"] = hashlib.sha256(Path(sys.argv[10]).read_bytes()).hexdigest()
manifest["usbAutoPatchSha256"] = hashlib.sha256(Path(sys.argv[11]).read_bytes()).hexdigest()
manifest["catalogueCapacityPatchSha256"] = hashlib.sha256(Path(sys.argv[12]).read_bytes()).hexdigest()
manifest["installerTransportSource"] = "PS5UPLOAD-NOTICE.md"
manifest["upstreamVersion"] = manifest["version"]
manifest["version"] = json.loads(Path("package.json").read_text())["version"]
content_version = json.loads(Path("app/sce_sys/param.json").read_text())["contentVersion"]
manifest["tvAppVersion"] = ".".join(str(int(part)) for part in content_version.split("."))
manifest["catalogueRevision"] = json.loads(Path("catalog/revision.json").read_text())["revision"]
manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
PY
(
  cd "$source_inputs"
  find . -type f ! -name SOURCE-SHA256SUMS -print0 |
    sort -z | xargs -0 sha256sum > SOURCE-SHA256SUMS
  sha256sum --check --quiet SOURCE-SHA256SUMS
)
mkdir -p .deps
cp -R "$source_inputs/build-inputs/cjson" .deps/
cp "$source_inputs/build-inputs/cacert.pem" "$source_inputs/7z2603-src.7z" \
   "$source_inputs/unrarsrc-7.2.7.tar.gz" "$source_inputs/sqlite-amalgamation-3540100.zip" .deps/
mkdir -p app/.deps/ps5-opengl app/.deps/pacbrew
cp "$source_inputs/ps5-opengl-sdk-1.0.0.tar.gz" app/.deps/ps5-opengl/
echo '::endgroup::'

echo '::group::Check the browser, backend and catalogue'
python3 -m venv .venv
.venv/bin/python -B tools/bootstrap.py
npm ci --no-audit --no-fund
npm test
make test-download-format HOST_CC=gcc
gcc -std=c11 -D_FILE_OFFSET_BITS=64 -O2 -Wall -Wextra -Werror -Ibackend backend/{loopback,listen_guard,http_range}.c tests/installer_loopback_selftest.c -pthread -o "$work/reader-test"
timeout 30 "$work/reader-test"
python3 -B "$root/ci/test-reader.py"
npm run build
echo '::endgroup::'

echo '::group::Build the PS5 service'
docker build -f tools/Dockerfile.sdk -t orbit-sdk:0.43 .
docker build -t orbit-build:0.1 .
docker run --rm -v "$PWD:/work" orbit-build:0.1 -j3 payload
docker run --rm --network none -v "$PWD:/work" -v "$root/ci:/ci:ro" --entrypoint bash orbit-build:0.1 \
  -c 'set -e; make -j3 build/orbit-test; export PYTHONPATH=tools; python3 -B /ci/test-catalogue-source.py; python3 -B /ci/test-installation.py'
echo '::endgroup::'

echo '::group::Test the native app'
docker build -t orbit-app-build:0.1 app
# The release archive carries the catalogue in its sealed format. The host
# smoke test also needs a plain local fixture from that exact snapshot.
PYTHONPATH=tools python3 -B -c 'from catalog import read, save; save("catalog.json", read("catalog.json"))'
docker run --rm -v "$PWD:/work" -w /work/app -e BUILD_JOBS=3 orbit-app-build:0.1 make test
rm -- catalog/catalog.json
echo '::endgroup::'

echo '::group::Build and verify the TV package'
fetch 'https://github.com/ps5-payload-dev/pacbrew-repo/releases/download/v0.40.2/ps5-payload-dev.tar.gz' "$pacbrew" "$pacbrew_sha"
cp "$pacbrew" app/.deps/pacbrew/
docker run --rm -v "$PWD:/work" -w /work/app -e BUILD_JOBS=3 orbit-app-build:0.1 make ffpkg
docker run --rm --network none -v "$PWD:/work" -w /work/app \
  -e "ORBIT_SOURCE_COMMIT=$revision" orbit-app-build:0.1 bash tools/verify-package.sh
echo '::endgroup::'

output="$work/output"
mkdir -- "$output"
cp build/orbit_store.elf app/dist/PPSA99177.ffpkg app/dist/PPSA99177.zip \
   app/build/package-verification.json "$output/"
cp catalog/catalog.enc "$output/catalogue-v8.enc"
bash "$root/ci/package-exfat.sh" app/dist "$output"
(cd "$source_inputs" && zip -q -r -0 "$output/$upstream-custom-source-bundle.zip" .)
(
  cd "$output"
  sha256sum orbit_store.elf PPSA99177.ffpkg PPSA99177.zip PPSA99177.exfat package-verification.json catalogue-v8.enc \
    "$upstream-custom-source-bundle.zip" > SHA256SUMS
  sha256sum --check SHA256SUMS
)
