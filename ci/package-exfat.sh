#!/usr/bin/env bash
# Build only a regular file on a fresh hosted runner, never a block device.
set -euo pipefail
dist=$(realpath "$1")
dest=$(realpath "$2")
title=PPSA99177
src="$dist/$title"
out="$dest/$title.exfat"
test -f "$src/eboot.bin" && test -f "$src/sce_sys/param.json" || exit 1
test -f "$src/orbit/orbit_store.elf"
test -f "$dist/$title.zip"
test ! -e "$out" && test ! -L "$out" || exit 1
work=$(mktemp -d "$dest/.image.XXXXXXXX")
img="$work/app.exfat"
mnt="$work/volume"
mkdir "$mnt"
cleanup() {
  if mountpoint -q "$mnt"; then sudo umount "$mnt" || return 1; fi
  rmdir "$mnt"
  if [[ ! -e "$img" ]]; then rmdir "$work"; fi
}
trap cleanup EXIT
# One 64 KiB allocation unit per directory and round up every file individually.
mib=$(python3 - "$src" <<'PY'
from pathlib import Path
import sys
clusters = 1
for path in Path(sys.argv[1]).rglob("*"):
    if path.is_symlink() or not (path.is_dir() or path.is_file()):
        raise SystemExit("Unexpected file type in package")
    clusters += 1 if path.is_dir() else (path.stat().st_size + 65535) // 65536
print((clusters + 15) // 16 + 32)
PY
)
truncate -s "${mib}M" "$img"
mkfs.exfat -c 64K -L "$title" "$img"
mount_image() {
  opts="$1,nosuid,nodev,noexec,uid=$(id -u),gid=$(id -g)"
  sudo mount -t exfat -o "loop,$opts" "$img" "$mnt" ||
    sudo mount.exfat-fuse -o "$opts,allow_other" "$img" "$mnt"
  mountpoint -q "$mnt"
}
mount_image rw
cp -R -- "$src/." "$mnt/"
sync -f "$mnt"
sudo umount "$mnt"
fsck.exfat -n "$img"
mount_image ro
python3 "$(dirname "$0")/verify-exfat.py" "$dist/$title.zip" "$mnt"
sudo umount "$mnt"
mv -- "$img" "$out"
echo "Verified $title.exfat ($mib MiB)"
