"""Test-only launcher observing OS handles for the batch supervisor's direct children."""
import ctypes
import json
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from app import evaluation, evaluation_batch

registry, log, *args = sys.argv[1:]
evaluation.REGISTRY = Path(registry)
events = []


class ObservedProcess(subprocess.Popen):
    def __enter__(self):
        process = super().__enter__()
        handle = ctypes.c_void_p(int(self._handle))
        pid = ctypes.windll.kernel32.GetProcessId(handle)
        assert pid == self.pid
        events.append(dict(event="start",pid=pid,plugin_dir=self.args[-1],time_ns=time.monotonic_ns()))
        return process

    def __exit__(self, *args):
        result = super().__exit__(*args)
        code = ctypes.c_ulong()
        assert ctypes.windll.kernel32.GetExitCodeProcess(ctypes.c_void_p(int(self._handle)),ctypes.byref(code))
        assert code.value != 259  # STILL_ACTIVE
        events.append(dict(event="exit",pid=self.pid,code=code.value,time_ns=time.monotonic_ns()))
        return result


subprocess.Popen = ObservedProcess
try:
    code = evaluation_batch.main(args)
finally:
    Path(log).write_text(json.dumps(events,indent=2),"utf8")
raise SystemExit(code)
