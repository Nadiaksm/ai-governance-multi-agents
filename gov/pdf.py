"""Conversion du rapport Markdown (sous-ensemble produit par gov/docs.py) en PDF, sans dépendance système."""
import io
import re
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

# caractères absents des polices PDF de base
REPLACEMENTS = {"→": "->", "≥": ">=", "≤": "<=", "✅": "", "❌": "", "⚠️": ""}


def _inline(text: str) -> str:
    for old, new in REPLACEMENTS.items():
        text = text.replace(old, new)
    text = escape(text.encode("cp1252", "replace").decode("cp1252"))
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    return re.sub(r"`(.+?)`", r'<font face="Courier">\1</font>', text)


def _cells(line: str) -> list:
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line.strip()[1:-1])]


def markdown_to_pdf(markdown: str) -> bytes:
    styles = getSampleStyleSheet()
    body = styles["BodyText"]
    for name in ("Heading2", "Heading3"):
        styles[name].keepWithNext = 1  # pas de titre seul en bas de page
    small = body.clone("small", fontSize=7, leading=8.5, wordWrap="CJK")
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=36, rightMargin=36, topMargin=36, bottomMargin=36,
                            title="Rapport de gouvernance")
    story, rows = [], []

    def flush():
        if not rows:
            return
        # largeur proportionnelle au contenu, bornée pour que les colonnes courtes restent lisibles
        weights = [min(max(max(len(r[i]) for r in rows), 9), 45) for i in range(len(rows[0]))]
        table = Table([[Paragraph(_inline(c), small) for c in r] for r in rows], repeatRows=1,
                      colWidths=[doc.width * w / sum(weights) for w in weights])
        table.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                   ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef5"))]))
        story.extend([table, Spacer(1, 8)])
        rows.clear()

    for line in markdown.splitlines():
        if line.startswith("|"):
            if not set(line) <= set("|- :"):
                rows.append(_cells(line))
            continue
        flush()
        heading = re.match(r"(#{1,3}) (.*)", line)
        if heading:
            story.append(Paragraph(_inline(heading.group(2)), styles[("Title", "Heading2", "Heading3")[len(heading.group(1)) - 1]]))
        elif line.startswith("- "):
            story.append(Paragraph(_inline(line[2:]), body, bulletText="•"))
        elif line.startswith("> "):
            story.append(Paragraph("<i>" + _inline(line[2:]) + "</i>", body))
        elif line.strip():
            story.append(Paragraph(_inline(line), body))
        else:
            story.append(Spacer(1, 4))
    flush()
    doc.build(story)
    return buf.getvalue()
