"""Chart extractor for older Infineon "Technische Information" datasheets (T4/E4/KT4/PT4 generation).

These pages draw:
  * the plot frame and legend box as four separate 0.9 pt lines each,
  * gridlines as zero-width images,
  * every curve as hundreds of short 0.6 pt line segments, with dash patterns baked in
    (a dashed curve is a run of short polylines with gaps), in drawing order, one curve after another,
  * tick labels and legend text as real text (decimal comma).
So: frames from line rectangles, axes from tick labels snapped to the image gridlines, and curves by
walking the segment stream in drawing order and starting a new curve wherever the pen jumps far.
Drawing order matches the legend order (checked against table values by the builder).
"""
import re

import numpy as np

NUM = re.compile(r"^-?\d+([.,]\d*)?([eE][-+]?\d+)?$")


def _num(t):
    t = t.replace("\x02", "").strip()
    return float(t.replace(",", ".")) if NUM.match(t) else None


def _rects(page, lw=0.9, tol=0.15):
    L = [l for l in page.lines if abs((l.get("linewidth") or 0) - lw) < tol]
    H = [l for l in L if abs(l["top"] - l["bottom"]) < 0.5]
    V = [l for l in L if abs(l["x0"] - l["x1"]) < 0.5]
    out = []
    for i, a in enumerate(H):
        for b in H[i + 1:]:
            if abs(a["x0"] - b["x0"]) > 1 or abs(a["x1"] - b["x1"]) > 1 or abs(a["top"] - b["top"]) < 10:
                continue
            y0, y1 = sorted((a["top"], b["top"]))
            x0, x1 = a["x0"], a["x1"]
            hasl = any(abs(v["x0"] - x0) < 1.2 and v["top"] <= y0 + 1.5 and v["bottom"] >= y1 - 1.5 for v in V)
            hasr = any(abs(v["x0"] - x1) < 1.2 and v["top"] <= y0 + 1.5 and v["bottom"] >= y1 - 1.5 for v in V)
            if hasl and hasr:
                out.append((x0, y0, x1, y1))
    return out


def _axis(ticks):
    ticks = sorted(set(ticks))
    if len(ticks) < 2:
        return None, False
    c = np.array([t[0] for t in ticks]); v = np.array([t[1] for t in ticks])
    if (v > 0).all() and len(v) >= 3 and np.allclose(np.diff(np.sort(np.log10(v))), 1.0, atol=0.02):
        p = np.polyfit(c, np.log10(v), 1)
        return (lambda x, p=p: 10 ** np.polyval(p, x)), True
    p = np.polyfit(c, v, 1)
    return (lambda x, p=p: np.polyval(p, x)), False


def extract_page(page, page_no=None, jump=6.0):
    rects = _rects(page)
    plots = [r for r in rects if (r[2] - r[0]) > 120 and (r[3] - r[1]) > 120]
    imgs = [im for im in page.images]
    vx = [im["x0"] for im in imgs if im["width"] < 0.5]
    hy = [im["top"] for im in imgs if im["height"] < 0.5]
    return _charts(page, page_no, plots, rects, vx, hy, lambda lw: abs(lw - 0.9) < 0.15, jump)


def extract_page_boxed(page, page_no=None, jump=6.0):
    """Later "Technische Information" sheets (some IGBT4 EconoPACK 2/3/4 parts): the plot
    frame is one stroked 1 pt rectangle, the legend a filled box, gridlines 0.25 pt lines and curves 0.8 pt
    segments in drawing order. Same curve walk as extract_page."""
    box = lambda r: (r["x0"], r["top"], r["x1"], r["bottom"])  # noqa: E731
    plots = [box(r) for r in page.rects if r.get("stroke") and not r.get("fill") and r["width"] > 120 and r["height"] > 120]
    rects = plots + [box(r) for r in page.rects if r.get("fill") and r["width"] < 120]
    grid = [l for l in page.lines if abs((l.get("linewidth") or 0) - 0.25) < 0.05]
    vx = [l["x0"] for l in grid if abs(l["x0"] - l["x1"]) < 0.5]
    hy = [l["top"] for l in grid if abs(l["top"] - l["bottom"]) < 0.5]
    return _charts(page, page_no, plots, rects, vx, hy, lambda lw: abs(lw - 0.8) > 0.1, jump,
                   words=_pdfium_words(page))


def _pdfium_words(page):
    """Words with pdfplumber-style boxes, read with pdfium. These sheets draw their chart text under a 0.25 scale
    transform that pdfminer places off the page; pdfium places it correctly."""
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(page.pdf.stream.name)
    tp, h = doc[page.page_number - 1].get_textpage(), float(page.height)
    words, cur = [], None
    for i in range(tp.count_chars()):
        ch = tp.get_text_range(i, 1)
        l, b, r, t = tp.get_charbox(i, loose=True)     # advance-width boxes: neighbouring glyphs touch
        if not ch.strip():
            cur = None
            continue
        top, bot = h - t, h - b
        # same word: overlaps the previous glyph vertically (subscripts sit lower) and starts where it ended
        if cur and min(bot, cur["bottom"]) - max(top, cur["top"]) > 0 and abs(l - cur["x1"]) <= 0.6:
            cur["text"] += ch; cur["x1"] = max(cur["x1"], r); cur["bottom"] = max(cur["bottom"], bot)
            cur["top"] = min(cur["top"], top)
        else:
            cur = {"text": ch, "x0": l, "x1": r, "top": top, "bottom": bot}
            words.append(cur)
    doc.close()
    return words


def _charts(page, page_no, plots, rects, vx, hy, skip_lw, jump, words=None):
    """Charts from frames (plots), legend boxes (the other rects inside a frame), gridline positions (vx, hy)
    and the page's line segments; skip_lw(linewidth) drops frame/grid strokes from the curve stream."""
    if words is None:
        words = page.extract_words(keep_blank_chars=False)
    charts = []
    for (x0, y0, x1, y1) in plots:
        legbox = [r for r in rects if r not in plots and r[0] >= x0 - 1 and r[2] <= x1 + 1 and r[1] >= y0 - 1 and r[3] <= y1 + 1]
        yt = [((w["top"] + w["bottom"]) / 2, _num(w["text"])) for w in words
              if _num(w["text"]) is not None and x0 - 40 <= w["x1"] <= x0 + 1 and y0 - 6 <= (w["top"] + w["bottom"]) / 2 <= y1 + 6]
        xt = [((w["x0"] + w["x1"]) / 2, _num(w["text"])) for w in words
              if _num(w["text"]) is not None and y1 - 1 <= w["top"] <= y1 + 16 and x0 - 14 <= (w["x0"] + w["x1"]) / 2 <= x1 + 14]

        def snap(v, cands, tol=4.0):
            c = min(cands, key=lambda q: abs(q - v)) if cands else v
            return c if abs(c - v) <= tol else v
        vxs = [v for v in vx if x0 - 1 <= v <= x1 + 1] + [x0, x1]
        hys = [h for h in hy if y0 - 1 <= h <= y1 + 1] + [y0, y1]
        xt = [(snap(c, vxs), v) for c, v in xt]
        yt = [(snap(c, hys), v) for c, v in yt]
        mx, xlog = _axis(xt)
        my, ylog = _axis(yt)
        if mx is None or my is None:
            continue
        # header: text lines above the frame (up to the previous chart's tick row)
        hw = [w for w in words if y0 - 60 <= w["bottom"] <= y0 - 2 and x0 - 60 <= w["x0"] <= x1 + 10]
        lines = {}
        for w in hw:
            lines.setdefault(round(w["top"] / 3), []).append(w)
        hl = []
        for _, v in sorted(lines.items()):
            ws_ = sorted(v, key=lambda w: w["x0"])
            if all(_num(w["text"]) is not None for w in ws_):
                hl = []
                continue
            hl.append(" ".join(w["text"].replace("\x02", " ") for w in ws_))
        header = "\n".join(hl)
        # legend text rows
        legend = []
        for (lx0, ly0, lx1, ly1) in legbox:
            lw_ = [w for w in words if lx0 <= w["x0"] <= lx1 and ly0 <= w["top"] <= ly1]
            rows = {}
            for w in lw_:
                rows.setdefault(round((w["top"] + w["bottom"]) / 4), []).append(w)
            for _, v in sorted(rows.items()):
                legend.append(" ".join(w["text"].replace("\x02", " ") for w in sorted(v, key=lambda w: w["x0"])))

        def in_leg(x, y):
            return any(r[0] - 0.5 <= x <= r[2] + 0.5 and r[1] - 0.5 <= y <= r[3] + 0.5 for r in legbox)
        segs = []
        for l in page.lines:
            lw = l.get("linewidth") or 0
            if skip_lw(lw):
                continue
            (ax, ay), (bx, by) = l["pts"][0], l["pts"][-1]
            if not (x0 - 0.5 <= min(ax, bx) and max(ax, bx) <= x1 + 0.5 and y0 - 0.5 <= min(ay, by) and max(ay, by) <= y1 + 0.5):
                continue
            if in_leg(ax, ay) or in_leg(bx, by):
                continue
            if abs(ax - bx) < 0.05 and abs(ay - by) > 2 and (abs(ax - x0) < 1 or abs(ax - x1) < 1):
                continue   # tick marks on the frame
            segs.append((ax, ay, bx, by, round(lw, 2)))
        curves, cur, pts = [], [], []
        last = None
        for s in segs:
            if last is not None and np.hypot(s[0] - last[0], s[1] - last[1]) > jump:
                curves.append(pts); pts = []
            pts += [(s[0], s[1]), (s[2], s[3])]
            last = (s[2], s[3])
        if pts:
            curves.append(pts)
        out = []
        for c in curves:
            a = np.array(c)
            if len(a) < 6 or np.ptp(a[:, 0]) < 0.15 * (x1 - x0) and np.ptp(a[:, 1]) < 0.15 * (y1 - y0):
                continue
            # pen-lift count per unit length characterises the dash style
            out.append({"x": mx(a[:, 0]), "y": my(a[:, 1]), "n_pts": len(a), "px": a})
        charts.append({"page": page_no, "frame": (x0, y0, x1, y1), "header": header, "legend": legend,
                       "xlog": xlog, "ylog": ylog, "curves": out, "xt": xt, "yt": yt})
    return charts


def extract_page_eupec(page, page_no=None, jump=25.0):
    """eupec/Excel-era sheets (KE3): plot area and legend are stroked rects, gridlines are lines,
    each curve is a sequence of curve objects (a solid polyline, or one small filled polygon per dash/dot)
    in drawing order."""
    words = page.extract_words(keep_blank_chars=False)
    big = [r for r in page.rects if r.get("stroke") and r["width"] > 150 and r["height"] > 100]
    keys = []
    for r in big:
        k = (r["x0"], r["top"], r["x1"], r["bottom"])
        if not any(abs(k[0] - q[0]) < 1 and abs(k[1] - q[1]) < 1 and abs(k[2] - q[2]) < 1 for q in keys):
            keys.append(k)
    plots = [k for k in keys if not any(o != k and o[0] >= k[0] - 1 and o[1] >= k[1] - 1 and o[2] <= k[2] + 1
                                         and o[3] <= k[3] + 1 for o in keys)]
    charts = []
    for (x0, y0, x1, y1) in plots:
        legbox = [(r["x0"], r["top"], r["x1"], r["bottom"]) for r in page.rects
                  if r.get("stroke") and r["width"] < 120 and r["x0"] >= x0 - 1 and r["x1"] <= x1 + 1
                  and r["top"] >= y0 - 1 and r["bottom"] <= y1 + 1]
        yt = [((w["top"] + w["bottom"]) / 2, _num(w["text"])) for w in words
              if _num(w["text"]) is not None and x0 - 40 <= w["x1"] <= x0 + 1 and y0 - 6 <= (w["top"] + w["bottom"]) / 2 <= y1 + 6]
        xt = [((w["x0"] + w["x1"]) / 2, _num(w["text"])) for w in words
              if _num(w["text"]) is not None and y1 - 1 <= w["top"] <= y1 + 16 and x0 - 14 <= (w["x0"] + w["x1"]) / 2 <= x1 + 14]
        hy = [l["top"] for l in page.lines if abs(l["top"] - l["bottom"]) < 0.5 and l["x1"] - l["x0"] > 50] + [y0, y1]
        vx = [l["x0"] for l in page.lines if abs(l["x0"] - l["x1"]) < 0.5 and l["bottom"] - l["top"] > 50] + [x0, x1]

        def snap(v, cands, tol=4.0):
            c = min(cands, key=lambda q: abs(q - v))
            return c if abs(c - v) <= tol else v
        mx, xlog = _axis([(snap(c, vx), v) for c, v in xt])
        my, ylog = _axis([(snap(c, hy), v) for c, v in yt])
        if mx is None or my is None:
            continue
        hw = [w for w in words if y0 - 90 <= w["bottom"] <= y0 - 2 and x0 - 80 <= w["x0"] <= x1 + 10]
        header = " ".join(w["text"] for w in sorted(hw, key=lambda w: (round(w["top"]), w["x0"])))
        legend = [w["text"] for w in words for (lx0, ly0, lx1, ly1) in legbox
                  if lx0 <= w["x0"] <= lx1 and ly0 <= w["top"] <= ly1]

        def in_leg(x, y):
            return any(r[0] - 0.5 <= x <= r[2] + 0.5 and r[1] - 0.5 <= y <= r[3] + 0.5 for r in legbox)
        pts_stream = []
        for c in page.curves:
            P = np.array(c["pts"], float)
            if not ((P[:, 0] >= x0 - 1).all() and (P[:, 0] <= x1 + 1).all() and (P[:, 1] >= y0 - 1).all() and (P[:, 1] <= y1 + 1).all()):
                continue
            if in_leg(*P.mean(0)):
                continue
            span = np.hypot(*np.ptp(P, 0))
            if len(P) <= 5 and span < 4:          # one dash / dot -> its centre
                pts_stream.append([tuple(P.mean(0))])
            else:
                pts_stream.append([tuple(q) for q in P])
        curves, cur, last = [], [], None
        for seg in pts_stream:
            if last is not None and np.hypot(seg[0][0] - last[0], seg[0][1] - last[1]) > jump:
                curves.append(cur); cur = []
            cur += seg
            last = seg[-1]
        if cur:
            curves.append(cur)
        out = []
        for c in curves:
            a = np.array(c)
            if len(a) < 3 or (np.ptp(a[:, 0]) < 0.15 * (x1 - x0) and np.ptp(a[:, 1]) < 0.15 * (y1 - y0)):
                continue
            o = np.argsort(a[:, 0])
            out.append({"x": mx(a[o, 0]), "y": my(a[o, 1]), "n_pts": len(a), "px": a})
        charts.append({"page": page_no, "frame": (x0, y0, x1, y1), "header": header, "legend": legend,
                       "xlog": xlog, "ylog": ylog, "curves": out})
    return charts
