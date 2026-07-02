"""
Helpers for parsing GitHub's unified-diff patches and figuring out which
line numbers in the NEW file are valid targets for an inline review comment.

GitHub's "create review comment" API only accepts a `line` that corresponds
to a line shown in the diff (an added or context line on the RIGHT side).
If a finding points at a line outside that set, GitHub rejects the whole
review submission with a 422 — so every finding must be validated against
this set before being submitted.
"""

from unidiff import PatchSet
from unidiff.errors import UnidiffParseError


def valid_comment_lines(patch_text: str) -> set[int]:
    """
    Return the set of new-file line numbers that GitHub will accept a
    review comment on, given one file's unified diff patch text.
    """
    if not patch_text:
        return set()

    # unidiff expects a full patch with a file header; GitHub's per-file
    # `patch` field omits it, so a minimal one is synthesized here.
    wrapped = f"--- a/file\n+++ b/file\n{patch_text}\n"

    try:
        patch = PatchSet(wrapped)
    except UnidiffParseError:
        return set()

    valid_lines: set[int] = set()
    for patched_file in patch:
        for hunk in patched_file:
            for line in hunk:
                # Added and unchanged context lines are valid RIGHT-side
                # comment targets; pure removals (target_line_no is None) are not.
                if not line.is_removed and line.target_line_no is not None:
                    valid_lines.add(line.target_line_no)
    return valid_lines


def nearest_valid_line(target: int, valid_lines: set[int]) -> int | None:
    """
    If `target` isn't directly commentable, snap to the closest valid line
    instead of silently dropping a real finding. Returns None only if
    there are no valid lines at all (e.g. an unparseable patch).
    """
    if not valid_lines:
        return None
    if target in valid_lines:
        return target
    return min(valid_lines, key=lambda ln: abs(ln - target))


def render_numbered_diff(patch_text: str) -> str:
    """
    Render a unified diff with explicit [N] line-number markers on every
    commentable line, so the LLM grounds its findings in real line numbers
    instead of guessing — small models drift badly on line numbers without this.
    """
    if not patch_text:
        return ""

    wrapped = f"--- a/file\n+++ b/file\n{patch_text}\n"
    try:
        patch = PatchSet(wrapped)
    except UnidiffParseError:
        return patch_text  # fall back to the raw patch if it won't parse

    out_lines = []
    for patched_file in patch:
        for hunk in patched_file:
            for line in hunk:
                text = line.value.rstrip("\n")
                if not text and line.value == "\n":
                    continue
                if line.is_added:
                    if line.target_line_no is None:
                        continue
                    marker = f"[{line.target_line_no:>4}]"
                    prefix = "+ "
                elif line.is_removed:
                    marker = "      "
                    prefix = "- "
                else:  # context
                    if line.target_line_no is None:
                        continue
                    marker = f"[{line.target_line_no:>4}]"
                    prefix = "  "
                out_lines.append(f"{marker} {prefix}{text}")
    return "\n".join(out_lines)
