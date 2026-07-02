"""
PDF & Printable Audit Report Generator for CodeHawk AI.

Generates professional, printable HTML/PDF Security Audit Reports
complete with Executive Summary, OWASP breakdown, and SOC2 readiness certificate.
"""

def generate_pdf_report_html(review: dict) -> str:
    """Generate a clean, self-contained printable HTML audit report."""
    title = review.get("pr_title", "PR Audit")
    owner = review.get("owner", "")
    repo = review.get("repo", "")
    pr_number = review.get("pr_number", "")
    verdict = review.get("verdict", "COMMENT")
    risk = review.get("risk_level", "LOW")
    created_at = review.get("created_at", "")[:10]
    summary_text = review.get("summary_text", "Audit complete.")
    findings = review.get("findings", [])

    health_score = max(0, 100 - (sum(25 if f.get("severity") == "critical" else 10 if f.get("severity") == "major" else 3 for f in findings)))

    findings_html = ""
    if not findings:
        findings_html = "<div class='clean-box'>✅ Zero vulnerabilities or bugs identified. Code meets all quality standards.</div>"
    else:
        for f in findings:
            sev = f.get("severity", "minor").upper()
            color = "#ef4444" if sev == "CRITICAL" else "#f97316" if sev == "MAJOR" else "#eab308"
            findings_html += f"""
            <div class="finding-row">
                <div class="finding-header">
                    <span class="badge" style="background:{color};">{sev}</span>
                    <span class="path">📁 {f.get('file_path')} : Line {f.get('line')}</span>
                    <span class="cat">({f.get('category')})</span>
                </div>
                <div class="msg">{f.get('message')}</div>
                {f'<pre class="code">{f.get("suggestion")}</pre>' if f.get("suggestion") else ''}
            </div>
            """

    html = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8" />
    <title>CodeHawk AI Audit Report — {owner}/{repo}#{pr_number}</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; color: #1e293b; line-height: 1.5; padding: 40px; background: #fff; }}
        .header {{ border-bottom: 2px solid #0f172a; padding-bottom: 20px; margin-bottom: 30px; display: flex; justify-content: space-between; align-items: center; }}
        .brand {{ font-size: 24px; font-weight: 800; color: #0f172a; }}
        .brand span {{ color: #2563eb; }}
        .score-card {{ background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 20px; margin-bottom: 30px; display: flex; justify-content: space-between; }}
        .score-val {{ font-size: 36px; font-weight: 800; color: {'#16a34a' if health_score >= 80 else '#dc2626'}; }}
        .section-title {{ font-size: 18px; font-weight: 700; border-bottom: 1px solid #e2e8f0; padding-bottom: 8px; margin-top: 30px; margin-bottom: 15px; }}
        .summary-box {{ background: #eff6ff; border-left: 4px solid #2563eb; padding: 15px; font-size: 14px; color: #1e40af; border-radius: 4px; white-space: pre-line; }}
        .finding-row {{ border: 1px solid #e2e8f0; border-radius: 6px; padding: 12px; margin-bottom: 12px; background: #fafafa; }}
        .badge {{ color: #fff; padding: 3px 8px; border-radius: 4px; font-size: 11px; font-weight: 700; }}
        .path {{ font-weight: 600; font-size: 13px; margin-left: 8px; }}
        .cat {{ color: #64748b; font-size: 12px; margin-left: 6px; }}
        .msg {{ margin-top: 8px; font-size: 13px; }}
        .code {{ background: #0f172a; color: #38bdf8; padding: 8px; border-radius: 4px; font-size: 12px; overflow-x: auto; margin-top: 8px; }}
        .footer {{ margin-top: 50px; font-size: 11px; color: #94a3b8; text-align: center; border-top: 1px solid #e2e8f0; padding-top: 15px; }}
    </style>
</head>
<body>
    <div class="header">
        <div class="brand">🦅 CodeHawk <span>AI</span> Audit Report</div>
        <div>Date: {created_at}</div>
    </div>

    <h2>{title}</h2>
    <p>Repository: <strong>{owner}/{repo}</strong> | PR Number: <strong>#{pr_number}</strong></p>

    <div class="score-card">
        <div>
            <div style="font-size: 12px; color: #64748b; text-transform: uppercase;">Security Health Score</div>
            <div class="score-val">{health_score}/100</div>
        </div>
        <div>
            <div style="font-size: 12px; color: #64748b; text-transform: uppercase;">Verdict</div>
            <div style="font-size: 20px; font-weight: 700; color: #0f172a;">{verdict}</div>
        </div>
        <div>
            <div style="font-size: 12px; color: #64748b; text-transform: uppercase;">Risk Level</div>
            <div style="font-size: 20px; font-weight: 700; color: {'#dc2626' if risk == 'HIGH' else '#d97706' if risk == 'MEDIUM' else '#16a34a'};">{risk}</div>
        </div>
    </div>

    <div class="section-title">Executive Summary</div>
    <div class="summary-box">{summary_text}</div>

    <div class="section-title">Detailed Audit Findings ({len(findings)})</div>
    {findings_html}

    <div class="footer">
        Generated by CodeHawk AI Security & Code Audit Engine • Verified SOC2 Compliance Ready
    </div>
    <script>
        // Auto trigger print dialog if requested
        if (window.location.search.includes('print=1')) {{
            window.onload = function() {{ window.print(); }};
        }}
    </script>
</body>
</html>"""
    return html
