"""
windows/wideband_window.py
==========================
Step 1 of the measurement workflow: the wideband scan.

* Parameters seed from saved defaults and are persisted on Run (so they become
  the new defaults).
* Optional reference-temperature wait: pick which reference temperature gates
  the run, the target, and rely on the +100% band. "Run now" starts immediately
  (skipping/short-circuiting the wait); "Stop" hands manual control back at any
  time.
* The result renders in an embedded pyqtgraph plot: hover reads the exact
  frequency, click toggles resonance picks. "Confirm picks" hands the chosen
  frequencies to the span picker (Phase 5).

4-port mode: the window has two chip names (S21 and S43). "Run sweep" measures
the S21 chip, then the S43 chip (or only one of them, see "Measure"). Each
branch has its own tab above the plot with its own trace and its own picks, and
"Confirm picks" sends the resonances of both chips to the span picker.
"""

from __future__ import annotations

import logging

from PyQt5.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QGroupBox,
    QLabel, QDoubleSpinBox, QSpinBox, QCheckBox, QComboBox, QPushButton,
    QTextEdit, QSplitter, QLineEdit, QMessageBox, QTabBar,
)
from PyQt5.QtCore import Qt, pyqtSignal

from core.instrument_manager import instrument_manager
from core.settings import settings
from core.measure_workers import WidebandWorker, format_temp_label
from windows.widgets.spectrum_plot import SpectrumPlot
from core import ports, theme

logger = logging.getLogger(__name__)
MAX_POINTS = 100001
MEASURE = [("both", "S21, then S43"), ("S21", "S21 only"), ("S43", "S43 only")]


class WidebandWindow(QMainWindow):
    # emitted on Confirm picks: list of frequencies in Hz, plus result dict
    picksConfirmed = pyqtSignal(list, dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("1 · Wideband Scan")
        self.setMinimumSize(1040, 700)
        if ports.four_port():
            self.resize(1200, 900)          # two more rows on the left
        self._worker = None
        self._last_result = {}
        self._four = ports.four_port()
        # 4-port mode: one result and one pick list per branch
        self._results = {}          # trace -> result dict of the worker
        self._picks = {}            # trace -> picked frequencies (Hz)
        self._sent = {}             # trace -> what was last confirmed
        self._view = "S21"          # branch shown in the plot
        self._filling = False       # plot is being filled, ignore its pick signals
        self._build_ui()
        self._load_defaults()
        instrument_manager.on_busy_changed(self._on_busy)
        self._on_busy(instrument_manager.busy)

    # ------------------------------------------------------------------

    def _build_ui(self):
        root = QWidget()
        outer = QVBoxLayout(root)
        self.setCentralWidget(root)
        split = QSplitter(Qt.Horizontal)
        outer.addWidget(split, 1)

        # ---- left: controls -------------------------------------------
        left = QWidget()
        L = QVBoxLayout(left)
        L.setContentsMargins(12, 12, 12, 12)

        chipgrp = QGroupBox("Chips  (required, two different names)" if self._four
                            else "Chip / sample  (required)")
        cg = QGridLayout(chipgrp)
        self.le_chip = QLineEdit()
        self.le_chip.setPlaceholderText("e.g. TaCN14_A  — set before scanning; change it for another chip")
        self.le_chip.setText(str(settings.get("wideband.chip_name", "") or ""))
        cg.addWidget(QLabel("S21 chip (1 → 2)" if self._four else "Chip name"), 0, 0)
        cg.addWidget(self.le_chip, 0, 1)
        self.le_chips = {"S21": self.le_chip}
        if self._four:
            le43 = QLineEdit(ports.chip_name("S43"))
            le43.setPlaceholderText("e.g. TaCN14_B  — the chip on ports 3 and 4")
            cg.addWidget(QLabel("S43 chip (3 → 4)"), 1, 0); cg.addWidget(le43, 1, 1)
            self.le_chips["S43"] = le43
            self.cmb_measure = QComboBox()
            for key, text in MEASURE:
                self.cmb_measure.addItem(text, key)
            i = self.cmb_measure.findData(settings.get("wideband.measure", "both"))
            self.cmb_measure.setCurrentIndex(max(i, 0))
            cg.addWidget(QLabel("Measure"), 2, 0); cg.addWidget(self.cmb_measure, 2, 1)
            for t, le in self.le_chips.items():
                le.editingFinished.connect(lambda t=t: self._chip_edited(t))
        L.addWidget(chipgrp)

        grp = QGroupBox("Sweep parameters")
        g = QGridLayout(grp)
        self.sp_start = QDoubleSpinBox(); self.sp_start.setRange(0, 50); self.sp_start.setDecimals(6); self.sp_start.setSuffix(" GHz")
        self.sp_stop = QDoubleSpinBox(); self.sp_stop.setRange(0, 50); self.sp_stop.setDecimals(6); self.sp_stop.setSuffix(" GHz")
        self.sp_points = QSpinBox(); self.sp_points.setRange(2, MAX_POINTS)
        self.sp_ifbw = QSpinBox(); self.sp_ifbw.setRange(1, 1_000_000); self.sp_ifbw.setSuffix(" Hz")
        self.sp_power = QDoubleSpinBox(); self.sp_power.setRange(-90, 30); self.sp_power.setDecimals(2); self.sp_power.setSuffix(" dBm")
        self.chk_avg = QCheckBox("Averaging")
        self.sp_avg = QSpinBox(); self.sp_avg.setRange(1, 100000)
        g.addWidget(QLabel("Start"), 0, 0); g.addWidget(self.sp_start, 0, 1)
        g.addWidget(QLabel("Stop"), 1, 0); g.addWidget(self.sp_stop, 1, 1)
        g.addWidget(QLabel(f"Points (≤{MAX_POINTS})"), 2, 0); g.addWidget(self.sp_points, 2, 1)
        g.addWidget(QLabel("IF bandwidth"), 3, 0); g.addWidget(self.sp_ifbw, 3, 1)
        g.addWidget(QLabel("Power"), 4, 0); g.addWidget(self.sp_power, 4, 1)
        g.addWidget(self.chk_avg, 5, 0); g.addWidget(self.sp_avg, 5, 1)
        self.lbl_step = QLabel("")
        self.lbl_step.setStyleSheet(f"color:{theme.hx('muted')};")
        g.addWidget(self.lbl_step, 6, 0, 1, 2)
        L.addWidget(grp)
        for w in (self.sp_start, self.sp_stop, self.sp_points):
            w.valueChanged.connect(self._update_step_label)

        # ---- ref-temp wait --------------------------------------------
        rgrp = QGroupBox("Reference-temperature wait (optional)")
        rg = QGridLayout(rgrp)
        self.chk_wait = QCheckBox("Wait until reference temperature is in band")
        rg.addWidget(self.chk_wait, 0, 0, 1, 3)
        self.cmb_ref = QComboBox()
        self.cmb_ref.addItems(instrument_manager.reference_options() or ["(no fridge)"])
        rg.addWidget(QLabel("Reference"), 1, 0); rg.addWidget(self.cmb_ref, 1, 1, 1, 2)
        self.sp_target = QDoubleSpinBox(); self.sp_target.setRange(0, 400); self.sp_target.setDecimals(3)
        self.cmb_unit = QComboBox(); self.cmb_unit.addItems(["mK", "K"])
        rg.addWidget(QLabel("Target"), 2, 0); rg.addWidget(self.sp_target, 2, 1); rg.addWidget(self.cmb_unit, 2, 2)
        self.sp_poll = QSpinBox(); self.sp_poll.setRange(1, 1440); self.sp_poll.setSuffix(" min")
        rg.addWidget(QLabel("Check every"), 3, 0); rg.addWidget(self.sp_poll, 3, 1)
        note = QLabel("Fires when measured ≤ 2× target (+100% band). "
                      "You can Run now or Stop at any time.")
        note.setWordWrap(True); note.setStyleSheet(f"color:{theme.hx('muted')}; font-size:11px;")
        rg.addWidget(note, 4, 0, 1, 3)
        L.addWidget(rgrp)

        # ---- buttons ---------------------------------------------------
        brow = QHBoxLayout()
        self.btn_run = QPushButton("Run sweep")
        self.btn_run.setObjectName("primary")
        self.btn_run.clicked.connect(lambda: self._start(wait=False))
        brow.addWidget(self.btn_run)
        self.btn_wait = QPushButton("Wait && run")
        self.btn_wait.clicked.connect(lambda: self._start(wait=True))
        brow.addWidget(self.btn_wait)
        L.addLayout(brow)
        brow2 = QHBoxLayout()
        self.btn_now = QPushButton("Run now")
        self.btn_now.clicked.connect(self._run_now)
        self.btn_now.setEnabled(False)
        brow2.addWidget(self.btn_now)
        self.btn_stop = QPushButton("Stop")
        self.btn_stop.setObjectName("danger")
        self.btn_stop.clicked.connect(self._stop)
        self.btn_stop.setEnabled(False)
        brow2.addWidget(self.btn_stop)
        L.addLayout(brow2)

        self.btn_load = QPushButton("Load from database…  (use a saved wideband scan)")
        self.btn_load.clicked.connect(self._load_db)
        L.addWidget(self.btn_load)

        self.lbl_status = QLabel("Idle.")
        self.lbl_status.setStyleSheet(f"color:{theme.hx('subtext')};")
        L.addWidget(self.lbl_status)
        self.log = QTextEdit(); self.log.setReadOnly(True); self.log.setMaximumHeight(140)
        L.addWidget(self.log)
        L.addStretch()
        split.addWidget(left)

        # ---- right: plot + pick confirm -------------------------------
        right = QWidget()
        R = QVBoxLayout(right)
        R.setContentsMargins(12, 12, 12, 12)
        self.tabs = QTabBar()
        self.tabs.setVisible(self._four)
        if self._four:
            for t in ports.active_traces():
                self.tabs.setTabData(self.tabs.addTab(t), t)
            self.tabs.currentChanged.connect(
                lambda i: self._show_branch(self.tabs.tabData(i)))
            self.tabs.setStyleSheet(
                f"QTabBar::tab:selected {{ background-color:{theme.hx('accent')}; "
                f"color:{theme.hx('accent_text')}; font-weight:bold; }}")
            R.addWidget(self.tabs)
        self.plot = SpectrumPlot(allow_picking=True)
        self.plot.picksChanged.connect(self._on_picks_changed)
        R.addWidget(self.plot, 1)
        crow = QHBoxLayout()
        self.lbl_picks = QLabel("Picks: 0")
        crow.addWidget(self.lbl_picks)
        crow.addStretch()
        self.btn_clear = QPushButton("Clear picks")
        self.btn_clear.clicked.connect(self.plot.clear_picks)
        crow.addWidget(self.btn_clear)
        self.btn_confirm = QPushButton("Confirm picks  →  Span picker")
        self.btn_confirm.setObjectName("success")
        self.btn_confirm.setEnabled(False)
        self.btn_confirm.clicked.connect(self._confirm)
        crow.addWidget(self.btn_confirm)
        R.addLayout(crow)
        split.addWidget(right)
        split.setStretchFactor(1, 1)

        self.statusBar().showMessage("Idle")
        if self._four:
            self._update_tabs()

    # ------------------------------------------------------------------
    # 4-port mode: one tab per branch
    # ------------------------------------------------------------------

    def _chip_of(self, trace: str) -> str:
        return self.le_chips[trace].text().strip()

    def _chip_edited(self, trace: str):
        ports.set_chip_name(trace, self._chip_of(trace))
        self._update_tabs()

    def _update_tabs(self):
        for i in range(self.tabs.count()):
            t = self.tabs.tabData(i)
            n = len(self._picks.get(t, []))
            state = f"{n} picks" if t in self._results else "no scan"
            self.tabs.setTabText(i, f"{t} · {self._chip_of(t) or 'no name'}  ({state})")

    def _show_branch(self, trace: str):
        """Show the scan and the picks of one branch."""
        self._view = trace
        res = self._results.get(trace)
        picks = list(self._picks.get(trace, []))
        self._filling = True
        try:
            self.plot.set_trace_name(trace)
            self.plot.set_data(res["freq_ghz"] if res else [], res["mag_db"] if res else [])
            self.plot.set_title(res.get("meas_name", "") if res else f"{trace}: no scan yet")
            if picks:
                self.plot.set_picks_hz(picks)
        finally:
            self._filling = False
        i = next(i for i in range(self.tabs.count()) if self.tabs.tabData(i) == trace)
        if self.tabs.currentIndex() != i:
            self.tabs.blockSignals(True); self.tabs.setCurrentIndex(i); self.tabs.blockSignals(False)
        self._on_picks_changed(picks)

    def _store_result(self, trace: str, result: dict):
        """New scan of a branch: its old picks no longer apply."""
        self._results[trace] = result
        self._picks[trace] = []
        # don't pull the user away from the other chip while picking there
        if trace == self._view or self._view not in self._results:
            self._show_branch(trace)
        else:
            self._update_tabs()
            self._log(f"The {trace} scan is ready — open its tab above the plot.")

    def _picked_total(self) -> int:
        if self._four:
            return sum(len(v) for v in self._picks.values())
        return len(self.plot.picked_frequencies_hz())

    # ------------------------------------------------------------------

    def _load_defaults(self):
        b = settings.block("pna")
        self.sp_start.setValue(float(b.get("start_ghz", 4.0)))
        self.sp_stop.setValue(float(b.get("stop_ghz", 7.0)))
        self.sp_points.setValue(int(b.get("points", MAX_POINTS)))
        self.sp_ifbw.setValue(int(b.get("if_bw", 1000)))
        self.sp_power.setValue(float(b.get("power_dbm", -30.0)))
        self.chk_avg.setChecked(bool(b.get("avg_enabled", False)))
        self.sp_avg.setValue(int(b.get("averages", 1)))

        w = settings.block("wideband")
        self.chk_wait.setChecked(bool(w.get("wait_for_ref_temp", False)))
        self.sp_poll.setValue(int(w.get("poll_interval_s", 3600)) // 60)
        # default target/unit from fridge base temperature
        base = instrument_manager.fridge.base_temperature_k if instrument_manager.fridge else 0.015
        target_k = float(w.get("ref_temp_target_k", base or 0.015))
        if target_k < 1.0:
            self.cmb_unit.setCurrentText("mK"); self.sp_target.setValue(target_k * 1000)
        else:
            self.cmb_unit.setCurrentText("K"); self.sp_target.setValue(target_k)
        ref_name = w.get("ref_temp_name", "")
        i = self.cmb_ref.findText(ref_name)
        if i >= 0:
            self.cmb_ref.setCurrentIndex(i)
        self._update_step_label()

    def _update_step_label(self):
        try:
            span = (self.sp_stop.value() - self.sp_start.value()) * 1e9
            n = self.sp_points.value()
            if n > 1 and span > 0:
                self.lbl_step.setText(f"Step ≈ {span/(n-1):,.1f} Hz")
        except Exception:
            pass

    def _target_k(self) -> float:
        v = self.sp_target.value()
        return v / 1000.0 if self.cmb_unit.currentText() == "mK" else v

    def _collect_params(self) -> dict:
        return {
            "start_hz": self.sp_start.value() * 1e9,
            "stop_hz": self.sp_stop.value() * 1e9,
            "points": self.sp_points.value(),
            "if_bw": self.sp_ifbw.value(),
            "power_dbm": self.sp_power.value(),
            "avg_enabled": self.chk_avg.isChecked(),
            "averages": self.sp_avg.value(),
            "trace": "S21",
            "sample_name": instrument_manager.sample_name,
            "chip": self.le_chip.text().strip(),
            "branches": ([{"trace": t, "chip": self._chip_of(t)} for t in self._selected_traces()]
                         if self._four else None),
            "inline_attenuation_db": settings.get("pna.inline_attenuation_db", 80),
            "ref_wait": self.chk_wait.isChecked(),
            "ref_label": self.cmb_ref.currentText(),
            "ref_target_k": self._target_k(),
            "ref_margin": 1.0,
            "poll_interval_s": self.sp_poll.value() * 60,
        }

    def _selected_traces(self):
        m = self.cmb_measure.currentData()
        return ports.active_traces() if m == "both" else [m]

    def _names_ok(self, needed) -> bool:
        """Check the chip names (4-port mode): filled where needed, and different."""
        names = {t: self._chip_of(t) for t in ports.active_traces()
                 if t in needed or self._chip_of(t)}
        problem = ports.chip_names_problem(names)
        if problem:
            QMessageBox.warning(self, "Chip names", problem)
            return False
        for t in names:
            ports.set_chip_name(t, names[t])
        self._update_tabs()
        return True

    def _persist(self, p):
        settings.remember("pna", {
            "start_ghz": self.sp_start.value(), "stop_ghz": self.sp_stop.value(),
            "points": self.sp_points.value(), "if_bw": self.sp_ifbw.value(),
            "power_dbm": self.sp_power.value(),
            "avg_enabled": self.chk_avg.isChecked(), "averages": self.sp_avg.value(),
        })
        settings.remember("wideband", {
            "wait_for_ref_temp": self.chk_wait.isChecked(),
            "ref_temp_name": self.cmb_ref.currentText(),
            "ref_temp_target_k": self._target_k(),
            "poll_interval_s": self.sp_poll.value() * 60,
        })

    # ------------------------------------------------------------------

    def _start(self, wait: bool):
        if not instrument_manager.pna_connected():
            self._log("✗ PNA not connected.")
            return
        if instrument_manager.busy:
            self._log("Another measurement is running.")
            return
        if self._four:
            traces = self._selected_traces()
            if not self._names_ok(traces):
                return
            problem = instrument_manager.ports_problem()
            if problem and "S43" in traces:
                QMessageBox.warning(self, "Number of ports", problem)
                return
            settings.set("wideband.measure", self.cmb_measure.currentData())
        else:
            if not self.le_chip.text().strip():
                QMessageBox.warning(self, "Chip name required",
                                    "Enter a chip / sample name before scanning. "
                                    "It labels every resonator and run for this chip.")
                self.le_chip.setFocus()
                return
            settings.set("wideband.chip_name", self.le_chip.text().strip())
        p = self._collect_params()
        p["ref_wait"] = wait   # 'Wait & run' -> True, 'Run sweep' -> False
        self._persist(p)
        self._log("Starting wideband sweep…" if not self._four else
                  "Starting wideband sweep: " + ", then ".join(
                      f"{b['trace']} ({b['chip']})" for b in p["branches"]) + "…")
        instrument_manager.set_busy(True)
        self.btn_run.setEnabled(False); self.btn_wait.setEnabled(False)
        self.btn_now.setEnabled(wait); self.btn_stop.setEnabled(True)
        self._worker = WidebandWorker(instrument_manager, p)
        self._worker.progress.connect(self._log)
        self._worker.temperature_update.connect(self._on_temp)
        self._worker.countdown.connect(self._on_countdown)
        self._worker.sweep_data.connect(self._on_data)
        self._worker.branch_finished.connect(self._on_branch_finished)
        self._worker.finished.connect(self._on_finished)
        self._worker.aborted.connect(self._on_aborted)
        self._worker.error.connect(self._on_error)
        self._worker.start()

    def _run_now(self):
        if self._worker:
            self._worker.run_now()
            self.btn_now.setEnabled(False)

    def _stop(self):
        if self._worker:
            self._worker.abort()
            self.btn_stop.setEnabled(False)
            self._log("Stopping… (aborting the PNA sweep)")

    def _on_aborted(self):
        self._log("■ Stopped. Manual control restored.")
        self._reset_buttons()

    # ------------------------------------------------------------------

    def _on_temp(self, t_k: float):
        import math
        txt = "unreadable" if math.isnan(t_k) else format_temp_label(t_k)
        self.lbl_status.setText(f"Reference: {txt}")

    def _on_countdown(self, secs: int):
        m, s = divmod(secs, 60)
        self.statusBar().showMessage(f"Next reference check in {m:d}m {s:02d}s")

    def _on_data(self, freq_ghz, mag_db):
        if not self._four:                  # 4-port: see _on_branch_finished
            self.plot.set_data(freq_ghz, mag_db)

    def _on_branch_finished(self, result: dict):
        if self._four:
            self._store_result(result["trace"], result)

    def _on_finished(self, result: dict):
        if self._four:
            self._log("✓ Done. Click the trace to pick resonances; each chip has its own tab.")
            self._reset_buttons()
            return
        self._last_result = result
        self.plot.set_data(result["freq_ghz"], result["mag_db"])
        self.plot.set_title(result.get("meas_name", ""))
        self._log(f"✓ Done. Run ID {result.get('run_id')}. "
                  "Click the trace to pick resonances.")
        self._reset_buttons()

    def _load_db(self):
        if instrument_manager.busy:
            return
        from windows.dialogs import QualityRunPicker
        from core import analysis_io as aio
        dlg = QualityRunPicker(self, single=True, name_filter="_Wide_",
                               title="Load a wideband scan from database")
        if not (dlg.exec_() and dlg.result_value):
            return
        db_path, run_ids = dlg.result_value
        rid = run_ids[0]
        try:
            ld = aio.load_run(db_path, rid)
        except Exception as e:
            self._log(f"✗ Could not load run {rid}: {e}"); return
        freq = ld["freq"]; mag = ld["mag"][0]
        if self._four:
            self._load_into_branch(db_path, rid, ld)
            return
        self._last_result = {
            "freq_ghz": freq / 1e9, "mag_db": mag, "run_id": rid,
            "meas_name": ld["name"], "temp_k": float("nan"),
            "sample_name": (ld["name"].split("_")[0] if ld.get("name") else ""),
        }
        self.plot.set_data(freq / 1e9, mag)
        self.plot.set_title(ld["name"])
        self._log(f"Loaded wideband run #{rid} ({ld['name']}). "
                  "Click the trace to pick resonances, then Confirm → Span picker.")

    def _load_into_branch(self, db_path, rid, ld):
        """4-port mode: put a saved scan on the branch its chip is on."""
        from core import analysis_io as aio
        chip = aio.chip_from_name(ld["name"])
        stored = aio.run_sparameters(db_path).get(int(rid))
        known = {self._chip_of(t).lower(): t for t in ports.active_traces() if self._chip_of(t)}
        trace = known.get(chip.lower()) or (stored if stored in ports.BRANCHES else self._view)
        if chip and chip != self._chip_of(trace):
            self.le_chips[trace].setText(chip)
            ports.set_chip_name(trace, chip)
        self._view = trace
        self._store_result(trace, {
            "trace": trace, "chip": chip, "freq_ghz": ld["freq"] / 1e9, "mag_db": ld["mag"][0],
            "run_id": rid, "meas_name": ld["name"], "temp_k": float("nan"),
            "sample_name": instrument_manager.sample_name})
        self._log(f"Loaded wideband run #{rid} ({ld['name']}) as the {trace} chip. "
                  "Click the trace to pick resonances, then Confirm → Span picker.")

    def _on_error(self, tb: str):
        self._log("✗ Error:\n" + tb.splitlines()[-1])
        logger.error(tb)
        self._reset_buttons()

    def _reset_buttons(self):
        instrument_manager.set_busy(False)
        self.btn_run.setEnabled(True); self.btn_wait.setEnabled(True)
        self.btn_now.setEnabled(False); self.btn_stop.setEnabled(False)

    # ------------------------------------------------------------------

    def _on_picks_changed(self, freqs_hz):
        if self._filling:
            return
        if self._four:
            self._picks[self._view] = list(freqs_hz)
            self._update_tabs()
            self.lbl_picks.setText("Picks: " + "   ".join(
                f"{t} {len(self._picks.get(t, []))}" for t in ports.active_traces()))
        else:
            self.lbl_picks.setText(f"Picks: {len(freqs_hz)}")
        self.btn_confirm.setEnabled(self._picked_total() > 0 and not instrument_manager.busy)

    def _confirm_branches(self):
        """4-port mode: send the picks of both chips (only what changed) to the span picker."""
        traces = [t for t in ports.active_traces() if self._picks.get(t)]
        if not traces or not self._names_ok(traces):
            return
        for t in traces:
            scanned, now = self._results[t].get("chip") or "", self._chip_of(t)
            if scanned and scanned != now:
                if QMessageBox.question(
                        self, "Chip name changed",
                        f"The {t} scan was measured as '{scanned}', but the name is now "
                        f"'{now}'.\n\nUse '{now}' for its resonators?",
                        QMessageBox.Yes | QMessageBox.Cancel) != QMessageBox.Yes:
                    return
        new = {t: (self._chip_of(t), self._results[t].get("run_id"), tuple(self._picks[t]))
               for t in traces}
        changed = [t for t in traces if self._sent.get(t) != new[t]] or traces
        branches = [{"trace": t, "chip": self._chip_of(t), "picks_hz": list(self._picks[t]),
                     "freq_ghz": self._results[t]["freq_ghz"],
                     "mag_db": self._results[t]["mag_db"]} for t in changed]
        self._sent.update({t: new[t] for t in changed})
        freqs = [f for b in branches for f in b["picks_hz"]]
        settings.set("resonator_picks_hz", freqs)
        self.picksConfirmed.emit(freqs, {"branches": branches})
        for b in branches:
            self._log(f"Confirmed {len(b['picks_hz'])} resonance(s) on {b['trace']} "
                      f"(chip '{b['chip']}'). → Span picker.")
        for t in ports.active_traces():
            if t in self._results and not self._picks.get(t):
                self._log(f"⚠ No resonance picked on {t} ({self._chip_of(t)}).")

    def _confirm(self):
        if self._four:
            self._confirm_branches()
            return
        freqs = self.plot.picked_frequencies_hz()
        if not freqs:
            return
        chip = self.le_chip.text().strip()
        if not chip:
            QMessageBox.warning(self, "Chip name required",
                                "Enter a chip / sample name before confirming picks.")
            self.le_chip.setFocus()
            return
        settings.set("wideband.chip_name", chip)
        self._last_result["chip"] = chip
        # remember for the next phase
        settings.set("resonator_picks_hz", freqs)
        self.picksConfirmed.emit(freqs, self._last_result)
        self._log(f"Confirmed {len(freqs)} resonance(s) for chip '{chip}'. → Span picker.")

    def _on_busy(self, busy: bool):
        # While a run is in progress, lock the parameter form but keep Stop/Run-now.
        for w in (self.btn_run, self.btn_wait):
            w.setEnabled(not busy and instrument_manager.pna_connected())
        self.btn_load.setEnabled(not busy)
        self.btn_confirm.setEnabled(
            not busy and self._picked_total() > 0)

    def _log(self, msg: str):
        self.log.append(msg)
        logger.info(msg)
