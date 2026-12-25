# THERMOSIM AI: AI slop

**Before 38.5, after 35** (0 is clean, 100 is worst). AI slop means code, text or claims that add volume but no value.

| Part | Most possible | Before | After |
|---|---|---|---|
| Look and wording | 15 | 4 | 3.5 |
| Substance behind the claims | 25 | 5 | 4.5 |
| Code | 20 | 9 | 8.5 |
| Documents | 15 | 11 | 9.5 |
| Usefulness | 15 | 7 | 7 |
| Engineering habits | 10 | 2.5 | 2 |

## Findings

### T3. The architecture page described a download path that does not exist (Medium, fixed)

- **Files:** docs/PROJECT_ARCHITECTURE.md, docs/GETTING_STARTED.md
- **Cause:** Written for a plan, not for the code.
- **Fix:** Download path and limits corrected.
- **Check:** read against the code

### T4. Self-awarded PASS marks, dead commit numbers and unclear origin (Medium, fixed)

- **Files:** README.md
- **Cause:** Old commit numbers were lost when the history was rewritten.
- **Fix:** Removed from the README, and the hackathon origin is stated.
- **Check:** read against the repository

### T5. About 250 process reports (Medium, open)

- **Files:** reports/
- **Cause:** Written after each task.
- **Status:** A warning page explains what they are. They stay because tests and checksum files refer to them.

### T7. The cloud part is larger than the need (Medium, open)

- **Files:** src/thermosim/backend/hybrid_repo.py (2,028 lines), services.py (2,485)
- **Cause:** The job queue exists twice: for SQLite and for PostgreSQL.
- **Status:** Can shrink once the new CI job has proved the PostgreSQL version.

### T8. No licence (Medium, open)

- **Files:** repository root
- **Cause:** The owner has not chosen one.
- **Status:** Owner's decision.

Safety checks, validation, tests and useful documents were not removed to lower the score.

## Evidence and limits

Work of 26 December 2026, on the branch `fix/engineering-excellence`, starting from commit `c0e28b0` and checked at `abf3b99`. Nothing was deployed. The score is a judgement; allow about 7 points either way. Unused imports were found with ruff.
