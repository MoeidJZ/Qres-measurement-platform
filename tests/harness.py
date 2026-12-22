"""
Shared setup of the simulator tests. Import it first in every test script:

* puts the project root on sys.path, so the scripts run from any folder;
* sends the app settings to a temporary file, so the tests never read or change
  the settings of the installed program;
* selects the off-screen Qt platform and UTF-8 output (Windows consoles);
* ``tmp(name)`` gives a path in a temporary folder that is removed at exit;
* ``make_pna`` builds a QCoDeS PNA driver on top of FakePNAHandle (no real VISA).
"""
from __future__ import annotations

import atexit
import contextlib
import os
import shutil
import sys
import tempfile

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS)
for p in (TESTS, ROOT):
    if p not in sys.path:
        sys.path.insert(0, p)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
for _stream in (sys.stdout, sys.stderr):
    with contextlib.suppress(Exception):
        _stream.reconfigure(encoding="utf-8", errors="replace")

_TMP = tempfile.mkdtemp(prefix="qres_tests_")
atexit.register(shutil.rmtree, _TMP, ignore_errors=True)


def tmp(name: str) -> str:
    return os.path.join(_TMP, name)


from core.settings import settings as _settings  # noqa: E402
_settings.path = tmp("settings.json")
_settings._data = {}

from qcodes.instrument import Instrument, VisaInstrument  # noqa: E402

from fake_pna import FakePNAHandle, Resonator  # noqa: E402,F401


@contextlib.contextmanager
def fake_visa(handle: FakePNAHandle):
    """Every VISA connection opened inside goes to ``handle``."""
    orig = VisaInstrument._connect_and_handle_error
    VisaInstrument._connect_and_handle_error = lambda self, address, visalib: handle
    try:
        yield handle
    finally:
        VisaInstrument._connect_and_handle_error = orig


def make_pna(cls, handle: FakePNAHandle, name="pna"):
    Instrument.close_all()
    with fake_visa(handle):
        return cls(name, "TCPIP0::fake-pna::inst0::INSTR")
