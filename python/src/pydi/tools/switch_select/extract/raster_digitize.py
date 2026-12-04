#!/usr/bin/env python3
"""
Minimal raster chart digitizer for datasheets whose characteristic plots are embedded images (Navitas).

* frame(): finds the black axis frame (rows/columns with long dark runs).
* Axis ranges are supplied by the caller (read once from the chart), linear or log.
* trace(): follows one curve column by column from a seed point, always taking the dark-pixel run
  closest to the previous position. Light-grey grid and leader lines are excluded by a darkness
  threshold; legends and annotation text are avoided by continuity from the seed.
"""
import numpy as np
from PIL import Image


def load(path):
    im = np.asarray(Image.open(path).convert("L"), dtype=float)
    return im


def frame(gray, dark=90, frac=0.6):
    m = gray < dark
    h, w = m.shape
    cols = np.where(m.sum(0) > frac * h * 0.8)[0]
    rows = np.where(m.sum(1) > frac * w * 0.8)[0]
    if len(cols) < 2 or len(rows) < 2:
        raise ValueError("frame not found")
    return int(cols.min()), int(rows.min()), int(cols.max()), int(rows.max())


class Axes:
    def __init__(self, fr, xr, yr, xlog=False, ylog=False):
        self.x0, self.y0, self.x1, self.y1 = fr
        self.xr, self.yr, self.xlog, self.ylog = xr, yr, xlog, ylog

    def _f(self, v, lo, hi, log):
        return (np.log10(v) - np.log10(lo)) / (np.log10(hi) - np.log10(lo)) if log else (v - lo) / (hi - lo)

    def _inv(self, f, lo, hi, log):
        return 10 ** (np.log10(lo) + f * (np.log10(hi) - np.log10(lo))) if log else lo + f * (hi - lo)

    def px(self, x):
        return self.x0 + self._f(x, *self.xr, self.xlog) * (self.x1 - self.x0)

    def py(self, y):
        return self.y1 - self._f(y, *self.yr, self.ylog) * (self.y1 - self.y0)

    def dx(self, col):
        return self._inv((col - self.x0) / (self.x1 - self.x0), *self.xr, self.xlog)

    def dy(self, row):
        return self._inv((self.y1 - row) / (self.y1 - self.y0), *self.yr, self.ylog)


def _runs(colmask):
    idx = np.where(colmask)[0]
    if len(idx) == 0:
        return []
    splits = np.where(np.diff(idx) > 1)[0] + 1
    return [(g[0], g[-1]) for g in np.split(idx, splits)]


def trace(gray, ax, seed_x, seed_y, direction=+1, dark=90, window=10, prefer="nearest", inset=3,
          max_gap=25):
    """Trace a curve from data point (seed_x, seed_y) towards +x (direction=+1) or -x (-1).
    Returns arrays (x_data, y_data) for the columns where the curve was found."""
    m = gray < dark
    c = int(round(ax.px(seed_x)))
    r = float(ax.py(seed_y))
    xs, ys = [], []
    gap = 0
    last = c
    end = ax.x1 - inset if direction > 0 else ax.x0 + inset
    while (c <= end) if direction > 0 else (c >= end):
        col = m[ax.y0 + inset: ax.y1 - inset + 1, c]
        runs = [(a + ax.y0 + inset, b + ax.y0 + inset) for a, b in _runs(col)]
        cands = [((a + b) / 2, a, b) for a, b in runs if abs((a + b) / 2 - r) <= window + 2 * gap]
        if cands:
            if prefer == "upper":
                cands.sort(key=lambda t: (t[1] > r + 2, t[1]))   # topmost run near r
            elif prefer == "lower":
                cands.sort(key=lambda t: (t[2] < r - 2, -t[2]))
            else:
                cands.sort(key=lambda t: abs(t[0] - r))
            mid, a, b = cands[0]
            y_px = a if prefer == "upper" else (b if prefer == "lower" else mid)
            r = 0.7 * mid + 0.3 * r
            xs.append(ax.dx(c)); ys.append(ax.dy(y_px))
            gap = 0
            last = c
        else:
            gap += 1
            if gap > max_gap:
                break
        c += direction
    o = np.argsort(xs)
    return np.asarray(xs)[o], np.asarray(ys)[o]


def smooth_resample(x, y, xs, log_x=False, log_y=False, win=7):
    """Median-smooth then interpolate onto xs."""
    if len(x) < 3:
        return np.interp(xs, x, y)
    from scipy.ndimage import median_filter
    yy = np.log10(np.maximum(y, 1e-12)) if log_y else y
    yy = median_filter(yy, size=min(win, len(yy) // 2 * 2 + 1), mode="nearest")
    xx = np.log10(x) if log_x else x
    xq = np.log10(xs) if log_x else xs
    out = np.interp(xq, xx, yy)
    return 10 ** out if log_y else out
