"""Run a harness script with a clock that jumps instead of waiting: `python3 fastclock.py ui.py <args>`.

`time.sleep(s)` returns at once and `time.time()` moves forward by `s`, so a loop that polls "every
0.5 s for 5 s" makes the same polls and reaches the same deadline — only nobody waits for it. It lives
here and not in harness/: a switch in ui.py that skips waiting is a switch a real campaign could set,
and there the waits are for a device that really is slow.

The one caller that really sleeps is `subprocess`, which polls a child while it waits for it: that is a
wait on this computer, not on a device. When the clock jumped for it too, a loaded computer moved it by
minutes and a live claim looked stale (14 of 600 runs).
"""
import os
import runpy
import sys
import time

_real, _real_sleep, _skipped = time.time, time.sleep, [0.0]


def _sleep(seconds):
    if sys._getframe(1).f_globals.get("__name__") == "subprocess":
        return _real_sleep(seconds)
    _skipped[0] += seconds


time.sleep = _sleep
time.time = lambda: _real() + _skipped[0]
sys.argv = sys.argv[1:]
sys.path[0] = os.path.dirname(os.path.abspath(sys.argv[0]))
runpy.run_path(sys.argv[0], run_name="__main__")
