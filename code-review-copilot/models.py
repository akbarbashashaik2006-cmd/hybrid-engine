"""
Core data structures shared across the Code Review Copilot pipeline.
"""

from dataclasses import dataclass, field
from enum import Enum


class Severity(str, Enum):
    CRITICAL = "critical"   # security vuln, will break in prod
    MAJOR = "major"         # likely bug, logic error
    MINOR = "minor"         # style, maintainability
    NIT = "nit"             # nitpick, optional


class Category(str, Enum):
    SECURITY = "security"
    BUG = "bug"
    PERFORMANCE = "performance"
    STYLE = "style"


@dataclass
class FileDiff:
    """A single changed file in a pull request, with its unified diff patch."""
    path: str
    patch: str                  # raw unified diff text from GitHub's API
    status: str                 # "added" | "modified" | "removed" | "renamed"
    additions: int
    deletions: int

    @property
    def is_reviewable(self) -> bool:
        # Removed files, and patches GitHub omits (binary, too large), can't carry a line comment.
        return self.status != "removed" and bool(self.patch)


@dataclass
class Finding:
    """A single issue the review agent found in a file."""
    file_path: str
    line: int                   # line number in the NEW version of the file
    severity: Severity
    category: Category
    message: str
    suggestion: str = ""

    def to_github_comment(self) -> dict:
        body = f"**[{self.severity.value.upper()} · {self.category.value}]** {self.message}"
        if self.suggestion:
            body += f"\n\n```suggestion\n{self.suggestion}\n```"
        return {"path": self.file_path, "line": self.line, "side": "RIGHT", "body": body}


@dataclass
class ReviewResult:
    """Aggregated output of reviewing an entire pull request."""
    findings: list[Finding] = field(default_factory=list)
    files_reviewed: int = 0
    files_skipped: int = 0

    @property
    def has_critical(self) -> bool:
        return any(f.severity == Severity.CRITICAL for f in self.findings)

    @property
    def counts_by_severity(self) -> dict[str, int]:
        counts = {s.value: 0 for s in Severity}
        for f in self.findings:
            counts[f.severity.value] += 1
        return counts

    def github_event(self) -> str:
        """Decide the GitHub review verdict based on what was found."""
        if self.has_critical:
            return "REQUEST_CHANGES"
        if self.findings:
            return "COMMENT"
        return "APPROVE"

    def summary_body(self, pr_title: str) -> str:
        counts = self.counts_by_severity
        lines = [
            f'### Code Review Copilot — review of "{pr_title}"',
            "",
            f"Reviewed {self.files_reviewed} file(s), skipped {self.files_skipped}.",
            "",
            f"- Critical: {counts['critical']}",
            f"- Major: {counts['major']}",
            f"- Minor: {counts['minor']}",
            f"- Nit: {counts['nit']}",
        ]
        if not self.findings:
            lines += ["", "No issues found. Looks good to merge."]
        return "\n".join(lines)
