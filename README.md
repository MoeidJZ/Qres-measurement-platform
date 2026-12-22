# QRes Platform

**A guided desktop program for measuring and analysing superconducting microwave resonators in a dilution refrigerator or a variable temperature cryostat.**

QRes controls a Keysight PNA vector network analyser (VNA) together with an Oxford cryostat, and it guides the user through the full measurement of a resonator chip: from the first wideband scan to the internal quality factor as a function of power and temperature. Each step has its own window, and the program does not let you move to the next step before the current step is finished. In this way every chip is measured with the same procedure, and all data are saved with the same structure and the same names. The analysis window can open any saved database, also on a computer without instruments.

<p align="center">
  <img src="docs/images/main_window.png" alt="Main window of QRes" width="600">
</p>

QRes was developed at NYU Tandon for the resonator measurements of the ProteoxS dilution refrigerator, and it is described in Appendix A of the PhD dissertation of M. Jamalzadeh (see [How to cite](#how-to-cite)).

---

## Table of contents

1. [What QRes does](#1-what-qres-does)
2. [Quick start (5 minutes)](#2-quick-start-5-minutes)
3. [Installation in detail](#3-installation-in-detail)
4. [Your first session: connection and main window](#4-your-first-session-connection-and-main-window)
5. [The measurement workflow, step by step](#5-the-measurement-workflow-step-by-step)
6. [Analysis window](#6-analysis-window)
7. [Data names and exported files](#7-data-names-and-exported-files)
8. [Physics and fitting](#8-physics-and-fitting)
9. [Settings and saved configurations](#9-settings-and-saved-configurations)
10. [Working without instruments](#10-working-without-instruments)
11. [Tests and hardware checks](#11-tests-and-hardware-checks)
12. [Building a Windows .exe](#12-building-a-windows-exe)
13. [Project structure](#13-project-structure)
14. [Troubleshooting](#14-troubleshooting)
15. [How to cite](#how-to-cite), [References](#references), [License](#license)

---

## 1. What QRes does

| Step | Window | What you do | Needs instruments |
|---|---|---|---|
| 1 | Wideband scan | Wide sweep at high power, click on the dips to pick the resonances | Yes |
| 2 | Span picker | Select a narrow frequency span around each resonance | No (uses step 1 data) |
| 3 | Quality assessment | Measure and fit each resonator once, then confirm or ignore it | Yes |
| 4 | Power-dependent sweep | Measure each confirmed resonator over a list of powers (SPD or HPD) | Yes |
| 5 | Temperature-dependent sweep | Repeat the power sweep at a list of temperatures | Yes |
| 6 | Analysis | Circle fit of any saved run, photon number, and CSV export | No |

You can run the steps one after the other, or start from any step with data loaded from an earlier run in the database. The analysis can be done during the measurement (it reads the same database safely) or later, on any computer.

**Main features**

- **Supported hardware:** Keysight PNA-L N5235A and PNA-X N5245A; Oxford Proteox dilution refrigerator, Oxford Teslatron cryostat, or a Manual mode without any cryostat.
- **Homophasal point distribution (HPD):** the frequency points of a power sweep are placed with equal steps in the phase of the resonance, with a real segment sweep of the PNA, following Baity *et al.* [3]. The standard linear sweep (SPD) is also available.
- **Circle fit:** the bundled Probst `resonator_tools` notch port fitter with the diameter correction method [1, 2], with uncertainties and χ².
- **Live feedback:** the Qi versus power plot is updated after every power, and the log warns you when a fit is not reliable.
- **Safe and interruptible:** every long sweep can be stopped, and at the end of every sweep the PNA is set to a safe state (-80 dBm, RF off), so the chip is not left under a strong drive.
- **Self-describing data:** all runs go to one QCoDeS SQLite database per session, with run names that give the chip, the resonator, the measurement type, the temperature and the frequency range.
- **Light and dark themes**, remembered settings, and two built-in tutorials (Measurement and Analysis).

---

## 2. Quick start (5 minutes)

```bash
git clone https://github.com/MoeidJZ/Qres-measurement-platform.git
cd Qres-measurement-platform
python -m venv .venv
.venv\Scripts\activate            # Windows
# source .venv/bin/activate       # macOS / Linux
pip install -r requirements.txt
python check_env.py               # every line should show [✓]
python main.py
```

Then:

1. On the welcome window choose **Other / Manual** if you only want to look around, or your cryostat if you are on the measurement PC.
2. In the connection window give the PNA address, choose a database file (`.db`) and a sample name, and press **Open Measurement Platform →**.
3. In the main window, open **Tutorial: Measurement** once. It is a short guide to the same steps as this README.

If you only want to analyse old data, choose **Other / Manual**, skip the PNA, and open **Analysis (Probst Qi vs power)** from the main window.

---

## 3. Installation in detail

### 3.1 Requirements

- **Python 3.9 to 3.12** (`check_env.py` warns for other versions).
- Packages from `requirements.txt`:

  | Package | Used for |
  |---|---|
  | PyQt5 ≥ 5.15 | GUI |
  | pyqtgraph ≥ 0.13 | Interactive plots (hover, click, draggable regions) |
  | qcodes ≥ 0.40 | Instrument framework, station, and SQLite database |
  | qcodes_contrib_drivers ≥ 0.18 | Oxford Proteox / DECS-VISA tools |
  | numpy ≥ 1.23, scipy ≥ 1.9 | Numerics and circle fit |
  | matplotlib ≥ 3.5 | Imported by the bundled Probst utilities |
  | ipywidgets ≥ 8.0, ipython ≥ 8.0 | Imported by `MercuryITC.py` when it loads |

- On the measurement PC only: a VISA library (Keysight IO Libraries Suite or NI-VISA) for the PNA.

A conda environment works as well (the `.vscode/settings.json` of the repository assumes conda). If `PyQt5` does not install, first update pip with `python -m pip install -U pip`. On Apple Silicon, use conda or the system Python if no `PyQt5` wheel exists for your Python version.

### 3.2 Check the environment

```bash
python check_env.py
```

It reports the Python version, each package, and the driver and fitter files that must sit next to `main.py`, and it prints the exact `pip install` command for anything that is missing. The four fitter files (`circuit.py`, `circlefit.py`, `calibration.py`, `utilities.py`) are always required. `Proteox.py` and `MercuryITC.py` are needed only for that cryostat.

### 3.3 Settings on the measurement PC

- **Proteox:** `Proteox.py` starts the DECS-VISA bridge (`decs_visa.py`) as a subprocess. Open `Proteox.py` and set `decs_visa_path` near the top of the file to the real `decs_visa.py` of your installed `qcodes_contrib_drivers` package. The path in the repository is the path of our lab PC, so it will not exist on your computer.
- **Teslatron:** give the VISA address in the connection window. You can save it as the new default.
- **PNA:** give the VISA address in the connection window, for example `TCPIP0::192.168.1.151::5025::SOCKET`.

---

## 4. Your first session: connection and main window

### 4.1 Welcome window

The welcome window asks **Which system are you using?**

| Choice | Description |
|---|---|
| Oxford Proteox | Dilution refrigerator, base about 15 mK. The mixing chamber temperature is used for control and run names. |
| Oxford Teslatron | VTI cryostat, base about 1.5 K. The sample (VTI loop) temperature is used for control and run names. |
| Other / Manual | No cryostat control. Use it for tests, for a bench setup, or to analyse data. |

Your last choice is marked, and the theme (Dark or Bright) can be chosen here. The two tutorials can also be opened from this window.

### 4.2 Connection window

<p align="center">
  <img src="docs/images/connection_window.png" alt="Connection window for the Proteox" width="500">
</p>

*Connection window for the ProteoxS: status of the refrigerator and of the PNA, the session database, the sample name, and the connection log.*

Work from top to bottom:

1. **Cryostat.** Press **Connect**. For the Proteox, QRes first connects to the control computer of the refrigerator, and a confirmation dialog lets you close any error popup of the DECS software before the connection finishes. For the Teslatron, edit the address in the same panel if needed.
2. **Keysight PNA (optional).** Give the address and press **Connect PNA**. The platform can open without the PNA, but the measurement steps stay disabled until the PNA is connected.
3. **Session database and sample.** Select or create the `.db` file (**Browse…**) and type the sample name. All runs of the session are saved in this database. A good habit is one database per chip, for example `C:/Qcodes_Database/<user>/<chip>/<chip>.db`.
4. Press **Open Measurement Platform →**.

The log at the bottom shows each step of the connection, and the status bar shows what is connected.

### 4.3 Main window

<p align="center">
  <img src="docs/images/main_window.png" alt="Main window" width="600">
</p>

*Main window: Session panel (left, top), Workflow panel (left, bottom), and Instrument Control panel with the temperatures, the control setpoints and the pressures of the refrigerator (right).*

<details>
<summary>Show the same window in the dark theme</summary>

<p align="center">
  <img src="docs/images/main_window_dark.png" alt="Main window, dark theme" width="600">
</p>

</details>

- **Session panel:** cryostat, PNA status, sample name, and database.
- **Workflow panel:** one button for each step (1 to 5) and for the analysis. The buttons are disabled while a measurement is running, except the analysis.
- **Instrument Control panel:** temperatures (mixing chamber, 4 K plate, still, cold plate, sample) and the pressures P1 to P6 of the gas handling system. Press **Refresh** to read the values. You can also set the mixing chamber target temperature and the heater powers of the mixing chamber and the still (**Apply**). **Pop out** separates the panel from the main window, so it stays visible during the measurement.
- **Toolbar:** Instrument Control, PNA Parameters, Theme, Tutorial: Measurement, Tutorial: Analysis, and ← Connection.

### 4.4 PNA Parameters window

<p align="center">
  <img src="docs/images/pna_parameters.png" alt="PNA Parameters window" width="400">
</p>

*PNA Parameters window, opened from the toolbar of the main window.*

Direct access to the main settings of the PNA: start and stop frequency, points (up to 100001), IF bandwidth, power, trace (S21), averaging, trigger mode, and RF output.

- **Read from PNA** reads the present settings of the instrument.
- **Apply to PNA** sends the values of the window.
- **Safe state (-80 dBm, RF off)** puts the PNA in a safe state. QRes does this automatically at the end of every sweep.

The window is locked while a measurement is running.

---

## 5. The measurement workflow, step by step

The examples below come from chip TaCN6.0-2, a TaCxN1-x chip with seven resonators between 4.4 and 5.9 GHz, measured at about 18 to 29 mK in the ProteoxS.

### Step 1: Wideband scan

<p align="center">
  <img src="docs/images/step1_wideband_scan.png" alt="Step 1, wideband scan" width="750">
</p>

*Wideband scan of chip TaCN6.0-2 from 4 to 7 GHz. The circles mark the seven picked resonances. The left panel has the sweep settings, the optional wait for a reference temperature, and the log.*

<details>
<summary>Show the same window in the dark theme</summary>

<p align="center">
  <img src="docs/images/step1_wideband_scan_dark.png" alt="Step 1, wideband scan, dark theme" width="750">
</p>

</details>

1. Type the **Chip name**. It is required, because it is used in the names of all runs of this chip.
2. Set the sweep: start and stop frequency, points (≤ 100001), IF bandwidth, power, and averaging. The window shows the frequency step, for example about 30 kHz for 3 GHz with 100001 points.
3. Start the sweep:
   - **Run sweep** starts now.
   - **Wait & run** waits for the cryostat. QRes reads a reference thermometer (usually the mixing chamber) at the chosen interval (**Check every**) and starts the sweep when the temperature is below 2 times the target. During the wait you can press **Run now** or **Stop**.
   - **Load from database…** uses a wideband scan that was saved before, so you do not need to measure again.
4. Click on the dips of the trace to pick the resonances. Each pick is marked with a circle; click again to remove it, or use **Clear picks**. The readout above the plot gives the exact frequency and |S21| under the cursor.
5. Press **Confirm picks → Span picker**.

> **Tip:** the baseline often has a ripple of several dB from standing waves in the lines, so a resonance is not always at the lowest point of the trace. Pick by eye, and look for narrow dips rather than the deepest points.

### Step 2: Span picker

*(No screenshot of this window yet.)*

The picked resonances become Res1, Res2, ... from the lowest to the highest frequency. For each resonator:

1. Drag the shaded region around the resonance, or type an exact span (for example `500 kHz`) and press **Re-show** to recentre and zoom. The centre moves to the middle of the selected region, and the span you type is the span that is measured.
2. Choose **Confirm span**, **Ignore (keep, don't measure)**, or **Discard (delete)**.
3. When all resonators are done, press **Confirm all & continue → Quality**.

A span of about 5 to 10 times the resonance bandwidth is usually a good choice. The span is kept for the next steps, and you can still change it in step 4 with **Edit freq/span…**. The curated resonator list is saved and remains after you close the program.

### Step 3: Quality assessment

<p align="center">
  <img src="docs/images/step3_quality_assessment.png" alt="Step 3, quality assessment" width="750">
</p>

*Fit of Res4 of chip TaCN6.0-2 at 5.3266 GHz in the complex plane (top), magnitude (middle) and phase (bottom). The list on the left gives fr, Qi and the state of all resonators, and the buttons under the plots act on the selected resonator.*

<details>
<summary>Show the same window in the dark theme</summary>

<p align="center">
  <img src="docs/images/step3_quality_assessment_dark.png" alt="Step 3, quality assessment, dark theme" width="750">
</p>

</details>

Each resonator is measured once at a fixed power, with more points and a narrower IF bandwidth than the wideband scan (for example 3001 points and 100 Hz), and fitted with the circle fit.

- The plots show S21 in the complex plane (top), the magnitude (middle) and the phase (bottom), with the fit in red. Drag the shaded range to change the fit window; the header shows fr, Qi, Ql and Qc.
- The list on the left gives every resonator with fr, Qi and its state: `unmeasured → measured → fitted → confirmed / ignored`.
- The first measured resonator is selected automatically, so you can check it while the others are still measured.
- Buttons for the selected resonator:

  | Button | Effect |
  |---|---|
  | Run fit | Fit again with the present fit window |
  | Confirm | Accept the resonator for the power sweep |
  | Ignore | Keep its number but skip it |
  | Delete | Remove it and free its number for another resonator |
  | Re-measure | Open a span panel for this resonator only, choose a new span around its latest trace, and measure only this resonator again |

- **Continue → Power-dependent** is enabled only when every resonator is confirmed or ignored, and at least one is confirmed.
- **Load from database… (bypass wideband + quality)** loads quality runs that were saved before.

This step finds problems before the long power sweep: a resonance outside the span, two resonances close to each other, or a poor fit. In the figure, Res4 at 5.3266 GHz gives Qi ≈ 3.2 × 10⁶, Ql ≈ 3.6 × 10⁵ and Qc ≈ 4.0 × 10⁵ at -30 dBm at the PNA (about -110 dBm on chip).

### Step 4: Power-dependent sweep

<p align="center">
  <img src="docs/images/step4_power_sweep_hpd.png" alt="Step 4, power-dependent sweep with HPD" width="750">
</p>

*Power sweep with HPD. Left, from top to bottom: sweep mode and power list, HPD options, averaging / IF bandwidth rule, power table with the Sweep column, resonators to run, and the log. Right: Qi versus PNA power for the seven resonators of chip TaCN6.0-2, updated after each power.*

<details>
<summary>Show the same window in the dark theme</summary>

<p align="center">
  <img src="docs/images/step4_power_sweep_hpd_dark.png" alt="Step 4, power-dependent sweep, dark theme" width="750">
</p>

</details>

**a. Choose the mode**

| Mode | Order | Frequency points |
|---|---|---|
| SPD (standard point distribution) | Low → high power | The same linearly spaced points for all powers |
| HPD (homophasal point distribution) | High → low power | Equal steps in the resonance phase over the full span, with a PNA segment sweep. The measured frequencies are read back and saved for every power. |

**b. Build the power table**

1. Set **P start**, **P stop**, **P step** and **Points**, and press **Generate table**. Example: -24 to -76 dBm in steps of 4 dB at the PNA, which is about -104 to -156 dBm on chip with -80 dB of line attenuation.
2. Set the **Averaging / IF-bandwidth rule**: the averages and the IF bandwidth at the lowest and the highest power. Press **Apply rule → table** and QRes interpolates them over the power list. At low power the SNR is low, so you need more averaging and a narrower IF bandwidth; at high power they only add time. In the example the IF bandwidth goes from 500 Hz at high power to 5 Hz at low power, and the averaging from 1 to 4.
3. Edit single rows with **Modify table…**. **Power table for:** lets you give one resonator its own table. Use **Save config…** and **Load config…** to reuse the same table for the next chip (see [Section 9](#9-settings-and-saved-configurations)).

The averaging is limited to 1 to 15, and the IF bandwidth to 1 to 1000 Hz.

**c. HPD options**

- **HPD from ≤ X dBm:** powers above X are measured with linear points. At high power the resonance can be distorted by the Kerr nonlinearity, and its fit should not be used to place the HPD points. The **Sweep** column of the table shows Linear or HPD for each row, and clicking a cell in this column sets the HPD start at that power.
- **Seeding:** the first HPD power uses fr and Ql of the fit at the lowest linear power; each next power uses the fit of the previous power. Before the run, a warning lists which powers are linear and which fit starts the HPD, so you can check that fit first.
- **Qi reject ×:** if Qi of a fit changes by more than this factor, the previous fit is kept to place the points.
- **Check seed fits before the sweep:** right after you press **Run power sweep**, each selected resonator is measured once with linear points at its seed power. All fits appear in one window (circle and |S21| for each resonator), where you tick which resonators may use HPD (**All HPD**, **All linear**). A resonator whose fit fails, or whose circle is too small (Ql/|Qc| < 0.01), cannot be ticked. After **Start power sweep** the run continues without you. If nobody answers within the **timeout** (10 min by default), all resonators are measured with linear points, so an unattended run is not blocked.
- **Fallback:** if the PNA does not accept the segment table for a power, that power is measured with linear points and flagged (`fallback_spd`) in the data.

**d. Run**

1. Select the resonators in **Resonators to run** (filter with **Chip**). **Load resonator(s) from DB…** takes resonators from a saved quality run.
2. Press **Run power sweep**. The plot on the right shows Qi versus PNA power for all resonators, with error bars, and is updated after each power. The log gives Qi of each power, the number of HPD segments, and the span to linewidth ratio.
3. **Stop** ends the sweep cleanly within a fraction of a second.
4. **Continue → Temperature-dependent** opens step 5 with the same resonators.

> **Noise warning:** at every power QRes reports the ratio of the background noise to the radius of the fitted circle. Below about 0.05, HPD gives clearly smaller Qi errors than SPD. Above about 0.1 the fit is biased by noise and gives a too high Qi, and this bias is larger for HPD because few of its points are near the off-resonance point. When you see this warning, add averaging or lower the IF bandwidth for that power in the table.

All powers of one resonator are saved in **one run**. In the example, Qi of the seven resonators increases from about 3 × 10⁵ at the lowest power to 3 to 6 × 10⁶ at the highest power, which is the expected TLS saturation.

### Step 5: Temperature-dependent sweep

*(No screenshot of this window yet. Its layout is close to the step 4 window, with two more groups at the top for the temperatures and the stability criterion.)*

The power sweep of step 4 is repeated at a list of temperatures.

1. **Temperatures:** give start, stop and step in mK or K, and tick **High → low** to reverse the order. **Modify temperatures…** lets you type any list; **Use range** goes back to the start/stop/step list.
2. **Stability criterion:** before each temperature, QRes sets the target, reads it back to check that the cryostat accepted it, and waits until the last `window` readings (default 30, every `poll` = 5 s) have |mean - T| < 2 mK and a standard deviation < 2 mK. `timeout (0=none)` stops the wait after the given time. The Proteox uses the mixing chamber temperature, and the Teslatron the sample temperature.
3. **Power sweep at each temperature:** the same SPD/HPD controls, table, averaging rule and HPD options as in step 4.
4. Press **Run temperature sweep**. The status line shows the measured temperature during the wait, and the plot shows one Qi versus power curve for each resonator and temperature.

If the seed fits were checked, the same choice of resonators is used at every temperature, and the HPD at each temperature starts from the fit at that temperature. Each resonator and temperature combination is saved as a separate run, labelled with the target temperature. These data are used to separate the TLS loss from the temperature dependent losses.

---

## 6. Analysis window

<p align="center">
  <img src="docs/images/analysis_window.png" alt="Analysis window" width="750">
</p>

*Analysis window with the runs of chip TaCN6.0-2. The fit of the HPD run of Res2 at -56 dBm (-136 dBm on chip) is shown in the complex plane, magnitude and phase, with the fit parameters at the top. The panel at the bottom left sets the power, the fit range, the line attenuation and the export.*

<details>
<summary>Show the same window in the dark theme</summary>

<p align="center">
  <img src="docs/images/analysis_window_dark.png" alt="Analysis window, dark theme" width="750">
</p>

*Dark theme, HPD run of Res5 at -28 dBm (-108 dBm on chip): Qi = 3.31 × 10⁶, Qc = 6.59 × 10⁵, n̄ ≈ 2.3 × 10⁵.*

</details>

Open it from the main window (**Analysis (Probst Qi vs power)**) or from the welcome window. It works without instruments and also while a measurement writes to the same database.

1. **Open .db…** and select a database. QRes asks for an **export folder** and a **base name** for the exported files of this database.
2. Select a run in the list on the left (wideband, quality, SPD and HPD runs). **Refresh runs** reloads the list during a measurement. Runs measured with other programs also open, if they are saved in the same QCoDeS format.
3. The run is fitted at once and shown in the complex plane, magnitude, and phase.
4. **Power (n / p):** move between powers with **◀ Prev** / **Next ▶** or the list. HPD runs keep their own frequency points for each power.
5. **Fit start / Fit stop:** set the fit range with the two sliders or by dragging the shaded region; the fit updates immediately. **Reset range (full)** uses all points.
6. **Attenuation (dB):** the attenuation of the input line as a negative number (-80 dB for the ProteoxS). It is added to the PNA power to give the on-chip power used for the photon number.
7. **Smoothing σ:** optional Gaussian smoothing. Keep it at 0 (default) unless you have a reason; smoothing can bias the fit.

The header shows `fr`, `Qi ± err`, `Qc ± err`, `Ql`, `φ`, `χ²`, and `n̄ @ P_chip`. In the figure, the HPD run of Res2 at -56 dBm (-136 dBm on chip) gives Qi = (8.68 ± 0.11) × 10⁵ and Qc = (1.101 ± 0.009) × 10⁶.

**Export**

| Button | Result |
|---|---|
| Save this fit (Ctrl+W) | Adds one row with the fit parameters of the current power to the metrics file |
| Fit & export all powers | Fits every power of the run with the present fit range (highest power first) and adds one row per power |
| Also save trace data + fit (per-power CSV) | When ticked, each export also writes the trace file of that power |

For a wideband run the two buttons become **Export data (CSV)** and **Export image (PNG)**.

**Keyboard shortcuts**

| Key | Action |
|---|---|
| `N` / `P` | Next / previous power |
| `→` / `←` | Move the fit range slider (not when a number field has focus) |
| `Ctrl+W` | Save this fit |

---

## 7. Data names and exported files

### 7.1 Database and run names

All runs of a session are saved in its QCoDeS SQLite database. The run name tells you what the run contains, so you do not need separate notes:

| Run type | Name pattern | Example |
|---|---|---|
| Wideband | `<chip>_Wide_<T>_<f0>to<f1>GHz_-<att>dBInlineAttenuation` | `TaCN6.0-2_Wide_29.0mK_4.000to7.000GHz_-80dBInlineAttenuation` |
| Quality | `<chip>_Res<n>_Quality_<T>_<f0>to<f1>GHz_<P>dBm` | `TaCN6.0-2_Res1_Quality_24.6mK_4.483446to4.483953GHz_-30dBm` |
| Power sweep, SPD | `<chip>_Res<n>_PowerDep_SPD_<T>_<f0>to<f1>GHz` | `TaCN6.0-2_Res1_PowerDep_SPD_22.1mK_4.483446to4.483953GHz` |
| Power sweep, HPD | `<chip>_Res<n>_PowerDep_HPD_<T>_<f0>to<f1>GHz` | `TaCN6.0-2_Res2_PowerDep_HPD_18.5mK_4.763355to4.763655GHz` |

- `<T>` is the measured temperature (target temperature in step 5). If the cryostat cannot be read, the run still runs and is labelled `?mK`, with a warning in the log.
- All powers of a power sweep are stored in one run for each resonator and temperature. HPD runs store the actual (non-uniform) frequencies of each power.

### 7.2 Exported files (analysis window)

**Trace file** (one per power, when "Also save trace data + fit" is ticked):
`<base>_<chip>_Res<n>_<T>_<P>dBm.csv`

| Column | Unit | Note |
|---|---|---|
| `frequency_Hz`, `magnitude_dB`, `phase_deg` | Hz, dB, deg | Measured trace |
| `frequency_sim_Hz`, `magnitude_sim_dB`, `phase_sim_deg` | Hz, dB, deg | Fitted curve, only over the fit range, so these columns are shorter and the remaining cells are empty |

A wideband export has only the first three columns and is named `<run name>.csv`.

**Metrics file** (cumulative, one row per saved fit): `<base>.csv`

```
run_id, chip_res, temperature_mK, power_idx, freq_idx_start, freq_idx_end,
power_dBm, photon_count, Qi, Qc, Ql, fr, phi, tau,
Qi_err, Qc_err, Ql_err, fr_err, measurement_type
```

- `power_dBm` is the **on-chip** power (PNA power + attenuation).
- `freq_idx_start` / `freq_idx_end` are the fit range as point indices, so a fit can be reproduced.
- `measurement_type` is `single_power` or `multi_power`.
- Rows are appended, so you can collect many runs and chips in one file. File names are cleaned so they are valid on Windows.

> **Note:** the analysis window and the built-in tutorial show the metrics file as `<base>_fitting_parameters.csv`, but the present code (`core/analysis_io.append_metrics`) writes it as `<base>.csv`. Look for `<base>.csv` in the export folder.

---

## 8. Physics and fitting

### 8.1 Circle fit (notch port)

QRes uses the full Probst `resonator_tools` circle fit (bundled as `circuit.py`, `circlefit.py`, `calibration.py`, `utilities.py`) in the notch port configuration, with the diameter correction method [1, 2]. For each trace it reports:

- `fr`: resonance frequency
- `Qi`: diameter-corrected internal quality factor (`Qi_dia_corr`)
- `Qc`: coupling quality factor (`absQc`; the diameter-corrected `Qc_dia_corr` is also available)
- `Ql`: loaded quality factor
- `phi`: impedance mismatch angle; `theta0`: rotation angle
- Uncertainties of `Qi`, `Qc`, `Ql`, `fr`, and the χ² of the fit

The complex plane plot shows the **raw** measured S21 together with the fitted circle, so you see directly how well the model follows the data.

### 8.2 Homophasal point distribution

For a notch resonator the phase along the circle is

```
θ(f) = θ₀ + 2·arctan( 2·Ql·(1 - f/fr) )
```

HPD places the points with equal steps in θ, so they are spread evenly around the circle instead of collecting at the off-resonance point [3, Sec. IV]. In QRes:

- fr, Ql and θ₀ come from the seed fit (Section 5, step 4).
- The points cover the **full span you selected**, not only a few linewidths.
- The point set is sent to the PNA as a few dozen contiguous linear segments. A new segment starts where the local spacing changes by more than about 20 %.
- Near fr the spacing cannot be smaller than the 1 Hz resolution of the PNA. Points that do not fit are moved outward.
- The real stimulus frequencies are read back in 64-bit (`SENS:X?`). The default 32-bit transfer would round them to about 512 Hz at 5 GHz.

### 8.3 Photon number

The on-chip power is the PNA power plus the (negative) line attenuation. The mean photon number in the resonator is calculated from the fit:

```
Qc  = |Qc| / cos(phi)          (real coupling quality factor)
n̄   = 2·Ql²·P_chip / ( ħ·(2π·fr)²·Qc )
    = P_chip·2·Ql²·cos(phi) / ( 2π·h·fr²·|Qc| )
```

This is Eq. (E2) of ref. [3] for a notch coupled resonator.

### 8.4 PNA driver

QRes uses its own copy of the QCoDeS N52xx driver, `core/drivers/keysight_pna.py`; the model class is selected from `*IDN?`. Compared with the stock driver it adds:

- Segment sweep: program and read back a segment table, and read the stimulus frequencies in 64-bit. The stock driver has no segment API and raises an error in segment mode.
- Option 216 (source attenuators) on the N5235A, for powers down to -90 dBm.
- Binary trace transfer (`FORM REAL,32`) for magnitude and phase.
- Triggering that can be stopped: the sweep is polled for completion, so **Stop** acts within a fraction of a second without breaking the VISA session.
- Tolerant mapping of values that some firmware reports as `+0` / `+1` (for example `averages_enabled`).

---

## 9. Settings and saved configurations

- **Remembered settings.** The last values you entered (addresses, sweep settings of each window, theme, last database, export folder) become the defaults of the next session. They are stored in
  - Windows: `%APPDATA%\QResPlatform\settings.json`
  - macOS: `~/Library/Application Support/QResPlatform/settings.json`
  - Linux: `~/.config/QResPlatform/settings.json`

  To go back to the factory defaults, close QRes and delete this file. The factory defaults are in `core/settings.py` (`FACTORY_DEFAULTS`).
- **Power table configs.** **Save config…** in steps 4 and 5 writes a JSON file that can be loaded again for another chip:

  ```json
  {"kind": "qres_power_schedule", "version": 2,
   "schedule": [[-24, 1, 500], [-28, 1, 500], [-76, 4, 5]],
   "hpd_start_dbm": -28}
  ```

  Each row is `[power_dBm, averages, if_bw_Hz]`. Older files without `hpd_start_dbm` also load.
- **Theme.** Dark or Bright, from the welcome window or the toolbar. All plots follow the theme.

---

## 10. Working without instruments

- Choose **Other / Manual** on the welcome window and skip the PNA connection.
- The analysis window works fully: open any `.db`, fit, and export.
- The steps can be opened to learn the interface; the controls that need the PNA stay disabled.
- `qcodes_contrib_drivers` must still be installed, but the Proteox driver is loaded only when you select the Proteox.

---

## 11. Tests and hardware checks

### 11.1 Simulator tests (no instrument)

`tests/fake_pna.py` is a strict SCPI emulator of an N5235A (binary blocks in REAL,32/64, segment table rules, error queue) with a notch resonator from Eq. (1) of Baity *et al.* [3] and a power dependent Qi. Run the tests from the `tests` folder:

```bash
cd tests
python test_stock_driver_segment.py   # shows that the stock QCoDeS driver fails in segment mode
python test_driver_segment.py         # extended driver: table, 64-bit stimulus, fallbacks
python test_hpd_plan.py               # HPD point plan against the theta mapping of the paper
python test_hpd_threshold.py          # linear above the HPD start power, HPD below, seed timeout
python test_seed_precheck.py          # seed check with a resonator whose span misses the resonance
python test_gui_hpd_start.py          # headless GUI test of the Sweep column, warning and seed dialog
python test_hpd_end_to_end.py         # full HPD power sweep against SPD and the true value (about 2 min)
```

They need qcodes, PyQt5 and scipy. The GUI test runs with `QT_QPA_PLATFORM=offscreen`, so no display is needed.

### 11.2 Checks on the real PNA

Before the first HPD run on a new PNA or after a firmware update:

```bash
# Segment sweep / HPD check over a real resonance
python -m tools.pna_segment_hw_test --address TCPIP0::<ip>::inst0::INSTR --fstart <Hz> --fstop <Hz> --power -20

# Smoke test of the segment commands, no resonator needed
python pna_segment_smoke_test.py --list        # list the VISA instruments
python pna_segment_smoke_test.py --address TCPIP0::<ip>::inst0::INSTR
```

`pna_segment_hw_test` also accepts `--points` (default 2001), `--ifbw` (default 100 Hz) and `--avg` (default 1). The smoke test reports PASS or FAIL for each step (linear sweep, segment table in one command, segment by segment, driver path with 64-bit stimulus, averaged segment sweep) and prints the PNA error queue when a step fails. Its log and trace files (`pna_segment_smoke_*.log.txt`, `*_traces.npz`) are written next to the script.

---

## 12. Building a Windows .exe

```bat
pip install pyinstaller
pyinstaller qres_platform.spec
```

The program is created in `dist\QResPlatform\QResPlatform.exe` (one-folder build). Zip the whole `dist\QResPlatform` folder to move it to another PC.

- A one-folder build is used because `Proteox.py` starts `decs_visa.py` as a subprocess, and these files must sit next to the exe. It also lets you replace `circuit.py` or a driver without rebuilding.
- Before building, place `circuit.py` (and the other fitter files), `MercuryITC.py`, `Proteox.py` and the DECS-VISA files next to `main.py`, and check that the interpreter path used to start `decs_visa.py` is valid on the target PC.
- Windows SmartScreen or antivirus may flag a new unsigned exe. Allow it, or sign the exe.
- `ModuleNotFoundError: circuit` (or a driver) in the frozen build means the file was not next to `main.py` at build time. Add it and rebuild, or add it to `hiddenimports` in the spec file.

---

## 13. Project structure

```
Qres-measurement-platform/
├── main.py                      # Entry point: python main.py
├── check_env.py                 # Environment check (packages and driver files)
├── requirements.txt
├── qres_platform.spec           # PyInstaller build
├── README.md  README_RUN.md  BUILD.md  ROADMAP.md  LICENSE
│
├── circuit.py  circlefit.py     # Probst resonator_tools circle fit (bundled, required)
├── calibration.py  utilities.py
├── Proteox.py                   # Oxford Proteox driver (oiDECS / DECS-VISA)
├── MercuryITC.py                # Oxford Teslatron driver (MercuryiTC)
├── pna_segment_smoke_test.py    # Smoke test of PNA segment commands
│
├── core/
│   ├── settings.py              # Remembered settings (JSON) and factory defaults
│   ├── theme.py                 # Light/dark themes and plot style
│   ├── fridge.py                # Cryostat backends: Proteox, Teslatron, Manual
│   ├── instrument_manager.py    # Owns cryostat + PNA + QCoDeS station + database, "busy" state
│   ├── connect_workers.py       # Connection threads
│   ├── control_workers.py       # Instrument control threads
│   ├── measure_workers.py       # Wideband, Quality, Power and Temperature workers
│   ├── pna_segment.py           # HPD point plan → PNA segment table
│   ├── fitting.py               # Circle fit wrapper, photon number
│   ├── analysis_io.py           # Run loading, name parsing, CSV export
│   ├── schedule_io.py           # Save/load power table configs
│   └── drivers/keysight_pna.py  # N52xx driver with segment sweep (N5235A, N5245A)
│
├── windows/
│   ├── welcome_window.py  connection_window.py  main_window.py
│   ├── instrument_control_dock.py  pna_window.py
│   ├── wideband_window.py  span_picker_window.py  quality_window.py
│   ├── power_window.py  temperature_window.py  hpd_controls.py
│   ├── analysis_window.py  tutorial_window.py  dialogs.py
│   └── widgets/                 # spectrum_plot, span_plot, fit_plot, resonator_fit_view
│
├── tools/pna_segment_hw_test.py # Hardware check of segment sweep / HPD
├── tests/                       # Simulated PNA and test scripts (Section 11)
└── docs/images/                 # Screenshots used in this README (keep this folder with README.md)
```

**Where to start reading the code:** `main.py` → `windows/welcome_window.py` → `windows/connection_window.py` → `windows/main_window.py`. Each step window starts a worker from `core/measure_workers.py` in a separate thread, and the worker talks to the instruments only through `core/instrument_manager.py`. The HPD logic is in `core/pna_segment.py` (point plan and segment table) and in `measure_resonator_hpd` of `core/measure_workers.py` (seeding, reject factor, fallback).

---

## 14. Troubleshooting

| Problem | Cause and solution |
|---|---|
| `check_env.py` reports a missing fitter file | `circuit.py`, `circlefit.py`, `calibration.py` and `utilities.py` must be in the project root. |
| Proteox does not connect | Check `decs_visa_path` in `Proteox.py` (Section 3.3). Close any DECS error popup, then confirm the dialog in QRes. |
| Measurement buttons are grey | The PNA is not connected, or a measurement is running (the platform is "busy"). |
| Sweep does not stop at once | **Stop** acts at the end of the present poll cycle (a fraction of a second). The PNA is then set to the safe state. |
| Temperature shows `?mK` | The cryostat temperature could not be read. The run is still saved with this label. Check the cryostat connection. |
| "noise/radius" warning in the power sweep | Low SNR; the fit may give a too high Qi, especially for HPD. Add averaging or lower the IF bandwidth for that power. |
| "segment sweep unavailable" | The PNA refused the segment table for that power, so it was measured with linear points (`fallback_spd`). Run `tools/pna_segment_hw_test.py` to find the reason. Segment SCPI spelling can change with firmware; see `core/pna_segment.py`. |
| Very high Q with a small span | Near fr the HPD spacing is limited to 1 Hz. If the points do not fit in the span at 1 Hz, reduce the points or widen the span. |
| Seed check window shows a resonator that cannot be ticked | Its fit failed or its circle is too small (Ql/\|Qc\| < 0.01). Check the span with **Edit freq/span…** or measure it again in step 3. |
| Fit in the analysis looks wrong | Narrow the fit range around the resonance with the sliders, keep smoothing at 0, and check that the run has a real resonance. |
| Cannot find the metrics file | It is `<base>.csv` in the export folder (see the note in Section 7.2). |
| No PyQt5 or VISA on a computer | Use Manual mode and the analysis window only. |

---

## How to cite

If you use QRes for published data, please cite the repository at the release or commit you used, and:

> M. Jamalzadeh, *Materials Engineering for the Realization of Compact, Low-Loss Superconducting Resonators*, PhD dissertation, New York University Tandon School of Engineering (2027), Appendix A: QRes Measurement Platform.

Please also cite refs. [1, 2] for the circle fit and ref. [3] for the HPD method.

## Acknowledgements

- The circle fit uses the `resonator_tools` notch port fitter of S. Probst *et al.* [1], with the diameter correction method [2].
- The HPD acquisition and the photon number convention follow Baity *et al.* [3].
- Instrument control is built on [QCoDeS](https://qcodes.github.io/Qcodes/) and `qcodes_contrib_drivers`.
- QRes was developed with the help of an AI coding assistant (Claude, Anthropic).

## References

1. S. Probst, F. B. Song, P. A. Bushev, A. V. Ustinov, and M. Weides, "Efficient and robust analysis of complex scattering data under noise in microwave resonators," *Review of Scientific Instruments* **86**, 024706 (2015). https://doi.org/10.1063/1.4907935
2. M. S. Khalil, M. J. A. Stoutimore, F. C. Wellstood, and K. D. Osborn, "An analysis method for asymmetric resonator transmission applied to superconducting devices," *Journal of Applied Physics* **111**, 054510 (2012). https://doi.org/10.1063/1.3692073
3. P. G. Baity, C. Maclean, V. Seferai, J. Bronstein, Y. Shu, T. Hemakumara, and M. Weides, "Circle fit optimization for resonator quality factor measurements: Point redistribution for maximal accuracy," *Physical Review Research* **6**, 013329 (2024). https://doi.org/10.1103/PhysRevResearch.6.013329

## License

MIT License. See [`LICENSE`](LICENSE).
