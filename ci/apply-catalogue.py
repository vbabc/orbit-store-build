"""Compile a reviewed catalogue overlay against the pinned Orbit source."""

import json
from pathlib import Path
import sys

from addons import compile_addons
from catalog import CATALOG, MAX_RELEASES, compile_catalog, read
from catalog_crypto import source_envelopes


def apply(path):
    update = json.loads(path.read_bytes())
    revision_path = CATALOG / "revision.json"
    base_revision = json.loads(revision_path.read_bytes())["revision"]
    if update["baseRevision"] != base_revision or update["revision"] != base_revision + 1:
        raise ValueError("The overlay needs its original catalogue baseline.")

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

    writes = source_envelopes(CATALOG, games, releases, rows, update["revision"], addons, addon_rows)
    writes.append((revision_path, (json.dumps({"revision": update["revision"]}, indent=2) + "\n").encode()))
    for target, data in writes:
        temporary = target.with_suffix(".tmp")
        temporary.write_bytes(data)
        temporary.replace(target)
    print(f'Catalogue revision {update["revision"]}: {len(games)} games, {len(rows)} options, {len(addon_rows)} add-on options.')


if __name__ == "__main__":
    apply(Path(sys.argv[1]))
