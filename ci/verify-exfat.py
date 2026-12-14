"""Compare every file in the read-only image against the folder ZIP."""
import hashlib
import sys
from pathlib import Path
from zipfile import ZipFile


def digest(stream):
    result = hashlib.sha256()
    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
        result.update(chunk)
    return result.digest()


def verify(archive, root):
    expected = set()
    with ZipFile(archive) as package:
        for entry in package.infolist():
            if entry.is_dir():
                continue
            prefix, _, name = entry.filename.partition("/")
            if prefix != "PPSA99177" or not name or name.startswith("/") or ".." in name.split("/") or name in expected:
                raise ValueError(f"Unexpected ZIP entry {entry.filename}")
            expected.add(name)
            with package.open(entry) as source, (root / name).open("rb") as actual:
                if digest(source) != digest(actual):
                    raise ValueError(f"Content mismatch for {name}")
    found = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    required = {"eboot.bin", "sce_sys/param.json", "orbit/orbit_store.elf"}
    if expected != found or not required <= found:
        raise ValueError("The exFAT root does not match the app folder")
    print(f"Verified all {len(found)} files against the folder ZIP using SHA-256.")


if __name__ == "__main__":
    verify(Path(sys.argv[1]), Path(sys.argv[2]))
