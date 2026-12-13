"""PDF rendering of the report model with reportlab (A4, embedded DejaVu fonts for full Unicode coverage)."""

from __future__ import annotations

import io
import os
import threading
from typing import Any
from xml.sax.saxutils import escape

from .branding import CREDIT, LIGHT, MUTED, NAVY, OCEAN, PALE, TEAL, TEAL_DARK, TEXT, TONES, asset_bytes
from .model import Bullets, Callout, Cell, Cover, Figure, Heading, KeyValues, Metrics, Para, Report, Table

_FONT_LOCK = threading.Lock()
_FONTS_READY = False
FONT = "LQA"
BOLD = "LQA-Bold"
ITALIC = "LQA-Italic"


def _register_fonts() -> None:
    global _FONTS_READY
    with _FONT_LOCK:
        if _FONTS_READY:
            return
        import matplotlib
        from reportlab.lib.fonts import addMapping
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont

        folder = os.path.join(matplotlib.get_data_path(), "fonts", "ttf")
        for name, filename in ((FONT, "DejaVuSans.ttf"), (BOLD, "DejaVuSans-Bold.ttf"), (ITALIC, "DejaVuSans-Oblique.ttf"),
                               ("LQA-BoldItalic", "DejaVuSans-BoldOblique.ttf")):
            pdfmetrics.registerFont(TTFont(name, os.path.join(folder, filename)))
        addMapping(FONT, 0, 0, FONT)
        addMapping(FONT, 1, 0, BOLD)
        addMapping(FONT, 0, 1, ITALIC)
        addMapping(FONT, 1, 1, "LQA-BoldItalic")
        _FONTS_READY = True


def _x(value: str) -> str:
    return escape(str(value))


class _Renderer:
    def __init__(self, report: Report):
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_CENTER, TA_LEFT
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib.units import mm

        self.report = report
        self.colors = colors
        self.mm = mm
        self.page_width, self.page_height = A4
        self.margin_x = 17 * mm
        self.frame_width = self.page_width - 2 * self.margin_x
        c = colors.HexColor
        self.c = c
        base = ParagraphStyle("base", fontName=FONT, fontSize=9, leading=12.6, textColor=c(TEXT), alignment=TA_LEFT)
        self.styles = {
            "body": ParagraphStyle("body", parent=base, spaceAfter=5),
            "small": ParagraphStyle("small", parent=base, fontSize=7.6, leading=10.4, textColor=c(MUTED), spaceAfter=4),
            "note": ParagraphStyle("note", parent=base, fontSize=8.4, leading=11.6, textColor=c(MUTED), fontName=ITALIC,
                                   spaceBefore=2, spaceAfter=5),
            "h1": ParagraphStyle("h1", parent=base, fontName=BOLD, fontSize=15.5, leading=19, textColor=c(NAVY),
                                 spaceBefore=4, spaceAfter=2, keepWithNext=1),
            "h2": ParagraphStyle("h2", parent=base, fontName=BOLD, fontSize=11.2, leading=14, textColor=c(OCEAN),
                                 spaceBefore=10, spaceAfter=5, keepWithNext=1),
            "caption": ParagraphStyle("caption", parent=base, fontName=ITALIC, fontSize=7.4, leading=9.6, textColor=c(MUTED),
                                      alignment=TA_CENTER, spaceBefore=2, spaceAfter=8),
            "cell": ParagraphStyle("cell", parent=base, fontSize=7.8, leading=9.8),
            "cell_head": ParagraphStyle("cell_head", parent=base, fontName=BOLD, fontSize=7.6, leading=9.4,
                                        textColor=colors.white),
            "kv_label": ParagraphStyle("kv_label", parent=base, fontSize=7.6, leading=9.8, textColor=c(MUTED)),
            "bullet": ParagraphStyle("bullet", parent=base, leftIndent=11, bulletIndent=1, spaceAfter=3),
            "bullet_small": ParagraphStyle("bullet_small", parent=base, fontSize=7.8, leading=10.4, textColor=c(MUTED),
                                           leftIndent=11, bulletIndent=1, spaceAfter=2),
            "metric_label": ParagraphStyle("metric_label", parent=base, fontSize=6.8, leading=8.4, textColor=c(MUTED)),
            "metric_value": ParagraphStyle("metric_value", parent=base, fontName=BOLD, fontSize=12.5, leading=15,
                                           textColor=c(NAVY)),
            "metric_note": ParagraphStyle("metric_note", parent=base, fontSize=6.6, leading=8.2, textColor=c(MUTED)),
            "callout_title": ParagraphStyle("callout_title", parent=base, fontName=BOLD, fontSize=11, leading=14),
            "callout_text": ParagraphStyle("callout_text", parent=base, fontSize=8.8, leading=12),
            "cover_title": ParagraphStyle("cover_title", parent=base, fontName=BOLD, fontSize=25, leading=30,
                                          textColor=c(NAVY), spaceAfter=4),
            "cover_subtitle": ParagraphStyle("cover_subtitle", parent=base, fontSize=13, leading=17, textColor=c(TEAL_DARK),
                                             spaceAfter=16),
        }

    # ------------------------------------------------------------ primitives
    def p(self, content: str, style: str = "body", **kwargs):
        from reportlab.platypus import Paragraph

        return Paragraph(content, self.styles[style], **kwargs)

    def _cell(self, cell: Cell, style: str = "cell"):
        content = _x(cell.text)
        if cell.bold:
            content = f"<b>{content}</b>"
        if cell.tone:
            content = f'<font color="{TONES[cell.tone][0]}"><b>{content}</b></font>' if not cell.bold else \
                f'<font color="{TONES[cell.tone][0]}">{content}</font>'
        return self.p(content, style)

    def _widths(self, ratios: list[float] | None, count: int) -> list[float]:
        ratios = ratios or [1.0] * count
        total = sum(ratios)
        return [self.frame_width * r / total for r in ratios]

    def _table(self, data, widths, style_commands, repeat_rows: int = 0):
        from reportlab.platypus import Table as RLTable, TableStyle

        table = RLTable(data, colWidths=widths, repeatRows=repeat_rows, hAlign="LEFT")
        table.setStyle(TableStyle(style_commands))
        return table

    # ------------------------------------------------------------ blocks
    def heading(self, block: Heading) -> list[Any]:
        from reportlab.platypus import CondPageBreak, PageBreak
        from reportlab.platypus.flowables import HRFlowable

        flow: list[Any] = []
        if block.page_break:
            flow.append(PageBreak())
        if block.level == 1:
            if not block.page_break:
                flow.append(CondPageBreak(60 * self.mm))
            flow.append(self.p(_x(block.text), "h1"))
            flow.append(HRFlowable(width="100%", thickness=1.4, color=self.c(TEAL), spaceBefore=1, spaceAfter=8,
                                   hAlign="LEFT"))
        else:
            flow.append(CondPageBreak(35 * self.mm))
            flow.append(self.p(_x(block.text), "h2"))
        return flow

    def para(self, block: Para) -> list[Any]:
        content = _x(block.text)
        if block.lead:
            content = f'<font color="{NAVY}"><b>{_x(block.lead)}</b></font> {content}'.rstrip()
        flow = self.p(content, block.style)
        if not block.text:
            flow.keepWithNext = 1
        return [flow]

    def bullets(self, block: Bullets) -> list[Any]:
        style = "bullet_small" if block.style == "small" else "bullet"
        return [self.p(_x(item), style, bulletText="•") for item in block.items]

    def table(self, block: Table) -> list[Any]:
        data = [[self.p(_x(h), "cell_head") for h in block.header]]
        commands: list[tuple] = [
            ("BACKGROUND", (0, 0), (-1, 0), self.c(NAVY)),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LINEBELOW", (0, 1), (-1, -1), 0.4, self.c(LIGHT)),
            ("BOX", (0, 0), (-1, -1), 0.6, self.c(LIGHT)),
            ("TOPPADDING", (0, 0), (-1, -1), 3.2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3.6),
            ("LEFTPADDING", (0, 0), (-1, -1), 4.5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4.5),
        ]
        for r, row in enumerate(block.rows, start=1):
            data.append([self._cell(cell) for cell in row])
            if r % 2 == 0:
                commands.append(("BACKGROUND", (0, r), (-1, r), self.c(PALE)))
            for col, cell in enumerate(row):
                if cell.tone:
                    commands.append(("BACKGROUND", (col, r), (col, r), self.c(TONES[cell.tone][1])))
        flow: list[Any] = [self._table(data, self._widths(block.widths, len(block.header)), commands, repeat_rows=1)]
        flow.append(self.p(_x(block.caption), "caption") if block.caption else _spacer(7))
        return flow

    def key_values(self, block: KeyValues) -> list[Any]:
        columns = max(1, block.columns)
        rows = []
        commands: list[tuple] = [
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LINEBELOW", (0, 0), (-1, -1), 0.4, self.c(LIGHT)),
            ("BOX", (0, 0), (-1, -1), 0.6, self.c(LIGHT)),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3.4),
            ("LEFTPADDING", (0, 0), (-1, -1), 4.5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4.5),
        ]
        for i in range(0, len(block.rows), columns):
            chunk = block.rows[i:i + columns]
            row = []
            for label, cell in chunk:
                row += [self.p(_x(label), "kv_label"), self._cell(cell)]
            row += ["", ""] * (columns - len(chunk))
            rows.append(row)
        for col in range(columns):
            commands.append(("BACKGROUND", (2 * col, 0), (2 * col, -1), self.c(PALE)))
            if col:
                commands.append(("LINEBEFORE", (2 * col, 0), (2 * col, -1), 0.6, self.c(LIGHT)))
        for r, start in enumerate(range(0, len(block.rows), columns)):
            for col, (_label, cell) in enumerate(block.rows[start:start + columns]):
                if cell.tone:
                    commands.append(("BACKGROUND", (2 * col + 1, r), (2 * col + 1, r), self.c(TONES[cell.tone][1])))
        ratios = [0.95, 1.45] * columns if columns > 1 else [1.6, 4.4]
        return [self._table(rows, self._widths(ratios, 2 * columns), commands), _spacer(8)]

    def figure(self, block: Figure) -> list[Any]:
        from reportlab.platypus import Image, KeepTogether

        width = self.frame_width
        height = width * block.chart.height_in / block.chart.width_in
        image = Image(io.BytesIO(block.chart.png), width=width, height=height)
        return [KeepTogether([image, self.p(_x(block.caption), "caption")])]

    def callout(self, block: Callout) -> list[Any]:
        fg, bg = TONES.get(block.tone, TONES["info"])
        title = self.p(f'<font color="{fg}">{_x(block.title)}</font>', "callout_title")
        content = [title]
        if block.text:
            content.append(self.p(_x(block.text), "callout_text"))
        table = self._table([[content]], [self.frame_width], [
            ("BACKGROUND", (0, 0), (-1, -1), self.c(bg)),
            ("LINEBEFORE", (0, 0), (0, -1), 4, self.c(fg)),
            ("LEFTPADDING", (0, 0), (-1, -1), 10),
            ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ("TOPPADDING", (0, 0), (-1, -1), 7),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ])
        return [table, _spacer(9)]

    def metrics(self, block: Metrics) -> list[Any]:
        cells = []
        commands: list[tuple] = [
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("BACKGROUND", (0, 0), (-1, -1), self.c(PALE)),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ("LINEAFTER", (0, 0), (-2, -1), 3, self.colors.white),
        ]
        from reportlab.pdfbase.pdfmetrics import stringWidth

        tile_width = self.frame_width / max(1, len(block.items)) - 12
        for col, metric in enumerate(block.items):
            color = TONES[metric.tone][0] if metric.tone else NAVY
            size = 12.5
            while size > 8.5 and stringWidth(metric.value, BOLD, size) > tile_width:
                size -= 0.5
            content = [self.p(_x(metric.label.upper()), "metric_label"),
                       self.p(f'<font color="{color}" size="{size}">{_x(metric.value)}</font>', "metric_value")]
            if metric.note:
                content.append(self.p(_x(metric.note), "metric_note"))
            cells.append(content)
            commands.append(("LINEABOVE", (col, 0), (col, 0), 2.4, self.c(TONES[metric.tone][0] if metric.tone else TEAL)))
        return [self._table([cells], self._widths(None, len(cells)), commands), _spacer(10)]

    def cover(self, cover: Cover) -> list[Any]:
        flow: list[Any] = [_spacer(58 * self.mm), self.p(_x(cover.title), "cover_title"), self.p(_x(cover.subtitle), "cover_subtitle")]
        flow += self.callout(Callout(f"Overall screening result: {cover.result}", cover.result_text, cover.result_tone))
        flow += self.key_values(KeyValues([(label, Cell(value)) for label, value in cover.info], columns=1))
        flow.append(self.p(_x(cover.statement), "note"))
        return flow

    def render(self) -> bytes:
        from reportlab.platypus import BaseDocTemplate, Frame, NextPageTemplate, PageTemplate

        handlers = {
            Heading: self.heading, Para: self.para, Bullets: self.bullets, Table: self.table, KeyValues: self.key_values,
            Figure: self.figure, Callout: self.callout, Metrics: self.metrics,
        }
        story: list[Any] = self.cover(self.report.cover)
        story.insert(0, NextPageTemplate("body"))
        for block in self.report.blocks:
            story.extend(handlers[type(block)](block))

        buffer = io.BytesIO()
        mm = self.mm
        doc = BaseDocTemplate(
            buffer, pagesize=(self.page_width, self.page_height), leftMargin=self.margin_x, rightMargin=self.margin_x,
            topMargin=24 * mm, bottomMargin=22 * mm, title=f"{self.report.title} – {self.report.source_name}",
            author="Mike Kertser, Atlantium Technologies", subject="MP UV lamp burn-in stabilization and optical-life screening",
            creator="Atlantium Lamp QA", producer="Atlantium Lamp QA",
        )
        frame = Frame(self.margin_x, 22 * mm, self.frame_width, self.page_height - 46 * mm, id="body", leftPadding=0,
                      rightPadding=0, topPadding=0, bottomPadding=0)
        doc.addPageTemplates([
            PageTemplate("cover", [frame], onPage=self._decorate_cover),
            PageTemplate("body", [frame], onPage=self._decorate_body),
        ])
        doc.build(story, canvasmaker=_numbered_canvas(self))
        return buffer.getvalue()

    # ------------------------------------------------------------ page decoration
    def _image(self, canvas, name: str, x: float, y: float, height: float = 0.0, width: float = 0.0) -> float:
        from reportlab.lib.utils import ImageReader

        reader = ImageReader(io.BytesIO(asset_bytes(name)))
        iw, ih = reader.getSize()
        if width and not height:
            height = width * ih / iw
        elif height and not width:
            width = height * iw / ih
        canvas.drawImage(reader, x, y, width=width, height=height, mask="auto")
        return width

    def _footer(self, canvas) -> None:
        mm = self.mm
        canvas.saveState()
        canvas.setStrokeColor(self.c(LIGHT))
        canvas.setLineWidth(0.7)
        canvas.line(self.margin_x, 17 * mm, self.page_width - self.margin_x, 17 * mm)
        self._image(canvas, "alpha-numerical-logo.png", self.margin_x, 5.2 * mm, height=10.5 * mm)
        canvas.setFont(FONT, 7.6)
        canvas.setFillColor(self.c(NAVY))
        canvas.drawCentredString(self.page_width / 2, 9.4 * mm, CREDIT)
        canvas.restoreState()

    def _decorate_body(self, canvas, doc) -> None:
        mm = self.mm
        canvas.saveState()
        top = self.page_height - 11 * mm
        self._image(canvas, "atlantium-logo.png", self.margin_x, top - 4.2 * mm, height=4.6 * mm)
        canvas.setFont(FONT, 7.4)
        canvas.setFillColor(self.c(MUTED))
        label = f"{self.report.title} report · {self.report.source_name}"
        canvas.drawRightString(self.page_width - self.margin_x, top - 3.2 * mm, label[:110])
        canvas.setStrokeColor(self.c(TEAL))
        canvas.setLineWidth(1.1)
        canvas.line(self.margin_x, top - 7 * mm, self.page_width - self.margin_x, top - 7 * mm)
        canvas.restoreState()
        self._footer(canvas)

    def _decorate_cover(self, canvas, doc) -> None:
        mm = self.mm
        canvas.saveState()
        # Brand header: wordmark on white, then the full-bleed ocean band.
        self._image(canvas, "atlantium-logo.png", self.margin_x, self.page_height - 30 * mm, height=10 * mm)
        canvas.setFont(FONT, 8)
        canvas.setFillColor(self.c(MUTED))
        canvas.drawRightString(self.page_width - self.margin_x, self.page_height - 24 * mm, "Engineering QA report")
        band_height = self.page_width * 126 / 1894
        self._image(canvas, "atlantium-banner.jpg", 0, self.page_height - 40 * mm - band_height, width=self.page_width,
                    height=band_height)
        canvas.setFillColor(self.c(NAVY))
        canvas.rect(0, self.page_height - 40 * mm - band_height - 1.6 * mm, self.page_width, 1.6 * mm, stroke=0, fill=1)
        canvas.restoreState()
        self._footer(canvas)


def _spacer(height: float):
    from reportlab.platypus import Spacer

    return Spacer(1, height)


def _numbered_canvas(renderer: _Renderer):
    from reportlab.pdfgen.canvas import Canvas

    class NumberedCanvas(Canvas):
        """Defers page output so that 'Page x of y' can be drawn once the total is known."""

        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._pages: list[dict[str, Any]] = []

        def showPage(self):  # noqa: N802 (reportlab API)
            self._pages.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._pages)
            for state in self._pages:
                self.__dict__.update(state)
                self.setFont(FONT, 7.6)
                self.setFillColor(renderer.c(MUTED))
                self.drawRightString(renderer.page_width - renderer.margin_x, 9.4 * renderer.mm,
                                     f"Page {self._pageNumber} of {total}")
                super().showPage()
            super().save()

    return NumberedCanvas


def render_pdf(report: Report) -> bytes:
    _register_fonts()
    return _Renderer(report).render()
