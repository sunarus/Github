"""star-tracker: record your starred repos and report what changed.

The first run saves a snapshot (``stars.json``) of every repository you
have starred: name, star count, language and last update. Later runs
compare against that snapshot and report:

- newly starred repos,
- repos you unstarred,
- the biggest star-count movers (gainers and losers).
"""

import json
from pathlib import Path


def build_snapshot(starred):
    """Turn the /user/starred list into a {full_name: info} snapshot."""
    snapshot = {}
    for repo in starred:
        snapshot[repo["full_name"]] = {
            "name": repo["name"],
            "full_name": repo["full_name"],
            "stars": repo.get("stargazers_count", 0),
            "language": repo.get("language"),
            "updated_at": repo.get("updated_at"),
            "url": repo.get("html_url"),
            "description": repo.get("description"),
        }
    return snapshot


def load_snapshot(path):
    """Load a previous stars.json, or return an empty snapshot."""
    path = Path(path)
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def diff_snapshots(old, new, top_movers=5):
    """Compare two snapshots.

    Returns {"added": [...], "removed": [...], "movers": [...]} where
    movers are entries with a changed star count, sorted by the size of
    the change (largest first), limited to ``top_movers``.
    """
    added = sorted(set(new) - set(old))
    removed = sorted(set(old) - set(new))
    movers = []
    for full_name in set(old) & set(new):
        delta = new[full_name]["stars"] - old[full_name]["stars"]
        if delta != 0:
            movers.append(
                {
                    "full_name": full_name,
                    "old_stars": old[full_name]["stars"],
                    "new_stars": new[full_name]["stars"],
                    "delta": delta,
                }
            )
    movers.sort(key=lambda m: abs(m["delta"]), reverse=True)
    return {
        "added": added,
        "removed": removed,
        "movers": movers[:top_movers],
    }


def run_stars(client, stars_file="stars.json"):
    """Fetch starred repos, report changes vs the last run, save snapshot."""
    starred = client.list_starred()
    new = build_snapshot(starred)
    old = load_snapshot(stars_file)
    diff = diff_snapshots(old, new)
    path = Path(stars_file)
    path.write_text(json.dumps(new, indent=2) + "\n", encoding="utf-8")

    if not old:
        print(f"Snapshot awal disimpan: {len(new)} repo yang di-star ({path}).")
        return diff

    print(f"Total repo yang di-star sekarang: {len(new)}")
    if diff["added"]:
        print(f"Baru di-star ({len(diff['added'])}):")
        for name in diff["added"]:
            print(f"  + {name}")
    if diff["removed"]:
        print(f"Tidak lagi di-star ({len(diff['removed'])}):")
        for name in diff["removed"]:
            print(f"  - {name}")
    if diff["movers"]:
        print("Pergerakan star terbesar:")
        for mover in diff["movers"]:
            sign = "+" if mover["delta"] > 0 else ""
            print(
                f"  {mover['full_name']}: {mover['old_stars']} -> "
                f"{mover['new_stars']} ({sign}{mover['delta']})"
            )
    if not diff["added"] and not diff["removed"] and not diff["movers"]:
        print("Tidak ada perubahan sejak run terakhir.")
    return diff
