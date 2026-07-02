"""
Thin wrapper around GitHub's REST API: fetching PR diffs and submitting
reviews. Uses a personal access token (PAT) for auth — the simplest path
for a portfolio project. (A production version would use a GitHub App with
short-lived installation tokens instead of a long-lived PAT; see README.)
"""

import hashlib
import hmac
import re

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

import config

GITHUB_API_BASE = config.GITHUB_API_BASE


def _build_session(token: str) -> requests.Session:
    """Build a requests session with auth headers and automatic retry."""
    session = requests.Session()
    session.headers.update({
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    retry = Retry(total=3, backoff_factor=1, status_forcelist=[502, 503, 504])
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


class GitHubClient:
    def __init__(self, token: str | None = None):
        token = token or config.get_github_token()
        if not token:
            raise ValueError("GITHUB_TOKEN is not set — see .env.example")
        self.session = _build_session(token)

    def get_pr(self, owner: str, repo: str, pr_number: int) -> dict:
        url = f"{GITHUB_API_BASE}/repos/{owner}/{repo}/pulls/{pr_number}"
        resp = self.session.get(url, timeout=15)
        resp.raise_for_status()
        return resp.json()

    def get_pr_files(self, owner: str, repo: str, pr_number: int) -> list[dict]:
        """Paginates through every changed file in a PR (GitHub caps each page at 100)."""
        files, page = [], 1
        url = f"{GITHUB_API_BASE}/repos/{owner}/{repo}/pulls/{pr_number}/files"
        while True:
            resp = self.session.get(url, params={"per_page": 100, "page": page}, timeout=15)
            resp.raise_for_status()
            batch = resp.json()
            if not batch:
                break
            files.extend(batch)
            page += 1
        return files

    def submit_review(
        self,
        owner: str,
        repo: str,
        pr_number: int,
        commit_id: str,
        body: str,
        event: str,
        comments: list[dict],
    ) -> dict:
        """
        Submits every inline comment as one atomic review, instead of
        posting comments one by one — avoids partial-failure states and
        matches how GitHub's own review UI submits a review.
        """
        url = f"{GITHUB_API_BASE}/repos/{owner}/{repo}/pulls/{pr_number}/reviews"
        payload = {"commit_id": commit_id, "body": body, "event": event, "comments": comments}
        resp = self.session.post(url, json=payload, timeout=30)
        resp.raise_for_status()
        return resp.json()

    def update_file_content(
        self,
        owner: str,
        repo: str,
        path: str,
        content_b64: str,
        message: str,
        sha: str,
        branch: str,
    ) -> dict:
        """Commit updated file content directly to GitHub PR branch."""
        url = f"{GITHUB_API_BASE}/repos/{owner}/{repo}/contents/{path}"
        payload = {
            "message": message,
            "content": content_b64,
            "sha": sha,
            "branch": branch,
        }
        resp = self.session.put(url, json=payload, timeout=20)
        resp.raise_for_status()
        return resp.json()


def parse_pr_url(url: str) -> tuple[str, str, int]:
    """'https://github.com/owner/repo/pull/123' -> ('owner', 'repo', 123)"""
    match = re.search(r"github\.com/([^/]+)/([^/]+)/pull/(\d+)", url)
    if not match:
        raise ValueError(f"Not a valid GitHub PR URL: {url}")
    owner, repo, number = match.groups()
    return owner, repo, int(number)


def verify_webhook_signature(payload_body: bytes, signature_header: str, secret: str) -> bool:
    """
    Validates the X-Hub-Signature-256 header GitHub sends with every
    webhook delivery, so /webhook can't be spoofed by anyone who finds the URL.
    """
    if not signature_header or not signature_header.startswith("sha256="):
        return False
    expected = hmac.new(secret.encode(), payload_body, hashlib.sha256).hexdigest()
    received = signature_header.removeprefix("sha256=")
    return hmac.compare_digest(expected, received)
