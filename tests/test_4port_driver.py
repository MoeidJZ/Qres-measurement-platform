"""
4-port support of the driver, on simulated instruments: an E5080B (4 ports), a
4-port PNA-X, and the 2-port N5235A, which must behave as before.
"""
import sys
import harness                      # paths, settings, temporary folder
import numpy as np

from harness import FakePNAHandle, Resonator, fake_visa
from core.drivers.keysight_pna import (KeysightE5080B, KeysightN5235A, KeysightN5245A,
                                       PNAError, open_vna, ports_from_options)
from qcodes.instrument import Instrument

ok = True
def check(cond, msg):
    global ok
    print(("  PASS " if cond else "  FAIL ") + msg)
    ok &= bool(cond)

A = Resonator(fr=5.123456789e9)                    # chip on ports 1 -> 2
B = Resonator(fr=6.2e9, absQc=1.0e5, a=0.03)       # chip on ports 3 -> 4

def connect(**kw):
    Instrument.close_all()
    h = FakePNAHandle(resonator=A, **kw)
    with fake_visa(h):
        return h, open_vna("pna", "TCPIP0::fake::inst0::INSTR")

def sweep(pna):
    pna.auto_sweep(False); pna.sweep_mode("SING")
    while pna.sweep_mode() != "HOLD":
        pass
    return pna.magnitude(), pna.phase()

# ------------------------------------------------------------------ model choice
check(ports_from_options(["080", "216", "P02"], 4) == 2 and ports_from_options(["4K0"], 2) == 4
      and ports_from_options(["419", "080"], 2) == 4 and ports_from_options([], 2) == 2,
      "number of ports from the test-set option (216 -> 2, 4K0 and 419 -> 4)")
h, pna = connect(model="E5080B", options="4K0", resonator43=B)
check(type(pna) is KeysightE5080B and pna.nports == 4 and pna.max_freq == 20e9
      and pna.min_freq == 9e3 and pna.power.vals._min_value == -100,
      "E5080B opt. 4K0 -> KeysightE5080B, 4 ports, 9 kHz to 20 GHz, from -100 dBm")
check(pna.get_errors() == [], "connecting leaves no SCPI errors")
check([p.port for p in pna.ports] == [1, 2, 3, 4], "ports 1 to 4 available")

# ------------------------------------------------------------------ E5080B branches
for trace, chip, span in (("S43", B, 2e6), ("S21", A, 2e6)):
    pna.select_branch(trace); pna.power(-20)
    f = np.linspace(chip.fr - span, chip.fr + span, 801)
    pna.start(f[0]); pna.stop(f[-1]); pna.points(801); pna.output(True)
    mag, ph = sweep(pna)
    check(pna.trace() == trace and mag.size == ph.size == 801
          and abs(f[np.argmin(mag)] - chip.fr) < 50e3,
          f"{trace}: the dip is at the resonance of its own chip ({chip.fr/1e9:.3f} GHz)")
    check(h.sweep_log[-1] == (trace, -20.0, True), f"{trace}: source power is -20 dBm")

# someone switched the port coupling off at the front panel
h.coupled = False; h.port_power[3] = 0.0
pna.select_branch("S43"); pna.power(-60); sweep(pna)
check(h.sweep_log[-1] == ("S43", -60.0, True),
      "uncoupled port powers are coupled again: port 3 really gets -60 dBm")

# segment sweep (HPD) on S43
segs = [(6.1990e9, 6.1995e9, 11), (6.1995001e9, 6.2005e9, 401), (6.2005001e9, 6.2010e9, 11)]
stim = pna.set_segment_table(segs)
truth = np.concatenate([np.round(np.linspace(a, b, n)) for a, b, n in segs])
mag, _ = sweep(pna)
check(np.array_equal(stim, truth) and mag.size == truth.size,
      "S43 segment sweep: 64-bit stimulus and trace have every point")
pna.use_linear_sweep()
used = " ".join(h.log)
check("CALC:MEAS1:PAR" in used and "CALC:MEAS1:X?" in used and "CALC:MEAS1:DATA:FDATA?" in used
      and not any(c in used for c in ("CALC:PAR:MOD", "CALC:PAR:SEL", "SENS:X?", "CALC:DATA?")),
      "only commands listed for the E5080B are used")
check(pna.get_errors() == [], "no SCPI errors")

h.extra_traces = ["S11"]
check(pna.other_traces() == ["S11"], "a second trace in the channel is reported")
h.extra_traces = []

# a switch that does not happen must not go unnoticed
orig = h._set_sparam
pna.select_branch("S21"); h._set_sparam = lambda arg: None
try:
    pna.select_branch("S43"); check(False, "failed switch raises")
except PNAError as e:
    check("S43" in str(e), "failed switch raises instead of measuring the wrong chip")
h._set_sparam = orig

# ------------------------------------------------------------------ other models
h, pna = connect(model="N5245A", options="400,080", resonator43=B)
pna.select_branch("S43"); pna.power(-15)
pna.start(B.fr - 2e6); pna.stop(B.fr + 2e6); pna.points(401)
mag, _ = sweep(pna)
check(type(pna) is KeysightN5245A and pna.nports == 4 and pna.trace() == "S43"
      and abs(np.linspace(B.fr - 2e6, B.fr + 2e6, 401)[np.argmin(mag)] - B.fr) < 50e3,
      "4-port PNA-X: S43 measured with the N52xx commands")

h, pna = connect(model="N5232B", options="400", resonator43=B)
check(type(pna) is KeysightN5235A and pna.nports == 4, "other 4-port PNA-L: 4 ports from its option")

h, pna = connect(options="080,216,P02")
check(type(pna) is KeysightN5235A and pna.nports == 2, "N5235A: 2 ports, class as before")
n = len(h.log)
pna.select_branch("S21")
check(not any("COUP" in c for c in h.log[n:]), "N5235A: no port-coupling commands")
try:
    pna.select_branch("S43"); check(False, "S43 refused on a 2-port instrument")
except ValueError as e:
    check("4-port" in str(e), f"S43 refused on a 2-port instrument: {e}")
check(pna.get_errors() == [], "N5235A: no SCPI errors")
Instrument.close_all()

print("ALL PASS" if ok else "SOME FAILURES"); sys.exit(0 if ok else 1)
