# TASK 006 — Package 2T Verification Evidence

**Verified against:** `17f40a498bea2a4e776cf219288caa1631394e9d` (`master`) after all Package 2T code and test edits.

---

## 1. `N-M1` — `CheckpointCache` Single-Snapshot Invariance & Concurrency Proof

Verified via `tests/test_package2t_remediation.py::test_nm1_checkpoint_cache_single_snapshot_and_toctou` and inspection of [`src/thermosim/backend/core.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/core.py#L123-L327):

- **Zero post-hash disk reopen:** `load_pinn_checkpoint` is no longer imported or called in `core.py`. `CheckpointCache.get` calls `.read_bytes()` once per load on `model.pt` and `manifest.json`, computes SHA-256 digests (`ckpt_sha`, `man_sha`) from those in-memory buffers, and passes them directly to `_load_snapshot` (`torch.load(io.BytesIO(pt_bytes), map_location="cpu", weights_only=True)`).
- **Simulated `A -> B -> A` mid-load disk swap invariance:** Intercepting `_load_snapshot` to overwrite `model.pt` on disk with zeroed/alien weights (`B`) during deserialization left the returned cached model weights matching canonical checkpoint `A` and its `checkpoint_sha256` with zero digest-vs-weight split.
- **Fail-closed eviction & timestamp-preserved reload:** Corrupt `model.pt` bytes and missing `model.pt` paths evict all cached CPU/device entries and raise cleanly without serving stale entries; timestamp-preserved disk replacement reloads the new weights cleanly under SHA-256 keying.
- **Concurrent reader + atomic `os.replace` swapper:** 4 concurrent reader threads racing against an atomic `os.replace` writer switching between distinct models never observed a mismatch between `checkpoint_sha256` and loaded model parameter tensors.

---

## 2. `N-M2` — Numerical 201-vs-401 Energy Refinement Gate Proof

Verified via `tests/test_package2t_remediation.py::test_nm2_numerical_201_vs_401_refinement_and_regression`, live API catalog/detail/run probe, and [`src/thermosim/backend/validation.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/validation.py#L159-L254):

- **Canonical 5-case refinement verification (all pass cleanly):**
  - `Case-0`: `nt_levels = [101, 201, 401]`, `gated_value = 0.00016784629775103203`, `rel_change_last_two = 0.0013352914758308217` -> `ok`
  - `Case-1A`: `nt_levels = [101, 201, 401]`, `gated_value = 0.00719181845401111`, `rel_change_last_two = 0.031011150371835924` -> `ok`
  - `Case-1B`: `nt_levels = [101, 201, 401]`, `gated_value = 1.7509539226253897e-05`, `rel_change_last_two = 7.242215526799921e-07` -> `ok`
  - `Case-2A`: `nt_levels = [101, 201, 401]`, `gated_value = 0.0003999256114223012`, `rel_change_last_two = 0.10612676704954883` (`abs_change = 4.24e-5 <= abs_tol = 1e-3`) -> `ok` (ADR-020 `0.1 pp` floor holds)
  - `Case-2B`: `nt_levels = [101, 201, 401]`, `gated_value = 0.00418786301267891`, `rel_change_last_two = 0.0029747748814532692` -> `ok`
- **Adversarial failure & insufficient-evidence rejections observed in `test_nm2_...`:**
  - `9x` disagreement (`v201` vs `v401`) with spoofed `converged: True` and `gated_value = 0.009` -> rejected as `fail` across unit assessment and FastAPI catalog / detail / simulation run routes (`scientifically_validated: False`).
  - `[3, 401]`, `[400, 401]`, `[101, 401]`, `[201, 201, 401]`, `[201, 401, 601]`, missing `max_imbalance`, mismatched `gated_value != max_imbalance[idx(401)]`, relaxed `rel_tol = 10.0`, relaxed `abs_tol = 0.05`, string `"true"`, and negative imbalance values -> all rejected as `insufficient_evidence`.
  - Boundary checks at exact `abs_tol = 1e-3` floor and `10%` relative tolerance limit pass as expected.

---

## 3. Live API 6-Case Canonical Parity & Caveat Preservation Probe

Executed via `TestClient(create_app())` across `/api/simulations/cases`, `/run` (`wait_for_completion=true`), `/metadata`, and `/compare` at each case's `validated_resolution`:

| Case | Mode / Resolution | `overall_status` | Live `rel_l2` (delta T) | Canonical `rel_l2` (delta T) | `live_l_inf` | `delta_u_rel_diff_at_final` | `checkpoint_sha256` prefix | Caveats Observed |
|---|---|---|---|---|---|---|---|---|
| `Case-0` | `pinn_pretrained` (`101 x 201`) | `pass` | `0.0004755` | `0.0004680` | `0.0004828` | `1.539e-05` | `ad97c249596f86f7` | `[]` |
| `Case-1A` | `pinn_pretrained` (`101 x 201`) | `pass_with_limitations` | `0.0016616` | `0.0019985` | `8.470 K` | `0.0012557` | `19023c61bb93d593` | IC corner `8.47 K` + early `Delta U` `5.92%` |
| `Case-1B` | `pinn_pretrained` (`101 x 201`) | `pass` | `0.0002936` | `0.0002937` | `0.0951` | **`null`** (valid `Delta U = 0` steady/null case) | `281d1f6f46f0c331` | `[]` |
| `Case-1C` | `reference` (`101 x 201`) | `reference_only` | `null` | `null` | `null` | `null` | `null` | Reference-only (`scientifically_validated: false`) |
| `Case-2A` | `pinn_pretrained` (`101 x 101 x 101`) | `pass` | `0.0008521` | `0.0008521` | `0.2343 K` | `9.476e-05` | `4f3faa2575fb99dd` | `[]` |
| `Case-2B` | `pinn_pretrained` (`101 x 101 x 101`) | `pass_with_limitations` | `0.0030524` | `0.0030524` | `2.001 K` | `0.0021648` | `67861bf81e55c8f6` | IC wall smoothing `0.907 K` + early `Delta U` `3.11%` |

---

## 4. Baseline & Protected-Path Integrity Checks

- **Git branch:** `master` (`git branch --show-current`)
- **HEAD commit:** `17f40a498bea2a4e776cf219288caa1631394e9d` (`git rev-parse HEAD`)
- **Problem Statement PDF SHA-256 (`WCE_Hackathon_2027_PS3.pdf`):** `7011A8E7FC28B11E97426488B4785C0573D0DCE86CCD58A3BD3D43033B7A35CF`
- **Protected-path diff check:** `git diff --quiet 17f40a4 -- src/thermosim/physics src/thermosim/pinn src/thermosim/reference src/thermosim/parallel experiments docs` -> `protected_exit=0`
