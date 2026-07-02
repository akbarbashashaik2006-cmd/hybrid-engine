"""
Orchestrates a full PR review end to end: fetch diff -> ensure the
codebase index is current -> review each file -> decide a verdict ->
submit one review to GitHub. Used by both app.py (webhook) and
review_pr.py (CLI) so the two entry points share one code path.
"""

import requests

from codebase_indexer import build_or_load_index, clone_or_update_repo, get_relevant_context
from github_client import GitHubClient
from models import FileDiff, ReviewResult
from review_agent import ReviewAgent
import config


def review_pull_request(
    owner: str, repo: str, pr_number: int, client: GitHubClient | None = None
) -> tuple[ReviewResult, dict]:
    """
    Runs the full pipeline for one PR and returns (ReviewResult, pr_details).
    Does NOT post to GitHub — callers decide whether/how to submit.
    """
    client = client or GitHubClient()

    pr = client.get_pr(owner, repo, pr_number)
    files = client.get_pr_files(owner, repo, pr_number)[: config.MAX_FILES_PER_REVIEW]

    repo_path = clone_or_update_repo(owner, repo, pr["base"]["repo"]["clone_url"])
    index = build_or_load_index(owner, repo, repo_path) if repo_path else None

    agent = ReviewAgent()
    result = ReviewResult()

    for f in files:
        diff = FileDiff(
            path=f["filename"],
            patch=f.get("patch", ""),
            status=f["status"],
            additions=f["additions"],
            deletions=f["deletions"],
        )
        if not diff.is_reviewable:
            result.files_skipped += 1
            continue

        context = get_relevant_context(index, query=f"{diff.path}\n{diff.patch[:300]}") if index else ""
        findings = agent.review_file(diff.path, diff.patch, context)
        result.findings.extend(findings)
        result.files_reviewed += 1

    return result, pr


def submit_pr_review(
    owner: str, repo: str, pr_number: int, result: ReviewResult, pr: dict, client: GitHubClient | None = None
) -> dict:
    """Posts the aggregated findings to GitHub as a single review."""
    client = client or GitHubClient()
    event = result.github_event()
    comments = [f.to_github_comment() for f in result.findings]

    try:
        return client.submit_review(
            owner, repo, pr_number,
            commit_id=pr["head"]["sha"],
            body=result.summary_body(pr["title"]),
            event=event,
            comments=comments,
        )
    except requests.HTTPError:
        if event == "APPROVE":
            # Some repos block a token from approving its own author's PR,
            # or block self-approval entirely — fall back to a plain
            # comment rather than losing the review output.
            return client.submit_review(
                owner, repo, pr_number,
                commit_id=pr["head"]["sha"],
                body=result.summary_body(pr["title"]),
                event="COMMENT",
                comments=comments,
            )
        raise


def handle_pull_request_webhook(payload: dict) -> dict | None:
    """Entry point called by app.py for each incoming webhook delivery."""
    action = payload.get("action")
    if action not in ("opened", "synchronize", "reopened"):
        return None  # ignore PR edits, closes, label changes, etc.

    pr_data = payload["pull_request"]
    owner = payload["repository"]["owner"]["login"]
    repo = payload["repository"]["name"]
    pr_number = pr_data["number"]

    result, pr = review_pull_request(owner, repo, pr_number)
    return submit_pr_review(owner, repo, pr_number, result, pr)
