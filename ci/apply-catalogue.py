"""Compile a reviewed catalogue overlay against the pinned Orbit source."""

import argparse
import json
from pathlib import Path

from addons import compile_addons
from catalog import CATALOG, MAX_RELEASES, compile_catalog, read
from catalog_crypto import source_envelopes


def apply(path, revision=None):
    update = json.loads(path.read_bytes())
    revision_path = CATALOG / "revision.json"
    base_revision = json.loads(revision_path.read_bytes())["revision"]
    if update["baseRevision"] != base_revision:
        raise ValueError("The overlay needs its original catalogue baseline.")
    revision = update["revision"] if revision is None else revision
    if type(revision) is not int or not base_revision < revision < 2147483647:
        raise ValueError("Use a revision higher than the bundled catalogue.")

    games = read("games.json")
    releases = read("releases.json")
    addons = read("addons.json")
    by_id = {game["id"]: game for game in games}
    for game_id, fields in update["metadata"].items():
        game = by_id[game_id]
        for field, value in fields.items():
            if field not in {"coverFallback", "publisher", "releaseDate"} or game.get(field):
                raise ValueError(f"Overlay would change existing metadata for {game_id}: {field}")
            game[field] = value

    games.extend(update["games"])
    releases.extend(update["releases"])
    rows = compile_catalog(games, releases)
    addon_rows = compile_addons(games, releases, addons)
    if len(rows) + len(addon_rows) > MAX_RELEASES:
        raise ValueError("The combined catalogue exceeds the console capacity.")

    writes = source_envelopes(CATALOG, games, releases, rows, revision, addons, addon_rows)
    writes.append((revision_path, (json.dumps({"revision": revision}, indent=2) + "\n").encode()))
    for target, data in writes:
        temporary = target.with_suffix(".tmp")
        temporary.write_bytes(data)
        temporary.replace(target)
    print(f"Catalogue revision {revision}: {len(games)} games, {len(rows)} options, {len(addon_rows)} add-on options.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("overlay", type=Path)
    parser.add_argument("--revision", type=int, help="Override the revision for this feed")
    args = parser.parse_args()
    apply(args.overlay, args.revision)
