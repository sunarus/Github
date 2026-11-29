"""backup-repos: snapshot all your repositories as tarballs.

Downloads one ``.tar.gz`` snapshot per repository (no git binary needed)
into a local backup directory and writes ``backup-manifest.json`` with the
repo names, head SHAs and dates, so a later backup can tell what changed.

Archived repositories are skipped by default; pass
``--include-archived`` to include them. Nothing is ever deleted from
GitHub by this tool.
"""

import json
from datetime import datetime, timezone
from pathlib import Path


def write_manifest(out_dir, entries, org=None):
    """Write backup-manifest.json and return its path."""
    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "org": org,
        "repos": entries,
    }
    path = Path(out_dir) / "backup-manifest.json"
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return path


def run_backup(client, out_dir, org=None, include_archived=False):
    """Back up every repo of the user (or org) into ``out_dir``.

    Returns the manifest dict. Each entry has the repo name, head SHA,
    archive file name and dates.
    """
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    today = datetime.now(timezone.utc).strftime("%Y%m%d")
    entries = []
    for repo in client.list_repos(org=org):
        if repo.get("archived") and not include_archived:
            print(f"Lewati (archived): {repo['full_name']}")
            continue
        owner = repo["owner"]["login"]
        name = repo["name"]
        branch = repo.get("default_branch") or "main"
        head_sha = client.get_head_sha(owner, name, branch)
        filename = f"{owner}-{name}-{today}.tar.gz"
        dest = out / filename
        print(f"Mengunduh {repo['full_name']} ({branch}@{head_sha[:7]})...")
        client.download_tarball(owner, name, branch, dest)
        entries.append(
            {
                "name": name,
                "full_name": repo["full_name"],
                "default_branch": branch,
                "head_sha": head_sha,
                "private": repo.get("private", False),
                "archived": repo.get("archived", False),
                "updated_at": repo.get("updated_at"),
                "file": filename,
            }
        )
    manifest_path = write_manifest(out, entries, org=org)
    print(
        f"Selesai: {len(entries)} repo dibackup ke {out} "
        f"(manifest: {manifest_path.name})"
    )
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "org": org,
        "repos": entries,
    }
