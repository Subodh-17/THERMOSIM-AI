import sys
sys.path.insert(0, r"F:\wce 2027 thermosim AI\tests")
import _e2e_support

_orig = _e2e_support.ManagedProcess.stop

def _stop(self, timeout=10.0):
    if self.name == "vite-preview":  # injected: cleanup of one server raises without stopping it
        raise RuntimeError("injected stop failure")
    return _orig(self, timeout)

_e2e_support.ManagedProcess.stop = _stop
