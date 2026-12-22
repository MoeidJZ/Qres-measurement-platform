"""
4-port mode from the first page to the analysis, in the real windows with the
real settings and database code, on a simulated 4-port E5080B with one chip on
S21 (3 resonators) and another on S43 (2 resonators). No display needed.

Optional: set QRES_TEST_SHOTS to a folder to save a picture of every window.
"""
import os, sys, time, warnings
import harness                      # paths, off-screen Qt, temporary folder
warnings.filterwarnings("ignore")
import numpy as np

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication, QMessageBox
app = QApplication.instance() or QApplication([])

from core import analysis_io as aio, ports, theme
from core.instrument_manager import instrument_manager as im
from core.settings import settings
from harness import FakePNAHandle, Resonator, fake_visa
from qcodes.dataset import load_by_id

ok = True
def check(cond, msg):
    global ok
    print(("  PASS " if cond else "  FAIL ") + msg)
    ok &= bool(cond)

def pump(sec):
    t0 = time.time()
    while time.time() - t0 < sec:
        app.processEvents(); time.sleep(0.005)

def wait(worker, limit=300):
    t0 = time.time()
    while worker.isRunning() and time.time() - t0 < limit:
        pump(0.02)
    pump(0.1)

shots = os.environ.get("QRES_TEST_SHOTS", "")
def shot(w, name, size=None):
    if shots:
        os.makedirs(shots, exist_ok=True)
        if size:
            w.resize(*size)
        w.show(); pump(0.4); w.grab().save(os.path.join(shots, name + ".png"))

messages = []                       # message boxes shown; the answer is always yes/ok
def _box(kind, answer):
    def f(parent, title, text, *a, **k):
        messages.append((kind, title, text)); return answer
    return staticmethod(f)
QMessageBox.warning = _box("warning", QMessageBox.Ok)
QMessageBox.information = _box("information", QMessageBox.Ok)
QMessageBox.critical = _box("critical", QMessageBox.Ok)
QMessageBox.question = _box("question", QMessageBox.Yes)

theme.apply_theme(app)

class Chip:
    """Several notch resonators in one line (looks like fake_pna.Resonator)."""
    def __init__(self, *res): self.res = res
    def s21(self, f, p, bw, n, rng):
        z = self.res[0].s21(f, p, bw, n, rng)
        for r in self.res[1:]:
            Ql = r.Ql(p)
            z = z * (1 - (Ql / r.absQc) * np.exp(1j * r.phi) / (1 + 2j * Ql * (f / r.fr - 1)))
        return z

# low Q, so that the wideband scan resolves the dips
kw = dict(absQc=2e4, Qi_high=4e5, Q_tls=1e5, tau=1e-9)
FA = [5.10e9, 5.30e9, 5.55e9]; FB = [5.20e9, 5.48e9]
chipA = Chip(*[Resonator(fr=f, **kw) for f in FA])
chipB = Chip(*[Resonator(fr=f, phi=0.1, **{**kw, "absQc": 3e4, "Q_tls": 2e5, "Qi_high": 8e5})
                for f in FB])

# ------------------------------------------------------------------ first page
from windows.welcome_window import WelcomeWindow
w = WelcomeWindow()
check(w.rb_2port.isChecked() and not w.le_chips["S43"].isVisibleTo(w),
      "first page: 2 ports by default, no chip name fields")
w.rb_4port.setChecked(True)
check(ports.four_port() and all(le.isVisibleTo(w) for le in w.le_chips.values()),
      "first page: 4 ports selected -> name fields for S21 and S43 appear")
w.le_chips["S21"].setText("chipA"); w.le_chips["S43"].setText("chipA")
w._choose("manual")
check(messages and "same name" in messages[-1][2] and w._connection_window is None,
      "the same name for both chips is refused")
w.le_chips["S43"].setText("chipB")
shot(w, "1_welcome")
w._choose("manual")
conn = w._connection_window
check(conn is not None and "chipA" in conn.lbl_ports.text() and "chipB" in conn.lbl_ports.text(),
      "connection window shows both chips")

# ------------------------------------------------------------------ connect
h = FakePNAHandle(resonator=chipA, resonator43=chipB, model="E5080B", options="4K0", seed=3)
im.connect_fridge()
im.fridge.write("manual_t", 0.02)
with fake_visa(h):
    im.connect_pna("TCPIP0::fake::inst0::INSTR")
conn._pna_address = settings.get("network.pna_address"); conn._pna_done(True, "Connected")
check(im.pna_description() == "E5080B, 4 ports" and im.ports_problem() is None,
      "E5080B connected and recognised as a 4-port VNA")
shot(conn, "2_connection")
db = harness.tmp("4port.db")
conn.txt_db.setText(db); conn.txt_sample.setText("cooldown1")
conn._open_platform()
main = conn._platform
check("S21 = chipA" in main.lbl_chips.text() and "S43 = chipB" in main.lbl_chips.text(),
      "main window lists the chip of each port pair")
shot(main, "3_main")

# ------------------------------------------------------------------ 1 wideband
main._open_wideband(); wb = main._wideband_window
wb.sp_start.setValue(5.0); wb.sp_stop.setValue(5.7); wb.sp_points.setValue(20001)
wb.sp_power.setValue(-20)
check([wb.tabs.tabData(i) for i in range(wb.tabs.count())] == ["S21", "S43"]
      and wb.le_chips["S43"].text() == "chipB", "wideband: one tab and one name per chip")
n0 = len(h.sweep_log)
wb._start(wait=False); wait(wb._worker)
check([s[0] for s in h.sweep_log[n0:]] == ["S21", "S43"],
      "one click sweeps S21, then S43 (never together)")
names = [r["name"] for r in aio.list_runs(db)]
check(len(names) == 2 and names[1].startswith("chipA_Wide_") and names[0].startswith("chipB_Wide_"),
      "two wideband runs, named after the chips")
check(wb._view == "S21" and set(wb._results) == {"S21", "S43"}, "both scans kept, S21 shown first")
wb.plot.set_picks_hz(FA)
wb.tabs.setCurrentIndex(1)
check(wb.plot.picked_frequencies_hz() == [], "S43 tab has its own picks")
wb.plot.set_picks_hz(FB)
shot(wb, "4_wideband_S43")
wb.tabs.setCurrentIndex(0)
check(len(wb.plot.picked_frequencies_hz()) == 3 and wb.lbl_picks.text() == "Picks: S21 3   S43 2",
      "switching tabs keeps the picks of both chips")
wb._confirm()

# ------------------------------------------------------------------ 2 span picker
sp = main._span_picker
LAB = ["S21-Res 1", "S21-Res 2", "S21-Res 3", "S43-Res 1", "S43-Res 2"]
rows = lambda lst: [lst.item(i).text() for i in range(lst.count())]
check([t.split("   ")[0] for t in rows(sp.list)] == LAB, f"span picker: {', '.join(LAB)}")
sp.list.setCurrentRow(3)
check(abs(sp.zoom._freq_ghz.mean() - FB[0] / 1e9) < 1e-3 and sp.zoom._trace == "S43"
      and abs(sp.zoom._freq_ghz[np.argmin(sp.zoom._mag_db)] - FB[0] / 1e9) < 2e-4,
      "S43-Res 1 is zoomed in the scan of its own chip")
for i in range(3):
    sp.list.setCurrentRow(i); sp._confirm_current()
sp._continue()
q = main._quality_window
check([q._label(r) for r in q._res] == LAB[:3], "S21 resonators can go to the quality step first")
for i in range(3, 5):
    sp.list.setCurrentRow(i); sp._confirm_current()
shot(sp, "5_span_picker")
sp._continue()
check([q._label(r) for r in q._res] == LAB, "then the S43 ones, without doubling the S21 ones")

# ------------------------------------------------------------------ 3 quality
q.sp_power.setValue(-20); q.sp_points.setValue(801)
n0 = len(h.sweep_log)
q._run(); wait(q._worker)
check([s[0] for s in h.sweep_log[n0:]] == ["S21"] * 3 + ["S43"] * 2
      and all(s[1:] == (-20.0, True) for s in h.sweep_log[n0:]),
      "quality: each resonator measured on its own ports, at -20 dBm")
fr = [r["fit"].get("fr", 0) for r in q._res]
check(np.allclose(fr, FA + FB, rtol=0, atol=2e4), "fits give the resonance frequencies of both chips")
check([q.cmb_chip.itemText(i) for i in range(q.cmb_chip.count())]
      == ["All chips", "S21 · chipA", "S43 · chipB"], "chip filter: S21 · chipA, S43 · chipB")
q.cmb_chip.setCurrentIndex(2)
check([t.split("  ·")[0] for t in rows(q.list)] == LAB[3:], "filter shows the S43 chip alone")
q.cmb_chip.setCurrentIndex(0)
for i in range(5):
    q.list.setCurrentRow(i); q._confirm()
q.list.setCurrentRow(3)
check(q.lbl_head.text().startswith("S43-Res 1 · chipB"), "header gives the full chip name")
shot(q, "6_quality")
check(q.btn_continue.isEnabled(), "all decided -> continue enabled")
q._continue()

# ------------------------------------------------------------------ 4 power
pw = main._power_window
check([t.split("  ")[0] for t in rows(pw.res_list)] == LAB, "power: same labels")
from windows.dialogs import ResonatorSpanDialog
dlg = ResonatorSpanDialog(pw, pw._resonators)
dlg.table.item(3, 2).setText("1500"); dlg._accept()
check(abs(dlg.result_value["chipB|1"]["span_hz"] - 1.5e6) < 1
      and abs(dlg.result_value["chipA|1"]["span_hz"] - 2e6) < 1e3,
      "span editor: S43-Res 1 and S21-Res 1 are edited separately")
pw.sp_points.setValue(401); pw.cmb_mode.setCurrentIndex(0)
pw._fill_table([(-10, 1, 1000), (-20, 1, 1000), (-30, 1, 1000)])
pw._schedules["chipB|2"] = [(-25.0, 1, 1000)]          # own table for S43-Res 2
n0 = len(h.sweep_log)
pw._run(); wait(pw._worker)
log = h.sweep_log[n0:]
check([s[0] for s in log] == ["S21"] * 9 + ["S43"] * 4 and
      [s[1] for s in log[9:]] == [-30.0, -20.0, -10.0, -25.0],
      "SPD power sweep: S21 resonators, then S43; correct powers, own table respected")
legend = [lab.text for _, lab in pw.qi_plot.getPlotItem().legend.items]
check(len(pw._curves) == 5 and legend == LAB, "one curve per resonator of each chip")
(x0, x1), (y0, y1) = pw.qi_plot.getPlotItem().vb.viewRange()
check(4 < y0 < y1 < 7, f"Qi axis fits the data in spite of the error bars (10^{y0:.1f} to 10^{y1:.1f})")
check("S43-Res 1 @ -20 dBm" in pw.log.toPlainText(), "log lines carry the label")

# HPD (segment sweep) on both chips, with the seed-check window
QMessageBox.exec_ = lambda self: QMessageBox.Ok
pw._schedules.pop("chipB|2")
pw.cmb_mode.setCurrentIndex(1); pw.hpd_ctrl.set_start_dbm(-20)
seen = []
orig = pw._show_seed_dialog
def auto(worker, info):
    orig(worker, info); seen.append([it["label"] for it in info["items"]])
    if shots:
        pw._seed_dlg.lst.setCurrentRow(3); shot(pw._seed_dlg, "7_seed_check")
    pw._seed_dlg.lst.item(4).setCheckState(Qt.Unchecked)      # S43-Res 2 stays linear
    pw._seed_dlg.btn_start.click()
pw._show_seed_dialog = auto
pts = []
pw._run(); pw._worker.point_measured.connect(pts.append); wait(pw._worker)
modes = {ports.short_label(p): [] for p in pts}
for p in pts:
    modes[ports.short_label(p)].append(p["sweep"])
check(seen == [LAB], "HPD seed check lists the resonators of both chips")
check(modes == {**{k: ["linear", "hpd", "hpd"] for k in LAB[:4]}, LAB[4]: ["linear"] * 3},
      f"HPD runs on both branches; the unticked S43-Res 2 stays linear")
check("(S21-Res 1, S21-Res 2, S21-Res 3, S43-Res 1)" in pw.log.toPlainText(),
      "seed choice logged with the labels")
shot(pw, "8_power", (1500, 1000))
pw._continue()

# ------------------------------------------------------------------ 5 temperature
tw = main._temperature_window
class Fridge:                         # accepts every target at once
    base_temperature_k = 0.02
    def __init__(self): self.t = 0.02
    def is_connected(self): return True
    def set_target_temperature(self, T, tol_k=0): self.t = T; return T
    def wait_until_stable(self, T, **k): return True
    def _control_temperature(self): return self.t
    def close(self): pass
real_fridge, im.fridge = im.fridge, Fridge()
tw._temp_list_k = [0.02, 0.1]
tw.cmb_mode.setCurrentIndex(0); tw.sp_points.setValue(401)
tw._fill_table([(-10, 1, 1000), (-20, 1, 1000)])
n0 = len(h.sweep_log)
tw._run(); wait(tw._worker)
check([s[0] for s in h.sweep_log[n0:]] == (["S21"] * 6 + ["S43"] * 4) * 2,
      "temperature sweep: both chips at every temperature")
legend = [lab.text for _, lab in tw.qi_plot.getPlotItem().legend.items]
check(legend == [f"{l} @ {t}" for t in ("20.0mK", "100.0mK") for l in LAB],
      "one curve per resonator and temperature")
shot(tw, "9_temperature", (1500, 1200))
im.fridge = real_fridge

# ------------------------------------------------------------------ database + analysis
runs = {r["run_id"]: r["name"] for r in aio.list_runs(db)}
sp_of = aio.run_sparameters(db)
check(set(sp_of) == set(runs) and all(
      sp_of[i] == ("S21" if n.startswith("chipA_") else "S43") for i, n in runs.items()),
      f"all {len(runs)} runs store the S-parameter that belongs to their chip name")
check(not any("S21" in n or "S43" in n for n in runs.values()),
      "run names use the chip names, not S21 / S43")
from windows.analysis_window import AnalysisWindow
an = AnalysisWindow(); an.db_path = db; an.export_dir = harness.tmp("export"); an.base_name = "exp"
an._refresh_runs()
check([an.cmb_chip.itemText(i) for i in range(an.cmb_chip.count())]
      == ["All chips", "chipA", "chipB"], "analysis: filter by chip name")
an.cmb_chip.setCurrentIndex(2)
check(an.run_list.count() == sum(n.startswith("chipB_") for n in runs.values())
      and all("chipB_" in t for t in rows(an.run_list)), "analysis: runs of chipB alone")
row = next(i for i, r in enumerate(an._runs) if "_Res1_PowerDep_HPD_" in r["name"])
an.run_list.setCurrentRow(row)
check(an.lbl_head.text().startswith("chipB_Res1_PowerDep_HPD") and an.lbl_head.text().endswith("S43")
      and abs(an._loaded["_fit"]["fr"] - FB[0]) < 2e4, "analysis: chipB Res1 fitted, header shows S43")
an._export_all_powers()
exported = sorted(os.listdir(an.export_dir))
check(sum(n.startswith("exp_chipB_Res1_") for n in exported) == 3
      and "chipB_Res1" in open(os.path.join(an.export_dir, "exp.csv")).read(),
      "export: file names and metrics rows use the chip name")
shot(an, "10_analysis")

# ------------------------------------------------------------------ load from the database
import windows.power_window as pmod, windows.quality_window as qmod, windows.dialogs as dmod
qual = [i for i, n in sorted(runs.items()) if "_Quality_" in n]
class Picker:                         # stands for the run-selection dialog
    ids = qual
    def __init__(self, *a, **k): self.result_value = (db, list(self.ids))
    def exec_(self): return True
pmod.QualityRunPicker = qmod.QualityRunPicker = dmod.QualityRunPicker = Picker
p2 = pmod.PowerWindow(); p2._load_from_db()
check([ports.short_label(r) for r in p2._resonators] == LAB,
      "power step: quality runs loaded from the database keep label and number")
q2 = qmod.QualityWindow(); q2._load_db()
check([q2._label(r) for r in q2._res] == LAB, "quality step: the same")
# the chips were swapped for the next cooldown: the names entered now decide
ports.set_chip_name("S21", "chipB"); ports.set_chip_name("S43", "chipA")
p3 = pmod.PowerWindow(); p3._load_from_db()
check({(r["chip"], r["trace"]) for r in p3._resonators} == {("chipB", "S21"), ("chipA", "S43")},
      "chips swapped between the ports: loaded resonators follow the present names")
ports.set_chip_name("S21", "chipA"); ports.set_chip_name("S43", "chipB")
Picker.ids = [i for i, n in runs.items() if n.startswith("chipB_Wide_")]
wb2 = type(wb)(); wb2._load_db()
check(wb2._view == "S43" and "S43" in wb2._results, "a saved wideband scan opens in the tab of its chip")

# ------------------------------------------------------------------ stop between the two chips
from core.measure_workers import WidebandWorker
wk = WidebandWorker(im, dict(wb._collect_params(), points=2001, ref_wait=False))
got, stopped = [], []
wk.branch_finished.connect(lambda r: (got.append(r["trace"]), wk.abort()), Qt.DirectConnection)
wk.aborted.connect(lambda: stopped.append(1), Qt.DirectConnection)
wk.run()
check(got == ["S21"] and stopped == [1] and not h.output,
      "Stop after the first chip: S43 is not swept, RF off")

# ------------------------------------------------------------------ 4-port mode on a 2-port PNA
h2 = FakePNAHandle(seed=1)
with fake_visa(h2):
    im.connect_pna("TCPIP0::fake::inst0::INSTR")
n = len(messages); wb._start(wait=False)
check(len(messages) == n + 1 and "2 ports" in messages[-1][2] and h2.sweeps == 0,
      "4-port mode with a 2-port N5235A: refused with an explanation, nothing measured")
check(h.errors == [] and h2.errors == [], "no SCPI errors on either instrument")
check(not [m for m in messages if m[0] == "critical"], "no error dialogs")

# ------------------------------------------------------------------ back to 2 ports
ports.set_num_ports(2)
wb3 = type(wb)()
check(not wb3.tabs.isVisibleTo(wb3) and list(wb3.le_chips) == ["S21"], "2-port mode: one chip, no tabs")
wb3.sp_points.setValue(20001)
wb3._start(wait=False); wait(wb3._worker)
wb3.plot.set_picks_hz([5.15e9, 5.25e9])
main._on_picks_confirmed(wb3.plot.picked_frequencies_hz(),
                         {**wb3._last_result, "chip": wb3.le_chip.text()})
check([t.split("   ")[0] for t in rows(sp.list)] == ["Res 1", "Res 2"]
      and not any("trace" in sp._clean(r) for r in sp._res), "2-port mode: labels as before")
check(not any("COUP" in c for c in h2.log), "2-port mode: no 4-port commands sent")

im.close_all()
print("ALL PASS" if ok else "SOME FAILURES")
sys.stdout.flush(); os._exit(0 if ok else 1)      # skip Qt teardown of ~15 windows
