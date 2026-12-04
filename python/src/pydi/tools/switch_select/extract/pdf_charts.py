#!/usr/bin/env python3
"""
Vector chart extractor for power-module datasheets (Infineon layout, works on any PDF whose
characteristic diagrams are vector paths with numeric tick labels as text).

For each plot frame on each page it returns: the header text above the frame (title + conditions),
the axis calibration (linear or log, from tick labels), and every data curve mapped to data units,
together with its dash pattern so curves can be matched to legend entries / table values.
"""
import math
import re
import sys

import numpy as np
import pdfplumber

NUM = re.compile(r"^-?\d+(\.\d*)?([eE][-+]?\d+)?$")


def _num(t):
    t = t.replace("−", "-").replace(",", "")
    return float(t) if NUM.match(t) else None


def _axis_map(ticks, coord_key):
    """ticks: list of (coord, value). Returns (fn(coord)->value, is_log) or None."""
    ticks = sorted(set(ticks))
    if len(ticks) < 2:
        return None
    c = np.array([t[0] for t in ticks])
    v = np.array([t[1] for t in ticks])
    pos = v > 0
    is_log = False
    if pos.all() and len(v) >= 3:
        r = v[1:] / v[:-1] if c[1] > c[0] else v[:-1] / v[1:]
        lr = np.log10(np.abs(v))
        # log axis if values are decades and evenly spaced in log
        if np.allclose(np.diff(np.sort(lr)), 1.0, atol=0.02):
            is_log = True
    elif pos.all() and len(v) == 2 and abs(abs(np.log10(v[1] / v[0])) - 1.0) < 0.02 and min(v) < 1.0:
        is_log = True        # only two decade labels (e.g. "0.1", "1") printed on a log axis
    if is_log:
        p = np.polyfit(c, np.log10(v), 1)
        resid = np.max(np.abs(np.polyval(p, c) - np.log10(v)))
        return (lambda x, p=p: 10 ** np.polyval(p, x)), True, resid
    p = np.polyfit(c, v, 1)
    span = (v.max() - v.min()) or 1
    resid = np.max(np.abs(np.polyval(p, c) - v)) / span
    # merged tick labels (e.g. "100012001400" when glyphs run together) wreck the fit:
    # drop the worst tick while it is a clear outlier and >= 3 ticks remain
    while resid > 0.02 and len(c) > 3:
        best = None                       # leave-one-out: drop the tick whose removal fits best
        for k in range(len(c)):
            cc, vv = np.delete(c, k), np.delete(v, k)
            pp = np.polyfit(cc, vv, 1)
            rr = np.max(np.abs(np.polyval(pp, cc) - vv)) / ((vv.max() - vv.min()) or 1)
            if best is None or rr < best[0]:
                best = (rr, cc, vv, pp)
        resid, c, v, p = best
    return (lambda x, p=p: np.polyval(p, x)), False, resid


def frames(page, min_size=80):
    """Plot-area rectangles: rects big enough, de-duplicated, and not containing another frame."""
    rs = [r for r in page.rects if r["width"] > min_size and r["height"] > min_size]
    out = []
    for r in rs:
        key = (round(r["x0"]), round(r["top"]), round(r["x1"]), round(r["bottom"]))
        if key not in [o[0] for o in out]:
            out.append((key, r))
    keys = [o[0] for o in out]
    # fallback: frames drawn as separate lines (grid + border). Group long horizontal lines by their
    # x-span; a group of >= 3 such lines with vertical lines at both ends defines a plot area.
    hl = [l for l in page.lines if abs(l["bottom"] - l["top"]) < 0.6 and (l["x1"] - l["x0"]) > min_size]
    vl = [l for l in page.lines if abs(l["x1"] - l["x0"]) < 0.6 and (l["bottom"] - l["top"]) > min_size * 0.6]
    groups = {}
    for l in hl:
        groups.setdefault((round(l["x0"]), round(l["x1"])), []).append(l["top"])
    for (gx0, gx1), tops in groups.items():
        if len(tops) < 3:
            continue
        gy0, gy1 = min(tops), max(tops)
        if gy1 - gy0 < min_size * 0.6:
            continue
        has_l = any(abs(v["x0"] - gx0) < 1.5 and v["top"] <= gy0 + 2 and v["bottom"] >= gy1 - 2 for v in vl)
        has_r = any(abs(v["x0"] - gx1) < 1.5 and v["top"] <= gy0 + 2 and v["bottom"] >= gy1 - 2 for v in vl)
        key = (gx0, round(gy0), gx1, round(gy1))
        if has_l and has_r and not any(abs(k[0] - key[0]) < 3 and abs(k[1] - key[1]) < 3 and abs(k[2] - key[2]) < 3
                                       and abs(k[3] - key[3]) < 3 for k in keys):
            keys.append(key)
    # keep innermost: drop a rect that strictly contains another candidate
    inner = []
    for k in keys:
        contains = any(o != k and o[0] >= k[0] - 1 and o[1] >= k[1] - 1 and o[2] <= k[2] + 1 and o[3] <= k[3] + 1
                       and (o[2] - o[0]) < (k[2] - k[0]) - 4 for o in keys)
        if not contains:
            inner.append(k)
    return inner


def extract_page(page, page_no):
    words = page.extract_words(keep_blank_chars=False)
    charts = []
    for (x0, y0, x1, y1) in frames(page):
        # y tick labels: numeric words just left of frame, vertically inside
        yt = [((w["top"] + w["bottom"]) / 2, _num(w["text"])) for w in words
              if _num(w["text"]) is not None and w["x1"] <= x0 + 1 and w["x1"] >= x0 - 40
              and y0 - 6 <= (w["top"] + w["bottom"]) / 2 <= y1 + 6]
        xt = [((w["x0"] + w["x1"]) / 2, _num(w["text"])) for w in words
              if _num(w["text"]) is not None and w["top"] >= y1 - 1 and w["top"] <= y1 + 16
              and x0 - 12 <= (w["x0"] + w["x1"]) / 2 <= x1 + 12]
        # snap label centres to the nearest grid/tick line (label glyph boxes sit ~1 pt off the line)
        segs = page.lines + [r for r in page.rects if r["height"] < 0.8 or r["width"] < 0.8]
        hy = [l["top"] for l in segs if abs(l["top"] - l["bottom"]) < 0.8
              and l["x0"] <= x0 + 3 and l["x1"] >= x0 - 8 and y0 - 2 <= l["top"] <= y1 + 2]
        vx = [l["x0"] for l in segs if abs(l["x1"] - l["x0"]) < 0.8
              and l["top"] <= y1 + 8 and l["bottom"] >= y1 - 3 and x0 - 2 <= l["x0"] <= x1 + 2]
        hy += [y0, y1]; vx += [x0, x1]

        def snap(v, cands, tol=4.0):
            if not cands:
                return v
            c = min(cands, key=lambda q: abs(q - v))
            return c if abs(c - v) <= tol else v
        yt = [(snap(c, hy), v) for c, v in yt]
        xt = [(snap(c, vx), v) for c, v in xt]
        mx, my = _axis_map(xt, "x"), _axis_map(yt, "y")
        if not mx or not my:
            continue
        # header: text between the previous horizontal rule and the frame top
        hdr_words = [w for w in words if w["bottom"] <= y0 - 2 and w["top"] >= y0 - 75
                     and w["x0"] >= x0 - 60 and w["x1"] <= x1 + 40]
        lines = {}
        for w in hdr_words:
            lines.setdefault(round(w["top"] / 3), []).append(w)
        hl = []
        for _, v in sorted(lines.items()):
            ws_ = sorted(v, key=lambda w: w["x0"])
            if all(_num(w["text"]) is not None for w in ws_):
                hl = []          # a tick-label row of the chart above: restart header below it
                continue
            hl.append(" ".join(w["text"] for w in ws_))
        header = "\n".join(hl)
        curves = []
        for c in page.curves:
            pts = c["pts"]
            if len(pts) < 4:
                continue
            xs = np.array([p[0] for p in pts]); ys = np.array([p[1] for p in pts])
            inside = (xs >= x0 - 1) & (xs <= x1 + 1) & (ys >= y0 - 1) & (ys <= y1 + 1)
            # accept paths mostly inside the frame (some overshoot and rely on a clipping path)
            if inside.mean() < 0.5 and not (xs.min() >= x0 - 6 and xs.max() <= x1 + 6
                                            and ys.min() >= y0 - 6 and ys.max() <= y1 + 6):
                continue
            if (xs[inside].max() - xs[inside].min() if inside.any() else 0) < 0.25 * (x1 - x0):
                continue
            # clip to the frame (paths may overshoot and rely on a clipping path)
            keep = (xs >= x0 - 0.5) & (xs <= x1 + 0.5) & (ys >= y0 - 0.5) & (ys <= y1 + 0.5)
            xs, ys = xs[keep], ys[keep]
            if len(xs) < 3:
                continue
            X = mx[0](xs); Y = my[0](ys)
            dash = c.get("dash")
            dkey = tuple(round(d, 2) for d in dash[0]) if dash and dash[0] else ()
            curves.append({"x": X, "y": Y, "dash": dkey, "lw": round(c.get("linewidth") or 0, 2),
                           "color": tuple(round(float(v), 3) for v in (c.get("stroking_color") or ()))
                           if isinstance(c.get("stroking_color"), (tuple, list)) else c.get("stroking_color")})
        # legend samples: short horizontal stroked lines inside the frame, top to bottom
        legend = []
        for l in page.lines + [c for c in page.curves if len(c["pts"]) <= 3]:
            lx = [q[0] for q in l["pts"]]; ly = [q[1] for q in l["pts"]]
            if (x0 <= min(lx) and max(lx) <= x1 and y0 <= min(ly) and max(ly) <= y1
                    and 10 <= max(lx) - min(lx) <= 40 and max(ly) - min(ly) < 0.5):
                dash = l.get("dash")
                dkey = tuple(round(d, 2) for d in dash[0]) if dash and dash[0] else ()
                legend.append((min(ly), min(lx), dkey))
        legend = [d for _, _, d in sorted(legend)]
        if curves:
            charts.append({"legend": legend, "mx": mx[0], "my": my[0],"page": page_no, "frame": (x0, y0, x1, y1), "header": header,
                           "xlog": mx[1], "ylog": my[1], "xresid": mx[2], "yresid": my[2],
                           "xticks": sorted(v for _, v in xt), "yticks": sorted(v for _, v in yt),
                           "curves": curves})
    return charts


def extract(pdf_path):
    out = []
    with pdfplumber.open(pdf_path) as pdf:
        for i, p in enumerate(pdf.pages):
            out += extract_page(p, i + 1)
    return out


def find(charts, *patterns):
    """Charts whose header matches all regex patterns (whitespace-insensitive)."""
    res = []
    for c in charts:
        h = re.sub(r"\s+", "", c["header"])
        if all(re.search(p, h) for p in patterns):
            res.append(c)
    return res


if __name__ == "__main__":
    for ch in extract(sys.argv[1]):
        print(f"p{ch['page']} xlog={ch['xlog']} ylog={ch['ylog']} n={len(ch['curves'])} "
              f"resid=({ch['xresid']:.3g},{ch['yresid']:.3g})  {ch['header'].splitlines()[0] if ch['header'] else ''}")


def segments_by_color(page, chart):
    """All stroked path points (incl. tiny dash segments) inside a chart, grouped by stroke colour,
    mapped to data units. Used for dashed curves drawn as many short pieces."""
    x0, y0, x1, y1 = chart["frame"]
    out = {}
    for o in page.curves + page.lines:
        pts = o.get("pts") or []
        col = o.get("stroking_color")
        col = tuple(round(float(v), 3) for v in col) if isinstance(col, (tuple, list)) else col
        for (px, py) in pts:
            if x0 + 0.5 <= px <= x1 - 0.5 and y0 + 0.5 <= py <= y1 - 0.5:
                out.setdefault(col, []).append((float(chart["mx"](px)), float(chart["my"](py))))
    return {k: np.array(v) for k, v in out.items()}
