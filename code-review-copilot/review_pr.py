"""
CLI for reviewing a single PR without standing up the webhook server —
the fastest way to demo or debug the pipeline.

Usage:
    python review_pr.py https://github.com/owner/repo/pull/123
    python review_pr.py https://github.com/owner/repo/pull/123 --post
"""

import argparse
import sys

# Windows console defaults to cp1252 which can't print non-ASCII PR titles
# (Korean, emoji, etc.) — force UTF-8 to avoid UnicodeEncodeError.
if sys.stdout and hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if sys.stderr and hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from github_client import GitHubClient, parse_pr_url
from models import Severity
from webhook_handler import review_pull_request, submit_pr_review

SEVERITY_ORDER = {Severity.CRITICAL: 0, Severity.MAJOR: 1, Severity.MINOR: 2, Severity.NIT: 3}


def print_report(result, pr) -> None:
    print(f"\n{'=' * 70}")
    print(f"  Code Review Copilot — {pr['title']}")
    print(f"  {pr['html_url']}")
    print(f"{'=' * 70}\n")
    print(f"Files reviewed: {result.files_reviewed}  |  Skipped: {result.files_skipped}")
    print(f"Verdict: {result.github_event()}\n")

    if not result.findings:
        print("No issues found.\n")
        return

    findings = sorted(result.findings, key=lambda f: (f.file_path, SEVERITY_ORDER[f.severity]))
    current_file = None
    for f in findings:
        if f.file_path != current_file:
            current_file = f.file_path
            print(f"\n  {current_file}")
            print(f"  {'-' * len(current_file)}")
        print(f"    [{f.severity.value.upper():8s}] L{f.line:<5} ({f.category.value}) {f.message}")
        if f.suggestion:
            print(f"               suggestion: {f.suggestion}")
    print()


def main() -> int:
    parser = argparse.ArgumentParser(description="Review a GitHub pull request with a local LLM.")
    parser.add_argument("pr_url", help="e.g. https://github.com/owner/repo/pull/123")
    parser.add_argument("--post", action="store_true", help="Actually submit the review to GitHub (default: dry run)")
    args = parser.parse_args()

    try:
        owner, repo, pr_number = parse_pr_url(args.pr_url)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    client = GitHubClient()
    print(f"Reviewing {owner}/{repo}#{pr_number} ...")
    result, pr = review_pull_request(owner, repo, pr_number, client=client)
    print_report(result, pr)

    if args.post:
        response = submit_pr_review(owner, repo, pr_number, result, pr, client=client)
        print(f"Posted review: {response.get('html_url', response.get('id'))}")
    else:
        print("(dry run — pass --post to actually submit this review to GitHub)")

    return 0


if __name__ == "__main__":
    sys.exit(main())
