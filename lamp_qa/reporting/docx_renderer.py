"""Word (DOCX) rendering of the report model with python-docx."""

from __future__ import annotations

import io
from typing import Any

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor

from .branding import CREDIT, LIGHT, MUTED, NAVY, OCEAN, PALE, TEAL, TEAL_DARK, TEXT, TONES, asset_bytes
from .model import Bullets, Callout, Cell, Cover, Figure, Heading, KeyValues, Metrics, Para, Report, Table

FONT = "Calibri"
PAGE_W, PAGE_H = 210, 297
MARGIN_X, MARGIN_TOP, MARGIN_BOTTOM = 18, 25, 22
TEXT_W = PAGE_W - 2 * MARGIN_X
KEEP_TOGETHER_ROWS = 16

_TC_ORDER = ["tcW", "gridSpan", "vMerge", "tcBorders", "shd", "noWrap", "tcMar", "textDirection", "tcFitText", "vAlign",
             "hideMark"]
_TBL_ORDER = ["tblStyle", "tblpPr", "tblOverlap", "bidiVisual", "tblStyleRowBandSize", "tblStyleColBandSize", "tblW", "jc",
              "tblCellSpacing", "tblInd", "tblBorders", "shd", "tblLayout", "tblCellMar", "tblLook"]
_P_ORDER = ["pStyle", "keepNext", "keepLines", "pageBreakBefore", "framePr", "widowControl", "numPr", "suppressLineNumbers",
            "pBdr", "shd", "tabs", "suppressAutoHyphens", "kinsoku", "wordWrap", "overflowPunct", "topLinePunct",
            "autoSpaceDE", "autoSpaceDN", "bidi", "adjustRightInd", "snapToGrid", "spacing", "ind", "contextualSpacing",
            "mirrorIndents", "suppressOverlap", "jc", "textDirection", "textAlignment", "textboxTightWrap",
            "outlineLvl", "divId", "cnfStyle", "rPr", "sectPr", "pPrChange"]


# ---------------------------------------------------------------- low-level OOXML helpers
def _rgb(hex_color: str) -> RGBColor:
    return RGBColor.from_string(hex_color.lstrip("#").upper())


def _hex(hex_color: str) -> str:
    return hex_color.lstrip("#").upper()


def _reorder(parent, order: list[str]) -> None:
    rank = {name: i for i, name in enumerate(order)}
    children = list(parent)
    children.sort(key=lambda el: rank.get(el.tag.split("}")[-1], len(order)))
    for child in children:
        parent.remove(child)
        parent.append(child)


def _child(parent, tag: str):
    element = parent.find(qn(tag))
    if element is None:
        element = OxmlElement(tag)
        parent.append(element)
    return element


def _borders(parent, tag: str, edges: dict[str, tuple[str, int, str] | None]):
    """edges: name -> (val, size in eighths of a point, hex color) or None for 'nil'."""
    container = _child(parent, tag)
    for name, spec in edges.items():
        edge = container.find(qn(f"w:{name}"))
        if edge is None:
            edge = OxmlElement(f"w:{name}")
            container.append(edge)
        if spec is None:
            edge.set(qn("w:val"), "nil")
            continue
        val, size, color = spec
        edge.set(qn("w:val"), val)
        edge.set(qn("w:sz"), str(size))
        edge.set(qn("w:space"), "0")
        edge.set(qn("w:color"), _hex(color))
    return container


def _shade(cell, color: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = _child(tc_pr, "w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), _hex(color))
    _reorder(tc_pr, _TC_ORDER)


def _cell_borders(cell, **edges) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    _borders(tc_pr, "w:tcBorders", edges)
    _reorder(tc_pr, _TC_ORDER)


def _cell_margins(cell, top: int, bottom: int, left: int, right: int) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    mar = _child(tc_pr, "w:tcMar")
    for name, value in (("top", top), ("left", left), ("bottom", bottom), ("right", right)):
        edge = _child(mar, f"w:{name}")
        edge.set(qn("w:w"), str(value))
        edge.set(qn("w:type"), "dxa")
    _reorder(tc_pr, _TC_ORDER)


def _table_setup(table, widths_mm: list[float], borders: dict[str, Any], margins=(45, 45, 85, 85)) -> None:
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    table.autofit = False
    tbl_pr = table._tbl.tblPr
    _borders(tbl_pr, "w:tblBorders", borders)
    mar = _child(tbl_pr, "w:tblCellMar")
    for name, value in zip(("top", "bottom", "left", "right"), margins):
        edge = _child(mar, f"w:{name}")
        edge.set(qn("w:w"), str(value))
        edge.set(qn("w:type"), "dxa")
    width = _child(tbl_pr, "w:tblW")
    width.set(qn("w:w"), str(int(sum(widths_mm) * 56.6929)))
    width.set(qn("w:type"), "dxa")
    _reorder(tbl_pr, _TBL_ORDER)
    for i, w in enumerate(widths_mm):
        table.columns[i].width = Mm(w)
        for cell in table.columns[i].cells:
            cell.width = Mm(w)
    for row in table.rows:
        tr_pr = row._tr.get_or_add_trPr()
        if tr_pr.find(qn("w:cantSplit")) is None:
            tr_pr.insert(0, OxmlElement("w:cantSplit"))


def _repeat_header(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    tr_pr.append(OxmlElement("w:tblHeader"))


def _paragraph_border(paragraph, **edges) -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    _borders(p_pr, "w:pBdr", edges)
    _reorder(p_pr, _P_ORDER)


def _field(paragraph, instruction: str, size: float, color: str) -> None:
    """Complex field (begin/instr/separate/result/end); every run carries the formatting so updates keep it."""

    def styled_run(text: str = ""):
        run = paragraph.add_run(text)
        run.font.size = Pt(size)
        run.font.color.rgb = _rgb(color)
        return run

    def char(kind: str) -> None:
        element = OxmlElement("w:fldChar")
        element.set(qn("w:fldCharType"), kind)
        styled_run()._r.append(element)

    char("begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = f" {instruction} \\* MERGEFORMAT "
    styled_run()._r.append(instr)
    char("separate")
    styled_run("1")
    char("end")


def _tight(paragraph, before: float = 0, after: float = 0) -> None:
    fmt = paragraph.paragraph_format
    fmt.space_before = Pt(before)
    fmt.space_after = Pt(after)
    fmt.line_spacing = 1.0


def _run(paragraph, text: str, size: float | None = None, color: str | None = None, bold: bool = False,
         italic: bool = False):
    run = paragraph.add_run(text)
    if size:
        run.font.size = Pt(size)
    if color:
        run.font.color.rgb = _rgb(color)
    run.bold = bold or None
    run.italic = italic or None
    return run


# ---------------------------------------------------------------- renderer
class _Renderer:
    def __init__(self, report: Report):
        self.report = report
        self.doc = Document()
        self._next = None
        self._setup_document()

    # ------------------------------------------------------------ document setup
    def _setup_document(self) -> None:
        doc = self.doc
        section = doc.sections[0]
        section.orientation = WD_ORIENT.PORTRAIT
        section.page_width, section.page_height = Mm(PAGE_W), Mm(PAGE_H)
        section.left_margin = section.right_margin = Mm(MARGIN_X)
        section.top_margin, section.bottom_margin = Mm(MARGIN_TOP), Mm(MARGIN_BOTTOM)
        section.header_distance, section.footer_distance = Mm(9), Mm(7)
        section.different_first_page_header_footer = True

        styles = doc.styles
        normal = styles["Normal"]
        normal.font.name = FONT
        normal.font.size = Pt(10)
        normal.font.color.rgb = _rgb(TEXT)
        normal.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
        normal.paragraph_format.space_after = Pt(4)
        normal.paragraph_format.line_spacing = 1.1

        for name, size, color, before, after in (("Heading 1", 16, NAVY, 4, 8), ("Heading 2", 12.5, OCEAN, 12, 5)):
            style = styles[name]
            fonts = style.element.rPr.find(qn("w:rFonts")) if style.element.rPr is not None else None
            if fonts is not None:
                for attr in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
                    fonts.attrib.pop(qn(attr), None)
            style.font.name = FONT
            style.font.size = Pt(size)
            style.font.bold = True
            style.font.italic = False
            style.font.color.rgb = _rgb(color)
            style.paragraph_format.space_before = Pt(before)
            style.paragraph_format.space_after = Pt(after)
            style.paragraph_format.keep_with_next = True
        h1_ppr = styles["Heading 1"].element.get_or_add_pPr()
        _borders(h1_ppr, "w:pBdr", {"bottom": ("single", 12, TEAL)})
        _reorder(h1_ppr, _P_ORDER)

        caption = styles["Caption"]
        caption.font.name = FONT
        caption.font.size = Pt(8)
        caption.font.bold = False
        caption.font.italic = True
        caption.font.color.rgb = _rgb(MUTED)
        caption.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
        caption.paragraph_format.space_before = Pt(2)
        caption.paragraph_format.space_after = Pt(9)

        for name, size, italic in (("LQA Small", 8.5, False), ("LQA Note", 9, True)):
            style = styles.add_style(name, 1)
            style.base_style = normal
            style.font.size = Pt(size)
            style.font.italic = italic
            style.font.color.rgb = _rgb(MUTED)

        bullet = styles["List Bullet"]
        bullet.font.name = FONT
        bullet.paragraph_format.space_after = Pt(3)

        props = doc.core_properties
        props.title = f"{self.report.title} – {self.report.source_name}"
        props.subject = "MP UV lamp burn-in stabilization and optical-life screening"
        props.author = "Mike Kertser, Atlantium Technologies"
        props.last_modified_by = "Atlantium Lamp QA"
        props.keywords = "UV lamp, burn-in, stabilization, QA, Atlantium"
        props.comments = CREDIT

        self._header(section.header)
        self._footer(section.footer)
        self._footer(section.first_page_footer)
        first_header = section.first_page_header
        first_header.is_linked_to_previous = False
        _tight(first_header.paragraphs[0])

    def _header(self, header) -> None:
        header.is_linked_to_previous = False
        table = header.add_table(1, 2, Mm(TEXT_W))
        _table_setup(table, [60, TEXT_W - 60], {"top": None, "left": None, "right": None, "insideH": None,
                                                 "insideV": None, "bottom": ("single", 8, TEAL)}, margins=(0, 70, 0, 0))
        logo, label = table.rows[0].cells
        for cell in (logo, label):
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        p = logo.paragraphs[0]
        _tight(p)
        p.add_run().add_picture(io.BytesIO(asset_bytes("atlantium-logo.png")), height=Mm(4.6))
        p = label.paragraphs[0]
        _tight(p)
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        _run(p, f"{self.report.title} report · {self.report.source_name}", 7.5, MUTED)
        _tight(header.paragraphs[0])
        header.paragraphs[0]._p.getparent().remove(header.paragraphs[0]._p)
        tail = header.add_paragraph()
        _tight(tail)
        tail.paragraph_format.line_spacing = Pt(2)

    def _footer(self, footer) -> None:
        footer.is_linked_to_previous = False
        table = footer.add_table(1, 3, Mm(TEXT_W))
        _table_setup(table, [40, TEXT_W - 80, 40], {"bottom": None, "left": None, "right": None, "insideH": None,
                                                    "insideV": None, "top": ("single", 6, LIGHT)}, margins=(60, 0, 0, 0))
        logo, credit, page = table.rows[0].cells
        for cell in (logo, credit, page):
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        p = logo.paragraphs[0]
        _tight(p)
        p.add_run().add_picture(io.BytesIO(asset_bytes("alpha-numerical-logo.png")), height=Mm(10))
        p = credit.paragraphs[0]
        _tight(p)
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _run(p, CREDIT, 8, NAVY)
        p = page.paragraphs[0]
        _tight(p)
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        _run(p, "Page ", 8, MUTED)
        _field(p, "PAGE", 8, MUTED)
        _run(p, " of ", 8, MUTED)
        _field(p, "NUMPAGES", 8, MUTED)
        footer.paragraphs[0]._p.getparent().remove(footer.paragraphs[0]._p)
        tail = footer.add_paragraph()
        _tight(tail)
        tail.paragraph_format.line_spacing = Pt(2)

    # ------------------------------------------------------------ blocks
    def _spacer(self, points: float = 5) -> None:
        p = self.doc.add_paragraph()
        _tight(p)
        p.paragraph_format.line_spacing = Pt(points)

    def _write_cell(self, cell, value: Cell, size: float = 8.5) -> None:
        p = cell.paragraphs[0]
        _tight(p)
        color = TONES[value.tone][0] if value.tone else None
        _run(p, value.text, size, color, bold=value.bold or bool(value.tone))
        if value.tone:
            _shade(cell, TONES[value.tone][1])

    def _widths(self, ratios: list[float] | None, count: int) -> list[float]:
        ratios = ratios or [1.0] * count
        total = sum(ratios)
        return [TEXT_W * r / total for r in ratios]

    def heading(self, block: Heading) -> None:
        p = self.doc.add_heading(block.text, level=min(2, block.level))
        if block.page_break:
            p.paragraph_format.page_break_before = True

    def para(self, block: Para) -> None:
        style = {"small": "LQA Small", "note": "LQA Note"}.get(block.style, "Normal")
        p = self.doc.add_paragraph(style=style)
        if block.lead:
            _run(p, block.lead + (" " if block.text and not block.lead.endswith(" ") else ""), color=NAVY, bold=True)
        if block.text:
            p.add_run(block.text)
        if not block.text or isinstance(self._next, (Table, KeyValues)):
            p.paragraph_format.keep_with_next = True

    def bullets(self, block: Bullets) -> None:
        for item in block.items:
            p = self.doc.add_paragraph(style="List Bullet")
            if block.style == "small":
                _run(p, item, 8.5, MUTED)
                p.paragraph_format.space_after = Pt(2)
            else:
                p.add_run(item)

    def table(self, block: Table) -> None:
        table = self.doc.add_table(rows=1 + len(block.rows), cols=len(block.header))
        _table_setup(table, self._widths(block.widths, len(block.header)),
                     {"top": ("single", 4, LIGHT), "bottom": ("single", 4, LIGHT), "left": ("single", 4, LIGHT),
                      "right": ("single", 4, LIGHT), "insideH": ("single", 4, LIGHT), "insideV": None})
        header = table.rows[0]
        _repeat_header(header)
        for cell, title in zip(header.cells, block.header):
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            _shade(cell, NAVY)
            p = cell.paragraphs[0]
            _tight(p)
            _run(p, title, 8, "#FFFFFF", bold=True)
        for r, row in enumerate(block.rows, start=1):
            for col, value in enumerate(row):
                cell = table.rows[r].cells[col]
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                if r % 2 == 0 and not value.tone:
                    _shade(cell, PALE)
                self._write_cell(cell, value)
        if len(block.rows) <= KEEP_TOGETHER_ROWS:
            for row in table.rows[:-1]:
                for cell in row.cells:
                    for p in cell.paragraphs:
                        p.paragraph_format.keep_with_next = True
        if block.caption:
            self.doc.add_paragraph(block.caption, style="Caption")
        else:
            self._spacer(8)

    def key_values(self, block: KeyValues) -> None:
        columns = max(1, block.columns)
        rows = [block.rows[i:i + columns] for i in range(0, len(block.rows), columns)]
        table = self.doc.add_table(rows=len(rows), cols=2 * columns)
        ratios = [0.95, 1.45] * columns if columns > 1 else [1.6, 4.4]
        _table_setup(table, self._widths(ratios, 2 * columns),
                     {"top": ("single", 4, LIGHT), "bottom": ("single", 4, LIGHT), "left": ("single", 4, LIGHT),
                      "right": ("single", 4, LIGHT), "insideH": ("single", 4, LIGHT), "insideV": None})
        for r, chunk in enumerate(rows):
            cells = table.rows[r].cells
            for col in range(columns):
                label_cell, value_cell = cells[2 * col], cells[2 * col + 1]
                for cell in (label_cell, value_cell):
                    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                _shade(label_cell, PALE)
                if col:
                    _cell_borders(label_cell, left=("single", 4, LIGHT))
                if col < len(chunk):
                    label, value = chunk[col]
                    p = label_cell.paragraphs[0]
                    _tight(p)
                    _run(p, label, 8, MUTED)
                    self._write_cell(value_cell, value)
        self._spacer(8)

    def figure(self, block: Figure) -> None:
        p = self.doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _tight(p, 2, 0)
        p.paragraph_format.keep_with_next = True
        p.add_run().add_picture(io.BytesIO(block.chart.png), width=Mm(TEXT_W))
        self.doc.add_paragraph(block.caption, style="Caption")

    def callout(self, block: Callout) -> None:
        fg, bg = TONES.get(block.tone, TONES["info"])
        table = self.doc.add_table(rows=1, cols=1)
        _table_setup(table, [TEXT_W], {"top": None, "bottom": None, "right": None, "insideH": None, "insideV": None,
                                       "left": ("single", 30, fg)}, margins=(110, 130, 85, 85))
        cell = table.rows[0].cells[0]
        _shade(cell, bg)
        p = cell.paragraphs[0]
        _tight(p, 0, 2)
        p.paragraph_format.left_indent = p.paragraph_format.right_indent = Mm(2.5)
        _run(p, block.title, 12, fg, bold=True)
        if block.text:
            p = cell.add_paragraph()
            _tight(p)
            p.paragraph_format.left_indent = p.paragraph_format.right_indent = Mm(2.5)
            _run(p, block.text, 9.5)
        self._spacer(9)

    def metrics(self, block: Metrics) -> None:
        count = max(1, len(block.items))
        table = self.doc.add_table(rows=1, cols=count)
        _table_setup(table, self._widths(None, count), {"top": None, "bottom": None, "left": None, "right": None,
                                                        "insideH": None, "insideV": ("single", 24, "#FFFFFF")},
                     margins=(100, 120, 85, 85))
        for metric, cell in zip(block.items, table.rows[0].cells):
            color = TONES[metric.tone][0] if metric.tone else NAVY
            _shade(cell, PALE)
            _cell_borders(cell, top=("single", 18, TONES[metric.tone][0] if metric.tone else TEAL))
            p = cell.paragraphs[0]
            _tight(p, 0, 1)
            _run(p, metric.label.upper(), 7, MUTED)
            p = cell.add_paragraph()
            _tight(p, 0, 1)
            _run(p, metric.value, 13 if len(metric.value) <= 10 else 11, color, bold=True)
            if metric.note:
                p = cell.add_paragraph()
                _tight(p)
                _run(p, metric.note, 7, MUTED)
        self._spacer(10)

    def cover(self, cover: Cover) -> None:
        doc = self.doc
        table = doc.add_table(rows=1, cols=2)
        _table_setup(table, [100, TEXT_W - 100], {"top": None, "bottom": None, "left": None, "right": None,
                                                  "insideH": None, "insideV": None}, margins=(0, 0, 0, 0))
        logo, label = table.rows[0].cells
        for cell in (logo, label):
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        p = logo.paragraphs[0]
        _tight(p)
        p.add_run().add_picture(io.BytesIO(asset_bytes("atlantium-logo.png")), height=Mm(10))
        p = label.paragraphs[0]
        _tight(p)
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        _run(p, "Engineering QA report", 8.5, MUTED)

        banner = doc.add_paragraph()
        _tight(banner, 14, 0)
        banner.paragraph_format.left_indent = Mm(-MARGIN_X)
        banner.paragraph_format.right_indent = Mm(-MARGIN_X)
        banner.add_run().add_picture(io.BytesIO(asset_bytes("atlantium-banner.jpg")), width=Mm(PAGE_W))
        _paragraph_border(banner, bottom=("single", 36, NAVY))

        p = doc.add_paragraph()
        _tight(p, 60, 4)
        _run(p, cover.title, 27, NAVY, bold=True)
        p = doc.add_paragraph()
        _tight(p, 0, 18)
        _run(p, cover.subtitle, 14, TEAL_DARK)
        self.callout(Callout(f"Overall screening result: {cover.result}", cover.result_text, cover.result_tone))
        self.key_values(KeyValues([(label, Cell(value)) for label, value in cover.info], columns=1))
        doc.add_paragraph(cover.statement, style="LQA Note")

    def render(self) -> bytes:
        handlers = {
            Heading: self.heading, Para: self.para, Bullets: self.bullets, Table: self.table, KeyValues: self.key_values,
            Figure: self.figure, Callout: self.callout, Metrics: self.metrics,
        }
        body = self.doc.element.body
        for paragraph in list(self.doc.paragraphs):
            body.remove(paragraph._p)
        self.cover(self.report.cover)
        blocks = self.report.blocks
        for index, block in enumerate(blocks):
            self._next = blocks[index + 1] if index + 1 < len(blocks) else None
            handlers[type(block)](block)
        buffer = io.BytesIO()
        self.doc.save(buffer)
        return buffer.getvalue()


def render_docx(report: Report) -> bytes:
    return _Renderer(report).render()
