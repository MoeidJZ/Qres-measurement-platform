"""
core/analysis_io.py
===================
Read QCoDeS runs from a .db (the live one being written, or any other) and
export fit results with the required naming scheme.

Handles both storage layouts produced by this app:
  * SPD multi-power runs  -> 'pna_tr1_magnitude' / 'pna_tr1_phase' with
    setpoints 'pna_power' and 'pna_frequency_axis' (matches the existing
    circuit.analyze_qi_vs_power layout);
  * HPD / quality runs     -> custom 'mag' / 'phase' / 'frequency' / 'power'.

Listing runs is done by reading the SQLite 'runs' table directly (stable across
qcodes versions and safe to do on a database another process is writing, since
SQLite allows concurrent readers). Loading a run's data uses qcodes so the blob
format is parsed correctly; a dedicated connection is used when available so we
never disturb the measurement writer's global database path.
"""

from __future__ import annotations

import os
import re
import sqlite3
import logging
from typing import Dict, List, Optional, Tuple

import numpy as np

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Run listing (direct sqlite read; concurrency-safe)
# ---------------------------------------------------------------------------

def list_runs(db_path: str) -> List[Dict]:
    """Return [{run_id, name, timestamp}] newest first, via a read-only query."""
    runs: List[Dict] = []
    uri = f"file:{os.path.abspath(db_path)}?mode=ro"
    try:
        conn = sqlite3.connect(uri, uri=True, timeout=5)
    except Exception:
        conn = sqlite3.connect(db_path, timeout=5)
    try:
        cur = conn.cursor()
        cur.execute("SELECT run_id, name, run_timestamp FROM runs ORDER BY run_id DESC")
        for rid, name, ts in cur.fetchall():
            runs.append({"run_id": int(rid), "name": name or f"run_{rid}",
                         "timestamp": ts})
    except Exception:
        logger.exception("Failed to list runs from %s", db_path)
    finally:
        conn.close()
    return runs


def run_sparameters(db_path: str) -> Dict[int, str]:
    """
    {run_id: "S21" | "S43"} for the runs that store it. Runs measured before
    4-port support have no such entry. Read-only sqlite query, like list_runs.
    """
    uri = f"file:{os.path.abspath(db_path)}?mode=ro"
    try:
        conn = sqlite3.connect(uri, uri=True, timeout=5)
    except Exception:
        return {}
    try:
        cols = {row[1] for row in conn.execute("PRAGMA table_info(runs)")}
        if "s_parameter" not in cols:
            return {}
        return {int(i): str(s) for i, s in conn.execute(
            "SELECT run_id, s_parameter FROM runs WHERE s_parameter IS NOT NULL")}
    except Exception:
        logger.exception("Failed to read the S-parameters of the runs in %s", db_path)
        return {}
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Run loading (qcodes)
# ---------------------------------------------------------------------------

def _connect(db_path: str):
    for mod in ("qcodes.dataset.sqlite.database",
                "qcodes.dataset.sqlite.connection",
                "qcodes.dataset"):
        try:
            m = __import__(mod, fromlist=["connect"])
            if hasattr(m, "connect"):
                return m.connect(db_path)
        except Exception:
            continue
    return None


def _load_parameter_data(db_path: str, run_id: int) -> Tuple[dict, str]:
    try:
        from qcodes.dataset import load_by_id
    except Exception:
        from qcodes.dataset.data_set import load_by_id  # type: ignore
    conn = _connect(db_path)
    if conn is not None:
        ds = load_by_id(run_id, conn=conn)
    else:
        # Fallback: point qcodes at this db (only affects reads here).
        from qcodes.dataset import initialise_or_create_database_at
        initialise_or_create_database_at(db_path)
        ds = load_by_id(run_id)
    return ds.get_parameter_data(), getattr(ds, "name", f"run_{run_id}")


def load_run(db_path: str, run_id: int) -> Dict:
    """
    Return a normalised dict:
        {kind, name, powers(list[float]), freq(1d Hz),
         mag(2d [npow,nfreq] dB), phase(2d deg)}
    For single-power runs npow == 1.
    """
    pdata, name = _load_parameter_data(db_path, run_id)

    # ---- SPD multi-power layout (shared frequency axis) ------------
    mag_name = next((k for k in pdata if re.fullmatch(r"pna_tr\d+_magnitude", k)), None)
    if mag_name:
        block = pdata[mag_name]
        phase_name = mag_name.replace("_magnitude", "_phase")
        powers = np.atleast_2d(block["pna_power"])[:, 0]
        mag = np.atleast_2d(block[mag_name])
        freq = np.atleast_2d(block["pna_frequency_axis"])[0, :]
        phase = np.atleast_2d(pdata[phase_name][phase_name])
        freqs = np.tile(np.asarray(freq, float), (mag.shape[0], 1))
        return {"kind": "spd", "name": name, "powers": [float(p) for p in powers],
                "freq": np.asarray(freq, float), "freqs": freqs,
                "mag": np.asarray(mag, float),
                "phase": np.asarray(phase, float), "run_id": run_id}

    # ---- HPD / custom layout (frequency stored per power) ----------
    if "mag" in pdata:
        mb = pdata["mag"]
        mag = np.asarray(mb.get("mag"), float)
        pw = np.asarray(mb.get("power"), float)
        freq = np.asarray(pdata.get("frequency", {}).get("frequency", []), float)
        phase = np.asarray(pdata.get("phase", {}).get("phase", []), float)

        if mag.ndim == 2:                       # gridded (n_powers, n_points)
            mag2d = mag
            npow, npoint = mag2d.shape
            powers = pw[:, 0] if pw.ndim == 2 else pw.reshape(npow, npoint)[:, 0]
            freq2d = (freq if (freq.ndim == 2 and freq.shape == mag2d.shape)
                      else (freq.reshape(npow, npoint) if freq.size == mag2d.size
                            else np.tile(freq.ravel(), (npow, 1))))
            phase2d = (phase if (phase.ndim == 2 and phase.shape == mag2d.shape)
                       else (phase.reshape(npow, npoint) if phase.size == mag2d.size
                             else np.zeros_like(mag2d)))
        else:                                   # flattened — group power-major
            uniq = []
            for p in (pw.tolist() if pw.size else []):
                if not uniq or uniq[-1] != p:
                    uniq.append(float(p))
            npow = max(len(uniq), 1)
            npoint = mag.size // npow
            mag2d = mag.reshape(npow, npoint)
            freq2d = (freq.reshape(npow, npoint) if freq.size == mag.size
                      else np.tile(freq.ravel(), (npow, 1)))
            phase2d = (phase.reshape(npow, npoint) if phase.size == mag.size
                       else np.zeros_like(mag2d))
            powers = np.array(uniq) if uniq else np.arange(npow, dtype=float)
        return {"kind": "hpd", "name": name, "powers": [float(p) for p in powers],
                "freq": freq2d[0], "freqs": freq2d, "mag": mag2d,
                "phase": phase2d, "run_id": run_id}

    # ---- Generic fallback: find first magnitude-like dependent -----
    for dep, block in pdata.items():
        arrs = {k: np.asarray(v, float) for k, v in block.items()}
        mag_key = next((k for k in arrs if "mag" in k.lower()), None)
        f_key = next((k for k in arrs if "freq" in k.lower()), None)
        if mag_key and f_key:
            mag = np.atleast_2d(arrs[mag_key])
            freq = np.atleast_2d(arrs[f_key])
            freq1d = freq[0, :] if freq.ndim == 2 else freq
            freqs = freq if freq.shape == mag.shape else np.tile(freq1d, (mag.shape[0], 1))
            return {"kind": "generic", "name": name,
                    "powers": [float("nan")] * mag.shape[0],
                    "freq": freq1d, "freqs": freqs, "mag": mag,
                    "phase": np.zeros_like(mag), "run_id": run_id}
    raise ValueError(f"Run {run_id}: could not recognise data layout "
                     f"(parameters: {list(pdata.keys())}).")


def trace_at(loaded: Dict, i: int):
    """Return (freq_hz, mag_db, phase_deg) for power index i, handling both
    shared and per-power frequency axes."""
    freqs = loaded.get("freqs")
    if freqs is not None:
        freqs = np.asarray(freqs, float)
        f = freqs[i] if freqs.ndim == 2 else freqs
    else:
        f = np.asarray(loaded["freq"], float)
    return f, np.asarray(loaded["mag"][i], float), np.asarray(loaded["phase"][i], float)


def iter_traces(loaded: Dict):
    """Yield (power, freq_hz, mag_db, phase_deg) for each power in a loaded run."""
    for i, pw in enumerate(loaded["powers"]):
        f, mag, phase = trace_at(loaded, i)
        yield pw, f, mag, phase


# ---------------------------------------------------------------------------
# Name parsing -> resonator / temperature / power tags
# ---------------------------------------------------------------------------

def chip_from_name(name: str) -> str:
    """Chip name of a run: the part before ``_Res<n>_`` or ``_Wide_``."""
    name = name or ""
    for mark in ("_Res", "_Wide_"):
        if mark in name:
            return name.split(mark)[0]
    return ""


def parse_run_name(name: str) -> Dict[str, str]:
    res = re.search(r"Res(\d+)", name or "")
    pw = re.search(r"(-?\d+(?:\.\d+)?)dBm", name or "")
    temp = re.search(r"_(\d+(?:\.\d+)?(?:mK|K))(?:_|$)", name or "")
    chip = chip_from_name(name)
    return {
        "chip": chip,
        "res": f"Res{res.group(1)}" if res else "Res",
        "temp": temp.group(1) if temp else "unkT",
        "power": (pw.group(1) + "dBm") if pw else "",
    }


def res_num_from_name(name: str):
    m = re.search(r"Res(\d+)", name or "")
    return int(m.group(1)) if m else None


def quality_runs(db_path: str) -> List[Dict]:
    """Quality runs in a database (newest first), with parsed resonator number."""
    out = []
    for r in list_runs(db_path):
        if "_Quality_" in (r.get("name") or ""):
            rr = dict(r); rr["num"] = res_num_from_name(r["name"])
            out.append(rr)
    return out


def run_as_resonator(db_path: str, run_id: int) -> Dict:
    """Load a (single-power) quality run as a resonator dict ready for fitting."""
    ld = load_run(db_path, run_id)
    freq = np.asarray(ld["freq"], float)
    mag = np.asarray(ld["mag"][0], float)
    phase = np.asarray(ld["phase"][0], float)
    return {
        "num": res_num_from_name(ld["name"]),
        "name": ld["name"], "run_id": run_id,
        "chip": chip_from_name(ld["name"]),
        "s_parameter": run_sparameters(db_path).get(int(run_id)),
        "center_hz": float((freq[0] + freq[-1]) / 2.0),
        "fstart_hz": float(min(freq[0], freq[-1])),
        "fstop_hz": float(max(freq[0], freq[-1])),
        "span_mhz": float(abs(freq[-1] - freq[0]) / 1e6),
        "points": int(freq.size),
        "f_hz": freq, "mag_db": mag, "phase_deg": phase,
    }


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------

import re as _re


def _safe_filename(name: str) -> str:
    """Replace characters illegal in Windows filenames (e.g. ? from an
    unreadable-temperature label) so CSV export never fails."""
    return _re.sub(r'[<>:"/\\|?*]', "", name)


def export_wideband_csv(export_dir: str, run_name: str,
                        freq_hz, mag_db, phase_deg) -> str:
    """Write a wideband scan (no fit) as <run_name>.csv:
    frequency_Hz, magnitude_dB, phase_deg."""
    os.makedirs(export_dir, exist_ok=True)
    path = os.path.join(export_dir, _safe_filename(f"{run_name}.csv"))
    cols = [np.asarray(freq_hz, float), np.asarray(mag_db, float),
            np.asarray(phase_deg, float)]
    np.savetxt(path, np.column_stack(cols), delimiter=",",
               header="frequency_Hz,magnitude_dB,phase_deg", comments="")
    return path


def _write_ragged_csv(path: str, columns) -> None:
    """Write named columns of possibly different lengths to a CSV.

    columns is a list of (header, array) pairs. The file has as many rows as the
    longest column; any column that is shorter (e.g. the fitted trace, which only
    spans the fit range) leaves its trailing cells EMPTY rather than padded with
    zeros. Values are written full precision and round-trippable; non-finite
    entries (NaN/inf) are written as empty cells too.
    """
    names = [c[0] for c in columns]
    arrays = [np.asarray(c[1], float).ravel() for c in columns]
    nrows = max((a.size for a in arrays), default=0)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(",".join(names) + "\n")
        for r in range(nrows):
            cells = []
            for a in arrays:
                if r < a.size and np.isfinite(a[r]):
                    cells.append(repr(float(a[r])))
                else:
                    cells.append("")
            fh.write(",".join(cells) + "\n")


def export_trace(export_dir: str, base_name: str, run_name: str, power_dbm,
                 freq_hz, mag_db, phase_deg, fit: Optional[dict] = None) -> str:
    """
    Write one trace to <base>_<Res>_<T>_<P>.csv. Columns:
        frequency_Hz, magnitude_dB, phase_deg
        [, frequency_sim_Hz, magnitude_sim_dB, phase_sim_deg]
    The fitted (sim) columns are appended when a successful fit is provided. They
    span only the fit range, so they are generally shorter than the raw trace;
    their trailing cells are left blank (never zero-padded). Magnitudes are in dB
    and phases in degrees for both the raw and fitted columns.
    Returns the file path.
    """
    os.makedirs(export_dir, exist_ok=True)
    tags = parse_run_name(run_name)
    p_tag = tags["power"] or (f"{power_dbm:g}dBm" if power_dbm == power_dbm else "")
    parts = [base_name, tags.get("chip", ""), tags["res"], tags["temp"]] + ([p_tag] if p_tag else [])
    fname = _safe_filename("_".join(p for p in parts if p) + ".csv")
    path = os.path.join(export_dir, fname)

    columns = [
        ("frequency_Hz", np.asarray(freq_hz, float)),
        ("magnitude_dB", np.asarray(mag_db, float)),
        ("phase_deg", np.asarray(phase_deg, float)),
    ]

    if fit and fit.get("ok"):
        f_sim = fit.get("f_sim_hz")
        m_sim = fit.get("mag_sim_db")
        p_sim = fit.get("phase_sim_deg")
        if f_sim is not None and m_sim is not None and p_sim is not None:
            f_sim = np.asarray(f_sim, float).ravel()
            m_sim = np.asarray(m_sim, float).ravel()
            p_sim = np.asarray(p_sim, float).ravel()
            if f_sim.size and f_sim.size == m_sim.size == p_sim.size:
                columns += [
                    ("frequency_sim_Hz", f_sim),
                    ("magnitude_sim_dB", m_sim),
                    ("phase_sim_deg", p_sim),
                ]

    _write_ragged_csv(path, columns)
    return path


METRICS_HEADER = ("run_id,chip_res,temperature_mK,power_idx,freq_idx_start,freq_idx_end,"
                  "power_dBm,photon_count,Qi,Qc,Ql,fr,phi,tau,Qi_err,Qc_err,Ql_err,fr_err,"
                  "measurement_type\n")


def _num(x):
    """Full-precision, round-trippable number for CSV (blank for None/NaN).
    Whole numbers are written without a trailing .0 (used for indices)."""
    if x is None:
        return ""
    try:
        xf = float(x)
    except Exception:
        return str(x)
    if not np.isfinite(xf):
        return ""
    if xf == int(xf) and abs(xf) < 1e15:
        return str(int(xf))
    return repr(xf)


def _numf(x):
    """Like _num but always keeps a float form (e.g. -100.0), for power/temperature."""
    if x is None:
        return ""
    try:
        xf = float(x)
    except Exception:
        return str(x)
    if not np.isfinite(xf):
        return ""
    return repr(xf)


def _temp_mK(temp_tag) -> str:
    m = re.match(r"(-?\d+(?:\.\d+)?)(mK|K)$", str(temp_tag or ""))
    if not m:
        return ""
    v = float(m.group(1))
    return _numf(v if m.group(2) == "mK" else v * 1000.0)


def append_metrics(export_dir: str, base_name: str, run_id, run_name,
                   power_idx, freq_idx_start, freq_idx_end, power_dbm,
                   fit: dict, measurement_type: str = "single_power") -> str:
    """Append one fit-result row (per power) to <base>.csv, matching the
    standard column schema (run_id, chip_res, temperature_mK, power_idx,
    freq_idx_start/end, power_dBm, photon_count, Q's, fr, phi, tau, errors,
    measurement_type)."""
    os.makedirs(export_dir, exist_ok=True)
    path = os.path.join(export_dir, f"{base_name}.csv")
    tags = parse_run_name(run_name)
    chip = tags.get("chip", "")
    chip_res = f"{chip}_{tags['res']}" if chip else tags["res"]
    new = not os.path.exists(path)
    with open(path, "a", encoding="utf-8") as fh:
        if new:
            fh.write(METRICS_HEADER)
        fh.write(",".join(str(x) for x in [
            run_id, chip_res, _temp_mK(tags["temp"]),
            _num(power_idx), _num(freq_idx_start), _num(freq_idx_end),
            _numf(power_dbm), _num(fit.get("photons")),
            _num(fit.get("Qi")), _num(fit.get("Qc")), _num(fit.get("Ql")),
            _num(fit.get("fr")), _num(fit.get("phi")), _num(fit.get("tau", 0)),
            _num(fit.get("Qi_err")), _num(fit.get("Qc_err")),
            _num(fit.get("Ql_err")), _num(fit.get("fr_err")),
            measurement_type,
        ]) + "\n")
    return path


def _fmt(x):
    return "" if x is None else (f"{x:.8g}" if isinstance(x, (int, float)) else str(x))
