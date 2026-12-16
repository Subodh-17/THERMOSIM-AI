"""TASK 020 dependency DAG check: internal import graph of src/thermosim, cycles, and top-level torch importers.

Usage: python dependency_dag.py <repo_root>   (prints JSON; exit 1 if a module-level import cycle exists)
Module-level imports form the graph; imports inside functions (lazy) are listed separately, because they do not run
at import time and cannot create import-order cycles. `if TYPE_CHECKING:` imports are ignored (never executed).
"""
from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve() / "src"
mods: dict[str, Path] = {}
for p in (root / "thermosim").rglob("*.py"):
    parts = list(p.relative_to(root).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts = parts[:-1]
    mods[".".join(parts)] = p


def resolve(cur: str, is_pkg: bool, node: ast.ImportFrom) -> str | None:
    if node.level == 0:
        return node.module
    base = cur.split(".") if is_pkg else cur.split(".")[:-1]
    base = base[: len(base) - (node.level - 1)]
    return ".".join(base + ([node.module] if node.module else []))


def owner(name: str) -> str | None:
    while name:
        if name in mods:
            return name
        name = name.rpartition(".")[0]
    return None


graph: dict[str, set[str]] = {m: set() for m in mods}
lazy: dict[str, set[str]] = {m: set() for m in mods}
torch_top: set[str] = set()
for m, p in mods.items():
    tree = ast.parse(p.read_text(encoding="utf-8"))
    is_pkg = p.name == "__init__.py"
    top_level = set(map(id, tree.body))
    # walk module body, try/if blocks at top level count as module-level
    def walk(nodes, module_level):
        for n in nodes:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                walk(ast.iter_child_nodes(n), False); continue
            if isinstance(n, ast.ClassDef):
                walk(n.body, module_level); continue
            if isinstance(n, ast.If) and "TYPE_CHECKING" in ast.unparse(n.test):
                walk(n.orelse, module_level); continue  # type-only imports never execute at runtime
            targets: list[str] = []
            if isinstance(n, ast.Import):
                targets = [a.name for a in n.names]
            elif isinstance(n, ast.ImportFrom):
                base = resolve(m, is_pkg, n)
                if base:
                    targets = [base] + [f"{base}.{a.name}" for a in n.names]
            for t in targets:
                if t.split(".")[0] == "torch" and module_level:
                    torch_top.add(m)
                o = owner(t)
                if o and o != m:
                    (graph if module_level else lazy)[m].add(o)
            walk(ast.iter_child_nodes(n), module_level)
    walk(tree.body, True)

# Tarjan SCC for cycles
index, low, stack, on, sccs, i = {}, {}, [], set(), [], [0]
def strong(v):
    index[v] = low[v] = i[0]; i[0] += 1; stack.append(v); on.add(v)
    for w in graph[v]:
        if w not in index:
            strong(w); low[v] = min(low[v], low[w])
        elif w in on:
            low[v] = min(low[v], index[w])
    if low[v] == index[v]:
        comp = []
        while True:
            w = stack.pop(); on.discard(w); comp.append(w)
            if w == v: break
        if len(comp) > 1: sccs.append(sorted(comp))
sys.setrecursionlimit(10000)
for v in graph:
    if v not in index:
        strong(v)

# Package-init edges (pkg -> its own submodule) are not cycles in practice only if submodules don't import the pkg back;
# Tarjan reports them if they do, so a reported SCC is a real module-level cycle.
closure = {}
def reach(v, seen):
    for w in graph[v]:
        if w not in seen:
            seen.add(w); reach(w, seen)
    return seen
cloud_entry = ["thermosim.backend.hybrid_api", "thermosim.backend.hybrid_service", "thermosim.backend.hybrid_repo",
               "thermosim.backend.auth", "thermosim.backend.artifacts"]
cloud_closure = sorted(set().union(*(reach(e, {e}) for e in cloud_entry if e in graph)))
out = {
    "modules": len(mods),
    "module_level_edges": sum(len(v) for v in graph.values()),
    "lazy_edges": sum(len(v) for v in lazy.values()),
    "cycles": sccs,
    "top_level_torch_importers": sorted(torch_top),
    "cloud_control_plane_closure": cloud_closure,
    "torch_in_cloud_closure": sorted(set(cloud_closure) & torch_top),
}
print(json.dumps(out, indent=1))
sys.exit(1 if sccs or out["torch_in_cloud_closure"] else 0)
