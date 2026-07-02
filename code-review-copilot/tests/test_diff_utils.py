"""
Standalone tests for diff_utils — no network, no LLM, no GitHub needed.
Run with: python -m pytest tests/test_diff_utils.py -v
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from diff_utils import nearest_valid_line, render_numbered_diff, valid_comment_lines

# A realistic per-file `patch` string as returned by GitHub's
# "List pull request files" endpoint (no a/ b/ headers — GitHub omits them).
# Hunk header math: old file shows 3 context + 1 removed = 4 lines ("-10,4"),
# new file shows 3 context + 4 added = 7 lines ("+10,7").
SAMPLE_PATCH = (
    "@@ -10,4 +10,7 @@ def process(items):\n"
    "     total = 0\n"
    "     for item in items:\n"
    "-        total += item.value\n"
    "+        if item is None:\n"
    "+            continue\n"
    "+        total += item.value * item.weight\n"
    '+        log.debug("added %s", item)\n'
    "     return total\n"
)


def test_valid_lines_excludes_pure_removals():
    lines = valid_comment_lines(SAMPLE_PATCH)
    # The removed line ("total += item.value") must not be commentable.
    assert 10 in lines  # context line "total = 0"
    assert 11 in lines  # context line "for item in items:"


def test_valid_lines_includes_additions():
    lines = valid_comment_lines(SAMPLE_PATCH)
    assert {12, 13, 14, 15}.issubset(lines)


def test_valid_lines_includes_trailing_context():
    lines = valid_comment_lines(SAMPLE_PATCH)
    assert 16 in lines  # "return total"


def test_valid_lines_count_is_exact():
    # 2 leading context + 4 added + 1 trailing context = 7 commentable lines.
    # The removed line contributes nothing.
    assert valid_comment_lines(SAMPLE_PATCH) == {10, 11, 12, 13, 14, 15, 16}


def test_empty_patch_returns_empty_set():
    assert valid_comment_lines("") == set()


def test_unparseable_patch_returns_empty_set():
    assert valid_comment_lines("not a real diff at all") == set()


def test_nearest_valid_line_exact_match():
    valid = {10, 11, 12, 15, 16}
    assert nearest_valid_line(12, valid) == 12


def test_nearest_valid_line_snaps_to_closest():
    valid = {10, 11, 12, 15, 16}
    assert nearest_valid_line(13, valid) == 12  # 13 is 1 away from 12, 3 away from 15
    assert nearest_valid_line(14, valid) == 15  # 14 is 2 away from 12, 1 away from 15


def test_nearest_valid_line_empty_set_returns_none():
    assert nearest_valid_line(5, set()) is None


def test_render_numbered_diff_marks_every_commentable_line_once():
    rendered = render_numbered_diff(SAMPLE_PATCH)
    valid = valid_comment_lines(SAMPLE_PATCH)
    # exactly one [N] marker per commentable line, none on the removed line
    assert rendered.count("[") == len(valid)


def test_render_numbered_diff_preserves_code_content():
    rendered = render_numbered_diff(SAMPLE_PATCH)
    assert "if item is None:" in rendered
    assert "total += item.value * item.weight" in rendered


if __name__ == "__main__":
    import subprocess

    result = subprocess.run(["python", "-m", "pytest", __file__, "-v"], cwd=Path(__file__).parent.parent)
    sys.exit(result.returncode)
