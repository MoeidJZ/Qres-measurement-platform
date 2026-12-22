"""
core/ports.py
=============
2-port / 4-port VNA support: which measurement branches exist, which chip sits
on which branch, and how resonators are labelled.

A *branch* is one complete signal path through the cryostat:

    branch   source port   receiver port   used in
    S21      1             2               2-port and 4-port mode
    S43      3             4               4-port mode only

Ports 3 and 4 mirror ports 1 and 2, but for a different chip. The branches are
always measured one after the other, never at the same time: the VNA channel
holds a single trace, and that trace is switched between S21 and S43.

Rule used in the whole program
------------------------------
A resonator dict carries ``r["trace"]`` ("S21" or "S43") only in 4-port mode.
In 2-port mode the key is absent and everything (labels, commands, run names)
is the same as before 4-port support was added.

Labels
------
* measurement steps, 4-port:  ``S21-Res 1``, ``S43-Res 1``
* measurement steps, 2-port:  ``<chip>_Res1`` (or ``Res 1`` without a chip name)
* run names and analysis:     always ``<chip>_Res1_...``, so the chip name takes
  the place of S21 / S43. The branch is also stored in the run's metadata
  (``s_parameter``), so a run loaded from a database is measured again on the
  right ports.

No Qt / qcodes dependency.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from core.settings import settings

BRANCHES: Dict[str, Tuple[int, int]] = {"S21": (1, 2), "S43": (3, 4)}   # (source, receiver)
DEFAULT_TRACE = "S21"

# the S21 chip keeps the settings key of the 2-port version
_CHIP_KEYS = {"S21": "wideband.chip_name", "S43": "wideband.chip_name_s43"}


# ---------------------------------------------------------------------------
# Mode and chip names (settings)
# ---------------------------------------------------------------------------

def num_ports() -> int:
    """2 or 4, as chosen on the welcome window."""
    try:
        return 4 if int(settings.get("app.num_ports", 2) or 2) == 4 else 2
    except (TypeError, ValueError):
        return 2


def set_num_ports(n: int) -> None:
    settings.set("app.num_ports", 4 if int(n) == 4 else 2)


def four_port() -> bool:
    return num_ports() == 4


def active_traces() -> List[str]:
    """Branches available in the present mode, in measurement order."""
    return ["S21", "S43"] if four_port() else ["S21"]


def chip_name(trace: str = DEFAULT_TRACE) -> str:
    return str(settings.get(_CHIP_KEYS[trace], "") or "").strip()


def set_chip_name(trace: str, name: str) -> None:
    settings.set(_CHIP_KEYS[trace], (name or "").strip())


def chip_names_problem(names: Dict[str, str]) -> Optional[str]:
    """
    None if the chip names of the branches to be used are fine, else a message.
    ``names`` maps trace -> chip name. The names must be present and different:
    runs are identified by the chip name, so two chips with the same name could
    not be told apart in the database and in the analysis.
    """
    for trace, name in names.items():
        if not (name or "").strip():
            return f"Enter the name of the chip on {trace} (ports {ports_text(trace)})."
    seen: Dict[str, str] = {}
    for trace, name in names.items():
        k = name.strip().lower()
        if k in seen:
            return (f"The chips on {seen[k]} and {trace} have the same name "
                    f"('{name.strip()}'). Give them different names; the chip name is "
                    "what separates their runs in the database and in the analysis.")
        seen[k] = trace
    return None


def ports_text(trace: str) -> str:
    src, rec = BRANCHES.get(trace, (0, 0))
    return f"{src} → {rec}"


# ---------------------------------------------------------------------------
# Resonator identity and labels
# ---------------------------------------------------------------------------

def res_key(r: dict) -> str:
    """Unique key of a resonator: chip name and number."""
    return f"{r.get('chip') or ''}|{r['num']}"


def trace_of(r: dict, default: str = DEFAULT_TRACE) -> str:
    """The S-parameter to measure this resonator with."""
    return r.get("trace") or default


def short_label(r: dict, others: Optional[List[dict]] = None) -> str:
    """
    Label for lists and legends in the measurement steps.

    ``others`` (optional) are the resonators shown together with ``r``. If a
    second chip was measured on the same branch in this session, the chip name
    is added, because ``S21-Res 1`` alone would then be ambiguous.
    """
    trace, chip, num = r.get("trace"), r.get("chip") or "", r.get("num")
    if trace:
        lab = f"{trace}-Res {num}"
        if others and any(o.get("trace") == trace and (o.get("chip") or "") != chip
                          for o in others):
            lab += f" ({chip or 'unnamed'})"
        return lab
    return f"{chip}_Res{num}" if chip else f"Res {num}"


def log_label(r: dict) -> str:
    """Short name for log lines: ``S43-Res 1`` or, in 2-port mode, ``Res 1``."""
    return short_label(r) if r.get("trace") else f"Res {r.get('num')}"


def chip_filter_items(resonators: List[dict]) -> List[Tuple[str, str]]:
    """Entries (text, chip name) for the chip filter of the step windows."""
    out: List[Tuple[str, str]] = []
    seen = set()
    order = {t: i for i, t in enumerate(BRANCHES)}
    rs = sorted(resonators, key=lambda r: order.get(r.get("trace"), 0))
    for r in rs:
        chip = r.get("chip") or ""
        if chip in seen:
            continue
        seen.add(chip)
        text = chip or "(unnamed)"
        out.append((f"{r['trace']} · {text}" if r.get("trace") else text, chip))
    return out


def next_free_num(num: Optional[int], chip: str, resonators: List[dict]) -> int:
    """``num`` if this chip does not use it yet, else the next number after its last."""
    used = {r["num"] for r in resonators
            if r.get("num") is not None and (r.get("chip") or "") == (chip or "")}
    if num is not None and num not in used:
        return num
    return (max(used) + 1) if used else 1


# ---------------------------------------------------------------------------
# Runs loaded from a database
# ---------------------------------------------------------------------------

def trace_for_loaded(chip: str, stored: Optional[str]) -> Optional[str]:
    """
    Branch for a resonator loaded from a database, or None in 2-port mode.

    The present wiring comes first: if the chip name is one of the two names
    entered for this session, its branch is used. Otherwise the branch stored
    with the run, and S21 for older runs that have none.
    """
    if not four_port():
        return None
    for t in BRANCHES:
        if chip and chip_name(t).lower() == chip.strip().lower():
            return t
    return stored if stored in BRANCHES else DEFAULT_TRACE


def tag_loaded(r: dict, stored: Optional[str]) -> dict:
    """Set ``r['trace']`` for a resonator loaded from a database (4-port mode only)."""
    t = trace_for_loaded(r.get("chip") or "", stored)
    if t:
        r["trace"] = t
    return r
