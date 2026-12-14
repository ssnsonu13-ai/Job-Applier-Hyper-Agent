"""Synthetic private tracker fixtures only. No host paths or external services."""
import csv
import io
import unittest
import zipfile
from unittest.mock import patch

from openpyxl import Workbook, load_workbook

from tracker import COLUMNS, key, read_tracker, write_tracker


def as_csv(rows):
    f = io.StringIO()
    writer = csv.writer(f)
    writer.writerows(rows)
    return f.getvalue().encode("utf-8-sig")


def as_xlsx(rows, title="Applications"):
    wb = Workbook()
    wb.active.title = "Summary"
    wb.active["B2"] = "=COUNTIF(Applications!$I:$I,A2)"
    ws = wb.create_sheet(title)
    for row in rows:
        ws.append(row)
    data = io.BytesIO()
    wb.save(data)
    return data.getvalue()


HEADERS = [label for _, label, _ in COLUMNS[:14]]
BASE = ["Example", "Director, Enterprise", "0005", "Sales", "3d", "Bengaluru Hybrid",
        "Undisclosed", "Careers", "https://company.example/5", "resume.docx", "B2B",
        "Submitted", "2026-12-13 09:45 IST", "Received confirmation A"]


class TrackerTest(unittest.TestCase):
    def test_csv_and_sheets_xlsx(self):
        jobs = read_tracker(as_csv([HEADERS, BASE]), "seed.CSV")
        self.assertEqual(jobs, read_tracker(as_xlsx([HEADERS, BASE], "Untitled"), "sheet.xlsx"))
        job = jobs[0]
        self.assertEqual((job["company"], job["req"], job["title"]), ("Example", "0005", "Director, Enterprise"))
        self.assertEqual((job["location"], job["mode"]), ("Bengaluru", "Hybrid"))
        self.assertEqual(job["status"], "Submitted")
        self.assertEqual(job["evidence"], "Received confirmation A")
        self.assertEqual(job["run_time"], BASE[12])

    def test_legacy_xlsx(self):
        headings = ["Portal", "Company", "Role", "Location", "Work model", "Posted", "Link",
                    "Job ID", "Status", "Date and time", "Documents", "Evidence or reason", "Next step"]
        row = ["Job board", "Example", "Partner", "India", "Remote", "Yesterday", "https://example.org/",
               113, "Approved, not yet submitted", "", "draft.pdf", "Needs an answer", "Revisit"]
        job = read_tracker(as_xlsx([headings, row]), "legacy.xlsx")[0]
        self.assertEqual(job["status"], "Needs my action")
        self.assertEqual(job["req"], "113")
        self.assertEqual(job["mode"], "Remote")
        self.assertEqual(job["evidence"], "Needs an answer")
        self.assertIn("Revisit", job["notes"])
        self.assertIn("Approved, not yet submitted", job["notes"])

    def test_ledger_preserves_records_without_fabricating_title(self):
        headers = ["Employer", "Title", "Source", "Latest status"]
        rows = [["Example sales", "", "History (ledger A13)", "Submitted (earlier)"],
                ["On every form: instructions", "", "History (Sent)", "Submitted (earlier)"]]
        jobs = read_tracker(as_csv([headers] + rows), "seed.csv")
        self.assertEqual(len(jobs), 1)
        self.assertEqual((jobs[0]["company"], jobs[0]["title"]), ("Example sales", "Title not recorded"))
        self.assertEqual(jobs[0]["status"], "Already applied")
        self.assertIn("Submitted (earlier)", jobs[0]["notes"])

    def test_unknown_or_unsupported_status_does_not_inflate_submissions(self):
        rows = [["Company", "Role", "Status", "Work location and mode"],
                ["A", "B", "Submitted", "India R"], ["C", "D", "Already applied", "Delhi O"],
                ["E", "F", "Result pending", "Mumbai H"], ["G", "H", "Skipped", "City Not stated"]]
        jobs = read_tracker(as_csv(rows), "sheet.csv")
        self.assertEqual([j["status"] for j in jobs], ["Unconfirmed", "Already applied", "Unconfirmed", "Skipped"])
        self.assertEqual([j["mode"] for j in jobs], ["Remote", "On-site", "Hybrid", "Unknown"])
        self.assertEqual([j["location"] for j in jobs], ["India", "Delhi", "Mumbai", "City"])

    def test_keys_are_stable_across_source_and_url(self):
        first = {"company": " Example  Co", "req": "IX-4", "title": "Sales", "location": "Bengaluru"}
        other = dict(first, company="example co", title="Sales head", req="ix-4", url="https://example.com/")
        self.assertEqual(key(first), key(other))
        self.assertNotEqual(key(first), key(dict(other, req="IX-5")))
        self.assertEqual(key(dict(first, req="")), key(dict(first, req="N/A", location=" Bangalore ")))
        self.assertNotEqual(key(dict(first, req="")), key(dict(first, req="", location="Mumbai")))

    def test_excel_export_roundtrip_and_history(self):
        jobs = read_tracker(as_csv([HEADERS, BASE]), "jobs.csv")
        jobs[0].update(id=23, score=91, gate="Pass", pay_min=85, pay_max=90,
                       description=("word " * 7999) + "end", notes="Saved\nin app")
        event = {"job_id": 23, "at": "2026-12-14T01:03:00Z", "kind": "Edit", "detail": "=1+1"}
        data = write_tracker(jobs, [event])
        wb = load_workbook(io.BytesIO(data))
        self.assertEqual(wb.sheetnames, ["Summary", "Applications", "History"])
        self.assertEqual(wb["Summary"]["C6"].value, 1)
        self.assertEqual(wb["History"]["C2"].value, "Example")
        self.assertEqual(wb["History"]["F2"].data_type, "s")
        self.assertEqual(wb["Applications"]["I2"].hyperlink.target, BASE[8])
        self.assertEqual([c.value for c in wb["Applications"][1][:14]], HEADERS)
        jobs[0].pop("id")
        self.assertEqual(read_tracker(data, "tracker.xlsx"), jobs)
        self.assertEqual(read_tracker(write_tracker([], []), "empty.xlsx"), [])

    def test_formula_text_and_link_safety(self):
        dangerous = ["javascript:alert(0)", "file:///tmp/app", "https://a.example@b.example",
                     "https://a.example/\r\nx", "mailto:me@example.org?body=secret"]
        data = as_csv([["Company", "Role", "URL"]] + [["=1+1", "+x", url] for url in dangerous])
        jobs = read_tracker(data, "jobs.csv")
        self.assertTrue(all(not j["url"] for j in jobs))
        wb = load_workbook(io.BytesIO(write_tracker(jobs, [])))
        self.assertEqual(wb["Applications"]["A2"].value, "=1+1")
        self.assertIsNone(wb["Applications"]["I2"].hyperlink)
        self.assertFalse(any(c.data_type == "f" for ws in wb for row in ws for c in row))
        with self.assertRaises(ValueError):
            read_tracker(as_xlsx([HEADERS, ["=1+1", "Title"]]), "unsafe.xlsx")

    def test_bad_inputs(self):
        for data, filename in [(b"", "a.csv"), (b"broken", "x.xlsx"), (b"X,Y\nA,B", "a.csv"),
                               (b"Company,Title\nA,B", "a.xls"), (b"Company,Role\n,X", "a.csv"),
                               (b"Company,Role,Score\nA,B,nan", "a.csv"),
                               (b"Company,Role,Score\nA,B,101", "a.csv"),
                               (b"Company,Role,Title\nA,B,C", "a.csv")]:
            with self.subTest(name=filename, length=len(data)), self.assertRaises(ValueError):
                read_tracker(data, filename)

    def test_limits_and_xml_checks(self):
        with patch("tracker.MAX_INPUT", 5), self.assertRaises(ValueError):
            read_tracker(as_csv([HEADERS]), "x.csv")
        with patch("tracker.MAX_ROWS", 1), self.assertRaises(ValueError):
            read_tracker(as_csv([HEADERS, BASE, BASE]), "x.csv")
        with patch("tracker.MAX_UNPACKED", 10), self.assertRaises(ValueError):
            read_tracker(as_xlsx([HEADERS, BASE]), "x.xlsx")
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as archive:
            archive.writestr("metadata.xml", "<!DOCTYPE unsupported>")
        with self.assertRaisesRegex(ValueError, "Unsupported workbook XML"):
            read_tracker(data.getvalue(), "x.xlsx")
