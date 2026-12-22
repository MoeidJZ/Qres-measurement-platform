"""
Runs the two scripts of tests/hardware against the simulator, so that they are
known to work before they are used on a real VNA: on the 2-port N5235A (S21) and
on both port pairs of a 4-port E5080B.
"""
import contextlib, glob, io, os, runpy, sys
import harness                      # paths, settings, temporary folder

from harness import FakePNAHandle, Resonator, fake_visa
from qcodes.instrument import Instrument

ok = True
def check(cond, msg):
    global ok
    print(("  PASS " if cond else "  FAIL ") + msg)
    ok &= bool(cond)
    if not cond:
        print("    " + text.replace("\n", "\n    "))

HW = os.path.join(harness.TESTS, "hardware")
A, B = Resonator(), Resonator(fr=5.123456789e9, absQc=1.5e5)

def run(script, handle, *args):
    """Run a script as from the command line; returns (exit code, its output)."""
    Instrument.close_all()
    argv, sys.argv = sys.argv, [script, "--address", "TCPIP0::fake::inst0::INSTR", *args]
    text = io.StringIO()
    try:
        with fake_visa(handle), contextlib.redirect_stdout(text):
            runpy.run_path(os.path.join(HW, script), run_name="__main__")
        return 0, text.getvalue()
    except SystemExit as e:
        return e.code or 0, text.getvalue()
    finally:
        sys.argv = argv

two = lambda: FakePNAHandle(resonator=A)
four = lambda: FakePNAHandle(resonator=A, resonator43=B, model="E5080B", options="4K0")
lw = A.fr / A.Ql(-20)
span = ["--fstart", f"{A.fr - 20 * lw:.0f}", "--fstop", f"{A.fr + 20 * lw:.0f}"]
for name, make, trace in (("N5235A", two, "S21"), ("E5080B", four, "S21"), ("E5080B", four, "S43")):
    out = harness.tmp(f"smoke_{name}_{trace}")
    h = make()
    code, text = run("pna_segment_smoke_test.py", h, "--trace", trace, "--out", out)
    check(code == 0 and {s[0] for s in h.sweep_log} == {trace} and not h.output,
          f"smoke test: {name} {trace} passes, RF off at the end")
    check(len(glob.glob(os.path.join(out, "*.log.txt"))) == 1
          and len(glob.glob(os.path.join(out, "*_traces.npz"))) == 1,
          f"smoke test: {name} {trace} log and traces written to the chosen folder")
    h = make()
    code, text = run("pna_segment_hw_test.py", h, *span, "--power", "-20", "--trace", trace)
    check(code == 0 and {s[0] for s in h.sweep_log} == {trace} and not h.output,
          f"segment/HPD check: {name} {trace} passes, RF off at the end")
h = two()
code, text = run("pna_segment_smoke_test.py", h, "--trace", "S43", "--out", harness.tmp("smoke_bad"))
check(code == 1 and h.sweeps == 0, "smoke test: S43 on a 2-port PNA is refused, nothing swept")

print("ALL PASS" if ok else "SOME FAILURES"); sys.exit(0 if ok else 1)
