"""Command line interface for ghtool.

Usage:
    python -m ghtool backup [--org ORG] [--out DIR] [--include-archived]
    python -m ghtool stars [--file stars.json]
    python -m ghtool workflows [list|install NAME --into DIR]
    python -m ghtool doctor
"""

import argparse
import os
import sys

from . import __version__
from .actions import install_workflow, list_workflows
from .backup import run_backup
from .client import GitHubAuthError, GitHubClient, GitHubError
from .stars import run_stars


def build_parser():
    parser = argparse.ArgumentParser(
        prog="ghtool", description="Small GitHub automation tools."
    )
    parser.add_argument(
        "--version", action="version", version=f"ghtool {__version__}"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    backup = sub.add_parser(
        "backup", help="Backup semua repo sebagai arsip tarball."
    )
    backup.add_argument("--org", default=None, help="Backup repo organisasi.")
    backup.add_argument(
        "--out", default="backup", help="Direktori backup (default: backup)."
    )
    backup.add_argument(
        "--include-archived",
        action="store_true",
        help="Sertakan repo yang sudah diarsipkan.",
    )

    stars = sub.add_parser(
        "stars", help="Lacak repo yang di-star dan laporkan perubahannya."
    )
    stars.add_argument(
        "--file", default="stars.json", help="File snapshot (default: stars.json)."
    )

    workflows = sub.add_parser(
        "workflows", help="Lihat / pasang workflow GitHub Actions bawaan."
    )
    workflows.add_argument(
        "action",
        nargs="?",
        default="list",
        choices=["list", "install"],
        help="list (default) atau install.",
    )
    workflows.add_argument("name", nargs="?", help="Nama file workflow.")
    workflows.add_argument(
        "--into", default=".", help="Repo tujuan untuk install (default: .)."
    )

    sub.add_parser(
        "doctor", help="Cek token dan koneksi ke GitHub."
    )
    return parser


def cmd_doctor():
    """Check the token is set (without printing it) and call GET /user."""
    if not os.environ.get("GITHUB_TOKEN"):
        print(
            "GITHUB_TOKEN belum diatur.\n"
            "Buat personal access token di GitHub (Settings > Developer "
            "settings > Personal access tokens), lalu jalankan:\n"
            "  export GITHUB_TOKEN=<token>",
            file=sys.stderr,
        )
        return 2
    try:
        client = GitHubClient()
        user = client.get_user()
    except GitHubAuthError as error:
        print(f"Autentikasi gagal: {error}", file=sys.stderr)
        return 2
    except GitHubError as error:
        print(f"GitHub API error: {error}", file=sys.stderr)
        return 1
    print(f"Terhubung sebagai: {user.get('login')}")
    print(f"Nama: {user.get('name') or '-'}")
    print(f"Repo publik: {user.get('public_repos')}")
    return 0


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.command == "doctor":
        return cmd_doctor()
    if args.command == "workflows":
        try:
            if args.action == "list":
                for item in list_workflows():
                    print(f"{item['file']}: {item['description']}")
            else:
                if not args.name:
                    print(
                        "Sebutkan nama workflow, contoh: "
                        "python -m ghtool workflows install stale.yml "
                        "--into /path/ke/repo",
                        file=sys.stderr,
                    )
                    return 2
                dest = install_workflow(args.name, args.into)
                print(f"Workflow terpasang: {dest}")
        except ValueError as error:
            print(f"Error: {error}", file=sys.stderr)
            return 2
        return 0

    try:
        client = GitHubClient()
    except GitHubAuthError as error:
        print(f"GITHUB_TOKEN bermasalah: {error}", file=sys.stderr)
        return 2

    try:
        if args.command == "backup":
            run_backup(
                client,
                out_dir=args.out,
                org=args.org,
                include_archived=args.include_archived,
            )
        elif args.command == "stars":
            run_stars(client, stars_file=args.file)
    except GitHubError as error:
        print(f"GitHub API error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
