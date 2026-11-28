"""PDF documents in Hindi (Devanagari shaped with HarfBuzz via fpdf2).

Decision: fpdf2 instead of ReportLab, because ReportLab cannot shape Devanagari conjuncts."""
from __future__ import annotations

from pathlib import Path

from fpdf import FPDF

from ..config import ASSETS_DIR

FONT_DIR = ASSETS_DIR / "fonts"
PINK = (219, 39, 119)
INK = (40, 20, 40)
MUTED = (120, 90, 110)


def _has_rupee() -> bool:
    try:
        from fontTools.ttLib import TTFont

        return 0x20B9 in TTFont(str(FONT_DIR / "NotoSans-Regular.ttf")).getBestCmap()
    except Exception:  # noqa: BLE001
        return False


_RUPEE_OK = None


def rs(text: str) -> str:
    global _RUPEE_OK
    if _RUPEE_OK is None:
        _RUPEE_OK = _has_rupee()
    return text if _RUPEE_OK else text.replace("₹", "Rs. ")


class Doc(FPDF):
    def __init__(self, title: str, subtitle: str = ""):
        super().__init__(format="A4")
        self.doc_title = title
        self.doc_subtitle = subtitle
        self.set_margins(16, 16, 16)
        self.set_auto_page_break(True, 18)
        # Latin font first, Devanagari as the fallback: neither Noto file covers both scripts on its own.
        lat, lat_b = FONT_DIR / "NotoSans-Regular.ttf", FONT_DIR / "NotoSans-Bold.ttf"
        reg, bold = FONT_DIR / "NotoSansDevanagari-Regular.ttf", FONT_DIR / "NotoSansDevanagari-Bold.ttf"
        self.font_ok = reg.exists() and lat.exists()
        if self.font_ok:
            self.add_font("Noto", "", str(lat))
            self.add_font("Noto", "B", str(lat_b if lat_b.exists() else lat))
            self.add_font("NotoDeva", "", str(reg))
            self.add_font("NotoDeva", "B", str(bold if bold.exists() else reg))
            self.set_fallback_fonts(["NotoDeva"], exact_match=False)
            try:
                self.set_text_shaping(True)
            except Exception:  # noqa: BLE001 - uharfbuzz missing: still readable, conjuncts may look off
                pass
        self.add_page()


    # Every text call goes through multi_cell: fpdf2's cell() garbles plain-Latin text that follows a
    # mixed Hindi/English cell when a fallback font is active; multi_cell() shapes both scripts correctly.
    def f(self, size: float = 11, bold: bool = False):
        if self.font_ok:
            # fpdf2 skips set_font when family/style/size look unchanged, but after a Devanagari fallback run the
            # PDF stream's active font is the fallback one; switching away first forces it to emit the font again.
            self.set_font("NotoDeva", "B" if bold else "", size)
            self.set_font("Noto", "B" if bold else "", size)
        else:
            self.set_font("Helvetica", "B" if bold else "", size)

    def txt(self, w: float, h: float, text: str, *, x: float | None = None, y: float | None = None, align: str = "L",
            border: int | str = 0, fill: bool = False, size: float = 10, bold: bool = False) -> float:
        """Write text in a box at (x, y); returns the box bottom."""
        self.f(size, bold)
        if x is not None or y is not None:
            self.set_xy(self.l_margin if x is None else x, self.get_y() if y is None else y)
        self.multi_cell(w, h, rs(text), border=border, align=align, fill=fill, new_x="LMARGIN", new_y="NEXT")
        return self.get_y()

    @property
    def W(self) -> float:
        return self.w - self.l_margin - self.r_margin

    def header(self):
        self.set_fill_color(*PINK)
        self.rect(0, 0, 210, 6, "F")
        self.set_text_color(*PINK)
        self.txt(self.W, 9, self.doc_title, y=12, size=18, bold=True)
        if self.doc_subtitle:
            self.set_text_color(*MUTED)
            self.txt(self.W, 6, self.doc_subtitle, size=10)
        self.set_text_color(*INK)
        self.ln(3)

    def footer(self):
        self.set_text_color(*MUTED)
        y = self.h - 14
        self.txt(self.W - 20, 5, "दीदी साथी · Didi Saathi · Tech4Bharat 2026 prototype", x=self.l_margin, y=y, size=8)
        self.txt(20, 5, str(self.page_no()), x=self.w - self.r_margin - 20, y=y, size=8, align="R")

    def para(self, text: str, size: float = 11, bold: bool = False, color=INK):
        self.set_text_color(*color)
        self.txt(self.W, size * 0.6, text, size=size, bold=bold)
        self.set_text_color(*INK)

    def kv(self, rows: list[tuple[str, str]]):
        for k, v in rows:
            y = self.get_y()
            self.set_text_color(*MUTED)
            b1 = self.txt(55, 7, k, x=self.l_margin, y=y, size=10)
            self.set_text_color(*INK)
            b2 = self.txt(self.W - 55, 7, v, x=self.l_margin + 55, y=y, size=10)
            self.set_y(max(b1, b2))
        self.ln(2)

    def _row(self, cells: list[str], widths: list[float], h: float, *, bold: bool, fill: bool, border):
        y = self.get_y()
        x = self.l_margin
        bottom = y
        for c, w in zip(cells, widths):
            bottom = max(bottom, self.txt(w, h, str(c), x=x, y=y, size=10, bold=bold, fill=fill, border=border))
            x += w
        self.set_y(bottom)

    def table(self, headers: list[str], rows: list[list[str]], widths: list[float] | None = None):
        widths = widths or [self.W / len(headers)] * len(headers)
        self.set_fill_color(252, 231, 243)
        self._row(headers, widths, 8, bold=True, fill=True, border=0)
        for r in rows:
            self._row(r, widths, 7, bold=False, fill=False, border="B")
        self.ln(3)

    def stamp(self, text: str):
        self.set_text_color(*PINK)
        self.set_draw_color(*PINK)
        self.txt(self.W, 9, text, size=10, bold=True, border=1, align="C")
        self.set_text_color(*INK)

    def save(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.output(str(path))
        return path
