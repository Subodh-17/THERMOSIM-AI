# THERMOSIM AI: security review

Threats considered: a forged or repeated worker message, a tampered model file, a user reading another user's run, and secrets in logs.

- Worker messages are signed and cannot be replayed. Files are checked by checksum.
- Model files are opened in PyTorch's safe mode.
- No secret was found in tracked files; the one match is text about hiding keys.
- 74 pinned Python packages were checked against the OSV database. One moderate advisory applies: Pillow 13.0.0, in a function the app does not use.
- npm audit: 0 known issues.

## Findings

None found.

## Evidence and limits

Work of 26 December 2026, on the branch `fix/engineering-excellence`, starting from commit `c0e28b0` and checked at `abf3b99`. Nothing was deployed. This was a code review with tests, not a penetration test. Nothing was attacked in production.
