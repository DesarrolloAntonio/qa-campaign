"""Every test, a class per process, a few at a time. Fails unless every test that exists was run."""
import concurrent.futures
import os
import re
import subprocess
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
JOBS = int(os.environ.get("QA_TEST_JOBS") or min(os.cpu_count() or 1, 6))


def cases(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from cases(item)
        else:
            yield item


def run(name):
    r = subprocess.run([sys.executable, "-m", "unittest", "-v", name], cwd=HERE, text=True,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    ran = re.findall(r"^Ran (\d+) tests? in", r.stdout, re.M)
    return r.returncode, int(ran[-1]) if ran else 0, r.stdout


def main():
    os.chdir(HERE)
    sys.path.insert(0, HERE)
    expected = {}
    for case in cases(unittest.defaultTestLoader.discover(HERE, pattern="test_*.py", top_level_dir=HERE)):
        # A module that does not import is one `unittest.loader._FailedTest` here.
        name = f"{type(case).__module__}.{type(case).__qualname__}"
        if type(case).__name__ == "_FailedTest":
            sys.exit(f"cannot load {case.id()}:\n{case._exception}")
        expected[name] = expected.get(name, 0) + 1
    if not expected:
        sys.exit("no tests found")
    started, bad, total = time.time(), [], 0
    with concurrent.futures.ThreadPoolExecutor(JOBS) as pool:
        jobs = {pool.submit(run, n): n for n in sorted(expected, key=expected.get, reverse=True)}
        for job in concurrent.futures.as_completed(jobs):
            name = jobs[job]
            code, ran, output = job.result()
            total += ran
            print(output, flush=True)
            if code or ran != expected[name]:
                bad.append(f"{name}: exit {code}, ran {ran} of {expected[name]}")
    wanted = sum(expected.values())
    print(f"Ran {total} of {wanted} tests in {time.time() - started:.1f}s, {JOBS} at a time")
    if bad or total != wanted:
        sys.exit("FAILED\n  " + "\n  ".join(bad))
    print("OK")


if __name__ == "__main__":
    main()
