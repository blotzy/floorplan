# /// script
# requires-python = ">=3.10"
# dependencies = ["ezdxf>=1.4", "matplotlib", "shapely>=2", "pymupdf"]
# ///
"""The parkway trees packet for LA County Public Works (renders/county/220-Laurel-parkway-trees.pdf).

Pages 1-2 are drawn from the current site plan A-1 (a detail of the parkway, then the full sheet); the photo
pages (3 on) are carried over from the existing packet.

    uv run scripts/parkway_packet.py
"""
from __future__ import annotations

import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

import permit_set as P  # noqa: E402
import schematic as S  # noqa: E402

OUT = S.RENDERS / "county" / "220-Laurel-parkway-trees.pdf"
HEAD = "220 Laurel Dr, Altadena 91001 (APN 5832-003-027) - Eaton Fire rebuild - east parkway trees"
DETAIL = (S.LOT_X0 - 20, S.EDGE_OF_PAVEMENT - 45, 720, 420)        # plan inches: x0, y0, x1, y1


PLAN_BOX = (0.04, 0.13, 0.96, 0.93)                                 # the drawing's area on the page (fractions)


def page(caption):
    """A letter page with the header and caption; the drawing goes in PLAN_BOX afterwards, as vectors."""
    fig = plt.figure(figsize=(11, 8.5))
    fig.text(0.5, 0.965, HEAD, ha="center", va="top", fontsize=11, color="#444")
    import textwrap
    fig.text(0.5, 0.075, "\n".join(textwrap.wrap(caption, 110)), ha="center", va="center", fontsize=12)
    return fig


def vector_pdf(fig):
    buf = io.BytesIO(); fig.savefig(buf, format="pdf"); plt.close(fig)
    return buf.getvalue()


def detail_png():
    fig, ax = P.site_plan_fig()
    x0, y0, x1, y1 = DETAIL
    olive = next(t for t in S.REMOVED_TREES if "OLIVE" in t[2])
    ficus = next(t for t in S.REMOVED_TREES if "FICUS" in t[2])
    ax.annotate("", (olive[0] - 16, olive[1] + 26), (ficus[0] + 16, olive[1] + 26),
                arrowprops=dict(arrowstyle="<->", color="#b03a2e", lw=0.8))
    ax.text((olive[0] + ficus[0]) / 2, olive[1] + 30, f"~{P.ftin(round(olive[0] - ficus[0]))} (survey)",
            ha="center", va="bottom", fontsize=6, color="#b03a2e", weight="bold")
    for a in list(fig.artists) + list(fig.texts) + list(fig.lines):
        a.remove()
    ax.set_xlim(x0, x1); ax.set_ylim(y0, y1)
    w, h = (x1 - x0), (y1 - y0)
    fig.set_size_inches(10, 10 * h / w)
    ax.set_position([0, 0, 1, 1])
    return vector_pdf(fig)


def sheet_pdf():
    fig, _ = P.site_plan_fig()
    return vector_pdf(fig)


def main():
    import pymupdf
    from matplotlib.backends.backend_pdf import PdfPages
    old = pymupdf.open(OUT)
    buf = io.BytesIO()
    with PdfPages(buf) as pdf:
        drawings = []
        for img, cap in ((detail_png(), "Site plan A-1 (detail): the new driveway approach (18' wide, straight to the "
                          "carport), the two east parkway trees marked for removal (the ficus and, about 13'-6\" "
                          "west of it, the olive; both on the survey), and the old driveway and its approach (from "
                          "the survey) to be removed, the approach closed and the parkway restored."),
                         (sheet_pdf(), "Site plan A-1, full sheet (owner-prepared draft).")):
            drawings.append(img)
            fig = page(cap); pdf.savefig(fig); plt.close(fig)
    new = pymupdf.open("pdf", buf.getvalue())
    for i, d in enumerate(drawings):                                  # the drawings as vectors, fitted in PLAN_BOX
        pg = new[i]; W, H = pg.rect.width, pg.rect.height
        x0, y0, x1, y1 = PLAN_BOX
        src = pymupdf.open("pdf", d)
        pg.show_pdf_page(pymupdf.Rect(W * x0, H * (1 - y1), W * x1, H * (1 - y0)), src, 0)
        src.close()
    new.insert_pdf(old, from_page=2)                                  # the photo pages
    new.set_metadata({"title": OUT.stem})
    data = new.tobytes(garbage=3, deflate=True)
    old.close()
    OUT.write_bytes(data)
    for i in (0, 1):
        new[i].get_pixmap(dpi=100).save(S.RENDERS / "county" / f"_packet-p{i + 1}.png")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
