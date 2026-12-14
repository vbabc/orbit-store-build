"""Create a temporary stress feed from a validated catalogue, without changing its source."""
from pathlib import Path
import json
import sys

from catalog_crypto import encode, seal, unseal


def build(source, out):
    feed = json.loads(unseal(source.read_bytes()))
    rows = feed["releases"]
    feed["revision"] += 10
    template = rows[0]
    for index in range(len(rows), 10000):
        rows.append(dict(template, id=f"scale-{index}", gameId=f"scale-game-{index}",
                         description="test " * 340))
    encoded = encode(feed)
    assert len(rows) > 8192 and len(encoded) > 16 * 1024 * 1024
    sealed = seal(encoded)
    assert unseal(sealed) == encoded
    out.write_bytes(sealed)
    print(f"Scale fixture passed envelope round trip with {len(rows)} game options and {len(sealed)} bytes.")
    return feed


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]))
