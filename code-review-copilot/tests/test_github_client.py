"""
Tests for webhook signature verification — the security-critical piece
that decides whether /webhook trusts an incoming request. Fully offline.
Run with: python -m pytest tests/test_github_client.py -v
"""

import hashlib
import hmac
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from github_client import parse_pr_url, verify_webhook_signature


def _sign(body: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def test_valid_signature_is_accepted():
    secret = "test-secret"
    body = b'{"action": "opened"}'
    assert verify_webhook_signature(body, _sign(body, secret), secret) is True


def test_wrong_secret_is_rejected():
    body = b'{"action": "opened"}'
    sig = _sign(body, "correct-secret")
    assert verify_webhook_signature(body, sig, "wrong-secret") is False


def test_tampered_body_is_rejected():
    secret = "test-secret"
    original_body = b'{"action": "opened"}'
    sig = _sign(original_body, secret)
    tampered_body = b'{"action": "closed"}'
    assert verify_webhook_signature(tampered_body, sig, secret) is False


def test_missing_sha256_prefix_is_rejected():
    assert verify_webhook_signature(b"x", "deadbeef", "secret") is False


def test_empty_signature_is_rejected():
    assert verify_webhook_signature(b"x", "", "secret") is False


def test_parse_pr_url_extracts_owner_repo_number():
    owner, repo, number = parse_pr_url("https://github.com/octocat/hello-world/pull/42")
    assert (owner, repo, number) == ("octocat", "hello-world", 42)


def test_parse_pr_url_rejects_non_pr_url():
    try:
        parse_pr_url("https://github.com/octocat/hello-world")
        assert False, "expected ValueError"
    except ValueError:
        pass


if __name__ == "__main__":
    import subprocess

    result = subprocess.run(["python", "-m", "pytest", __file__, "-v"], cwd=Path(__file__).parent.parent)
    sys.exit(result.returncode)
