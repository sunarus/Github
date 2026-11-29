"""Tests for ghtool. The HTTP layer is mocked; no real network is used."""

import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import yaml

import ghtool
from ghtool import actions
from ghtool.backup import run_backup, write_manifest
from ghtool.client import GitHubAuthError, GitHubClient, GitHubError
from ghtool.stars import build_snapshot, diff_snapshots, run_stars
from ghtool.__main__ import build_parser, main

WORKFLOWS_DIR = Path(__file__).resolve().parent.parent / "workflows"


def fake_response(status=200, data=None, headers=None, links=None):
    """A mock requests.Response with the fields the client reads."""
    resp = Mock()
    resp.status_code = status
    resp.headers = headers or {}
    resp.json.return_value = data
    resp.links = links or {}
    resp.text = json.dumps(data) if data is not None else ""
    resp.iter_content = lambda chunk_size: [b"fake-tarball-bytes"]
    return resp


def make_client(responses, sleep=None):
    """Client whose session.get returns the given responses in order."""
    session = Mock()
    session.get.side_effect = responses
    sleeps = []
    return GitHubClient(
        token="test-token",
        session=session,
        sleep=(sleep if sleep is not None else sleeps.append),
    ), session, sleeps


class ClientTests(unittest.TestCase):
    def test_missing_token_raises(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(GitHubAuthError):
                GitHubClient()

    def test_get_single_page(self):
        client, _, _ = make_client(
            [fake_response(200, [{"full_name": "a/b"}])]
        )
        items = list(client.get_paged("/user/repos"))
        self.assertEqual([i["full_name"] for i in items], ["a/b"])

    def test_pagination_follows_next_link(self):
        page1 = fake_response(
            200,
            [{"full_name": "a/b"}],
            links={"next": {"url": "https://api.github.com/user/repos?page=2"}},
        )
        page2 = fake_response(200, [{"full_name": "c/d"}])
        client, _, _ = make_client([page1, page2])
        items = list(client.get_paged("/user/repos"))
        self.assertEqual(
            [i["full_name"] for i in items], ["a/b", "c/d"]
        )

    def test_rate_limit_wait_when_low(self):
        reset = int(time.time()) + 120
        resp = fake_response(
            200,
            {"login": "sunarus"},
            headers={
                "X-RateLimit-Remaining": "3",
                "X-RateLimit-Reset": str(reset),
            },
        )
        client, _, sleeps = make_client([resp])
        client.get("/user")
        self.assertEqual(len(sleeps), 1)
        self.assertTrue(115 <= sleeps[0] <= 125)

    def test_rate_limit_no_wait_when_plenty(self):
        resp = fake_response(
            200,
            {"login": "sunarus"},
            headers={
                "X-RateLimit-Remaining": "5000",
                "X-RateLimit-Reset": str(int(time.time()) + 3600),
            },
        )
        client, _, sleeps = make_client([resp])
        client.get("/user")
        self.assertEqual(sleeps, [])

    def test_403_rate_limit_retries_once(self):
        reset = int(time.time()) + 1
        first = fake_response(
            403,
            {"message": "API rate limit exceeded"},
            headers={
                "X-RateLimit-Remaining": "0",
                "X-RateLimit-Reset": str(reset),
            },
        )
        second = fake_response(200, {"login": "sunarus"})
        client, _, sleeps = make_client([first, second])
        data = client.get("/user")
        self.assertEqual(data["login"], "sunarus")
        self.assertEqual(len(sleeps), 1)

    def test_401_raises_auth_error(self):
        client, _, _ = make_client([fake_response(401, {"message": "Bad"})])
        with self.assertRaises(GitHubAuthError):
            client.get("/user")

    def test_404_raises_github_error(self):
        client, _, _ = make_client(
            [fake_response(404, {"message": "Not Found"})]
        )
        with self.assertRaises(GitHubError):
            client.get("/repos/nope/nope")


class StarsTests(unittest.TestCase):
    def test_build_snapshot(self):
        starred = [
            {
                "name": "repo",
                "full_name": "someone/repo",
                "stargazers_count": 42,
                "language": "Python",
                "updated_at": "2026-01-01T00:00:00Z",
                "html_url": "https://github.com/someone/repo",
                "description": "demo",
            }
        ]
        snap = build_snapshot(starred)
        self.assertEqual(snap["someone/repo"]["stars"], 42)
        self.assertEqual(snap["someone/repo"]["language"], "Python")

    def test_diff_added_removed_movers(self):
        old = {
            "a/x": {"stars": 10},
            "a/y": {"stars": 5},
            "a/z": {"stars": 100},
        }
        new = {
            "a/x": {"stars": 12},
            "a/y": {"stars": 5},
            "a/w": {"stars": 1},
        }
        diff = diff_snapshots(old, new)
        self.assertEqual(diff["added"], ["a/w"])
        self.assertEqual(diff["removed"], ["a/z"])
        self.assertEqual(len(diff["movers"]), 1)
        self.assertEqual(diff["movers"][0]["full_name"], "a/x")
        self.assertEqual(diff["movers"][0]["delta"], 2)

    def test_run_stars_first_then_second_run(self):
        client = Mock()
        client.list_starred.return_value = [
            {
                "name": "r1",
                "full_name": "o/r1",
                "stargazers_count": 10,
                "language": "Python",
                "updated_at": "2026-01-01T00:00:00Z",
                "html_url": "https://github.com/o/r1",
                "description": None,
            }
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "stars.json"
            first = run_stars(client, stars_file=str(path))
            self.assertEqual(first["added"], ["o/r1"])
            self.assertTrue(path.exists())
            client.list_starred.return_value = [
                {
                    "name": "r1",
                    "full_name": "o/r1",
                    "stargazers_count": 15,
                    "language": "Python",
                    "updated_at": "2026-01-02T00:00:00Z",
                    "html_url": "https://github.com/o/r1",
                    "description": None,
                },
                {
                    "name": "r2",
                    "full_name": "o/r2",
                    "stargazers_count": 3,
                    "language": None,
                    "updated_at": "2026-01-02T00:00:00Z",
                    "html_url": "https://github.com/o/r2",
                    "description": None,
                },
            ]
            second = run_stars(client, stars_file=str(path))
            self.assertEqual(second["added"], ["o/r2"])
            self.assertEqual(second["movers"][0]["delta"], 5)


class BackupTests(unittest.TestCase):
    def _fake_client(self):
        client = Mock()
        client.list_repos.return_value = [
            {
                "name": "alpha",
                "full_name": "sunarus/alpha",
                "owner": {"login": "sunarus"},
                "default_branch": "main",
                "private": False,
                "archived": False,
                "updated_at": "2026-01-01T00:00:00Z",
            },
            {
                "name": "old",
                "full_name": "sunarus/old",
                "owner": {"login": "sunarus"},
                "default_branch": "main",
                "private": False,
                "archived": True,
                "updated_at": "2025-01-01T00:00:00Z",
            },
        ]
        client.get_head_sha.return_value = "abc1234" * 5 + "abc"
        client.download_tarball.side_effect = lambda o, r, ref, dest: (
            Path(dest).write_bytes(b"tarball")
        )
        return client

    def test_backup_skips_archived_by_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = run_backup(self._fake_client(), tmp)
            self.assertEqual(len(manifest["repos"]), 1)
            self.assertEqual(manifest["repos"][0]["name"], "alpha")
            self.assertTrue(
                (Path(tmp) / "sunarus-alpha-20261129.tar.gz").exists()
                or list(Path(tmp).glob("sunarus-alpha-*.tar.gz"))
            )
            self.assertTrue((Path(tmp) / "backup-manifest.json").exists())

    def test_backup_include_archived(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = run_backup(
                self._fake_client(), tmp, include_archived=True
            )
            self.assertEqual(len(manifest["repos"]), 2)

    def test_write_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_manifest(
                tmp, [{"name": "alpha", "head_sha": "abc"}], org=None
            )
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["repos"][0]["name"], "alpha")


class ActionsTests(unittest.TestCase):
    def test_workflows_are_valid_yaml(self):
        found = actions.list_workflows()
        self.assertEqual(len(found), 3)
        for item in found:
            data = yaml.safe_load(
                (WORKFLOWS_DIR / item["file"]).read_text(encoding="utf-8")
            )
            self.assertIn("name", data)
            # PyYAML (YAML 1.1) reads the `on:` key as boolean True;
            # GitHub Actions reads it as `on`. Accept either.
            self.assertTrue("on" in data or True in data)
            self.assertIn("jobs", data)

    def test_install_workflow_copies_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = actions.install_workflow("stale.yml", tmp)
            self.assertTrue(dest.exists())
            self.assertEqual(dest.parent.name, "workflows")

    def test_install_unknown_workflow_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                actions.install_workflow("../evil.yml", tmp)


class CliTests(unittest.TestCase):
    def test_version(self):
        self.assertEqual(ghtool.__version__, "0.1.0")

    def test_parse_backup_args(self):
        args = build_parser().parse_args(
            ["backup", "--org", "acme", "--out", "b", "--include-archived"]
        )
        self.assertEqual(args.command, "backup")
        self.assertEqual(args.org, "acme")
        self.assertTrue(args.include_archived)

    def test_parse_stars_args(self):
        args = build_parser().parse_args(["stars", "--file", "s.json"])
        self.assertEqual(args.file, "s.json")

    def test_doctor_without_token_fails_cleanly(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(main(["doctor"]), 2)

    def test_workflows_list_needs_no_token(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(main(["workflows", "list"]), 0)


if __name__ == "__main__":
    unittest.main()
