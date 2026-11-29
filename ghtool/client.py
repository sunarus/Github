"""Minimal GitHub REST API client.

Uses a personal access token from the GITHUB_TOKEN environment variable.
The token is never printed and never stored anywhere in this repo.

Rate limits: after every response the client reads X-RateLimit-Remaining.
When 5 or fewer calls are left it waits until the reset time. A 403 caused
by an exhausted limit is retried once after waiting.
"""

import os
import time

import requests

BASE_URL = "https://api.github.com"


class GitHubError(Exception):
    """A GitHub API call failed."""


class GitHubAuthError(GitHubError):
    """Missing token, or the token was rejected (401)."""


class GitHubClient:
    """Small wrapper around the GitHub REST API.

    Pass ``token`` explicitly, or set the GITHUB_TOKEN environment
    variable. ``session`` and ``sleep`` exist so tests can inject fakes.
    """

    def __init__(self, token=None, session=None, sleep=time.sleep):
        self.token = token or os.environ.get("GITHUB_TOKEN")
        if not self.token:
            raise GitHubAuthError(
                "GITHUB_TOKEN belum diatur. Buat personal access token "
                "di GitHub (Settings > Developer settings > Personal "
                "access tokens) lalu export GITHUB_TOKEN=<token>."
            )
        self.session = session or requests.Session()
        self.sleep = sleep

    def _headers(self):
        return {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {self.token}",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    def _wait_for_rate_limit(self, response):
        """Sleep until the rate-limit window resets, when nearly out."""
        remaining = response.headers.get("X-RateLimit-Remaining")
        reset = response.headers.get("X-RateLimit-Reset")
        if remaining is None or reset is None:
            return
        try:
            remaining = int(remaining)
            reset = int(reset)
        except ValueError:
            return
        if remaining <= 5:
            wait = reset - int(time.time()) + 1
            if wait > 0:
                print(
                    f"Rate limit hampir habis (sisa {remaining}), "
                    f"menunggu {wait} detik sampai reset..."
                )
                self.sleep(wait)

    def get(self, path, params=None):
        """GET one resource. ``path`` may be relative or a full URL."""
        url = path if path.startswith("http") else BASE_URL + path
        response = self.session.get(
            url, headers=self._headers(), params=params, timeout=30
        )
        if response.status_code == 401:
            raise GitHubAuthError(
                "Token GitHub ditolak (401). Periksa GITHUB_TOKEN Anda."
            )
        if response.status_code == 403:
            remaining = response.headers.get("X-RateLimit-Remaining")
            reset = response.headers.get("X-RateLimit-Reset")
            if remaining == "0" and reset is not None:
                wait = int(reset) - int(time.time()) + 1
                if wait > 0:
                    print(f"Rate limit habis, menunggu {wait} detik...")
                    self.sleep(wait)
                response = self.session.get(
                    url, headers=self._headers(), params=params, timeout=30
                )
            else:
                raise GitHubError(
                    f"GitHub menolak permintaan (403): "
                    f"{response.text[:200]}"
                )
        if response.status_code >= 400:
            raise GitHubError(
                f"GitHub API error {response.status_code}: "
                f"{response.text[:200]}"
            )
        self._wait_for_rate_limit(response)
        return response.json()

    def get_paged(self, path, params=None):
        """GET a list endpoint, following pagination. Yields each item."""
        params = dict(params or {})
        params.setdefault("per_page", 100)
        url = path if path.startswith("http") else BASE_URL + path
        while url:
            response = self.session.get(
                url, headers=self._headers(), params=params, timeout=30
            )
            if response.status_code == 401:
                raise GitHubAuthError(
                    "Token GitHub ditolak (401). Periksa GITHUB_TOKEN Anda."
                )
            if response.status_code >= 400:
                raise GitHubError(
                    f"GitHub API error {response.status_code}: "
                    f"{response.text[:200]}"
                )
            self._wait_for_rate_limit(response)
            data = response.json()
            if isinstance(data, list):
                yield from data
            else:
                yield data
                return
            url = response.links.get("next", {}).get("url")
            params = None  # the next URL already carries the query string

    def get_user(self):
        """Return the authenticated user's profile (GET /user)."""
        return self.get("/user")

    def list_repos(self, org=None):
        """List repositories of the user (or of an org)."""
        if org:
            return list(self.get_paged(f"/orgs/{org}/repos"))
        return list(self.get_paged("/user/repos"))

    def list_starred(self):
        """List repositories the user has starred."""
        return list(self.get_paged("/user/starred"))

    def get_head_sha(self, owner, repo, branch):
        """SHA of the head commit of a branch."""
        data = self.get(f"/repos/{owner}/{repo}/commits/{branch}")
        return data["sha"]

    def download_tarball(self, owner, repo, ref, dest_path):
        """Download a tarball snapshot of a repo at ``ref`` to ``dest_path``.

        No git binary needed; the API redirects to an archive download.
        """
        url = f"{BASE_URL}/repos/{owner}/{repo}/tarball/{ref}"
        response = self.session.get(
            url, headers=self._headers(), timeout=120, stream=True
        )
        if response.status_code >= 400:
            raise GitHubError(
                f"Gagal mengunduh arsip {owner}/{repo} "
                f"({response.status_code}): {response.text[:200]}"
            )
        with open(dest_path, "wb") as handle:
            for chunk in response.iter_content(chunk_size=65536):
                if chunk:
                    handle.write(chunk)
        return dest_path
