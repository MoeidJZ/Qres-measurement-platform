"""
windows/widgets/qi_plot.py
==========================
Shared look of the live Qi-versus-power plots (steps 4 and 5).
"""

from __future__ import annotations

import numpy as np

from core import theme


def setup_qi_plot(plot) -> None:
    """Axes, log scale, grid, legend and theme colours of a Qi(P) plot."""
    theme.style_plot(plot)
    plot.setLabel("bottom", "PNA power", units="dBm")
    plot.setLabel("left", "Qi")
    plot.getAxis("left").enableAutoSIPrefix(False)
    plot.setLogMode(x=False, y=True)
    plot.showGrid(x=True, y=True, alpha=0.3)
    plot.addLegend(labelTextColor=theme.hx("text"))


def log_error_bars(y, err) -> dict:
    """
    y / top / bottom of a pyqtgraph ErrorBarItem on a log axis. The item ignores
    the log mode of the plot, so it needs log10 values; with linear values the
    axis would stretch over hundreds of decades.
    """
    y = np.asarray(y, float)
    err = np.asarray(err, float)
    ly = np.log10(y)
    return {"y": ly, "top": np.log10(y + err) - ly, "bottom": ly - np.log10(y - err)}
