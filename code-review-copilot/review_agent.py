"""
The core LLM agent: takes one file's diff plus relevant codebase context,
asks the local Ollama model to review it, and returns validated Finding
objects. This is the only file that talks to the LLM directly.
"""

import json
import re

import ollama

import config
from diff_utils import nearest_valid_line, render_numbered_diff, valid_comment_lines
from models import Category, Finding, Severity
from prompts import SYSTEM_PROMPT, build_review_prompt


class ReviewAgent:
    def __init__(self, model: str = config.OLLAMA_MODEL, host: str = config.OLLAMA_HOST):
        self.model = model
        self.client = ollama.Client(host=host)

    def review_file(self, file_path: str, patch: str, codebase_context: str, model_override: str | None = None) -> list[Finding]:
        valid_lines = valid_comment_lines(patch)
        if not valid_lines:
            return []  # nothing in this patch can carry a comment (e.g. binary file)

        numbered_diff = render_numbered_diff(patch)
        prompt = build_review_prompt(file_path, numbered_diff, codebase_context)

        chosen_model = model_override or self.model

        response = self.client.chat(
            model=chosen_model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            options={
                "temperature": 0.0,      # Deterministic, zero-creativity analysis
                "num_predict": 768,       # Cap max output tokens for speed
                "top_p": 0.9,
            },
        )
        raw = response["message"]["content"]
        return self._parse_findings(raw, file_path, valid_lines)

    def _parse_findings(self, raw: str, file_path: str, valid_lines: set[int]) -> list[Finding]:
        data = self._extract_json(raw)
        if data is None:
            return []

        findings = []
        for item in data.get("findings", []):
            try:
                line = nearest_valid_line(int(item["line"]), valid_lines)
                if line is None:
                    continue
                findings.append(Finding(
                    file_path=file_path,
                    line=line,
                    severity=Severity(item.get("severity", "minor")),
                    category=Category(item.get("category", "style")),
                    message=str(item.get("message", "")).strip(),
                    suggestion=str(item.get("suggestion", "")).strip(),
                ))
            except (KeyError, ValueError, TypeError):
                # One malformed finding shouldn't sink the whole file's review.
                continue
        return findings

    def generate_executive_summary(self, pr_title: str, files_reviewed: int, findings: list[Finding]) -> tuple[str, str]:
        """Generate a 3-bullet executive summary and risk level rating for tech leads & PMs."""
        critical_cnt = sum(1 for f in findings if f.severity == Severity.CRITICAL)
        major_cnt = sum(1 for f in findings if f.severity == Severity.MAJOR)

        if critical_cnt > 0:
            risk_level = "HIGH"
        elif major_cnt > 1:
            risk_level = "MEDIUM"
        else:
            risk_level = "LOW"

        if not findings:
            summary = (
                f"• Clean PR Submission: All {files_reviewed} file(s) reviewed passed quality and security audits.\n"
                f"• Zero Vulns Identified: No OWASP Top 10 vulnerabilities or logic bugs found.\n"
                f"• Approved for Merge: Recommended to proceed with merging into primary branch."
            )
        else:
            summary = (
                f"• PR Impact Audit: Reviewed {files_reviewed} file(s) and identified {len(findings)} total issue(s).\n"
                f"• Security & Logic Risk: Flagged {critical_cnt} critical security flaw(s) and {major_cnt} major bug(s).\n"
                f"• Action Items: Review inline suggestion snippets before merging."
            )

        return summary, risk_level

    @staticmethod
    def _extract_json(raw: str) -> dict | None:
        """Small models occasionally wrap JSON in markdown fences or add a
        stray sentence despite instructions — try a strict parse first,
        then fall back to extracting the outermost {...} block."""
        raw = raw.strip()
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            pass

        match = re.search(r"\{.*\}", raw, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                return None
        return None
