"""
windows/welcome_window.py
=========================
First screen. Explains the platform, asks for the number of VNA ports (2 ports:
one chip on S21; 4 ports: two chips, on S21 and S43, with one name field each)
and which cryostat is in use.
Selecting one creates the (not-yet-connected) fridge backend and opens the
connection window.
"""

from __future__ import annotations

from PyQt5.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QComboBox, QGroupBox, QGridLayout, QRadioButton, QLineEdit, QMessageBox,
)
from PyQt5.QtCore import Qt

from core.instrument_manager import instrument_manager
from core.settings import settings
from core import ports, theme


FRIDGES = [
    ("proteox", "Oxford Proteox", "Dilution refrigerator · base ≈ 15 mK",
     "Uses the oiDECS / DECS-VISA driver."),
    ("teslatron", "Oxford Teslatron", "VTI cryostat · base ≈ 1.5 K",
     "Uses the Mercury iTC driver."),
    ("manual", "Other / Manual", "No automated fridge control",
     "PNA + analysis only; temperature entered manually for labels."),
]


class WelcomeWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("QRes Platform")
        self.setMinimumSize(760, 640)
        self._connection_window = None
        self._build_ui()

    def _build_ui(self):
        root = QWidget()
        layout = QVBoxLayout(root)
        layout.setSpacing(14)
        layout.setContentsMargins(40, 36, 40, 36)
        self.setCentralWidget(root)

        title = QLabel("🔬  QRes Platform")
        title.setStyleSheet(f"font-size: 26px; font-weight: bold; color:{theme.hx('accent')};")
        trow = QHBoxLayout()
        trow.addWidget(title); trow.addStretch()
        trow.addWidget(QLabel("Theme:"))
        self.cmb_theme = QComboBox(); self.cmb_theme.addItems(["Dark", "Bright"])
        from core.theme import current_mode
        self.cmb_theme.setCurrentIndex(0 if current_mode() == "dark" else 1)
        self.cmb_theme.currentIndexChanged.connect(self._change_theme)
        trow.addWidget(self.cmb_theme)
        layout.addLayout(trow)

        blurb = QLabel(
            "Measure and analyze superconducting resonators seamlessly — from a "
            "wideband scan, through power- and temperature-dependent sweeps, to "
            "Qi fitting — all in one guided workflow while you stay in control at "
            "every step."
        )
        blurb.setWordWrap(True)
        blurb.setStyleSheet(f"color:{theme.hx('subtext')}; font-size: 13px;")
        layout.addWidget(blurb)

        sep = QFrame(); sep.setFrameShape(QFrame.HLine)
        layout.addWidget(sep)

        layout.addWidget(self._ports_group())

        prompt = QLabel("Which system are you using?")
        prompt.setStyleSheet("font-size: 15px; font-weight: bold; padding-top:6px;")
        layout.addWidget(prompt)

        last = settings.get("app.last_fridge", "")
        for kind, name, sub, note in FRIDGES:
            layout.addWidget(self._fridge_card(kind, name, sub, note, highlight=(kind == last)))

        layout.addStretch()
        help_row = QHBoxLayout()
        btn_tm = QPushButton("Tutorial: Measurement")
        btn_tm.clicked.connect(lambda: self._tutorial("measurement"))
        btn_ta = QPushButton("Tutorial: Analysis")
        btn_ta.clicked.connect(lambda: self._tutorial("analysis"))
        help_row.addWidget(btn_tm); help_row.addWidget(btn_ta); help_row.addStretch()
        layout.addLayout(help_row)
        foot = QLabel("Your last selections and parameters are remembered between sessions.")
        foot.setStyleSheet(f"color:{theme.hx('muted')}; font-size:11px;")
        layout.addWidget(foot)

    # ------------------------------------------------------------------
    # number of VNA ports + chip names
    # ------------------------------------------------------------------

    def _ports_group(self):
        grp = QGroupBox("Vector network analyser")
        g = QGridLayout(grp)
        self.rb_2port = QRadioButton("2 ports — one chip, S21")
        self.rb_4port = QRadioButton("4 ports — two chips, S21 and S43")
        g.addWidget(self.rb_2port, 0, 0, 1, 2)
        g.addWidget(self.rb_4port, 0, 2, 1, 2)

        self.le_chips, self._chip_labels = {}, []
        for col, trace in enumerate(ports.BRANCHES):
            lab = QLabel(f"{trace} chip (ports {ports.ports_text(trace)})")
            le = QLineEdit(ports.chip_name(trace))
            le.setMinimumHeight(30)
            le.setPlaceholderText("e.g. TaCN14_A" if trace == "S21" else "e.g. TaCN14_B")
            le.textChanged.connect(lambda txt, t=trace: ports.set_chip_name(t, txt))
            g.addWidget(lab, 1, 2 * col); g.addWidget(le, 1, 2 * col + 1)
            self.le_chips[trace] = le
            self._chip_labels.append(lab)
        self.lbl_ports = QLabel("The two chips are measured one after the other, never at the "
                                "same time. The names can still be changed in step 1.")
        self.lbl_ports.setWordWrap(True)
        self.lbl_ports.setStyleSheet(f"color:{theme.hx('muted')}; font-size:11px;")
        g.addWidget(self.lbl_ports, 2, 0, 1, 4)

        (self.rb_4port if ports.four_port() else self.rb_2port).setChecked(True)
        self.rb_4port.toggled.connect(self._ports_changed)
        self._show_chip_fields()
        return grp

    def _ports_changed(self, four: bool):
        ports.set_num_ports(4 if four else 2)
        self._show_chip_fields()

    def _show_chip_fields(self):
        on = self.rb_4port.isChecked()
        for w in [*self.le_chips.values(), *self._chip_labels, self.lbl_ports]:
            w.setVisible(on)
        self.resize(self.width(), max(self.height(), 780 if on else 700))

    def _fridge_card(self, kind, name, sub, note, highlight=False):
        frame = QFrame()
        frame.setFrameShape(QFrame.StyledPanel)
        frame.setStyleSheet(
            "QFrame { border:1px solid %s; border-radius:8px; }" %
            ("#89b4fa" if highlight else "#45475a")
        )
        row = QHBoxLayout(frame)
        row.setContentsMargins(16, 12, 16, 12)

        txt = QVBoxLayout()
        n = QLabel(name); n.setStyleSheet(f"font-size:15px; font-weight:bold; color:{theme.hx('text')}; border:none;")
        s = QLabel(sub); s.setStyleSheet(f"color:{theme.hx('subtext')}; border:none;")
        nt = QLabel(note); nt.setStyleSheet(f"color:{theme.hx('muted')}; font-size:11px; border:none;")
        txt.addWidget(n); txt.addWidget(s); txt.addWidget(nt)
        row.addLayout(txt)
        row.addStretch()

        btn = QPushButton("Select" + ("  ✓" if highlight else ""))
        btn.setObjectName("primary")
        btn.setMinimumWidth(120)
        btn.clicked.connect(lambda _=False, k=kind: self._choose(k))
        row.addWidget(btn)
        return frame

    def _choose(self, kind: str):
        if ports.four_port():
            # empty names are allowed here (analysis only); step 1 asks for them
            names = {t: ports.chip_name(t) for t in ports.BRANCHES if ports.chip_name(t)}
            problem = ports.chip_names_problem(names)
            if problem:
                QMessageBox.warning(self, "Chip names", problem)
                self.le_chips["S43"].setFocus()
                return
        instrument_manager.select_fridge(kind)
        # Lazy import to avoid circular import at module load.
        from windows.connection_window import ConnectionWindow
        self._connection_window = ConnectionWindow(on_back=self._show_again)
        self._connection_window.show()
        self.hide()

    def _show_again(self):
        self.show()

    def _tutorial(self, kind):
        from windows.tutorial_window import TutorialWindow
        if not hasattr(self, "_tuts"):
            self._tuts = []
        t = TutorialWindow(kind, self)
        self._tuts.append(t)
        t.show(); t.raise_()

    def _change_theme(self, idx):
        from PyQt5.QtWidgets import QApplication
        from core.theme import set_mode
        set_mode("dark" if idx == 0 else "light", QApplication.instance())
        self._build_ui()   # rebuild so this page repaints in the new theme immediately
