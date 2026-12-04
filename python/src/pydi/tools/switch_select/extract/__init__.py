"""Datasheet chart readers used to build device files for switch-select.

  pdf_charts       vector characteristic diagrams (curves as paths, tick labels as text)
  seg_charts       older segment-drawn sheets: frames from line rectangles or stroked boxes, curves as short
                   segments in drawing order
  raster_digitize  charts embedded as images: frame detection and column-by-column curve tracing

They return curves in data units; matching curves to legend entries and datasheet table values is left to
the caller, which holds the part data (none ships here).
"""
