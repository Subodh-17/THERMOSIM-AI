# TASK 006 Package 1: Independent Review of Test Infrastructure Hygiene

**Date:** 2026-12-15 · **Baseline:** `a181693` · **Reviewed:** the Package 1 working tree (uncommitted) · **Gap register items:** G-05, G-06
**Reviewer role:** independent. I did not write this code. Every claim below was reproduced or checked against the code, not taken from the implementation report.

**Verdict: APPROVED WITH MINOR FINDINGS** (see section 6). There are no Critical or High findings. One Medium finding concerns how the evidence is packaged and should be fixed before commit.

---

## 1. Scope and method

**Diff reviewed.** `git diff a181693` (`.gitignore`, `tests/test_frontend_e2e.py`) plus the untracked files `tests/_e2e_support.py`, `tests/test_test_infrastructure.py`, `tests/fixtures/historical_evidence_sha256.json`, `reports/TASK_006_PACKAGE_1_TEST_HYGIENE_REPORT.md` and `reports/task006_package1_evidence/`.

**Environment.** Windows 11 (10.0.26300), Python 3.11.0 run through the venv launcher `.venv/Scripts/python.exe`, psutil 7.2.2, Node v22.18.0, Playwright with the Edge channel.

**Rules followed.** Workspace implementation files were not modified. SHA-256 of the files at the end of the review: `_e2e_support.py` 7062f0f6…, `test_test_infrastructure.py` 88d626bf…, `test_frontend_e2e.py` 56ddbbf1…, fixture 33556d41…, `.gitignore` 030b10bf…. No git state was changed. All mutation and failure-injection work used copies in the scratch directory
`C:\Users\Subodh\AppData\Local\Temp\claude\s\575115057217\scratchpad\review_p1\` (abbreviated `$S` below). Experiments that needed the evidence folders used **copies** of the screenshots. I terminated only processes my own runs had started, by pid, after checking each one's command line (`$S/kill_mine.py`).

**Reviewer tooling (all in `$S`):**

| Script | Purpose |
|---|---|
| `hist_check.sh` | Hashes every file in the two evidence folders at `a181693` via `git show a181693:<path>` and compares (a) the working file and (b) the fixture value. Also counts files and runs `git status` on both folders |
| `scan.py`, `diff_scan.py` | Snapshot of node/python/msedge/esbuild/cmd processes (pid and create time) and listening ports, before and after each scenario. Excludes the scanner itself and its parents |
| `job_probe.py` | Independent Job Object probes on a scratch copy of `_e2e_support.py` (byte-identical, same SHA-256): struct layout, flag read-back, handle inheritability, containment rate, race demonstration, hard kill of the **real** interpreter with and without the job |
| `mutate.py` | 24 mutants. Each runs the 7 infrastructure tests in a self-contained scratch tree; REPO_ROOT and ARTIFACT_ROOT resolve to the scratch tree |
| `e2e_run.py` + `plug/inject.py` | Runs the **unmodified** workspace E2E test. A `-p inject` pytest plugin outside the repo injects failures. After each run the script checks rc, manifest, leaks (processes created after start), bystanders, listeners, historical hashes against git blobs, temporary dist removal, and whether `frontend/dist` changed |
| `extra_checks.py` | Run-id collisions across 8 processes, pruning edge cases, path-guard variants (against a scratch copy of the evidence folder), `free_port` pair collisions |

---

## 2. Reproducible evidence table

`PY` = `.venv/Scripts/python.exe`, run from the workspace root unless stated otherwise. Logs and JSON output are in `$S/logs/`.

| # | Check | Command | Observed result | Pass/Fail |
|---|---|---|---|---|
| 1 | Historical hashes against the **committed blobs** (not only the fixture) | `bash $S/hist_check.sh` (before, during and after all runs) | 17 files at `a181693`; 0 mismatches between working file, `git show` blob and fixture; 17 files on disk; `git status` clean on both folders. Re-run after every scenario below gave the same result | PASS |
| 2 | Full suite | `PY -m pytest -p no:cacheprovider` | **86 passed in 176.97 s**, rc=0. No new processes or listeners afterwards (`diff_scan`: NEW [], NEW LISTEN []) | PASS |
| 3 | Standalone E2E, run A | `PY $S/e2e_run.py normalA` | 1 passed in 45.93 s; 11 screenshots in run dir; `outcome=passed`, `leaked=[]`; 3 servers + build all `job_object=true`, `leaked_pids=[]`; temp dist removed; `frontend/dist` unchanged; 0 leaks, 0 bystanders killed | PASS |
| 4 | Standalone E2E, run B | `PY $S/e2e_run.py normalB` | 1 passed in 45.51 s; same checks clean | PASS |
| 5 | E2E while `npm run build` ×3 loops on `frontend/dist` | `PY $S/e2e_run.py concurrent concurrent_build` | E2E 1 passed in 48.94 s; 6 production builds ran meanwhile (5 rc=0, 1 rc=1 `EBUSY` from two **npm builds colliding with each other** on `frontend/dist/favicon.svg`, after the E2E build had finished). `frontend/dist` content identical to the pre-review build (`diff dist_pre.txt dist_post.txt`) | PASS (see I-08) |
| 6 | Two E2E runs at the same time | two background `PY -m pytest tests/test_frontend_e2e.py` | Both 1 passed (45.70 s and 45.74 s). Distinct run dirs created in the same second (`…064307Z-000051fefbcd54a0` / `…8128`); both `leaked=[]`; no new processes or listeners | PASS |
| 7 | Failure: exception after both servers ready | `e2e_run.py inj_raise_after_ready raise_after_ready` | 1 failed (RuntimeError), manifest `outcome=RuntimeError`, both servers stopped rc=15, `leaked=[]`, dist removed, no leaks | PASS |
| 8 | Failure: backend cannot import app | `… badbackend` | Fails fast with uvicorn's "Could not import module" in the message (log tail); backend rc=3; preview stopped; clean | PASS |
| 9 | Failure: frontend port already held | `… portclash` | vite `--strictPort` exits rc=1; `wait_http_ok` fails fast with the log tail; clean | PASS |
| 10 | Failure: isolated build fails | `… buildfail` | `AssertionError: Isolated frontend build failed (rc=1)` with the injected stderr; no servers started; clean. Manifest `build` is `null` (see L-04) | PASS |
| 11 | Missing prerequisite: no Node | `… nonode` | `Prerequisite missing: Node.js is not on PATH…`; clean | PASS |
| 12 | Ctrl+C equivalent (KeyboardInterrupt in main thread at 33 s) | `… inj_kbint kbint:33` | rc=2; manifest `outcome=KeyboardInterrupt`, both servers stopped, `leaked=[]`, dist removed; 0 leaked processes (Edge and Playwright driver included) | PASS (closes the implementer's untested risk #6) |
| 13 | Hard kill of the **real** pytest interpreter (not the venv launcher) while Edge, Playwright driver, uvicorn, vite preview and esbuild were live | `PY $S/e2e_run.py hardkill hardkill` | All 15 processes in the tree at kill time gone (pid check); no new listeners; manifest absent; 5 MB temp `dist` left behind (documented risk) | PASS |
| 14 | Job Object struct layout and flags | `PY $S/job_probe.py layout` | `sizeof(EXTENDED)=144`, `sizeof(BASIC)=64`, `LimitFlags` offset 16 (matches the x64 SDK layout); `QueryInformationJobObject` reads back `0x2000`; job handle **not** inheritable; root is in the job; dies on close | PASS |
| 15 | Natural containment rate | `PY $S/job_probe.py containment 20` | venv launcher → real python child in the job 20/20; node that spawns a child **as its first statement** → child in the job 20/20 | PASS |
| 16 | Pre-assignment race (forced) | `PY $S/job_probe.py race` (assignment delayed 1.5 s) | Grandchild **not** in job; survives closing the job handle; cleaned up by reviewer | Confirms L-01 under injected delay |
| 17 | Hard kill of the real owner, job enabled vs. disabled | `job_probe.py hardkill_real` / `hardkill_real_nojob` | With job: child and grandchild die. Without job: 4 processes survive (killed by reviewer). So the venv launcher's own job (SILENT_BREAKAWAY_OK) does **not** mask the mechanism; the package's Job Object is what does the work | PASS |
| 18 | Mutation testing (24 mutants) | `PY $S/mutate.py` | 18 of 23 non-identity mutants killed; identity mutant 7/7 passed. Survivors: M02, M06 (equivalent), M15, M16, M19. See section 4.4 | PASS with gaps (L-03) |
| 19 | Flakiness of the infrastructure tests | `PY -m pytest tests/test_test_infrastructure.py` ×5 | 7 passed every time (1.51–1.62 s) | PASS |
| 20 | Run-id collisions | `PY $S/extra_checks.py` (8 processes × 250) | 2000 created, 2000 unique, each process's ids sorted; prune kept exactly the newest 10 of the 2000 | PASS |
| 21 | Path guard variants (scratch copy of the evidence folder) | same | Blocked: exact, dir, UPPER-CASE, `..` traversal, nested new subdir, trailing-dot dir, **junction**. Allowed: `\\localhost\C$\…` UNC and `\\?\` prefix (I-01); sibling `…005C_new` correctly allowed | PASS with Info |
| 22 | Pruning edge cases | same | keep=0 removes all; keep=-5 removes all; a dir with a locked file is reported removed but still exists (L-05) | Info / Low |
| 23 | `free_port()` pair collisions | same | 0 identical pairs out of 5000 | PASS |
| 24 | Browser steps unchanged | `git diff a181693 -- tests/test_frontend_e2e.py` | Every removed line is screenshot path, server launch/readiness/teardown, the `frontend/dist` precondition, the hard-coded `channel="msedge"`, or the print label. All `page.*` steps and assertions are unchanged; assertion/interaction count 71 → 70 (the removed `dist_index.is_file()` assert) | PASS |
| 25 | Implementer's evidence packaging | `git check-ignore -v reports/task006_package1_evidence/*.log` | `pytest_full.log`, `failure.log`, `interrupt.log` matched by `.gitignore:37 *.log` | **FAIL (M-01)** |
| 26 | No reviewer leftovers | `PY $S/scan.py` at end | python/node/msedge/esbuild count back to baseline (4); no marked processes | PASS |

New listeners seen mid-review (14334, 51024, 59554, 61577) belong to the user's VS Code (`Code.exe`, started during the review). They are not related to the tests.

---

## 3. Findings

"Confirmed" means I reproduced it. "Theoretical" means it was reasoned from the code and not observed as a failure.

| ID | Severity | File:line | Finding | Status |
|---|---|---|---|---|
| M-01 | **Medium** | `.gitignore:37` (`*.log`) | The three evidence logs the report cites (`reports/task006_package1_evidence/pytest_full.log`, `failure.log`, `interrupt.log`) are git-ignored. A normal `git add reports/` silently leaves them out, so the committed evidence would not contain the full-suite, failure and interrupt logs. **Fix:** rename to `.txt`, add a `!reports/task006_package1_evidence/*.log` negation, or `git add -f` | Confirmed (`git check-ignore`) |
| L-01 | Low | `tests/_e2e_support.py:120-122` | The process starts running before `AssignProcessToJobObject`. Anything it spawns in that gap is outside the job and survives a hard kill of the owner. (The documented risk.) | Confirmed only with an injected 1.5 s delay (#16). Natural rate 0/40 escapes (#15), so it is theoretical in practice. Fix if ever needed: `CREATE_SUSPENDED` + resume, or `PROC_THREAD_ATTRIBUTE_JOB_LIST` |
| L-02 | Low | `tests/test_frontend_e2e.py:296-304` | If any `srv.stop()` raises in `finally`, the remaining servers are not stopped, the temp `dist` is not removed, `run_manifest.json` is not written, and the reported failure becomes the stop error. The original exception only shows up as chained context. Processes then live until the pytest process exits; in a full-suite run that means the rest of the session. The Job Object then kills them | Confirmed by injection (`inj_stopraise`: reported `OSError`, manifest None, dist kept; no process left after exit). The trigger (psutil `AccessDenied` etc. on an own child) is unlikely |
| L-03 | Low | `tests/test_test_infrastructure.py` (whole file) | Mutation gaps: **M16** (`leaked_pids` always `[]`) survives, so the leak reporter, which is the E2E's last line of defence at `test_frontend_e2e.py:303`, is never shown to detect a leak. **M19** (pid-reuse/create-time guard removed) survives. **M02/M15** (root-only kill, no descendant tracking) survive because the Job Object masks them on Windows, so tree termination is effectively untested (it matters on POSIX and in the L-01 window) | Confirmed (mutation) |
| L-04 | Low | `tests/test_frontend_e2e.py:92,300` | The leak check covers only `manifest["processes"]`. The isolated build's `leaked_pids` (`manifest["build"]`) is recorded but never fails the test. On build failure the build record is not saved at all (`build: null`). The log path is only in the exception text | Confirmed by code reading and the `buildfail` run. No build leak was observed |
| L-05 | Low | `tests/_e2e_support.py:284-285`; `tests/test_frontend_e2e.py:299` | `rmtree(..., ignore_errors=True)` hides cleanup failures. `prune_runs` reports a directory as removed when it still exists, and temp-dist removal failures are not recorded in the manifest | Confirmed (locked-file test, #22) |
| L-06 | Low | `tests/_e2e_support.py:77-98` | A Job Object failure degrades silently. `_kill_on_close_job_for` returns `None` with no error or `GetLastError`, `_close_job` ignores return values, and the E2E never asserts `job_object is True` (only the orphan unit test does). On a host where nesting is refused, hard-kill protection disappears with only a `false` in the manifest | Theoretical |
| I-01 | Info | `tests/_e2e_support.py:269-273` | `assert_not_historical` does not block `\\localhost\C$\…` UNC or `\\?\`-prefixed aliases of the evidence folder. No code builds such paths (the E2E uses fixed `shot_dir / name`) | Confirmed in scratch. No exposure |
| I-02 | Info | `tests/_e2e_support.py:283`; `tests/test_frontend_e2e.py:44,81` | `THERMOSIM_E2E_KEEP_RUNS<=0` deletes every run, including a concurrently running E2E's dir and the `dist` it is serving. A non-integer value breaks collection. Prune runs before the new dir is created, so 11 dirs remain, not 10 | Confirmed (#22) |
| I-03 | Info | `tests/_e2e_support.py:312` | The isolated build calls `vite build` only. `npm run build` also runs `tsc --noEmit`. The E2E no longer implicitly requires a type-clean tree (the old flow served an `npm run build` output) | Confirmed by reading `frontend/package.json` |
| I-04 | Info | `tests/test_test_infrastructure.py:96-135` | When the mechanism under test is broken, the tests leave sleeping grandchildren behind (bounded by `sleep(120)`), because their own cleanup uses `ManagedProcess`. Seen during mutation runs; I killed them by pid | Confirmed |
| I-05 | Info | `tests/test_test_infrastructure.py:78-93` | The "cleanup on exception" test calls `mp.stop()` in its own `finally`. It does not exercise the E2E's `finally`/manifest path. That path is covered by my injections #7–#12 | Confirmed by reading |
| I-06 | Info | `reports/task006_package1_evidence/normal2.json`, `p1_verify.py` | The concurrent-build claim has no supporting artifact: `p1_verify.py` contains no build-loop logic, and `normal2.json` records only the scenario name. There is no `normal1` evidence file. Both claims were independently reproduced here (#3–#5) | Confirmed |
| I-07 | Info | `tests/_e2e_support.py:100-106` | The POSIX path (no job, tree termination only) is untested. Hard-kill protection does not exist there. Documented | Theoretical |
| I-08 | Info | `frontend/` (outside the package) | Concurrent `npm run build` processes collide **with each other** on `frontend/dist` (`EBUSY`). This existed before the package; the E2E is unaffected | Confirmed (#5) |
| I-09 | Info | `tests/_e2e_support.py:186`, manifest | Servers are always stopped with `TerminateProcess` (rc=15 for uvicorn and vite), never gracefully. Harmless for these servers | Confirmed |

**Note on pruning.** My runs pruned the implementer's earlier `test-artifacts/e2e/20261215T0610…–0620…` directories. This is the designed behaviour (git-ignored, keep 10), and the copies they relied on are in `reports/task006_package1_evidence/`.

---

## 4. Assessment by objective

### 4.1 Historical evidence integrity: **Met**
- All 17 working files match the `a181693` blobs byte for byte (`git show`), and the fixture matches the blobs. Checked before, during and after the 86-test suite, 13 E2E runs (normal, concurrent, injected failures, KeyboardInterrupt, hard kill) and the mutation runs. `git status` was clean on both folders throughout.
- No code in `tests/` writes into `reports/`. The only screenshot sink is `run_dir/screenshots`, guarded by `assert_not_historical` on the run dir and the shot dir. The guard resolves case, `..`, trailing dots, nested subdirs and junctions correctly. UNC and `\\?\` aliases are not blocked (I-01, unreachable).
- `test_retained_historical_qa_evidence_is_unchanged` caught modified, added, deleted and added-subdirectory cases on copies (E01–E04).
- Run ids: 2000 concurrent creations in 8 processes, all unique and ordered. Pruning keeps exactly the newest N and leaves non-matching names alone (M10/M11/M12/M13 killed).

### 4.2 Windows process lifecycle: **Met (minor gaps)**
- The ctypes layout matches the SDK on x64. Flag `0x2000` (`KILL_ON_JOB_CLOSE`) reads back. The handle is non-inheritable, so a child cannot keep the job alive. The access mask (`SET_QUOTA|TERMINATE`) is correct. The handle is owned by the `ManagedProcess`, closed in `stop()` and otherwise by process exit.
- Containment: 40/40 natural spawns were in the job, including node spawning a child on its first line and the venv launcher's real-interpreter child.
- Cleanup was verified normal (#3, #4, #6), exceptional (#7–#11), KeyboardInterrupt (#12) and hard kill of the **real** interpreter (#13, #17). The hard kill included Edge, the Playwright driver and esbuild.
- I independently ruled out the concern that the venv launcher's own job, not the package's, does the work: with the package's job disabled, killing the real owner leaves 4 survivors (#17), and the unit test catches that mutant (M01).
- Ownership: create-time-checked psutil handles. Bystanders were never touched in any scenario, and the M14 mutant (kills the test's other children) is caught. Pid-reuse protection is correct by design (`psutil.is_running`) but untested (M19).
- The pre-assignment race is real but needs scheduler-level delay to show up (L-01).

### 4.3 Build isolation: **Met**
- Each run builds into `test-artifacts/e2e/<run_id>/dist` and serves from there. `frontend/dist` content was byte-identical before and after all my runs, and the E2E passed while 6 production builds rewrote `frontend/dist`. Two E2Es in parallel both passed. The temp dist was removed in every non-hard-kill scenario.
- Build failure and missing Node / missing `node_modules/vite` give clear messages. The build record is lost on failure (L-04). Type-checking is no longer part of the E2E path (I-03).

### 4.4 Test correctness: **Mostly met**
Mutation results (`$S/mut/results.json`):

| Mutant | Killed by |
|---|---|
| M01 no job / M07 wrong access mask | orphan, hard-kill |
| M03 no job + root-only kill | exception, orphan, hard-kill |
| M04 `_close_job` no-op | orphan |
| M05 no KILL_ON_JOB_CLOSE flag | hard-kill |
| M08/M09 guard disabled / exact-only | run-dir test |
| M10–M13 prune / run-id mutants | run-dir test |
| M14 kills unrelated children | bystander |
| M17 flush after close | exception |
| M18 prerequisite message | prerequisite test |
| E01–E04 evidence modify/add/delete/subdir | historical-hash test |
| **Survived:** M02 root-only kill, M15 no descendant tracking (masked by the job), M16 leak reporter always empty, M19 no create-time check, M06 (equivalent: close alone kills) | — (L-03) |

Browser steps and assertions are unchanged (#24). Flakiness: infra tests 5/5, E2E 6/6 passing runs with stable timings (overview ≈1.3 s, Case-2B ≈0.88 s). Ports: 0/5000 pair collisions; a held port fails fast. The remaining TOCTOU between `free_port()` and the server's bind is theoretical.

### 4.5 Evidence integrity: **Met, with one packaging defect**
- Reported 86 passed: **reproduced** (86 passed, 176.97 s vs reported 177.3 s). Standalone E2E: **reproduced** ×2 standalone, plus ×1 concurrent-build and ×2 parallel, all passing. Manifests show `leaked: []` and `job_object: true` for all servers and builds. No server, Node, Playwright or browser processes leaked in any scenario.
- The implementer's hard-kill evidence killed the venv **launcher**. My stronger variant, which kills the real interpreter, also passes.
- Three cited logs are git-ignored (M-01). The concurrent-build claim has no artifact in the evidence folder (I-06).

### 4.6 Code quality: **Good, minor issues**
The code is small and readable. Ownership is explicit. Output goes to log files instead of an unread pipe. Readiness checks fail fast with the log tail. The manifest is useful. Weak spots: a raising `stop()` in the `finally` loop (L-02), silent Job Object degradation (L-06), errors hidden by `ignore_errors` (L-05), build leaks not part of the leak gate (L-04), and the untested POSIX path (I-07). No Windows API misuse found: argtypes/restype are set for pointer-sized handles, and `SetInformationJobObject` uses class 9 with the correct size.

---

## 5. Recommended follow-ups

1. **Before commit (M-01):** make the three `.log` evidence files committable (rename or negation rule).
2. Wrap each `srv.stop()` in its own `try` and always write the manifest (L-02). Include `manifest["build"]` in the leak gate, and record the build failure in the manifest (L-04).
3. Add one unit test that makes `leaked_pids` non-empty, for example a process that ignores termination with the job disabled through monkeypatch. Add one POSIX-style test with the job monkeypatched off, to cover tree termination (L-03).
4. Raise or warn when `job_object` is false on Windows (L-06). Record `dist_removed` in the manifest (L-05). Clamp `KEEP_RUNS >= 1` (I-02).

None of these block the package goals (G-05, G-06), which are achieved.

---

## 6. Acceptance decision

**APPROVED WITH MINOR FINDINGS**

The package does what G-05 and G-06 require. The E2E no longer writes to TASK 005B/005C evidence: all 17 files are unchanged against the committed blobs after every scenario. It no longer depends on a shared `frontend/dist`: it passed while production builds rewrote it, and in parallel with another E2E. It does not leak server, Node, Playwright or browser processes in normal, failure, KeyboardInterrupt or hard-kill scenarios. I reproduced the full suite (86 passed) and the standalone E2E. The single Medium finding (M-01) is an evidence-packaging issue, fixable with a rename. The Low findings are robustness and test-coverage gaps, not defects in the delivered guarantees.

**Reviewer processes not cleaned up:** none. Six mutant-run leftovers (sleeping test grandchildren) and four `hardkill_real_nojob` survivors were killed by pid after their command lines were checked. The final scan matches the pre-review baseline.
