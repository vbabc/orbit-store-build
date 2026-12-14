#!/usr/bin/env bash
# Run from the clean, verified Orbit 1.9.7 source directory.
set -euo pipefail
patches=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../patches" && pwd)
for name in phase-1-2 configurable-catalogue personal-catalogue catalogue-build-version; do
  git apply --check "$patches/$name.patch"
  git apply "$patches/$name.patch"
done
installer=$(sha256sum backend/packages.c backend/package_platform.c)
git apply --check "$patches/services.patch"
git apply "$patches/services.patch"
printf '%s\n' "$installer" | sha256sum --check
# The installer is intentionally a separate patch after the 1.9.12 guard.
git apply --check "$patches/installer.patch"
git apply "$patches/installer.patch"
installer=$(sha256sum backend/{packages,package_platform,loopback,listen_guard,http_range}.c)
git apply --check "$patches/usb-auto.patch"
git apply "$patches/usb-auto.patch"
git apply --check "$patches/catalogue-capacity.patch"
git apply "$patches/catalogue-capacity.patch"
printf '%s\n' "$installer" | sha256sum --check
