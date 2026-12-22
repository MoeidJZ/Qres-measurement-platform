"""
Run every simulator test (tests/test_*.py), each in its own process.

    python tests/run_all.py            # all tests (about 2 min)
    python tests/run_all.py 4port gui  # only the scripts whose name contains one of the words

The scripts are plain Python programs, not pytest modules. Exit code 0 = all passed.
The checks on the real instrument are in tests/hardware and are not run here.
"""
import glob
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    words = sys.argv[1:]
    scripts = [s for s in sorted(glob.glob(os.path.join(HERE, "test_*.py")))
               if not words or any(w in os.path.basename(s) for w in words)]
    failed = []
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    for s in scripts:
        name = os.path.basename(s)
        print(f"{name:36s} ", end="", flush=True)
        t0 = time.time()
        p = subprocess.run([sys.executable, s], cwd=HERE, env=env, encoding="utf-8",
                           errors="replace", stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        n = sum(line.startswith("  PASS") for line in p.stdout.splitlines())
        bad = [line for line in p.stdout.splitlines() if line.startswith("  FAIL")]
        print(f"{'ok    ' if p.returncode == 0 else 'FAILED'}  {n} passed, {len(bad)} failed"
              f"  ({time.time() - t0:.0f} s)", flush=True)
        if p.returncode != 0:
            failed.append(name)
            print("\n".join(bad or p.stdout.splitlines()[-15:]))
    print(f"\n{len(scripts) - len(failed)}/{len(scripts)} test scripts passed")
    return 1 if failed or not scripts else 0


if __name__ == "__main__":
    sys.exit(main())
