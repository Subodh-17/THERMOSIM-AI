"""M-2 in-process: duplicate prevention over repeated lifespans, root-configured hosts, unhandled exception logging and sanitization."""
import logging, sys
from fastapi.testclient import TestClient
if sys.argv[1] == "root": logging.basicConfig(level=logging.INFO, format="ROOT %(levelname)s %(name)s %(message)s")
from thermosim.backend import BackendSettings, create_app
lg = logging.getLogger("thermosim.backend")
for i in range(3):
    app = create_app(BackendSettings())
    with TestClient(app, raise_server_exceptions=False) as c:
        if i == 2:
            def boom(): raise RuntimeError(r"C:\secret\path\leak.txt")
            app.state.manager.health = boom
            r = c.get("/api/health"); print("PROBE unhandled ->", r.status_code, r.json(), file=sys.stderr)
print(f"PROBE mode={sys.argv[1]} handlers_on_thermosim.backend={len(lg.handlers)} root_handlers={len(logging.getLogger().handlers)} propagate={lg.propagate}", file=sys.stderr)
