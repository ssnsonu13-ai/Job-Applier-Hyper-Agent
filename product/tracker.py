"""Read private application trackers and produce an Excel snapshot. No network I/O."""
import csv
import hashlib
import io
import json
import math
import re
import unicodedata
import zipfile
from collections import Counter
from datetime import datetime, timezone
from functools import lru_cache
from urllib.parse import urlsplit

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

STATUSES = ("New", "Saved", "Submitted", "Needs my action", "Already applied",
            "Skipped", "Unconfirmed", "Interview", "Offer", "Rejected")
# Keep A:N in the same order as the original tracker and Sheets export.
COLUMNS = [
    ("company", "Employer", 26), ("title", "Title", 34), ("req", "Requisition ID", 19),
    ("family", "Role family", 24), ("posted", "Posting date", 21),
    ("where", "Work location and mode", 25), ("pay", "Pay", 21), ("source", "Source", 17),
    ("url", "Direct application URL", 35), ("resume", "Resume filename", 28),
    ("reason", "Reason for match", 38), ("status", "Latest status", 22),
    ("run_time", "Run time IST", 23), ("evidence", "Confirmation or blocker", 46),
    ("location", "Location", 20), ("mode", "Work model", 15), ("score", "Match score", 16),
    ("gate", "Eligibility", 16), ("pay_min", "Minimum LPA", 16), ("pay_max", "Maximum LPA", 16),
    ("notes", "Notes", 42), ("description", "Job description", 49),
    ("id", "Record ID", 14), ("updated_at", "Last change UTC", 26),
    ("continued", "Description continued", 49),
]
HISTORY = [("at", "Time UTC", 27), ("job_id", "Record ID", 14), ("company", "Employer", 26),
           ("title", "Title", 32), ("kind", "Event", 23), ("detail", "Detail", 62)]
MAX_ROWS = 10_000
MAX_INPUT = 8 * 1024 * 1024
MAX_UNPACKED = 40 * 1024 * 1024
MAX_COLUMNS = 64
_MODES = re.compile(r'\b(remote|hybrid|on[\s-]?site|in[\s-]?office|work from home|wfh|not stated|unknown)\b', re.I)


def _text(value):
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.isoformat(" ")
    return str(value).strip()


def _fold(value):
    return " ".join(unicodedata.normalize("NFKC", _text(value)).casefold().split())


def _req(value):
    return "" if _fold(value) in {"n/a", "na", "not stated", "none", "unknown", "-", "—"} else _text(value)


def key(job):
    """Identity excludes mutable statuses, mobile/client IDs and tracking URL parameters."""
    req = _req(job.get("req"))
    identity = [_fold(job.get("company"))]
    if req:
        identity += ["req", _fold(req)]
    else:
        city = re.sub(r"\bbangalore\b", "bengaluru", _fold(job.get("location")))
        identity += ["fallback", _fold(job.get("title")), city]
    return hashlib.sha256(json.dumps(identity).encode()).hexdigest()


def _safe_url(value):
    if len(value) > 2048 or re.search(r'[\s\x00-\x1f\\]|%0[ad]', value, re.I):
        return ""
    if re.fullmatch(r"mailto:[\w.+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", value, re.I):
        return value
    try:
        url = urlsplit(value)
        if (url.scheme == "https" and url.hostname and url.username is None and
                url.password is None and url.port in (None, 443) and
                re.fullmatch(r"[a-zA-Z0-9.-]+", url.hostname)):
            return value
    except ValueError:
        pass
    return ""


def _label(s):
    return re.sub(r"[^a-z0-9]", "", _fold(s))


_HEADERS = {_label(heading): field for field, heading, _ in COLUMNS}
_HEADERS.update({_label(k): k for k, _, _ in COLUMNS})
_HEADERS.update({
    "portal": "source", "role": "title", "jobtitle": "title", "link": "url",
    "jobid": "req", "workmode": "mode", "dateandtime": "run_time", "documents": "resume",
    "evidenceorreason": "evidence", "nextstep": "notes", "companyname": "company",
    "joburl": "url", "applicationurl": "url", "applicationstatus": "status",
    "requisition": "req", "locationandmode": "where", "rolename": "title",
})
_STATUS = {_fold(s): s for s in STATUSES}
_STATUS.update({
    "submitted and verified": "Submitted", "approved, not yet submitted": "Needs my action",
    "submitted (earlier)": "Already applied",
    "needs your input": "Needs my action", "needs action": "Needs my action",
    "applied": "Submitted", "skipped (with reason)": "Skipped",
})


def _normalize(row, number):
    if not row.get("company") or not row.get("title"):
        raise ValueError(f"Row {number} needs both an employer and a title.")
    # Never accept client IDs or modification times from uploads.
    job = {k: row.get(k, "") for k, _, _ in COLUMNS
           if k not in {"where", "id", "updated_at", "score", "pay_min", "pay_max", "continued"}}
    if row.get("continued"):
        job["description"] = (job["description"] + row["continued"]).strip()
        if len(job["description"]) > 40000:
            raise ValueError(f"Description too long on row {number}.")
    job["req"] = _req(job["req"])
    where = row.get("where", "")
    where, _, suffix = where.rpartition(" ") if where.endswith((" O", " H", " R")) else (where, "", "")
    work_mode = job["mode"] or suffix
    found = _MODES.search(work_mode or where)
    mode = re.sub(r"[\s-]", "", found[0].lower()) if found else _fold(work_mode)
    job["mode"] = {"remote": "Remote", "wfh": "Remote", "workfromhome": "Remote",
                   "onsite": "On-site", "inoffice": "On-site", "hybrid": "Hybrid",
                   "o": "On-site", "h": "Hybrid", "r": "Remote"}.get(mode, "Unknown")
    if "location" not in row:
        job["location"] = _MODES.sub("", where).strip(" ,|/-").removesuffix("()").strip()
    job["url"] = _safe_url(job["url"])
    label = _fold(job["status"])
    job["status"] = _STATUS.get(label, "Unconfirmed" if label else "New")
    if job["status"] == "Submitted" and _fold(job["evidence"]) in {"", "-", "—", "none", "n/a", "pending"}:
        job["status"] = "Unconfirmed"
    if label and _fold(job["status"]) != label:
        job["notes"] = "\n".join(filter(None, (job["notes"], "Source status: " + row["status"])))
    for field in ("pay_min", "pay_max", "score"):
        value = row.get(field)
        if value:
            try:
                n = float(value)
                if not math.isfinite(n) or n < 0 or (field == "score" and (n > 100 or not n.is_integer())):
                    raise ValueError
            except ValueError:
                raise ValueError(f"Invalid {field} on row {number}.") from None
            job[field] = int(n) if field == "score" else n
        else:
            job[field] = None
    if job["pay_min"] is not None and job["pay_max"] is not None and job["pay_min"] > job["pay_max"]:
        raise ValueError(f"Minimum pay exceeds maximum on row {number}.")
    return job


def _parse(rows):
    columns = {}
    jobs = []
    expanded = 0
    for number, values in enumerate(rows, start=1):
        if number > MAX_ROWS + 1:
            raise ValueError(f"Import up to {MAX_ROWS:,} jobs at a time.")
        if len(values) > MAX_COLUMNS:
            raise ValueError("Unexpectedly wide tracker.")
        cells = [_text(v) for v in values]
        # A tiny XLSX may repeatedly reference one very long shared string.
        expanded += sum(map(len, cells))
        if expanded > MAX_UNPACKED:
            raise ValueError("This tracker contains too much text.")
        if not any(cells):
            continue
        if not columns:
            for n, cell in enumerate(cells):
                field = _HEADERS.get(_label(cell))
                if field:
                    if field in columns:
                        raise ValueError(f"Repeated column {cell!r}.")
                    columns[field] = n
            if not {"company", "title"} <= columns.keys():
                raise ValueError("The header row must contain Employer and Title or Company and Role.")
            continue
        row = {k: cells[i] if i < len(cells) else "" for k, i in columns.items()}
        if row.get("continued") and "description" in columns:
            # Split cells must be joined without trimming the middle of a sentence.
            row["description"] = str(values[columns["description"]] or "")
            row["continued"] = str(values[columns["continued"]] or "")
        # The seed CSV includes earlier ledger entries in one field and a prose
        # instructions line with contact details. Never turn that line into a role.
        if not row.get("title") and row.get("source", "").startswith("History ("):
            if row.get("company", "").startswith("On every form:"):
                continue
            if row["source"].startswith("History (ledger "):
                row["title"] = "Title not recorded"
        if any(len(s) > 32767 or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", s) for s in row.values()):
            raise ValueError(f"Invalid or oversized text on row {number}.")
        jobs.append(_normalize(row, number))
    if not columns:
        raise ValueError("The tracker is empty.")
    return jobs


def _spreadsheet(data):
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        files = archive.infolist()
        if len(files) > 512 or sum(item.file_size for item in files) > MAX_UNPACKED:
            raise ValueError("Workbook is too large when unpacked.")
        for item in files:
            if item.filename.lower().endswith((".xml", ".rels")):
                xml = archive.read(item).replace(b"\0", b"").upper()
                if b"<!ENTITY" in xml or b"<!DOCTYPE" in xml:
                    raise ValueError("Unsupported workbook XML.")
    wb = load_workbook(io.BytesIO(data), read_only=True, data_only=False, keep_links=False)
    try:
        names = {_fold(name): name for name in wb.sheetnames}
        tab = next((names[s] for s in ("applications", "all applications", "untitled", "jobs")
                    if s in names), wb.sheetnames[0])
        ws = wb[tab]
        ws.reset_dimensions()
        def rows():
            # Ignore the file's declared dimensions. Never allocate an arbitrary range.
            for cells in ws.iter_rows(max_col=MAX_COLUMNS + 1, max_row=MAX_ROWS + 2):
                if cells[-1].value is not None:
                    raise ValueError("Unexpectedly wide tracker.")
                if any(c.data_type == "f" for c in cells):
                    raise ValueError("Paste values only in Applications before importing.")
                yield [c.value for c in cells[:-1]]
        return _parse(rows())
    finally:
        wb.close()


def read_tracker(data: bytes, filename: str) -> list[dict]:
    """Read all rows before insertion. Leave duplicate resolution to the destination store."""
    if len(data) > MAX_INPUT:
        raise ValueError("Upload a file smaller than 8 MiB.")
    if filename.lower().endswith(".csv"):
        try:
            text = data.decode("utf-8-sig")
            header = text.lstrip().partition("\n")[0]
            return _parse(csv.reader(io.StringIO(text, newline=""), strict=True,
                                     delimiter=max(",;\t", key=header.count)))
        except (csv.Error, UnicodeError):
            raise ValueError("Use a valid UTF-8 CSV file.") from None
    if filename.lower().endswith(".xlsx"):
        try:
            return _spreadsheet(data)
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError("Cannot read this workbook. Export a clean XLSX or UTF-8 CSV.") from exc
    raise ValueError("Choose a CSV or XLSX tracker.")


# A static snapshot keeps totals legible in mobile viewers without a formula engine.
NAVY, BLUE, INK, PALE = "13294A", "2354DA", "213650", "EFF4FF"
MINT, FOREST, AMBER, RUST = "DDF6ED", "096546", "FFF1D8", "904500"


@lru_cache(maxsize=64)
def _style(bg, color, size, bold, link, align, wrap):
    return (Font(name="Calibri", size=size, color=color, bold=bold,
                 underline="single" if link else None),
            PatternFill("solid", fgColor=bg),
            Alignment(horizontal=align, vertical="center", wrap_text=wrap, indent=1))


def _cell(ws, row, col, value, bg="FFFFFF", color=INK, size=10, bold=False,
          align="left", wrap=False, link=False):
    c = ws.cell(row, col)
    if isinstance(value, str):
        # Explicit string storage prevents CSV-sourced formula text executing in Excel.
        value = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", "", value)
        c.value = value if len(value) <= 32767 else value[:32745] + "… [truncated]"
        c.data_type = "s"
        if link and _safe_url(value):
            c.hyperlink = value
            color = BLUE
    else:
        c.value = value
    c.font, c.fill, c.alignment = _style(bg, color, size, bold, bool(c.hyperlink), align, wrap)
    return c


def _summary(ws, jobs):
    ws.sheet_view.showGridLines = False
    ws.sheet_properties.tabColor = BLUE
    for col, width in zip("ABCDEFG", [3, 26, 14, 17, 4, 23, 16]):
        ws.column_dimensions[col].width = width
    ws.row_dimensions[1].height = 12

    def banner(row, text, bg, color, size, height):
        ws.merge_cells(start_row=row, start_column=2, end_row=row, end_column=7)
        _cell(ws, row, 2, text, bg, color, size, True)
        ws.row_dimensions[row].height = height

    stamp = datetime.now(timezone.utc).strftime("%d %b %Y   %H:%M UTC")
    banner(2, "HYPER AGENT     /     TRACKER SNAPSHOT     /     " + stamp, NAVY, "C4D7FF", 10, 27)
    banner(3, "Application overview", NAVY, "FFFFFF", 22, 46)
    counts = Counter(j.get("status") or "New" for j in jobs)
    modes = Counter(j.get("mode") or "Unknown" for j in jobs)
    cards = [(2, 2, "Roles tracked", len(jobs), BLUE, PALE),
             (3, 4, "Submitted", counts["Submitted"], FOREST, MINT),
             (6, 7, "Needs my action", counts["Needs my action"], RUST, AMBER)]
    for start, end, label, n, color, bg in cards:
        for row, val, size in [(5, label, 11), (6, n, 24)]:
            if start < end:
                ws.merge_cells(start_row=row, start_column=start, end_row=row, end_column=end)
            _cell(ws, row, start, val, bg, color, size, True)
            ws.row_dimensions[row].height = 26 if row == 5 else 41

    for col, label in [(2, "Current status"), (3, "Roles"), (4, "Share"), (6, "Work model"), (7, "Roles")]:
        _cell(ws, 8, col, label, BLUE, "FFFFFF", bold=True)
    ws.row_dimensions[8].height = 26
    for row, status in enumerate(STATUSES, 9):
        bg = "F4F7FC" if row % 2 else "FFFFFF"
        _cell(ws, row, 2, status, bg)
        _cell(ws, row, 3, counts[status], bg, bold=True)
        _cell(ws, row, 4, counts[status] / max(1, len(jobs)), bg).number_format = "0.0%"
        ws.row_dimensions[row].height = 23
    for row, mode in enumerate(["Remote", "Hybrid", "On-site", "Unknown"], 9):
        bg = "F4F7FC" if row % 2 else "FFFFFF"
        _cell(ws, row, 6, mode, bg)
        _cell(ws, row, 7, modes[mode], bg, bold=True)
    banner(20, "Reading the totals", PALE, BLUE, 11, 25)
    banner(21, "Counts reflect each role’s current status at export. Later edits do not refresh this page.", "FFFFFF", INK, 10, 23)
    banner(22, "Submitted excludes Already applied and Unconfirmed. See Applications for evidence.", "FFFFFF", INK, 10, 23)
    banner(23, "Use the record ID to find a role’s past changes in History.", "FFFFFF", INK, 10, 23)
    ws.print_area = "A1:G24"
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = ws.page_setup.fitToHeight = 1


def _table(ws, columns, rows):
    ws.sheet_view.showGridLines = False
    ws.sheet_view.zoomScale = 85
    ws.freeze_panes = "C2"
    ws.print_title_rows = "1:1"
    ws.sheet_properties.tabColor = "169A7D" if ws.title == "Applications" else "889DC3"
    for col, (_, heading, width) in enumerate(columns, start=1):
        ws.column_dimensions[get_column_letter(col)].width = width
        _cell(ws, 1, col, heading, NAVY, "FFFFFF", bold=True)
    ws.row_dimensions[1].height = 30
    for i, entry in enumerate(rows, start=2):
        for col, (k, _, _) in enumerate(columns, start=1):
            v = entry.get(k)
            bg, color = ("F4F7FC" if i % 2 else "FFFFFF"), INK
            if k == "where":
                v = " ".join(filter(None, [entry.get("location"), entry.get("mode")]))
            if k == "description":
                v = (v or "")[:32767]
            if k == "continued":
                v = (entry.get("description") or "")[32767:]
            if k == "status":
                if v in ("Submitted", "Offer", "Interview"):
                    bg, color = MINT, FOREST
                elif v in ("Needs my action", "Unconfirmed"):
                    bg, color = AMBER, RUST
                else:
                    bg, color = PALE, BLUE
            _cell(ws, i, col, v, bg, color, bold=k in ("company", "status"), wrap=True, link=k == "url")
        ws.row_dimensions[i].height = 52
    ws.auto_filter.ref = ws.dimensions


def write_tracker(jobs: list[dict], events: list[dict]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    _summary(ws, jobs)
    _table(wb.create_sheet("Applications"), COLUMNS, jobs)
    lookup = {j["id"]: j for j in jobs if j.get("id") is not None}
    history = ({**e, "company": job.get("company"), "title": job.get("title")}
               for e in events for job in [lookup.get(e.get("job_id"), {})])
    _table(wb.create_sheet("History"), HISTORY, history)
    output = io.BytesIO()
    wb.save(output)
    return output.getvalue()
