"""Self-contained HTML rendering of the report model (embedded logos and charts, print-ready A4 CSS)."""

from __future__ import annotations

import base64
from html import escape
from typing import Any

from .branding import CREDIT, LIGHT, MUTED, NAVY, OCEAN, PALE, TEAL, TEAL_DARK, TEXT, TONES, asset_bytes
from .model import Bullets, Callout, Cell, Cover, Figure, Heading, KeyValues, Metrics, Para, Report, Table


def _data_uri(data: bytes, mime: str) -> str:
    return f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"


def _asset(name: str) -> str:
    return _data_uri(asset_bytes(name), "image/jpeg" if name.endswith(".jpg") else "image/png")


def _e(value: Any) -> str:
    return escape(str(value), quote=True)


CSS = f"""
*{{box-sizing:border-box}}
html{{-webkit-text-size-adjust:100%}}
body{{margin:0;background:#E9EEF1;color:{TEXT};font:14px/1.5 "Segoe UI",Calibri,Roboto,"Helvetica Neue",Arial,sans-serif}}
.page{{max-width:900px;margin:24px auto;background:#fff;box-shadow:0 2px 18px rgba(32,38,87,.12);border-radius:6px;overflow:hidden}}
.topbar{{display:flex;align-items:center;justify-content:space-between;padding:22px 40px 18px;border-bottom:3px solid {TEAL}}}
.topbar img{{height:26px}}
.topbar span{{color:{MUTED};font-size:12px}}
.banner{{display:block;width:100%;height:auto;border-bottom:5px solid {NAVY}}}
main{{padding:8px 40px 24px}}
.cover{{padding:36px 0 8px}}
.cover h1{{margin:0 0 4px;font-size:34px;line-height:1.15;color:{NAVY};border:0;padding:0}}
.cover .subtitle{{margin:0 0 22px;font-size:18px;color:{TEAL_DARK}}}
h2.h1{{margin:34px 0 12px;padding-bottom:6px;font-size:23px;color:{NAVY};border-bottom:2px solid {TEAL}}}
h3{{margin:22px 0 8px;font-size:16px;color:{OCEAN}}}
p{{margin:0 0 8px}}
p.small{{font-size:12px;color:{MUTED}}}
p.note{{font-size:12.5px;color:{MUTED};font-style:italic}}
p .lead{{color:{NAVY};font-weight:700}}
ul{{margin:0 0 10px;padding-left:20px}}
ul.small{{font-size:12px;color:{MUTED}}}
li{{margin:0 0 4px}}
table{{width:100%;border-collapse:collapse;margin:0 0 12px;font-size:12.5px;border:1px solid {LIGHT}}}
th{{background:{NAVY};color:#fff;text-align:left;font-weight:600;padding:6px 8px;vertical-align:middle}}
td{{padding:5px 8px;border-top:1px solid {LIGHT};vertical-align:middle}}
tbody tr:nth-child(even) td{{background:{PALE}}}
table.kv td.k{{background:{PALE};color:{MUTED};font-size:12px}}
table.kv td.k+td.v+td.k{{border-left:1px solid {LIGHT}}}
.caption{{margin:-4px 0 16px;font-size:11.5px;font-style:italic;color:{MUTED};text-align:center}}
figure{{margin:6px 0 14px;break-inside:avoid}}
figure img{{display:block;width:100%;height:auto}}
figcaption{{margin-top:4px;font-size:11.5px;font-style:italic;color:{MUTED};text-align:center}}
.callout{{margin:0 0 14px;padding:12px 16px;border-left:6px solid;border-radius:0 4px 4px 0}}
.callout strong{{display:block;font-size:17px;margin-bottom:2px}}
.callout p{{margin:0;color:{TEXT}}}
.metrics{{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:6px;margin:0 0 16px}}
.metric{{background:{PALE};border-top:3px solid {TEAL};padding:8px 10px}}
.metric .label{{font-size:10.5px;letter-spacing:.04em;text-transform:uppercase;color:{MUTED}}}
.metric .value{{font-size:20px;font-weight:700;line-height:1.25;color:{NAVY}}}
.metric .note{{font-size:11px;color:{MUTED}}}
.tone{{font-weight:700}}
footer{{display:flex;align-items:center;justify-content:space-between;gap:16px;padding:14px 40px;border-top:1px solid {LIGHT};
  color:{NAVY};font-size:12.5px}}
footer img{{height:40px}}
footer .gen{{color:{MUTED};font-size:11.5px;text-align:right}}
@media (max-width:700px){{main,.topbar,footer{{padding-left:16px;padding-right:16px}}.page{{margin:0;border-radius:0}}
  table{{display:block;overflow-x:auto}}}}
@page{{size:A4;margin:14mm 14mm 16mm}}
@media print{{
  body{{background:#fff;font-size:11.5px}}
  .page{{margin:0;max-width:none;box-shadow:none;border-radius:0}}
  main,.topbar,footer{{padding-left:0;padding-right:0}}
  .break{{break-before:page}}
  .metrics{{grid-template-columns:repeat(auto-fit,minmax(110px,1fr))}}
  h2.h1,h3{{break-after:avoid}}
  tr,.callout,.metrics{{break-inside:avoid}}
  thead{{display:table-header-group}}
  *{{-webkit-print-color-adjust:exact;print-color-adjust:exact}}
}}
"""


class _Renderer:
    def __init__(self, report: Report):
        self.report = report

    def cell(self, cell: Cell, tag: str = "td", cls: str = "") -> str:
        style = ""
        if cell.tone:
            fg, bg = TONES[cell.tone]
            style = f' style="color:{fg};background:{bg}"'
            cls = (cls + " tone").strip()
        content = f"<strong>{_e(cell.text)}</strong>" if cell.bold else _e(cell.text)
        cls_attr = f' class="{cls}"' if cls else ""
        return f"<{tag}{cls_attr}{style}>{content}</{tag}>"

    def heading(self, block: Heading) -> str:
        cls = "h1" + (" break" if block.page_break else "")
        return f'<h2 class="{cls}">{_e(block.text)}</h2>' if block.level == 1 else f"<h3>{_e(block.text)}</h3>"

    def para(self, block: Para) -> str:
        lead = f'<span class="lead">{_e(block.lead)}</span> ' if block.lead else ""
        cls = f' class="{block.style}"' if block.style != "body" else ""
        return f"<p{cls}>{lead}{_e(block.text)}</p>"

    def bullets(self, block: Bullets) -> str:
        cls = ' class="small"' if block.style == "small" else ""
        return f"<ul{cls}>" + "".join(f"<li>{_e(item)}</li>" for item in block.items) + "</ul>"

    def table(self, block: Table) -> str:
        total = sum(block.widths) if block.widths else 0
        cols = "".join(f'<col style="width:{100 * w / total:.1f}%">' for w in block.widths) if total else ""
        head = "".join(f"<th>{_e(h)}</th>" for h in block.header)
        body = "".join("<tr>" + "".join(self.cell(c) for c in row) + "</tr>" for row in block.rows)
        caption = f'<p class="caption">{_e(block.caption)}</p>' if block.caption else ""
        return f"<table><colgroup>{cols}</colgroup><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>{caption}"

    def key_values(self, block: KeyValues) -> str:
        columns = max(1, block.columns)
        rows = []
        for i in range(0, len(block.rows), columns):
            chunk = block.rows[i:i + columns]
            cells = "".join(f'<td class="k">{_e(label)}</td>' + self.cell(value, cls="v") for label, value in chunk)
            cells += '<td class="k"></td><td class="v"></td>' * (columns - len(chunk))
            rows.append(f"<tr>{cells}</tr>")
        widths = ("19%", "31%") * columns if columns > 1 else ("27%", "73%")
        cols = "".join(f'<col style="width:{w}">' for w in widths)
        return f'<table class="kv"><colgroup>{cols}</colgroup><tbody>{"".join(rows)}</tbody></table>'

    def figure(self, block: Figure) -> str:
        return (f'<figure><img src="{_data_uri(block.chart.png, "image/png")}" alt="{_e(block.caption)}">'
                f"<figcaption>{_e(block.caption)}</figcaption></figure>")

    def callout(self, block: Callout) -> str:
        fg, bg = TONES.get(block.tone, TONES["info"])
        text = f"<p>{_e(block.text)}</p>" if block.text else ""
        return (f'<div class="callout" style="background:{bg};border-color:{fg}">'
                f'<strong style="color:{fg}">{_e(block.title)}</strong>{text}</div>')

    def metrics(self, block: Metrics) -> str:
        tiles = []
        for m in block.items:
            color = TONES[m.tone][0] if m.tone else NAVY
            border = f' style="border-top-color:{color}"' if m.tone else ""
            note = f'<div class="note">{_e(m.note)}</div>' if m.note else ""
            tiles.append(f'<div class="metric"{border}><div class="label">{_e(m.label)}</div>'
                         f'<div class="value" style="color:{color}">{_e(m.value)}</div>{note}</div>')
        return f'<div class="metrics">{"".join(tiles)}</div>'

    def cover(self, cover: Cover) -> str:
        info = self.key_values(KeyValues([(label, Cell(value)) for label, value in cover.info], columns=1))
        return (f'<section class="cover"><h1>{_e(cover.title)}</h1><p class="subtitle">{_e(cover.subtitle)}</p>'
                + self.callout(Callout(f"Overall screening result: {cover.result}", cover.result_text, cover.result_tone))
                + info + f'<p class="note">{_e(cover.statement)}</p></section>')

    def render(self) -> str:
        handlers = {
            Heading: self.heading, Para: self.para, Bullets: self.bullets, Table: self.table, KeyValues: self.key_values,
            Figure: self.figure, Callout: self.callout, Metrics: self.metrics,
        }
        report = self.report
        body = "\n".join(handlers[type(block)](block) for block in report.blocks)
        generated = f"Generated {_e(report.generated)}" if report.generated else ""
        return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="author" content="Mike Kertser, Atlantium Technologies">
<title>{_e(report.title)} – {_e(report.source_name)}</title>
<link rel="icon" type="image/png" href="{_asset('favicon.png')}">
<style>{CSS}</style>
</head>
<body>
<div class="page">
<div class="topbar"><img src="{_asset('atlantium-logo.png')}" alt="Atlantium Technologies"><span>{_e(report.title)} report · {_e(report.source_name)}</span></div>
<img class="banner" src="{_asset('atlantium-banner.jpg')}" alt="Atlantium – Pure Performance">
<main>
{self.cover(report.cover)}
{body}
</main>
<footer><img src="{_asset('alpha-numerical-logo.png')}" alt="Alpha-Numerical"><span>{_e(CREDIT)}</span><span class="gen">{generated}</span></footer>
</div>
</body>
</html>
"""


def render_html(report: Report) -> str:
    return _Renderer(report).render()
