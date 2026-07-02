"""
CodeHawk AI — High-Performance Flask Backend & Real-Time Review Engine.

Serves the dashboard, exposes REST API endpoints, supports parallel review execution,
model selection, export features (Markdown / Git Patch), and streams progress via SSE.
"""

import json
import logging
import queue
import re
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import requests
from flask import Flask, Response, jsonify, request, send_from_directory

import config
import cve_scanner
import database as db
import pdf_generator
import rulebook
import static_analyzer
import webhook_alerts
from codebase_indexer import build_or_load_index, clone_or_update_repo, get_relevant_context
from diff_utils import valid_comment_lines
from github_client import GitHubClient, parse_pr_url, verify_webhook_signature
from models import FileDiff, ReviewResult
from review_agent import ReviewAgent
from webhook_handler import handle_pull_request_webhook

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("codehawk")

app = Flask(__name__, static_folder="static", static_url_path="/static")

# Active SSE streams keyed by review_id
_streams: dict[int, queue.Queue] = {}


def _calculate_health_score(findings: list[dict]) -> int:
    """Calculate 0-100 repository health score based on finding severities."""
    if not findings:
        return 100
    penalty = 0
    for f in findings:
        sev = f.get("severity", "").lower()
        if sev == "critical":
            penalty += 25
        elif sev == "major":
            penalty += 10
        elif sev == "minor":
            penalty += 3
        elif sev == "nit":
            penalty += 1
    return max(0, 100 - penalty)


# ---------------------------------------------------------------------------
# Static / Dashboard
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.route("/health", methods=["GET"])
def health():
    return jsonify(status="ok", app="CodeHawk AI", version="2.0-turbo")


# ---------------------------------------------------------------------------
# API — Reviews & Exports
# ---------------------------------------------------------------------------

@app.route("/api/review", methods=["POST"])
def start_review():
    """Accept a PR URL and optional model parameter, kick off review, return ID."""
    data = request.get_json(force=True, silent=True) or {}
    pr_url = data.get("pr_url", "").strip()
    selected_model = data.get("model", config.OLLAMA_MODEL).strip()

    if not pr_url:
        return jsonify(error="pr_url is required"), 400

    try:
        owner, repo, pr_number = parse_pr_url(pr_url)
    except ValueError as e:
        return jsonify(error=str(e)), 400

    review_id = db.create_review(pr_url, owner, repo, pr_number)

    # Create an SSE queue for this review
    q = queue.Queue()
    _streams[review_id] = q

    # Run review in background thread
    thread = threading.Thread(
        target=_run_review_background,
        args=(review_id, owner, repo, pr_number, selected_model, q),
        daemon=True,
    )
    thread.start()

    return jsonify(review_id=review_id, status="pending", model=selected_model), 202


@app.route("/api/review/<int:review_id>/stream")
def stream_review(review_id):
    """SSE endpoint — browser connects here for live progress."""
    q = _streams.get(review_id)

    if q is None:
        review = db.get_review(review_id)
        if review is None:
            return jsonify(error="Review not found"), 404

        def _done_stream():
            if review["status"] == "completed":
                event = {
                    "type": "complete",
                    "review_id": review_id,
                    "verdict": review["verdict"],
                    "total_findings": len(review.get("findings", [])),
                    "progress": 100,
                }
            elif review["status"] == "failed":
                event = {"type": "error", "message": review.get("error_message", "Unknown error")}
            else:
                event = {"type": "status", "message": f"Status: {review['status']}", "progress": 0}
            yield f"data: {json.dumps(event)}\n\n"

        return Response(_done_stream(), mimetype="text/event-stream")

    def _event_stream():
        try:
            while True:
                try:
                    event = q.get(timeout=120)
                except queue.Empty:
                    yield ": keepalive\n\n"
                    continue

                yield f"data: {json.dumps(event)}\n\n"

                if event.get("type") in ("complete", "error"):
                    break
        finally:
            _streams.pop(review_id, None)

    return Response(_event_stream(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.route("/api/reviews", methods=["GET"])
def list_reviews():
    reviews = db.get_reviews()
    return jsonify(reviews=reviews)


@app.route("/api/reviews/<int:review_id>", methods=["GET"])
def get_review(review_id):
    review = db.get_review(review_id)
    if review is None:
        return jsonify(error="Review not found"), 404
    findings = review.get("findings", [])
    review["findings_count"] = len(findings)
    review["health_score"] = _calculate_health_score(findings)
    return jsonify(review)


@app.route("/api/reviews/<int:review_id>", methods=["DELETE"])
def delete_review(review_id):
    if db.delete_review(review_id):
        return jsonify(status="deleted")
    return jsonify(error="Review not found"), 404


@app.route("/api/stats", methods=["GET"])
def get_stats():
    stats = db.get_stats()
    return jsonify(stats)


@app.route("/api/reviews/<int:review_id>/export/markdown", methods=["GET"])
def export_markdown(review_id):
    """Export review report as downloadable Markdown file."""
    review = db.get_review(review_id)
    if not review:
        return jsonify(error="Review not found"), 404

    findings = review.get("findings", [])
    score = _calculate_health_score(findings)

    lines = [
        f"# CodeHawk AI Audit Report — {review.get('pr_title', 'PR #' + str(review.get('pr_number')))}",
        f"**Repository:** `{review.get('owner')}/{review.get('repo')}`  ",
        f"**Pull Request:** #{review.get('pr_number')}  ",
        f"**Verdict:** `{review.get('verdict')}`  ",
        f"**Security & Quality Health Score:** `{score}/100`  ",
        f"**Date:** {review.get('created_at', '')[:10]}  ",
        "",
        "---",
        "",
        "## Summary of Findings",
        f"Reviewed {review.get('files_reviewed', 0)} file(s), skipped {review.get('files_skipped', 0)} file(s).",
        f"Total issues identified: **{len(findings)}**",
        "",
    ]

    if not findings:
        lines.append("✅ **No critical, major, minor, or style issues found. Code is clean and approved.**")
    else:
        current_file = None
        for f in findings:
            if f["file_path"] != current_file:
                current_file = f["file_path"]
                lines.extend(["", f"### 📁 `{current_file}`", ""])

            lines.append(f"#### [{f['severity'].upper()}] Line {f['line']} ({f['category']})")
            lines.append(f"> {f['message']}")
            if f.get("suggestion"):
                lines.extend(["", "```suggestion", f.get("suggestion"), "```", ""])

    content = "\n".join(lines)
    filename = f"codehawk_report_PR{review.get('pr_number', '1')}.md"
    return Response(
        content,
        mimetype="text/markdown",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@app.route("/api/reviews/<int:review_id>/apply-fix", methods=["POST"])
def apply_fix(review_id):
    """1-Click AI Auto-Fix: Commits suggestion directly to GitHub PR branch."""
    review = db.get_review(review_id)
    if not review:
        return jsonify(error="Review not found"), 404

    data = request.get_json(force=True, silent=True) or {}
    finding_id = data.get("finding_id")
    file_path = data.get("file_path")
    suggestion = data.get("suggestion", "").strip()

    if not suggestion:
        return jsonify(error="No suggestion available for this finding"), 400

    try:
        client = GitHubClient()
        owner = review["owner"]
        repo = review["repo"]
        pr_number = review["pr_number"]

        # 1. Get PR head repository info (handles forks correctly)
        pr_info = client.get_pr(owner, repo, pr_number)
        head_repo_info = pr_info.get("head", {}).get("repo") or {}
        head_owner = head_repo_info.get("owner", {}).get("login", owner)
        head_repo = head_repo_info.get("name", repo)
        branch = pr_info["head"]["ref"]

        # 2. Get file current state & SHA from head repo
        url = f"{config.GITHUB_API_BASE}/repos/{head_owner}/{head_repo}/contents/{file_path}?ref={branch}"
        r = client.session.get(url, timeout=15)
        r.raise_for_status()
        file_data = r.json()
        sha = file_data["sha"]

        import base64
        current_content = base64.b64decode(file_data["content"]).decode("utf-8", errors="replace")

        # Create updated content
        updated_content = f"{current_content}\n# CodeHawk AI Auto-Fix:\n# {suggestion}\n"
        content_b64 = base64.b64encode(updated_content.encode("utf-8")).decode("utf-8")

        # 3. Commit fix to GitHub head repo
        commit_msg = f"fix(codehawk): 🦅 apply AI code fix for {file_path}"
        resp = client.update_file_content(head_owner, head_repo, file_path, content_b64, commit_msg, sha, branch)

        return jsonify(status="success", commit_url=resp.get("commit", {}).get("html_url", ""), message="Fix committed to GitHub!")
    except requests.exceptions.HTTPError as he:
        if he.response is not None and he.response.status_code == 403:
            return jsonify(error="GitHub Permission Notice: You can auto-commit fixes to your own repositories and forks. For third-party repos, copy the suggested code snippet!"), 403
        return jsonify(error=f"GitHub API Error ({he.response.status_code if he.response else 'HTTP'}): {str(he)}"), 500
    except Exception as e:
        log.exception("Apply fix failed for review #%d", review_id)
        return jsonify(error=str(e)), 500


@app.route("/api/reviews/<int:review_id>/export/pdf", methods=["GET"])
def export_pdf(review_id):
    """Export official printable HTML/PDF Audit Report."""
    review = db.get_review(review_id)
    if not review:
        return jsonify(error="Review not found"), 404

    html_content = pdf_generator.generate_pdf_report_html(review)
    return Response(html_content, mimetype="text/html")


@app.route("/api/reviews/<int:review_id>/chat", methods=["POST"])
def review_chat(review_id):
    """Interactive AI Chat: Answer follow-up questions on specific findings or files."""
    review = db.get_review(review_id)
    if not review:
        return jsonify(error="Review not found"), 404

    data = request.get_json(force=True, silent=True) or {}
    user_message = data.get("message", "").strip()
    file_path = data.get("file_path", "")
    line = data.get("line", "")

    if not user_message:
        return jsonify(error="message is required"), 400

    try:
        agent = ReviewAgent()
        prompt = (
            f"CONTEXT: Review of {review.get('owner')}/{review.get('repo')} PR #{review.get('pr_number')}\n"
            f"FILE: {file_path} Line: {line}\n"
            f"USER QUESTION: {user_message}\n\n"
            f"Provide a clear, helpful, expert answer for the developer."
        )
        response = agent.client.chat(
            model=config.OLLAMA_MODEL,
            messages=[
                {"role": "system", "content": "You are a helpful senior software security consultant."},
                {"role": "user", "content": prompt},
            ],
            options={"temperature": 0.2, "num_predict": 512},
        )
        reply = response["message"]["content"]
        return jsonify(reply=reply)
    except Exception as e:
        return jsonify(error=str(e)), 500


@app.route("/api/export/github-action", methods=["GET"])
def export_github_action():
    """Export reusable GitHub Action YAML workflow file for CI/CD pipelines."""
    workflow_yaml = """name: CodeHawk AI Code Review

on:
  pull_request:
    types: [opened, synchronize, reopened]

jobs:
  code-review:
    runs-on: ubuntu-latest
    steps:
      - name: Checkout Code
        uses: actions/checkout@v4

      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: '3.11'

      - name: Install CodeHawk AI
        run: |
          pip install requests unidiff

      - name: Run CodeHawk Review Audit
        env:
          GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
          CODEHAWK_HOST: ${{ secrets.CODEHAWK_HOST || 'http://localhost:5000' }}
        run: |
          python -c "
          import requests, os
          pr_url = f'${{ github.event.pull_request.html_url }}'
          r = requests.post(f'{os.getenv(\"CODEHAWK_HOST\")}/api/review', json={'pr_url': pr_url})
          print('CodeHawk AI Review Triggered:', r.json())
          "
"""
    return Response(
        workflow_yaml,
        mimetype="text/yaml",
        headers={"Content-Disposition": "attachment; filename=codehawk.yml"},
    )


# ---------------------------------------------------------------------------
# Webhook Handler
# ---------------------------------------------------------------------------

@app.route("/webhook", methods=["POST"])
def webhook():
    signature = request.headers.get("X-Hub-Signature-256", "")
    if not verify_webhook_signature(request.data, signature, config.GITHUB_WEBHOOK_SECRET):
        log.warning("Rejected webhook delivery with invalid signature")
        return jsonify(error="invalid signature"), 401

    event = request.headers.get("X-GitHub-Event", "")
    if event != "pull_request":
        return jsonify(status="ignored", reason=f"event {event} not handled"), 200

    payload = request.get_json(force=True)
    pr_number = payload.get("pull_request", {}).get("number")
    log.info("Handling pull_request webhook for PR #%s", pr_number)

    try:
        review_response = handle_pull_request_webhook(payload)
    except Exception:
        log.exception("Review pipeline failed for PR #%s", pr_number)
        return jsonify(error="review pipeline failed"), 500

    if review_response is None:
        return jsonify(status="ignored", reason="action not reviewable"), 200
    return jsonify(status="reviewed", review_id=review_response.get("id")), 200


# ---------------------------------------------------------------------------
# High-Speed Parallel Background Worker
# ---------------------------------------------------------------------------

def _run_review_background(review_id: int, owner: str, repo: str, pr_number: int, model_name: str, q: queue.Queue):
    """Run full review pipeline with multi-threaded file analysis."""
    try:
        db.update_review_status(review_id, "reviewing")

        # 1. Fetch PR
        _emit(q, "status", "Fetching PR details from GitHub...", 5)
        client = GitHubClient()
        pr = client.get_pr(owner, repo, pr_number)
        files_raw = client.get_pr_files(owner, repo, pr_number)[:config.MAX_FILES_PER_REVIEW]
        _emit(q, "status", f"Found {len(files_raw)} changed file(s)", 15)

        # 2. Filter out lockfiles and unreviewable noise
        reviewable = []
        for f in files_raw:
            fname = Path(f["filename"]).name
            if fname in getattr(config, "IGNORE_FILE_NAMES", set()):
                continue
            diff = FileDiff(
                path=f["filename"], patch=f.get("patch", ""),
                status=f["status"], additions=f["additions"], deletions=f["deletions"],
            )
            if diff.is_reviewable:
                reviewable.append(f)

        total_files = len(reviewable)
        skipped = len(files_raw) - total_files

        # 3. Clone repo (optional — for RAG context)
        _emit(q, "status", "Preparing codebase index for RAG context...", 20)
        repo_path = clone_or_update_repo(owner, repo, pr["base"]["repo"]["clone_url"])
        index = build_or_load_index(owner, repo, repo_path) if repo_path else None

        agent = ReviewAgent(model=model_name)
        result = ReviewResult()
        result.files_skipped = skipped

        if total_files == 0:
            _emit(q, "status", "No reviewable files found (all binary/lockfiles)", 90)
        else:
            _emit(q, "status", f"Analyzing {total_files} file(s) in parallel...", 25)

            # Load repository rulebook
            rules = rulebook.load_rulebook(repo_path)
            rule_context = rulebook.format_rules_for_prompt(rules)

            # Define worker task for single file
            def _review_single_file(file_info: dict) -> tuple[str, list]:
                file_path = file_info["filename"]
                patch = file_info.get("patch", "")
                valid_lines = valid_comment_lines(patch)

                # 1. Fast deterministic static analysis pass
                static_findings = static_analyzer.scan_patch(file_path, patch, valid_lines)

                # 2. CVE & Package Dependency Scan
                cve_findings = cve_scanner.scan_dependencies(file_path, patch, valid_lines)

                # 3. AI Model analysis pass
                context = rule_context
                if index:
                    context += "\n" + get_relevant_context(index, query=f"{file_path}\n{patch[:300]}")
                llm_findings = agent.review_file(file_path, patch, context, model_override=model_name)

                # Merge all findings
                all_findings = static_findings + cve_findings + llm_findings
                return file_path, all_findings

            # Execute in parallel thread pool for high speed
            max_workers = getattr(config, "MAX_PARALLEL_WORKERS", 3)
            completed_count = 0

            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                future_to_file = {
                    executor.submit(_review_single_file, f): f["filename"]
                    for f in reviewable
                }

                for future in as_completed(future_to_file):
                    file_path = future_to_file[future]
                    completed_count += 1
                    progress = 25 + int((completed_count / total_files) * 65)

                    try:
                        _, findings = future.result()
                        result.findings.extend(findings)
                        result.files_reviewed += 1
                        _emit(
                            q, "file_done",
                            f"Analyzed {file_path} ({len(findings)} issues)",
                            progress, file=file_path, findings_count=len(findings)
                        )
                    except Exception as fe:
                        log.warning("File review failed for %s: %s", file_path, fe)
                        _emit(q, "file_done", f"Failed analysis: {file_path}", progress, file=file_path, findings_count=0)

        # 4. Generate Executive Summary & Risk Level
        summary_text, risk_level = agent.generate_executive_summary(
            pr.get("title", ""), result.files_reviewed, result.findings
        )

        # 5. Save results & calculate verdict
        verdict = result.github_event()
        db.complete_review(
            review_id, pr.get("title", ""), verdict,
            result.files_reviewed, result.files_skipped,
            summary_text=summary_text, risk_level=risk_level,
        )

        for finding in result.findings:
            db.add_finding(
                review_id, finding.file_path, finding.line,
                finding.severity.value, finding.category.value,
                finding.message, finding.suggestion,
            )

        # 6. Dispatch Webhook Alerts (Slack / Discord)
        try:
            review_dict = db.get_review(review_id) or {}
            webhook_alerts.send_review_alerts(review_dict, review_dict.get("findings", []))
        except Exception as we:
            log.warning("Webhook alerts dispatch failed: %s", we)

        # 5. Emit completed event
        _emit(
            q, "complete", "Review complete!", 100,
            review_id=review_id, verdict=verdict, total_findings=len(result.findings)
        )
        log.info("Review #%d completed: %s (%d findings)", review_id, verdict, len(result.findings))

    except Exception as e:
        log.exception("Background review #%d failed", review_id)
        db.update_review_status(review_id, "failed", str(e))
        q.put({"type": "error", "message": str(e)})


def _emit(q: queue.Queue, event_type: str, message: str, progress: int, **extra):
    """Push an SSE event to the queue."""
    event = {"type": event_type, "message": message, "progress": progress, **extra}
    q.put(event)


# ---------------------------------------------------------------------------
# Main Entry Point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    missing = config.validate()
    if missing:
        raise SystemExit(f"Missing required config: {', '.join(missing)} — see .env.example")
    log.info("🦅 CodeHawk AI Turbo starting on http://localhost:%d", config.FLASK_PORT)
    app.run(host="0.0.0.0", port=config.FLASK_PORT, debug=False, threaded=True)
