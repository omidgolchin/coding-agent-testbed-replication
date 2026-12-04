#!/usr/bin/env python3
"""Build results.pdf from results.md (small markdown subset: #/## headings,
paragraphs, - and 1. lists, pipe tables, one image, **bold**).
Usage: python3 make_figure.py && python3 build_pdf.py"""
import os, re
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
                                Image, ListFlowable, ListItem, KeepTogether)
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

HERE = os.path.dirname(os.path.abspath(__file__))
F = "/usr/share/fonts/truetype/dejavu/"
pdfmetrics.registerFont(TTFont("Serif", F + "DejaVuSerif.ttf"))
pdfmetrics.registerFont(TTFont("Serif-B", F + "DejaVuSerif-Bold.ttf"))
pdfmetrics.registerFont(TTFont("Sans", F + "DejaVuSans.ttf"))
pdfmetrics.registerFont(TTFont("Sans-B", F + "DejaVuSans-Bold.ttf"))
from reportlab.lib.fonts import addMapping
addMapping("Serif", 0, 0, "Serif"); addMapping("Serif", 1, 0, "Serif-B")
addMapping("Sans", 0, 0, "Sans"); addMapping("Sans", 1, 0, "Sans-B")

INK = colors.HexColor("#1a1a1a"); ACC = colors.HexColor("#1f4e79"); RULE = colors.HexColor("#c9d3df")
body = ParagraphStyle("body", fontName="Serif", fontSize=9.6, leading=13.4, textColor=INK, spaceAfter=6)
title = ParagraphStyle("t", fontName="Sans-B", fontSize=16, leading=20, textColor=ACC, spaceAfter=4)
sub = ParagraphStyle("s", fontName="Sans", fontSize=10.5, leading=14, textColor=INK, spaceAfter=6)
h2 = ParagraphStyle("h2", fontName="Sans-B", fontSize=11.5, leading=15, textColor=ACC, spaceBefore=10, spaceAfter=4, keepWithNext=1)
cell = ParagraphStyle("c", fontName="Sans", fontSize=7.8, leading=9.6, textColor=INK)
cellh = ParagraphStyle("ch", parent=cell, fontName="Sans-B")
meta = ParagraphStyle("m", parent=body, fontName="Sans", fontSize=8.6, leading=11.5, textColor=colors.HexColor("#444"))

def inline(t):
    t = t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)

def table(lines):
    rows = [[c.strip() for c in l.strip().strip("|").split("|")] for l in lines]
    rows = [r for r in rows if not all(re.fullmatch(r":?-+:?", c) for c in r)]
    data = [[Paragraph(inline(c), cellh if i == 0 else cell) for c in r] for i, r in enumerate(rows)]
    ncol = len(rows[0]); avail = 7.0 * inch
    lens = [max(len(r[j]) for r in rows) + 2 for j in range(ncol)]
    widths = [avail * l / sum(lens) for l in lens]
    t = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
    t.setStyle(TableStyle([
        ("LINEABOVE", (0, 0), (-1, 0), 0.8, ACC), ("LINEBELOW", (0, 0), (-1, 0), 0.5, ACC),
        ("LINEBELOW", (0, -1), (-1, -1), 0.8, ACC),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f3f6fa")]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 2.2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.2)]))
    return t

def footer(c, d):
    c.saveState(); c.setFont("Sans", 7.5); c.setFillColor(colors.HexColor("#666"))
    c.drawString(0.75 * inch, 0.5 * inch, "Replication of one stratum of arXiv:2607.06413 · December 2026")
    c.drawRightString(7.75 * inch, 0.5 * inch, str(d.page)); c.restoreState()

def build(md, out):
    lines = open(md).read().splitlines(); story = []; i = 0; para = []; pending_caption = None
    def flush():
        nonlocal para
        if para: story.append(Paragraph(inline(" ".join(para)), body)); para = []
    first_meta = True
    while i < len(lines):
        l = lines[i]
        if l.startswith("# "): flush(); story.append(Paragraph(inline(l[2:]), title))
        elif l.startswith("## ") and len(story) == 1: flush(); story.append(Paragraph(inline(l[3:]), sub))
        elif l.startswith("## "): flush(); story.append(Paragraph(inline(l[3:]), h2))
        elif l.startswith("|"):
            flush(); block = []
            while i < len(lines) and lines[i].startswith("|"): block.append(lines[i]); i += 1
            t = table(block)
            if story and isinstance(story[-1], Paragraph) and story[-1].text.startswith("<b>Table"):
                cap = story.pop(); story.append(KeepTogether([cap, t, Spacer(1, 6)]))
            else: story += [t, Spacer(1, 6)]
            continue
        elif l.startswith("!["):
            flush(); src = re.search(r"\((.+?)\)", l).group(1)
            img = Image(os.path.join(HERE, src), width=6.0 * inch, height=6.0 * inch * 3.3 / 6.4)
            j = i + 1
            while j < len(lines) and not lines[j].strip(): j += 1
            cap = Paragraph(inline(lines[j]), body)
            story.append(KeepTogether([img, cap])); i = j + 1; continue
        elif re.match(r"^(- |\d+\. )", l):
            flush(); items = []; numbered = l[0].isdigit()
            while i < len(lines) and re.match(r"^(- |\d+\. )", lines[i]):
                items.append(re.sub(r"^(- |\d+\. )", "", lines[i])); i += 1
            story.append(ListFlowable([ListItem(Paragraph(inline(x), body), leftIndent=14) for x in items],
                         bulletType="1" if numbered else "bullet", start="1" if numbered else None,
                         bulletFontName="Sans", bulletFontSize=8.5, leftIndent=14,
                         **({"bulletFormat": "%s."} if numbered else {})))
            continue
        elif not l.strip(): flush()
        elif first_meta and len(story) == 2:
            story.append(Paragraph(inline(l), meta)); first_meta = False
        else: para.append(l.strip())
        i += 1
    flush()
    merged = []; k = 0
    while k < len(story):
        f = story[k]
        if isinstance(f, Paragraph) and f.style is h2 and k + 1 < len(story):
            merged.append(KeepTogether([f, story[k + 1]])); k += 2
        else:
            merged.append(f); k += 1
    story = merged
    doc = SimpleDocTemplate(out, pagesize=letter, leftMargin=0.75 * inch, rightMargin=0.75 * inch,
                            topMargin=0.7 * inch, bottomMargin=0.8 * inch,
                            title="Run-to-run variation in one stratum of the coding agent testbed",
                            author="Omid Golchin",
                            subject="Replication of the Claude Code t-wAUC stratum of arXiv:2607.06413")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)

if __name__ == "__main__":
    build(os.path.join(HERE, "results.md"), os.path.join(HERE, "results.pdf"))
    print("wrote", os.path.join(HERE, "results.pdf"))
