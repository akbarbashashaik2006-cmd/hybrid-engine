"""
Webhook Alert Dispatcher for CodeHawk AI.

Sends rich real-time notifications to Slack, Discord, and Teams channels
when a PR review is completed or flags critical security issues.
"""

import os
import requests
import logging

log = logging.getLogger("codehawk")

SLACK_WEBHOOK_URL = os.getenv("SLACK_WEBHOOK_URL", "")
DISCORD_WEBHOOK_URL = os.getenv("DISCORD_WEBHOOK_URL", "")


def send_review_alerts(review: dict, findings: list[dict]):
    """Send rich notification payloads to configured Slack & Discord webhooks."""
    pr_title = review.get("pr_title", "PR Audit")
    pr_url = review.get("pr_url", "")
    verdict = review.get("verdict", "COMMENT")
    risk_level = review.get("risk_level", "LOW")
    owner = review.get("owner", "")
    repo = review.get("repo", "")
    pr_number = review.get("pr_number", "")

    critical_cnt = sum(1 for f in findings if f.get("severity") == "critical")

    # 1. Dispatch Slack Notification
    if SLACK_WEBHOOK_URL:
        _send_slack(pr_title, pr_url, owner, repo, pr_number, verdict, risk_level, critical_cnt, len(findings))

    # 2. Dispatch Discord Notification
    if DISCORD_WEBHOOK_URL:
        _send_discord(pr_title, pr_url, owner, repo, pr_number, verdict, risk_level, critical_cnt, len(findings))


def _send_slack(title, url, owner, repo, number, verdict, risk, critical, total):
    try:
        color = "#ef4444" if risk == "HIGH" else "#f97316" if risk == "MEDIUM" else "#10b981"
        payload = {
            "attachments": [
                {
                    "color": color,
                    "title": f"🦅 CodeHawk AI Audit — {title}",
                    "title_link": url,
                    "text": f"Reviewed *{owner}/{repo}#{number}*\n*Verdict:* `{verdict}` | *Risk Level:* `{risk}`\nFound *{total}* issue(s) (*{critical}* Critical).",
                    "footer": "CodeHawk AI Security Engine",
                }
            ]
        }
        requests.post(SLACK_WEBHOOK_URL, json=payload, timeout=5)
    except Exception as e:
        log.warning("Slack alert failed: %s", e)


def _send_discord(title, url, owner, repo, number, verdict, risk, critical, total):
    try:
        color = 15684420 if risk == "HIGH" else 16347670 if risk == "MEDIUM" else 1095905
        payload = {
            "embeds": [
                {
                    "title": f"🦅 CodeHawk AI Audit — {title}",
                    "url": url,
                    "color": color,
                    "description": f"Repository: `{owner}/{repo}#{number}`\nVerdict: **{verdict}** | Risk: **{risk}**\nFound **{total}** issue(s) (**{critical}** Critical).",
                    "footer": {"text": "CodeHawk AI Automated Reviewer"},
                }
            ]
        }
        requests.post(DISCORD_WEBHOOK_URL, json=payload, timeout=5)
    except Exception as e:
        log.warning("Discord alert failed: %s", e)
