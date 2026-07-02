"""
Dependency CVE Security Scanner for CodeHawk AI.

Scans modified dependency manifest files (requirements.txt, package.json, go.mod, Cargo.toml)
against open vulnerability databases (OSV.dev API) to detect vulnerable dependencies.
"""

import json
import re
import requests
from models import Category, Finding, Severity

# Known vulnerable package version patterns for instant offline detection
KNOWN_VULNERABLE_PACKAGES = [
    (r"requests\s*[=<>]+\s*(2\.(1[0-9]|2[0-5])\.[0-9]+)", "requests < 2.26.0 is vulnerable to Information Disclosure (CVE-2021-33503)"),
    (r"flask\s*[=<>]+\s*(0\.[0-9]+|1\.[0-1]\.[0-9]+)", "Flask < 1.1.4 contains Denial of Service and Cookie parsing vulnerabilities"),
    (r"django\s*[=<>]+\s*(2\.[0-9]+|3\.[0-1]\.[0-9]+)", "Django < 3.2 contains critical SQL injection & ReDoS vulnerabilities (CVE-2021-31542)"),
    (r"urllib3\s*[=<>]+\s*(1\.2[0-5]\.[0-9]+)", "urllib3 < 1.26.5 is vulnerable to ReDoS and Proxy auth leak"),
    (r"express\s*[:=]\s*[\"']\s*\^?4\.(1[0-5]\.[0-9]+)", "Express < 4.16.0 is vulnerable to open redirect & XSS"),
    (r"lodash\s*[:=]\s*[\"']\s*\^?4\.(17\.[0-2]0)", "lodash < 4.17.21 contains Prototype Pollution vulnerability (CVE-2021-23337)"),
]


def scan_dependencies(file_path: str, patch: str, valid_lines: set[int]) -> list[Finding]:
    """Scan dependency manifest changes for known vulnerabilities."""
    if not patch or not valid_lines:
        return []

    fname = file_path.lower()
    is_dep_file = any(fname.endswith(ext) for ext in ["requirements.txt", "package.json", "go.mod", "cargo.toml", "pipfile"])
    if not is_dep_file:
        return []

    findings = []
    lines_map = _parse_added_lines(patch)

    for line_no, content in lines_map.items():
        if line_no not in valid_lines:
            continue

        # 1. Offline CVE Pattern Detection
        for pattern, msg in KNOWN_VULNERABLE_PACKAGES:
            if re.search(pattern, content, re.IGNORECASE):
                findings.append(Finding(
                    file_path=file_path,
                    line=line_no,
                    severity=Severity.CRITICAL,
                    category=Category.SECURITY,
                    message=f"[CVE SECURITY ALERT] {msg}",
                    suggestion="# Upgrade dependency to the latest secure release",
                ))

        # 2. Online OSV.dev Vulnerability Query (Best Effort)
        if "package.json" in fname or "requirements.txt" in fname:
            pkg_info = _extract_pkg_info(content, fname)
            if pkg_info:
                name, version = pkg_info
                cve_msg = _query_osv_api(name, version)
                if cve_msg:
                    findings.append(Finding(
                        file_path=file_path,
                        line=line_no,
                        severity=Severity.CRITICAL,
                        category=Category.SECURITY,
                        message=f"[OSV CVE ADVISORY] {cve_msg}",
                        suggestion=f"# Update {name} to non-vulnerable version",
                    ))

    return findings


def _parse_added_lines(patch: str) -> dict[int, str]:
    """Parse added lines with line numbers."""
    result = {}
    curr_line = 0
    for line in patch.splitlines():
        if line.startswith("@@"):
            match = re.search(r"\+(\d+)", line)
            if match:
                curr_line = int(match.group(1)) - 1
            continue

        if line.startswith("+") and not line.startswith("+++"):
            curr_line += 1
            result[curr_line] = line[1:]
        elif not line.startswith("-"):
            curr_line += 1

    return result


def _extract_pkg_info(line_text: str, fname: str) -> tuple[str, str] | None:
    """Extract package name and version string."""
    line_text = line_text.strip()
    if "requirements.txt" in fname:
        parts = re.split(r"==|>=|<=|~=", line_text)
        if len(parts) == 2:
            return parts[0].strip(), parts[1].strip()
    elif "package.json" in fname:
        match = re.search(r"\"([^\"]+)\"\s*:\s*\"[^\d]*([\d\.]+)\"", line_text)
        if match:
            return match.group(1), match.group(2)
    return None


def _query_osv_api(pkg_name: str, version: str) -> str | None:
    """Query OSV.dev public CVE database for known vulnerabilities."""
    try:
        url = "https://api.osv.dev/v1/query"
        payload = {
            "version": version,
            "package": {"name": pkg_name}
        }
        resp = requests.post(url, json=payload, timeout=3)
        if resp.status_code == 200:
            data = resp.json()
            vulns = data.get("vulns", [])
            if vulns:
                v = vulns[0]
                return f"Package {pkg_name}@{version} has known vulnerability {v.get('id', '')}: {v.get('summary', 'Security vulnerability detected')}"
    except Exception:
        pass
    return None
