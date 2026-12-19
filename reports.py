"""Private staff reports. Never include passport numbers or document contents."""
import csv
from datetime import date
from io import BytesIO, StringIO
from xml.sax.saxutils import escape

from flask import abort, send_file
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate

REPORTS = {
    "students": ("All students", """SELECT student_number,full_name,department,nationality,permit_expiry,
        passport_expiry,graduated_on FROM users WHERE role='student' ORDER BY full_name"""),
    "nationality": ("By nationality", """SELECT coalesce(nullif(nationality,''),'—') AS nationality,count(*) AS total
        FROM users WHERE role='student' AND graduated_on IS NULL GROUP BY 1 ORDER BY 2 DESC"""),
    "graduates": ("Graduated students", """SELECT student_number,full_name,department,graduated_on
        FROM users WHERE role='student' AND graduated_on IS NOT NULL ORDER BY graduated_on DESC"""),
    "requests": ("All requests", """SELECT r.id,u.full_name,r.type,r.status,r.created_at,r.updated_at
        FROM requests r JOIN users u ON u.id=r.student_id ORDER BY r.id DESC"""),
    "pending": ("Pending requests", """SELECT r.id,u.full_name,r.type,r.status,r.created_at
        FROM requests r JOIN users u ON u.id=r.student_id
        WHERE r.status IN ('Submitted','In review','Documents required') ORDER BY r.created_at"""),
    "monthly": ("Monthly requests", """SELECT substr(created_at,1,7) AS month,type,status,count(*) AS total
        FROM requests GROUP BY 1,2,3 ORDER BY 1 DESC"""),
}
for field, title in (("passport", "Passports due"), ("permit", "Permits due")):
    REPORTS[field] = (title, f"""SELECT student_number,full_name,department,{field}_expiry
        FROM users WHERE role='student' AND graduated_on IS NULL AND {field}_expiry!=''
        AND {field}_expiry<=date('now','localtime','+60 days') ORDER BY {field}_expiry""")


def export(db, kind, fmt):
    if kind not in REPORTS or fmt not in ("csv", "xlsx", "pdf"):
        abort(404)
    title, query = REPORTS[kind]
    cursor = db.execute(query)
    rows = [[col[0].replace("_", " ").title() for col in cursor.description]]
    for row in cursor:
        rows.append(["" if value is None else str(value).replace("\x00", "") for value in row])
    out = BytesIO()
    if fmt == "pdf":
        pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
        style = ParagraphStyle("Cell", fontName="STSong-Light", fontSize=10, leading=14, wordWrap="CJK")
        doc = SimpleDocTemplate(out, pagesize=landscape(A4), title=title, leftMargin=30, rightMargin=30)
        cells = [[Paragraph(escape(cell), style) for cell in row] for row in rows]
        table = LongTable(cells, colWidths=[(doc.width-12)/len(rows[0])] * len(rows[0]), repeatRows=1)
        table.setStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#c9e1ff")),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f1f5fb")]),
                        ("VALIGN", (0, 0), (-1, -1), "TOP")])
        doc.build([Paragraph(f"SIE | {title} | {date.today()}", getSampleStyleSheet()["Heading1"]), table])
    elif fmt == "xlsx":
        book = Workbook()
        sheet = book.active
        sheet.title = title
        for line in rows:
            sheet.append(line)
            for cell in sheet[sheet.max_row]:
                cell.data_type = "s"
        for cell in sheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="173D70")
            sheet.column_dimensions[get_column_letter(cell.column)].width = 26
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        book.save(out)
    else:
        text = StringIO()
        writer = csv.writer(text)
        for row in rows:
            writer.writerow(["'" + v if v.lstrip().startswith(("=", "+", "-", "@")) else v for v in row])
        out.write(text.getvalue().encode("utf-8-sig"))
    out.seek(0)
    return send_file(out, as_attachment=True, download_name=f"{kind}.{fmt}")
