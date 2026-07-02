"""
Hybrid Static Analysis Guardrail Engine for CodeHawk AI.

Runs deterministic AST & Regex security scanners on file diffs in 0.01 seconds
to detect critical security vulnerabilities, hardcoded secrets, and unsafe patterns
before passing context to the AI model.
"""

import ast
import re
from models import Category, Finding, Severity

# Secret & Credential Patterns
SECRET_PATTERNS = [
    (r"(?i)(aws_access_key_id|aws_secret_access_key)\s*[:=]\s*['\"][A-Za-z0-9/+=]{16,}['\"]", "Hardcoded AWS Credential detected"),
    (r"(?i)(api[_-]?key|secret[_-]?key|auth[_-]?token|bearer)\s*[:=]\s*['\"][A-Za-z0-9_\-]{16,}['\"]", "Hardcoded API Key or Secret Token detected"),
    (r"-----BEGIN (RSA|OPENSSH|EC|PRIVATE) KEY-----", "Hardcoded Private Key detected"),
    (r"(?i)password\s*[:=]\s*['\"][^'\"]{4,}['\"]", "Hardcoded Plaintext Password detected"),
]

# Unsafe Code Patterns
UNSAFE_PATTERNS = [
    (r"\beval\s*\(", "Use of `eval()` allows dangerous arbitrary code execution", Severity.CRITICAL, Category.SECURITY),
    (r"\bexec\s*\(", "Use of `exec()` allows dangerous arbitrary code execution", Severity.CRITICAL, Category.SECURITY),
    (r"subprocess\.(Popen|run|call)\(.*shell\s*=\s*True", "Subprocess execution with `shell=True` is vulnerable to Command Injection", Severity.CRITICAL, Category.SECURITY),
    (r"pickle\.loads\s*\(", "Insecure deserialization using `pickle.loads()` is vulnerable to Remote Code Execution (RCE)", Severity.CRITICAL, Category.SECURITY),
    (r"SELECT\s+.*\s+FROM\s+.*(\+|\%|\.format|f['\"]).*", "Possible SQL Injection via raw string formatting", Severity.CRITICAL, Category.SECURITY),
    (r"\.innerHTML\s*=", "Direct assignment to `innerHTML` is vulnerable to Cross-Site Scripting (XSS)", Severity.MAJOR, Category.SECURITY),
    (r"except:\s*pass", "Silently swallowing all exceptions with bare `except: pass` hides critical runtime bugs", Severity.MINOR, Category.BUG),
]


def scan_patch(file_path: str, patch: str, valid_lines: set[int]) -> list[Finding]:
    """Perform fast deterministic static security and bug analysis on diff lines."""
    if not patch or not valid_lines:
        return []

    findings = []
    lines_in_patch = _parse_numbered_lines(patch)

    for line_no, content in lines_in_patch.items():
        if line_no not in valid_lines:
            continue

        # 1. Secret scanning
        for pattern, msg in SECRET_PATTERNS:
            if re.search(pattern, content):
                findings.append(Finding(
                    file_path=file_path,
                    line=line_no,
                    severity=Severity.CRITICAL,
                    category=Category.SECURITY,
                    message=f"[STATIC SECURITY GUARD] {msg}",
                    suggestion="# Move sensitive credentials to environment variables (.env)",
                ))

        # 2. Unsafe code patterns
        for pattern, msg, severity, category in UNSAFE_PATTERNS:
            if re.search(pattern, content):
                findings.append(Finding(
                    file_path=file_path,
                    line=line_no,
                    severity=severity,
                    category=category,
                    message=f"[STATIC GUARD] {msg}",
                    suggestion="",
                ))

    # 3. Python AST Check if file is python
    if file_path.endswith(".py"):
        ast_findings = _scan_python_ast(file_path, patch, valid_lines)
        findings.extend(ast_findings)

    return findings


def _parse_numbered_lines(patch: str) -> dict[int, str]:
    """Extract line_no -> line_content mapping for added/context lines."""
    result = {}
    current_target_line = 0

    for line in patch.splitlines():
        if line.startswith("@@"):
            # Parse hunk header e.g. @@ -10,4 +10,7 @@
            match = re.search(r"\+(\d+)", line)
            if match:
                current_target_line = int(match.group(1)) - 1
            continue

        if line.startswith("+") and not line.startswith("+++"):
            current_target_line += 1
            result[current_target_line] = line[1:]
        elif not line.startswith("-"):
            current_target_line += 1
            result[current_target_line] = line[1:] if line.startswith(" ") else line

    return result


def _scan_python_ast(file_path: str, patch: str, valid_lines: set[int]) -> list[Finding]:
    """Parse python code snippet with AST to detect syntax errors or structural bugs."""
    lines_map = _parse_numbered_lines(patch)
    code_text = "\n".join(lines_map.values())
    if not code_text.strip():
        return []

    findings = []
    try:
        tree = ast.parse(code_text)
        # Check for bare excepts via AST
        for node in ast.walk(tree):
            if isinstance(node, ast.ExceptHandler) and node.type is None:
                # Find line number if available
                lineno = getattr(node, "lineno", None)
                target_line = lineno if (lineno and lineno in valid_lines) else next(iter(valid_lines), 1)
                findings.append(Finding(
                    file_path=file_path,
                    line=target_line,
                    severity=Severity.MINOR,
                    category=Category.BUG,
                    message="AST Guard: Bare `except:` block catches SystemExit & KeyboardInterrupt; catch `Exception` instead.",
                    suggestion="except Exception as e:",
                ))
    except SyntaxError:
        # Ignore AST syntax errors for diff fragments
        pass

    return findings
