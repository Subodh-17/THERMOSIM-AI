import psutil
me = psutil.Process(); skip = {me.pid, *(p.pid for p in me.parents())}
hits = [(p.pid, p.info["name"], " ".join(p.info["cmdline"])[:120]) for p in psutil.process_iter(["name", "cmdline"])
        if p.pid not in skip and p.info["cmdline"] and any(m in " ".join(p.info["cmdline"]) for m in ("test-artifacts", "thermosim.backend.app"))]
print("server leaks:", hits)
