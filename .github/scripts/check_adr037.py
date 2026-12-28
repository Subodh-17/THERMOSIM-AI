#!/usr/bin/env python3
"""ADR-037 commit-message guard: reject AI co-author trailers in commit messages."""

from __future__ import annotations

import re
import subprocess
import sys

AI_COAUTHOR_EMAIL_PATTERN = re.compile(
    r"^\s*co-authored-by\s*:.*<\s*("
    r"[^>]*(?:anthropic\.com|openai\.com|cursor\.sh|codeium\.com|devin\.ai|cognition\.ai|"
    r"windsurf\.com|sourcegraph\.com|github\.copilot)"
    r"|(?:copilot|claude|gemini|codex|cursor|devin|windsurf|codeium|cody|ai-assistant)"
    r"(?:\[bot\])?@[^>]*"
    r"|\d+\+(?:copilot|claude|gemini|codex|cursoragent|devin-ai-integration|coderabbitai)"
    r"(?:\[bot\])?@users\.noreply\.github\.com"
    r"|[^>]*(?:claude|copilot|chatgpt|codex|antigravity|gemini|ai[-_\s]?assistant)\[bot\]"
    r"[^>]*)\s*>",
    re.IGNORECASE | re.MULTILINE,
)

AI_COAUTHOR_NAME_PATTERN = re.compile(
    r"^\s*co-authored-by\s*:\s*("
    r"claude(?:\s+(?:opus|sonnet|haiku|code|\d[\d.]*))?"
    r"|github\s+copilot(?:\s+agent)?"
    r"|chatgpt|openai\s+codex|google\s+gemini|antigravity"
    r"|cursor\s+agent|devin\s+ai|windsurf|codeium|sourcegraph\s+cody"
    r"|ai[-_\s]?assistant"
    r")\s*<",
    re.IGNORECASE | re.MULTILINE,
)


def check_message(message: str, label: str = "<message>") -> list[str]:
    return [
        f"{label}: {line.strip()}"
        for line in message.splitlines()
        if AI_COAUTHOR_EMAIL_PATTERN.search(line) or AI_COAUTHOR_NAME_PATTERN.search(line)
    ]


def check_git_range(rev_range: str) -> list[str]:
    out = subprocess.check_output(
        ["git", "log", "--format=%H%x00%B%x1e", rev_range],
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    violations: list[str] = []
    for record in out.split("\x1e"):
        record = record.strip("\r\n")
        if not record:
            continue
        sha, _, body = record.partition("\x00")
        violations.extend(check_message(body, label=sha[:12]))
    return violations


def main(argv: list[str]) -> int:
    if len(argv) >= 2 and argv[1] == "--stdin":
        violations = check_message(sys.stdin.read(), label="stdin")
    elif len(argv) == 2:
        violations = check_git_range(argv[1])
    else:
        print("Usage: check_adr037.py <git-rev-range> | --stdin", file=sys.stderr)
        return 2
    if violations:
        print("ADR-037 violation: prohibited AI Co-Authored-By trailer(s) detected:", file=sys.stderr)
        for v in violations:
            print(f"  {v}", file=sys.stderr)
        return 1
    print("ADR-037 commit-message check passed (no AI Co-Authored-By trailers).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
