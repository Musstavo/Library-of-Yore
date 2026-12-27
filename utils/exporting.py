"""Exporting the library: Excel, and (since 2.4.0) CSV, JSON and XML.

CSV, JSON and XML use Library of Yore's own format, which keeps every field
(link, chapters, chapter list, progress, dates), so an exported file can be
imported again (see utils/importing.py). Excel is a readable sheet for people,
not meant for importing back.

Pure Python apart from openpyxl; no Qt.
"""
import csv
import datetime
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import List

from config import APP_VERSION
from utils import chapters as ch

FORMAT_NAME = "library-of-yore"
FORMAT_VERSION = 1

# Field order of the exported records. Keep in step with importing.FIELDS.
FIELDS = (
    "title", "author", "content_type", "status", "site_status",
    "source_name", "source_url", "cover_url",
    "current_chapter", "latest_chapter", "chapter_list", "locked_list",
    "rating", "genres", "synopsis", "notes",
    "date_added", "last_read", "read_count",
)
GENRE_SEPARATOR = "; "     # genres inside one CSV cell

EXPORT_FORMATS = ("xlsx", "csv", "json", "xml")


def _iso(dt) -> str:
    return dt.isoformat() if isinstance(dt, datetime.datetime) else (dt or "")


def novel_record(novel) -> dict:
    """One novel as a flat dict in the export format."""
    return {
        "title": novel.title,
        "author": novel.author,
        "content_type": novel.content_type,
        "status": novel.status,
        "site_status": novel.site_status,
        "source_name": novel.source_name,
        "source_url": novel.source_url,
        "cover_url": novel.cover_url,
        "current_chapter": ch.display(novel.current_chapter, empty=None),
        "latest_chapter": ch.display(novel.latest_chapter, empty=None),
        "chapter_list": novel.chapter_list,
        "locked_list": novel.locked_list,
        "rating": novel.rating,
        "genres": list(novel.genres),
        "synopsis": novel.synopsis,
        "notes": novel.notes,
        "date_added": _iso(novel.date_added),
        "last_read": _iso(novel.last_read),
        "read_count": novel.read_count,
    }


def _header() -> dict:
    return {
        "format": FORMAT_NAME,
        "format_version": FORMAT_VERSION,
        "app_version": APP_VERSION,
        "exported_at": datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat(),
    }


def export_json(novels, path) -> int:
    records = [novel_record(n) for n in novels]
    data = dict(_header(), total=len(records), library=records)
    Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return len(records)


def export_csv(novels, path) -> int:
    """UTF-8 with a byte-order mark, so Excel shows accented and CJK titles
    correctly when the file is opened there."""
    records = [novel_record(n) for n in novels]
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        for r in records:
            row = dict(r)
            row["genres"] = GENRE_SEPARATOR.join(r["genres"])
            row["current_chapter"] = r["current_chapter"] or ""
            row["latest_chapter"] = r["latest_chapter"] or ""
            writer.writerow(row)
    return len(records)


def export_xml(novels, path) -> int:
    records = [novel_record(n) for n in novels]
    root = ET.Element("library", dict({k: str(v) for k, v in _header().items()}, total=str(len(records))))
    for r in records:
        item = ET.SubElement(root, "novel")
        for field in FIELDS:
            el = ET.SubElement(item, field)
            if field == "genres":
                for g in r["genres"]:
                    ET.SubElement(el, "genre").text = g
            else:
                value = r[field]
                el.text = "" if value is None else str(value)
    ET.indent(root)
    ET.ElementTree(root).write(path, encoding="UTF-8", xml_declaration=True)
    return len(records)


# Excel (readable sheet, not for importing back)

def excel_rows(repo) -> List[dict]:
    return repo.export_to_list()


def write_excel(rows: List[dict], path) -> None:
    """Write rows (dicts with the same keys) as a formatted sheet.

    Text that starts with "=" is stored as text. openpyxl otherwise saves it
    as a formula, so a note such as "=reread from vol 3" (or a scraped title
    starting with "=") broke the file in Excel before 2.4.0."""
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Novel Library"
    headers = list(rows[0].keys())
    ws.append(headers)
    header_fill = PatternFill(start_color="4caf50", end_color="4caf50", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")
    for col in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")

    for row_index, row in enumerate(rows, start=2):
        for col_index, value in enumerate(row.values(), start=1):
            cell = ws.cell(row=row_index, column=col_index, value=value)
            if isinstance(value, str) and value.startswith("="):
                cell.data_type = "s"

    for col in ws.columns:
        width = max((len(str(c.value)) for c in col if c.value is not None), default=0)
        ws.column_dimensions[col[0].column_letter].width = min(width + 2, 50)
    wb.save(path)


def export_library(repo, path) -> int:
    """Export every novel to `path`; the format follows the file extension.
    Returns how many novels were written. Raises ValueError for an unknown
    extension or an empty library."""
    ext = Path(path).suffix.lower().lstrip(".")
    if ext not in EXPORT_FORMATS:
        raise ValueError(f"Unsupported export format: .{ext}")
    novels = repo.get_all(sort_by="title", sort_order="asc")
    if not novels:
        raise ValueError("No novels to export.")
    if ext == "xlsx":
        rows = excel_rows(repo)
        write_excel(rows, path)
        return len(rows)
    return {"csv": export_csv, "json": export_json, "xml": export_xml}[ext](novels, path)
