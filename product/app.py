"""Private, single-owner application tracker. Run with serve.py or Compose."""
import asyncio
import hmac
import io
import json
import os
import re
import secrets
import sqlite3
import threading
import time
import zipfile
import xml.etree.ElementTree as ET
from collections import defaultdict, deque
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from starlette.concurrency import run_in_threadpool

import discovery
import materials
import tracker

ROOT = Path(__file__).resolve().parent
DB = Path(os.getenv("HYPER_DATA", ROOT / "var")) / "agent.sqlite3"
SEED = ROOT.parent / "data" / "application_history_seed.csv"
MASTER = ROOT.parent / "resumes" / "Resume-Suman Nanda.docx"
IST = timezone(timedelta(hours=5, minutes=30))
STATUSES = ["New", "Saved", "Needs my action", "Unconfirmed", "Submitted",
            "Already applied", "Interview", "Offer", "Rejected", "Skipped"]
DEFAULTS = {**discovery.DEFAULT_PREFS, "boards": discovery.EXAMPLE_BOARDS,
            "scheduled": False, "times": ["09:46", "13:46", "17:46", "21:46"]}
PROFILE = dict(name="", headline="", contact="", resume="")
LOCK = threading.Lock()
LOGIN_LOCK = threading.Lock()
FAILED = defaultdict(deque)
SESSION = {}
MAXIMUM = 6 * 1024 * 1024


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


@contextmanager
def connect(write=False):
    con = sqlite3.connect(DB, timeout=12)
    con.row_factory = sqlite3.Row
    try:
        with con:
            con.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield con
    finally:
        con.close()


def init_db():
    DB.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with connect(True) as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS jobs(
          id INTEGER PRIMARY KEY, identity TEXT NOT NULL UNIQUE,
          payload TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS config(name TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, job_id INTEGER,
          at TEXT, kind TEXT, detail TEXT);
        CREATE TABLE IF NOT EXISTS packs(job_id INTEGER PRIMARY KEY, content TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY, slot TEXT UNIQUE,
          at TEXT, kind TEXT, outcome TEXT);
        """)
        con.execute("UPDATE runs SET outcome=? WHERE outcome IS NULL",
                    (json.dumps({"error": "Interrupted by restart", "reports": [], "added": 0}),))


def config(con, name):
    row = con.execute("SELECT value FROM config WHERE name=?", (name,)).fetchone()
    return json.loads(row[0]) if row else (DEFAULTS if name == "prefs" else PROFILE)


def put_config(con, name, value):
    con.execute("INSERT OR REPLACE INTO config VALUES (?,?)", (name, json.dumps(value)))


def event(con, jid, kind, detail):
    con.execute("INSERT INTO events(job_id,at,kind,detail) VALUES(?,?,?,?)",
                (jid, timestamp(), kind, detail))


def safe_url(url):
    if not url:
        return ""
    try:
        u = urlparse(url)
        if u.scheme == "https" and u.hostname and not u.username and not re.search(r'[\x00-\x20\\]', url):
            return url
        if re.fullmatch(r"mailto:[\w.+-]+@[\w.-]+\.[a-zA-Z]+", url):
            return url
    except ValueError:
        pass
    return ""


def unpack(row):
    if not row:
        raise HTTPException(404, "Role not found.")
    return dict(json.loads(row["payload"]), id=row["id"],
                version=row["version"], updated_at=row["updated_at"])


def job_at(con, jid):
    return unpack(con.execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone())


def check_version(job, version):
    if job["version"] != version:
        raise HTTPException(409, "This role changed on another device. Reload and try again.")


def add_rows(con, records, origin):
    added = 0
    batch_time = timestamp()
    first = None
    for r in records:
        job = {**r, "url": safe_url(r.get("url", "")), "origin": origin}
        ident = tracker.key(job)
        if con.execute("SELECT 1 FROM jobs WHERE identity=?", (ident,)).fetchone():
            continue
        cur = con.execute("INSERT INTO jobs(identity,payload,updated_at) VALUES(?,?,?)",
                          (ident, json.dumps(job), batch_time))
        first = first or cur.lastrowid
        added += 1
        event(con, cur.lastrowid, origin, job["status"])
    return {"added": added, "duplicates": len(records)-added, "first": first}


def scan_now(slot=None):
    if not LOCK.acquire(False):
        raise HTTPException(409, "A scan is already running.")
    try:
        with connect(True) as c:
            prefs = config(c, "prefs")
            if slot and not prefs["scheduled"]:
                return
            try:
                run = c.execute("INSERT INTO runs(slot,at,kind) VALUES(?,?,?)",
                                (slot, timestamp(), "Scheduled" if slot else "Manual")).lastrowid
            except sqlite3.IntegrityError:
                return
        try:
            scanned = discovery.scan(prefs["boards"], prefs)
            with connect(True) as c:
                outcome = add_rows(c, scanned["jobs"], "Scan")
                outcome.update(reports=scanned["reports"])
                c.execute("UPDATE runs SET outcome=? WHERE id=?", (json.dumps(outcome), run))
        except Exception:
            outcome = {"error": "Scan failed. Check board settings and connectivity.",
                       "reports": [], "added": 0}
            with connect(True) as c:
                c.execute("UPDATE runs SET outcome=? WHERE id=?", (json.dumps(outcome), run))
        return outcome
    finally:
        LOCK.release()


def tick():
    now = datetime.now(IST)
    with connect() as con:
        prefs = config(con, "prefs")
    if prefs["scheduled"] and now.strftime("%H:%M") in prefs["times"]:
        try:
            scan_now(now.strftime("%Y-%m-%d %H:%M"))
        except HTTPException:
            pass


async def scheduler():
    while True:
        try:
            await asyncio.to_thread(tick)
        except sqlite3.Error:
            import logging
            logging.exception("Scheduler database unavailable")
        await asyncio.sleep(15)


@asynccontextmanager
async def lifespan(_):
    if not 14 <= len(os.getenv("HYPER_PASSWORD", "")) <= 512:
        raise RuntimeError("Set a unique HYPER_PASSWORD of at least 14 characters or use serve.py.")
    init_db()
    task = asyncio.create_task(scheduler())
    try:
        yield
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.exception_handler(RequestValidationError)
async def invalid(_, exc):
    fields = list(dict.fromkeys(str(e["loc"][-1]) for e in exc.errors()))[:5]
    return JSONResponse({"detail": "Please check " + ", ".join(fields) + "."}, 422)


@app.middleware("http")
async def protect(req, call_next):
    path = req.url.path
    if path.startswith("/api/"):
        secure = req.url.scheme == "https"
        if not secure and req.url.hostname not in ("localhost", "127.0.0.1", "::1", "testserver"):
            return JSONResponse({"detail": "Use HTTPS for remote access."}, 403)
        if req.method not in {"HEAD", "GET"} and (
            req.headers.get("x-hyper-agent") != "1" or
            req.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none")
        ):
            return JSONResponse({"detail": "Use the app to make changes."}, 403)
        if path != "/api/login" and SESSION.get(req.cookies.get("hyper"), 0) <= time.time():
            return JSONResponse({"detail": "Sign in to your workspace."}, 401)
        if req.method in {"POST", "PUT", "PATCH"}:
            size = req.headers.get("content-length", "")
            if not size.isdigit() or int(size) > MAXIMUM:
                return JSONResponse({"detail": "Provide a file up to 6 MB."}, 413)
    res = await call_next(req)
    res.headers.update({
        "Cache-Control": "no-store" if path.startswith("/api/") else "no-cache",
        "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
        "Referrer-Policy": "no-referrer",
        "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
    })
    return res


class Form(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True,
                              str_max_length=40000, allow_inf_nan=False)


class Login(BaseModel):
    password: str = Field(max_length=512)


@app.post("/api/login")
def login(data: Login, req: Request, response: Response):
    ip = req.client.host if req.client else "local"
    now = time.time()
    with LOGIN_LOCK:
        attempts = FAILED[ip]
        while attempts and attempts[0] < now-300:
            attempts.popleft()
        if len(attempts) >= 8:
            raise HTTPException(429, "Too many attempts. Wait five minutes and try again.")
        if not hmac.compare_digest(data.password.encode(), os.environ["HYPER_PASSWORD"].encode()):
            attempts.append(now)
            raise HTTPException(401, "Incorrect workspace password.")
        attempts.clear()
        for k in list(SESSION):
            if SESSION.get(k, 0) <= now:
                SESSION.pop(k, None)
        token = secrets.token_urlsafe(40)
        SESSION[token] = now + 43200
    response.set_cookie("hyper", token, max_age=43200, httponly=True,
                        secure=req.url.scheme == "https", samesite="strict")
    return {"ok": True}


@app.post("/api/logout")
def logout(req: Request, response: Response):
    SESSION.pop(req.cookies.get("hyper"), None)
    response.delete_cookie("hyper")
    return {"ok": True}


def ai_ready():
    return bool(os.getenv("OPENAI_API_KEY") and os.getenv("OPENAI_MODEL"))


@app.get("/api/state")
def state():
    with connect() as c:
        jobs = []
        for row in c.execute("SELECT * FROM jobs ORDER BY updated_at DESC,id DESC"):
            j = unpack(row)
            for field in ("description", "evidence", "notes", "reason"):
                j.pop(field, None)
            jobs.append(j)
        # Inside a single import, surface the newest known tracker date first.
        jobs.sort(key=lambda j: (j["updated_at"], j.get("run_time") or "", -j["id"]), reverse=True)
        runs = [dict(id=r["id"], at=r["at"], kind=r["kind"],
                     outcome=json.loads(r["outcome"] or "null"))
                for r in c.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 50")]
        prof = config(c, "profile")
        return dict(jobs=jobs, prefs=config(c, "prefs"), runs=runs, statuses=STATUSES,
                    seed=SEED.is_file(), master=MASTER.is_file(), ai=ai_ready(), owner=prof["name"],
                    profile_ready=bool(prof["name"] and prof["resume"]))


class Board(Form):
    company: str = Field(min_length=1, max_length=100)
    provider: Literal["Greenhouse", "Lever", "Ashby"]
    slug: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,99}$")


class Preferences(Form):
    roles: list[str] = Field(min_length=1, max_length=40)
    cities: list[str] = Field(min_length=1, max_length=12)
    modes: list[Literal["Remote", "Hybrid", "On-site"]] = Field(min_length=1, max_length=3)
    hours: int = Field(ge=1, le=720)
    min_lpa: float = Field(ge=0, le=5000)
    times: list[str] = Field(max_length=8)
    scheduled: StrictBool
    boards: list[Board] = Field(min_length=1, max_length=10)


@app.put("/api/prefs")
def save_prefs(p: Preferences):
    if (p.scheduled and not p.times or any(not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", t) for t in p.times)
            or any(not s or len(s)>100 for s in p.roles+p.cities)):
        raise HTTPException(422, "Use HH:MM times, a city and at least one role keyword.")
    if len({(b.provider, b.slug.lower()) for b in p.boards}) != len(p.boards):
        raise HTTPException(422, "Remove duplicate employer boards.")
    p.times = sorted(set(p.times))
    with connect(True) as c:
        put_config(c, "prefs", p.model_dump())
    return {"ok": True}


def resume_text(data, filename):
    # Extract plain text from the document body only. Never open document links.
    try:
        if filename.lower().endswith(".docx"):
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if z.getinfo("word/document.xml").file_size > 4 * 1024 * 1024:
                    raise ValueError()
                doc = z.read("word/document.xml").decode("utf-8-sig")
            if "<!DOCTYPE" in doc.upper() or "<!ENTITY" in doc.upper():
                raise ValueError()
            ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
            root = ET.fromstring(doc)
            text = "\n".join("".join(t.text or "" for t in p.iter(ns+"t")).strip()
                             for p in root.iter(ns+"p"))
        elif filename.lower().endswith(".txt"):
            text = data.decode("utf-8-sig")
        else:
            raise ValueError()
        if not 1 <= len(text.strip()) <= 40000 or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", text):
            raise ValueError()
        return {"text": text.strip()}
    except Exception as exc:
        raise HTTPException(422, "Choose a text-readable DOCX or UTF-8 TXT file with up to 40,000 characters.") from exc


@app.post("/api/profile/extract")
async def extract(req: Request, filename: str):
    return await run_in_threadpool(resume_text, await req.body(), filename)


@app.post("/api/profile/master")
def load_master():
    if not MASTER.is_file():
        raise HTTPException(404, "Upload a résumé file instead.")
    return resume_text(MASTER.read_bytes(), MASTER.name)


class Profile(Form):
    name: str = Field(max_length=120)
    headline: str = Field(max_length=200)
    contact: str = Field(max_length=300)
    resume: str


@app.get("/api/profile")
def profile():
    with connect() as c:
        return config(c, "profile")


@app.put("/api/profile")
def save_profile(data: Profile):
    with connect(True) as c:
        if data.model_dump() != config(c, "profile"):
            put_config(c, "profile", data.model_dump())
            c.execute("DELETE FROM packs")
            for row in c.execute("SELECT id,payload FROM jobs WHERE payload LIKE '%\"score\"%'").fetchall():
                job = json.loads(row["payload"])
                job.pop("score", None)
                job.pop("method", None)
                c.execute("UPDATE jobs SET payload=?,version=version+1 WHERE id=?",
                          (json.dumps(job), row["id"]))
    return {"ok": True}


@app.post("/api/scan")
def scan():
    return scan_now()


@app.post("/api/seed")
def seed():
    if not SEED.is_file():
        raise HTTPException(404, "Import your tracker file instead.")
    return ingest(SEED.read_bytes(), SEED.name)


def ingest(data, filename):
    try:
        if filename.casefold().endswith(".json"):
            with connect() as c:
                prefs = config(c, "prefs")
            return ingest_n8n(data, prefs)
        jobs = tracker.read_tracker(data, filename)
    except Exception as e:
        raise HTTPException(422, "Choose a tracker CSV, Applications workbook or real n8n discovery results. Check the file format.") from e
    with connect(True) as c:
        return add_rows(c, jobs, "Import")


@app.post("/api/import")
async def upload(req: Request, filename: str):
    return await run_in_threadpool(ingest, await req.body(), filename)


@app.get("/api/jobs/{jid}")
def detail(jid: int):
    with connect() as c:
        j = job_at(c, jid)
        events = [dict(r) for r in c.execute("SELECT * FROM events WHERE job_id=? ORDER BY id DESC", (jid,))]
        pack = c.execute("SELECT content FROM packs WHERE job_id=?", (jid,)).fetchone()
        return dict(job=j, events=events, pack=json.loads(pack[0]) if pack else None,
                    checks=discovery.assess(j, config(c, "prefs")))


class JobForm(Form):
    company: str = Field(min_length=1, max_length=220)
    title: str = Field(min_length=1, max_length=300)
    req: str = Field(default="", max_length=200)
    mode: Literal["Hybrid", "Remote", "On-site", "Unknown"] = "Unknown"
    location: str = Field(default="", max_length=250)
    source: str = Field(default="Manual", max_length=300)
    posted: str = Field(default="", max_length=200)
    pay_min: float | None = Field(default=None, ge=0, le=100000)
    pay_max: float | None = Field(default=None, ge=0, le=100000)
    url: str = Field(default="", max_length=3000)
    description: str = ""
    version: int = 0


def ingest_n8n(data, prefs):
    """Ingest the starter workflow's output as data. Never execute workflow JSON."""
    items = json.loads(data.decode("utf-8-sig"))
    if isinstance(items, dict):
        items = [items]
    if not isinstance(items, list) or not 1 <= len(items) <= 500:
        raise ValueError()
    records = []
    for item in items:
        record = item.get("json", item)
        src = record["job"]
        if src["source"].lower() != "greenhouse" or not src.get("id"):
            raise ValueError()
        text = src.get("description", "")
        if not isinstance(text, str):
            raise ValueError()
        row = JobForm(company=src["company"], title=src["title"], req=str(src["id"]),
                      mode=(src.get("mode") or "unknown").title(),
                      location=src.get("location") or "", source="Greenhouse",
                      posted=src.get("posted_at") if src.get("posted_verified") is True else "",
                      url=src.get("url") or "", description=discovery._clean(text, length=40000, markup=True))
        j = row.model_dump(exclude={"version"})
        j["url"] = safe_url(j["url"])
        j["open"] = src.get("open") is True
        j.update(discovery.assess(j, prefs))
        # Output alone cannot prove submission or comparable CTC.
        j["status"] = "Skipped" if j["gate"] == "Skip" or not j["open"] else "Needs my action"
        j["reason"] = ". ".join(j["reasons"])
        records.append(j)
    with connect(True) as c:
        return add_rows(c, records, "n8n")


@app.post("/api/jobs")
@app.put("/api/jobs/{jid}")
def save_job(data: JobForm, jid: int | None = None):
    if data.url and not safe_url(data.url):
        raise HTTPException(422, "Use an HTTPS vacancy link or a simple mailto address.")
    if data.pay_min is not None and data.pay_max is not None and data.pay_max < data.pay_min:
        raise HTTPException(422, "Maximum CTC must be at least the minimum.")
    with connect(True) as c:
        previous = job_at(c, jid) if jid is not None else {}
        if previous:
            check_version(previous, data.version)
        j = {**previous, **data.model_dump(exclude={"version"})}
        for k in ["version", "updated_at", "id", "score", "method"]:
            j.pop(k, None)
        if (data.pay_min, data.pay_max) != (previous.get("pay_min"), previous.get("pay_max")):
            j["pay"] = " – ".join(str(v) for v in (data.pay_min, data.pay_max) if v is not None)
            if j["pay"]:
                j["pay"] += " LPA"
        j.update(discovery.assess(j, config(c, "prefs")))
        duplicate = c.execute("SELECT id FROM jobs WHERE identity=? AND id!=?",
                              (tracker.key(j), jid or 0)).fetchone()
        if duplicate:
            raise HTTPException(409, f"Role already tracked as #{duplicate[0]}.")
        if jid is None:
            j["status"] = {"Pass":"New","Review":"Needs my action","Skip":"Skipped"}[j["gate"]]
            j["run_time"] = datetime.now(IST).strftime("%Y-%m-%d %H:%M IST")
            jid = add_rows(c, [j], "Manual")["first"]
        else:
            c.execute("UPDATE jobs SET payload=?,identity=?,version=version+1,updated_at=? WHERE id=?",
                      (json.dumps(j), tracker.key(j), timestamp(), jid))
            c.execute("DELETE FROM packs WHERE job_id=?", (jid,))
            event(c, jid, "Updated", "Job details edited. Previous draft cleared.")
        return {"id":jid}


class Transition(Form):
    version: int
    status: str
    note: str = Field(default="", max_length=4000)


@app.post("/api/jobs/{jid}/status")
def change(jid: int, data: Transition):
    if data.status not in STATUSES:
        raise HTTPException(422, "Choose a supported status.")
    with connect(True) as c:
        j = job_at(c, jid)
        check_version(j, data.version)
        old = j["status"]
        if data.status != old and data.status in ("Submitted", "Already applied", "Interview", "Offer"):
            if data.note.casefold() in ("", "none", "n/a", "-", "pending", "—"):
                raise HTTPException(422, "Record a confirmation or reference first.")
            j["evidence"] = data.note
        if old == data.status and not data.note:
            raise HTTPException(422, "Choose a different status or enter a note.")
        j["status"] = data.status
        j["run_time"] = datetime.now(IST).strftime("%Y-%m-%d %H:%M IST")
        if data.note:
            j["notes"] = "\n".join(filter(None, [j.get("notes"), data.note]))[-30000:]
        for k in ("id", "updated_at", "version"):
            j.pop(k)
        c.execute("UPDATE jobs SET payload=?,updated_at=?,version=version+1 WHERE id=?",
                  (json.dumps(j), timestamp(), jid))
        event(c, jid, "Note" if old == data.status else f"{old} → {data.status}", data.note)
    return {"ok":True}


class Draft(Form):
    use_ai: StrictBool = False
    version: int


@app.post("/api/jobs/{jid}/draft")
def build(jid: int, data: Draft):
    with connect() as c:
        j = job_at(c, jid)
        check_version(j, data.version)
        j.update(discovery.assess(j, config(c, "prefs")))
        prof = config(c, "profile")
    if not prof["name"] or not prof["resume"]:
        raise HTTPException(422, "Save your name and résumé in Profile first.")
    if data.use_ai and not ai_ready():
        raise HTTPException(422, "OpenAI is not configured on this server.")
    try:
        draft = materials.prepare(j, prof, data.use_ai)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    with connect(True) as c:
        check_version(job_at(c, jid), data.version)
        if prof != config(c,"profile"):
            raise HTTPException(409, "Profile changed. Rebuild this draft.")
        c.execute("INSERT OR REPLACE INTO packs VALUES(?,?)", (jid,json.dumps(draft)))
        for k in ("id","updated_at","version"):
            j.pop(k)
        j.update(score=draft["score"],method=draft["method"])
        c.execute("UPDATE jobs SET payload=?,version=version+1,updated_at=? WHERE id=?",
                  (json.dumps(j), timestamp(), jid))
        event(c, jid, "Draft created", draft["method"])
    return {"ok":True}


def attachment(data, filename):
    mime = {"pdf":"application/pdf", "xlsx":"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "docx":"application/vnd.openxmlformats-officedocument.wordprocessingml.document"}
    return Response(data, media_type=mime[filename.split(".")[-1]],
                    headers={"Content-Disposition":f'attachment; filename="{filename}"'})


@app.get("/api/export.xlsx")
def export():
    with connect() as c:
        jobs = [unpack(r) for r in c.execute("SELECT * FROM jobs ORDER BY updated_at DESC,id DESC")]
        events = [dict(e) for e in c.execute("SELECT * FROM events ORDER BY id")]
    return attachment(tracker.write_tracker(jobs, events), "HyperAgent-"+datetime.now(IST).date().isoformat()+".xlsx")


@app.get("/api/jobs/{jid}/{kind}")
def download(jid: int, kind: Literal["resume.docx","resume.pdf","letter.docx","letter.pdf"]):
    with connect() as c:
        j = job_at(c,jid)
        prof = config(c,"profile")
        row = c.execute("SELECT content FROM packs WHERE job_id=?", (jid,)).fetchone()
    if not row:
        raise HTTPException(404, "Prepare this draft first.")
    try:
        content = materials.render(j, prof, json.loads(row[0]),kind)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return attachment(content, f"HyperAgent-{jid}-v{j['version']}-{kind}")


@app.get("/health")
def health():
    return {"ok": True}


app.mount("/", StaticFiles(directory=ROOT/"static", html=True), name="web")
