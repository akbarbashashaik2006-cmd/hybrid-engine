"""
Rulebook Engine for CodeHawk AI.

Loads custom repository rules from `.codehawk.yml` or defaults to enforce
team-specific architectural, style, and security guidelines.
"""

from pathlib import Path

DEFAULT_RULES = [
    "1. SECURITY: Zero-tolerance for hardcoded secrets, plain-text passwords, or unescaped SQL strings.",
    "2. ASYNC/IO: All database, network, and file I/O must be non-blocking/async where applicable.",
    "3. ERROR HANDLING: Always wrap external API requests in try/except blocks with clear error context.",
    "4. TYPE SAFETY: Prefer explicit type annotations or strict parameters.",
]


def load_rulebook(repo_path: Path | None = None) -> list[str]:
    """Load custom rules from `.codehawk.yml` inside repo_path if present, else return default rules."""
    if repo_path and repo_path.exists():
        rule_file = repo_path / ".codehawk.yml"
        if rule_file.exists():
            try:
                lines = []
                for line in rule_file.read_text(encoding="utf-8").splitlines():
                    cleaned = line.strip()
                    if cleaned and not cleaned.startswith("#"):
                        lines.append(cleaned)
                if lines:
                    return lines
            except Exception:
                pass
    return DEFAULT_RULES


def format_rules_for_prompt(rules: list[str]) -> str:
    """Format rulebook lines into a clear prompt block."""
    if not rules:
        return ""
    formatted = "\n".join(f"- {r}" for r in rules)
    return f"\nTEAM & REPOSITORY CUSTOM RULEBOOK (MANDATORY ENFORCEMENT):\n{formatted}\n"
