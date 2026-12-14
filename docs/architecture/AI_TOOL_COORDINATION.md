# AI Tool Inspection & Allocation Strategy — THERMOSIM AI

**Status:** Phase 1 Coordination Governance  
**Rule:** Do not assume undocumented capabilities; avoid multiple agents editing the same files simultaneously.

---

## 1. Audited AI Tool & Plugin Capabilities

| Tool / Platform | Audited State | Verified Capabilities | Verified Gaps / Constraints |
|---|---|---|---|
| **Antigravity Hydrogen** | **Active** (running Gemini 4 Hydrogen (High)) | Multi-step coding, file editing, PowerShell execution, `invoke_subagent` / `define_subagent` orchestration, background task monitoring, PDF/image inspection, MCP tools. | Session context window limits require compact reading & clean milestone handoffs (`PROGRESS.md`). |
| **EGM Plugin** (`v0.1.0`) | **Installed & Active** | Provides 7 workflow skills (`egm-draft`, `egm-review`, `egm-review-loop`, `egm-drift-report`, `egm-resolve`, `egm-bootstrap`, `egm-brainstorm`) and 10 Goldfish fresh-context subagents (`egm-zoom-out`, `egm-comprehension`, `egm-design`, `egm-implementation-readiness`, `egm-codebase-details`, `egm-inventive-catalyst`, `egm-structural`, `egm-style`, `egm-synthesizer`, `egm-bootstrap-orchestrator`). | Reviewers operate in read-only fresh contexts (`Goldfish` protocol) and should audit specs/plans without concurrent code edits. |
| **Claude Pro Model** | **CLI Broken / UI Unverified** | `@anthropic-ai/claude-code` `v2.1.197` npm package is present, but `bin/claude.exe` is missing (`claude.exe.old.1797168997135` only). | `claude` CLI is currently non-functional (`CommandNotFoundException`); Claude Pro availability in the Antigravity UI model picker cannot be verified from workspace/CLI files and must not be assumed in automation scripts. |
| **AgentSkills** | **Active** | Built-in skills (`agy-customizations`, `antigravity_guide`, `generative_ui`, `plugin`, etc.) + plugin skills (`egm-*`, `ponytail-*`, `supabase`). | Must read `SKILL.md` before activating any specialized skill workflow. |
| **Graphify** (`0.9.129`) | **CLI Installed (Not Wired)** | `graphify.exe` (`0.9.129`) and npm `graphifyy` (`graphify`, `graphify-mcp`) are installed on the machine for structural knowledge-graph queries (`path`, `explain`, `section`, `diagnose multigraph`). | Not yet installed into `.gemini` skills (`graphify install` not run) and no `graphify-out/` graph exists in workspace yet. Useful once codebase grows beyond ~15+ modules. |
| **Ponytail** (`@dietrichgebert/ponytail v5.3.2`) | **Installed & Active** | Provides `ponytail` (minimalism/anti-bloat guidance), `ponytail-review` (holistic diff + connected-code review), `ponytail-audit` (whole-repo bug/security/load/bloat audit), `ponytail-debt`, `ponytail-gain`, `ponytail-help`. | Best used as a disciplined review & anti-overengineering gate on implemented code diffs. |

---

## 2. Role Allocation Strategy

| Engineering Role | Primary Owner / Tool | Supporting Tool / Subagent | Scope & Collision Prevention Rule |
|---|---|---|---|
| **1. Primary Implementation** | **Antigravity Hydrogen** (Primary Agent) | `ponytail` discipline (minimalism, no bloat) | Single-writer rule per workspace directory (`src/`, `backend/`, `frontend/`). If parallel subagents are ever spawned for disjoint modules (e.g., `frontend/` vs `backend/`), each subagent gets strictly disjoint directory ownership or an isolated `branch`/`share` workspace. |
| **2. Independent Specification Review** | **EGM Plugin** (`egm-review` / `egm-review-loop`) | `egm-zoom-out`, `egm-design`, `egm-comprehension`, `egm-implementation-readiness`, `egm-synthesizer` | Runs **read-only** against frozen spec/research markdown documents before coding starts. Synthesized findings are resolved solely by the primary coordinator into the spec. |
| **3. Mathematical Validation** | **Antigravity Hydrogen** + deterministic `pytest` numerical suite | `egm-codebase-details` + `research` subagent (read-only audit of equations vs code) | Mathematical equations are locked in `docs/validation/MATHEMATICAL_SPECIFICATION.md` first, then verified exclusively via executable tests (MMS, analytical comparison, FDM convergence, energy conservation). |
| **4. Code Review** | **Ponytail Review** (`ponytail-review` / `ponytail-audit`) + **EGM Drift Check** (`egm-drift-report`) | `egm-codebase-details` / `egm-zoom-out` | Runs post-implementation on committed or staged diffs in read-only inspection mode; fixes are applied sequentially by the Primary Implementation agent. |
| **5. Testing (Backend, Scientific, E2E)** | **Antigravity Hydrogen** running `pytest` (Python 3.11) + Playwright | Isolated test subagent owning `tests/` only | Test execution never edits `src/` concurrently; scientific tests use deterministic seeds and report exact measured metrics. |
| **6. Documentation & Traceability** | **Antigravity Hydrogen** + **EGM** (`egm-style`, `egm-structural`) | `graphify` (optional once codebase >15 modules) | `PROGRESS.md`, `DECISIONS.md`, and `docs/requirements/PS3_REQUIREMENTS_TRACEABILITY.md` are updated by the Primary Coordinator at milestone boundaries only. |

---

## 3. Concurrency & Anti-Collision Rules

1. **No simultaneous multi-agent writes to the same file:** Only one agent may write to a given file path at a time.
2. **Read-only reviewers first:** EGM Goldfish reviewers and `ponytail-review` operate strictly on read-only snapshots.
3. **Branch/Worktree isolation if parallelizing implementation:** Any concurrent coding subagent must use `Workspace="branch"` or `"share"` (git worktree) or strictly disjoint directory scopes (`backend/` vs `frontend/`), merged sequentially by the coordinator.
4. **No unverified tool assumptions:** Do not depend on `claude` CLI (broken binary) or unprovisioned Playwright browser caches without explicit setup verification first.
