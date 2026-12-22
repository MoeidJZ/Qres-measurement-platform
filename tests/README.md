# Tests

    python tests/run_all.py            # every simulator test, about 2 min
    python tests/run_all.py 4port      # only the scripts whose name contains "4port"
    python tests/test_hpd_plan.py      # one script, with its full output

They run from any folder and need qcodes, PyQt5 and scipy, but no VISA, instrument
or display. The list of the scripts is in Section 11 of the main README.

| File / folder | Content |
|---|---|
| `test_*.py` | Simulator tests: plain scripts that print PASS / FAIL and exit with 0 or 1 (not pytest) |
| `harness.py` | Paths, temporary folder and settings for the tests, driver on a simulated VNA. Import it first. |
| `fake_pna.py` | Strict SCPI emulator of an N5235A, a 4-port N52xx and a 4-port E5080B |
| `hardware/` | Checks for the **real** VNA; not started by `run_all.py` |
| `hardware/results/` | Logs and traces of the smoke test |
| `archive/` | `hpd_seed_check.zip`, an older copy of the seed check files |

Pictures of all windows in 4-port mode: set `QRES_TEST_SHOTS` to a folder and run
`test_4port_gui.py`.
