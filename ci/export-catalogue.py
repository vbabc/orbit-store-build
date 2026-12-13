"""Export an Orbit feed to JSON without modifying the original."""

import argparse
import json
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Orbit source checkout")
    parser.add_argument("feed", type=Path, help="input .enc file")
    parser.add_argument("output", type=Path, help="new JSON output file")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new output path.")
    sys.path.insert(0, str(args.source.resolve() / "tools"))
    from catalog_crypto import LIMIT, OVERHEAD, unseal

    with args.feed.open("rb") as feed:
        data = feed.read(LIMIT + OVERHEAD + 1)
    plain = json.loads(unseal(data))
    if not isinstance(plain, dict) or plain.get("schemaVersion") != 1:
        raise ValueError("Unsupported catalogue schema")
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(plain, output, indent=2, ensure_ascii=False)
        output.write("\n")
    print(f"Exported catalogue revision {plain['revision']} to {args.output}")


if __name__ == "__main__":
    main()
