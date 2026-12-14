"""Read-only public job board adapters and reproducible commercial role filters.

Field references
https://docs.greenhouse.io/job-board.html
https://github.com/lever/postings-api
https://developers.ashbyhq.com/docs/public-job-posting-api
"""
import html
import json
import math
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import urlsplit

import httpx

DEFAULT_PREFS = {
    "cities": ["Bengaluru"],
    "modes": ["Hybrid", "Remote"],
    "min_lpa": 80,
    "hours": 24,
    "roles": ["Sales", "Business Development", "Partnerships", "Alliances", "Channels",
              "Client Partner", "Account Director", "Commercial", "Growth", "Marketing",
              "Chief Business Officer", "CBO", "CEO", "GCC", "Partner Management"],
}
EXAMPLE_BOARDS = [
    {"provider": "Greenhouse", "slug": "mixpanel", "company": "Mixpanel"},
    {"provider": "Ashby", "slug": "kong", "company": "Kong"},
    {"provider": "Lever", "slug": "apryse", "company": "Apryse"},
]
MAX_BOARDS = 10
MAX_JOBS = 50
_MAX_PAYLOAD = 12 * 1024 * 1024
_SLUG = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}")
_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")
_SENIOR = re.compile(
    r"\b(director|head|vice president|[aes]?vp|chief|cbo|cro|ceo|cmo|client partner|"
    r"country manager|regional lead|sales leader|alliances? lead|partnerships? lead)\b")
_JUNIOR = re.compile(
    r"\b(intern(ship)?|junior|jr|trainee|graduate|assistant|coordinator|entry level|"
    r"associate director|associate vice president|avp|assistant to|chief of staff)\b")
_INELIGIBLE_REMOTE = re.compile(
    r"\b(us|usa|united states|america|americas|canada|uk|united kingdom|london|emea|"
    r"europe|australia|germany|france|dubai|singapore|uae|brazil|japan|china|"
    r"mexico|spain|ireland|latam|netherlands|israel|italy|south africa|new york|"
    r"san francisco|austin|seattle|boston|toronto|sydney)\b")
_NONLOCAL = re.compile(r"\b(mumbai|delhi|noida|gurugram|gurgaon|pune|hyderabad|chennai|"
                       r"kolkata|jaipur|ahmedabad|kochi|bhubaneswar|indore)\b")


def _words(text):
    cleaned = re.sub(r"[^\w]+|_", " ", str(text or "").casefold()).strip()
    return re.sub(r"\bbangalore\b", "bengaluru", cleaned)


def _contains(phrase, string):
    return bool(phrase and " " + phrase + " " in " " + string + " ")


def _time(value):
    try:
        result = datetime.fromisoformat(str(value))
        return result if result.tzinfo is not None else None
    except (ValueError, OverflowError):
        return None


def _matches(title, roles):
    if _JUNIOR.search(title) or not _SENIOR.search(title):
        return False
    for role in roles:
        word = _words(role)
        if _contains(word, title) or (
            word in ("partnerships", "channels", "alliances") and _contains(word[:-1], title)
        ):
            return True
    return False


def _number(v):
    return type(v) in (float, int) and 0 <= v <= 10_000_000 and math.isfinite(v)


def assess(job: dict, prefs: dict) -> dict:
    """Apply hard exclusions first. Ambiguous evidence always requires review."""
    p = {**DEFAULT_PREFS, **prefs}
    skip, review = [], []
    title, location = _words(job.get("title")), _words(job.get("location"))
    mode = _words(job.get("mode"))
    local = any(_contains(_words(city), location) for city in p["cities"])
    india = _contains("india", location) or local
    if not _matches(title, p["roles"]):
        skip.append("Outside the target senior roles")
    if mode not in ("hybrid", "remote", "on site"):
        review.append("Work arrangement not confirmed")
    elif mode not in {_words(m) for m in p["modes"]}:
        skip.append("Work arrangement excluded")
    if mode == "remote" or (mode in ("", "unknown") and "remote" in location.split()):
        if not india and _INELIGIBLE_REMOTE.search(location):
            skip.append("Remote location outside India")
        elif not local and (not india or _NONLOCAL.search(location) or _INELIGIBLE_REMOTE.search(location)):
            review.append("Check that remote work from your city is allowed")
    elif not local:
        if _INELIGIBLE_REMOTE.search(location) or _NONLOCAL.search(location) or (
            mode in ("hybrid", "on site") and location not in
            ("", "india", "multiple", "multiple locations", "unknown", "not stated", "karnataka")
        ):
            skip.append("Location outside target cities")
        else:
            review.append("City not confirmed")

    now = datetime.now(timezone.utc)
    posted = _time(job.get("posted"))
    if not posted or posted > now:
        review.append("Original posting time not confirmed")
    elif (now - posted).total_seconds() > float(p["hours"]) * 3600:
        skip.append("Outside posting window")
    deadline = _time(job.get("deadline"))
    if job.get("open") is False or (deadline is not None and deadline <= now):
        skip.append("Posting closed")
    low, high, floor = job.get("pay_min"), job.get("pay_max"), float(p["min_lpa"])
    if _number(low) and _number(high) and low > high:
        review.append("Check inconsistent compensation range")
    elif _number(high) and high < floor:
        skip.append("Maximum annual CTC below target")
    elif not _number(low) or low < floor:
        review.append("Confirm annual CTC meets your minimum")
    if not str(job.get("description") or "").strip():
        review.append("Job description missing")
    if not str(job.get("url") or "").startswith("https://"):
        review.append("Confirm the employer link")
    if _contains("ceo", title) or _contains("chief executive officer", title):
        review.append("Verify company size and operating scope")
    return {"gate": "Skip" if skip else "Review" if review else "Pass",
            "reasons": skip + review}


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def _clean(raw, length=200, markup=False):
    if not isinstance(raw, str):
        return ""
    raw = raw[:length * 4]
    if markup:
        parser = _Text()
        parser.feed(html.unescape(raw))
        parser.close()
        raw = " ".join(parser.parts)
    return " ".join(raw.split())[:length]


def _family(title):
    for pattern, category in (
        ("gcc", "GCC"),
        ("marketing", "Marketing"),
        ("client partner|account director", "Account management"),
        ("partner|alliance|channel", "Partnerships"),
        ("chief|ceo|cro|cbo|commercial", "Commercial leadership"),
    ):
        if re.search(pattern, title.casefold()):
            return category
    return "Sales or Business Development"


def _mode(value, location, title):
    raw = _words(value)
    options = {"onsite": "On-site", "on site": "On-site", "hybrid": "Hybrid", "remote": "Remote"}
    if raw in options:
        return options[raw]
    area = _words(location + " " + title)
    hits = {mode for key, mode in options.items() if _contains(key, area)}
    return hits.pop() if len(hits) == 1 else "Unknown"


def _posting(provider, slug, company, row):
    """Only emit provider-hosted HTTPS URLs. Never fetch links from provider data."""
    ident = str(row.get("id") or "")
    posted, deadline, pay = "", "", ""
    if provider == "Greenhouse":
        if row.get("internal_job_id", True) is None:  # prospect post, not a live vacancy
            return None
        title = _clean(row.get("title"))
        location = _clean((row.get("location") or {}).get("name"))
        description = _clean(row.get("content"), 18_000, True)
        url = f"https://job-boards.greenhouse.io/{slug}/jobs/{ident}"
        posted = _clean(row.get("first_published"))
        deadline = _clean(row.get("application_deadline"))
    elif provider == "Ashby":
        if row.get("isListed") is False or row.get("employmentType") == "Intern":
            return None
        # The posting URL contains the stable identifier even if no id field is sent.
        source = urlsplit(row.get("jobUrl") or "")
        if source.hostname != "jobs.ashbyhq.com" or source.scheme != "https":
            return None
        path = source.path.strip("/").split("/")
        if len(path) != 2 or path[0].casefold() != slug.casefold():
            return None
        ident = path[1]
        locations = [row.get("location")] + [
            entry.get("location") for entry in (row.get("secondaryLocations") or [])[:20]
        ]
        location = _clean(" / ".join(_clean(loc) for loc in locations if loc), 500)
        title = _clean(row.get("title"))
        description = _clean(row.get("descriptionPlain"), 18_000) or _clean(
            row.get("descriptionHtml"), 18_000, True)
        url = f"https://jobs.ashbyhq.com/{path[0]}/{ident}"
        pay = _clean((row.get("compensation") or {}).get("compensationTierSummary"))
        # publishedAt is the LAST publication date. It can only rule an old job out.
    else:
        title = _clean(row.get("text"))
        cats = row.get("categories") or {}
        locations = cats.get("allLocations") or []
        location = _clean(" / ".join(dict.fromkeys(
            _clean(v) for v in [cats.get("location"), *locations[:20]] if v)), 500)
        if not location and row.get("country") == "IN":
            location = "India"
        description = _clean(row.get("descriptionPlain"), 18_000) or _clean(
            row.get("description"), 18_000, True)
        details = [_clean(x.get("text")) + " " + _clean(x.get("content"), 5000, True)
                   for x in (row.get("lists") or [])[:15]]
        description = _clean(" ".join([description, *details, _clean(
            row.get("additionalPlain"), 2000)]), 18_000)
        url = f"https://jobs.lever.co/{slug}/{ident}"
        pay = _clean(row.get("salaryDescriptionPlain"))
        salary = row.get("salaryRange") or {}
        if not pay and _number(salary.get("min")) and _number(salary.get("max")):
            pay = (f"{_clean(salary.get('currency'))} {salary['min']:,}–{salary['max']:,} "
                   f"{_clean(salary.get('interval'))} (salary)").strip()
        # Lever createdAt isn't documented as the date of first publication.
    if not title or not _ID.fullmatch(ident):
        return None
    # Salary or OTE cannot be equated to total CTC. Only populate numeric CTC
    # after owner verification. Never infer it from an unstructured description.
    return dict(company=company, title=title, req=ident, location=location,
                mode=_mode(row.get("workplaceType"), location, title),
                posted=posted if _time(posted) else "", deadline=deadline,
                pay=pay or "Undisclosed", pay_min=None, pay_max=None,
                source=provider, url=url, description=description, family=_family(title))


def _fetch(client, url, until):
    payload = bytearray()
    if time.monotonic() >= until:
        raise TimeoutError
    with client.stream("GET", url, timeout=min(8, max(0.2, until - time.monotonic()))) as response:
        response.raise_for_status()
        for chunk in response.iter_bytes(64 * 1024):
            if time.monotonic() >= until:
                raise TimeoutError
            if len(payload) + len(chunk) > _MAX_PAYLOAD:
                raise ValueError("oversized feed")
            payload.extend(chunk)
    return json.loads(payload)


_FEEDS = {
    "Greenhouse": "https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true",
    "Lever": "https://api.lever.co/v0/postings/{}?mode=json",
    "Ashby": "https://api.ashbyhq.com/posting-api/job-board/{}?includeCompensation=true",
}


def _board(board, prefs):
    provider, slug, company = (_clean(board.get(k)) for k in ("provider", "slug", "company"))
    report = dict(company=company, provider=provider, fetched=0, matched=0, error=None)
    found = []
    if provider not in _FEEDS or not _SLUG.fullmatch(slug) or not company:
        report["error"] = "Check provider, company and board slug."
        return found, report
    until = time.monotonic() + 15
    seen = set()
    details_left = 3
    try:
        with httpx.Client(follow_redirects=False, headers={"Accept": "application/json"}) as client:
            base = _FEEDS[provider].format(slug)
            # Greenhouse and Ashby return an entire board. Lever supports pagination.
            for page in range(3 if provider == "Lever" else 1):
                suffix = f"&limit=100&skip={page * 100}" if provider == "Lever" else ""
                data = _fetch(client, base + suffix, until)
                rows = data if provider == "Lever" else data.get("jobs")
                if not isinstance(rows, list):
                    raise ValueError("missing job list")
                report["fetched"] += len(rows)
                for row in rows:
                    try:
                        if not _matches(_words(row.get("title") or row.get("text")), prefs["roles"]):
                            continue
                        if provider == "Ashby":
                            last = _time(row.get("publishedAt"))
                            if last and (datetime.now(timezone.utc) - last).total_seconds() > float(prefs["hours"]) * 3600:
                                continue
                        job = _posting(provider, slug, company, row)
                        if not job or job["req"] in seen:
                            continue
                        result = assess(job, prefs)
                    except (AttributeError, TypeError, ValueError, OverflowError):
                        report["error"] = "Partial results. One or more records were unreadable."
                        continue
                    if result["gate"] == "Skip":
                        continue
                    seen.add(job["req"])
                    # Greenhouse list records may omit first_published. Only enrich
                    # plausible matches. Stop on any failed detail lookup, and
                    # keep the original record in review rather than guessing.
                    if provider == "Greenhouse" and not job["posted"] and details_left:
                        details_left -= 1
                        try:
                            url = base.split("?")[0] + "/" + job["req"]
                            details = _fetch(client, url, until)
                            if isinstance(details, dict) and str(details.get("id")) == job["req"]:
                                stamp = _clean(details.get("first_published"))
                                job["posted"] = stamp if _time(stamp) else ""
                                job["deadline"] = _clean(details.get("application_deadline")) or job["deadline"]
                                result = assess(job, prefs)
                                if result["gate"] == "Skip":
                                    continue
                        except (httpx.HTTPError, TimeoutError, ValueError, RecursionError, OverflowError):
                            details_left = 0
                            report["error"] = "Partial results. Could not check some original posting dates."
                    found.append({**job, **result,
                                  "status": "New" if result["gate"] == "Pass" else "Needs my action",
                                  "reason": ". ".join(result["reasons"]) or "Meets screening criteria"})
                if len(rows) < 100:
                    break
                if provider == "Lever" and page == 2:
                    report["error"] = "Partial results. Lever scan limit is 300 posts."
    except httpx.HTTPStatusError as error:
        report["error"] = f"Board returned HTTP {error.response.status_code}. Check the slug or try later."
    except (TimeoutError, httpx.TimeoutException):
        report["error"] = "Board timed out. Try again later."
    except httpx.HTTPError:
        report["error"] = "Could not reach the job board."
    except (AttributeError, TypeError, ValueError, RecursionError, OverflowError):
        report["error"] = "Invalid or oversized board response."
    report["matched"] = len(found)
    return found, report


def scan(boards: list[dict], prefs: dict) -> dict:
    """Fetch configured public boards, retaining partial results when a source fails."""
    if len(boards) > MAX_BOARDS:
        raise ValueError(f"Choose up to {MAX_BOARDS} boards.")
    settings = {**DEFAULT_PREFS, **prefs}
    targets = {(b.get("provider"), b.get("slug")): b for b in boards}
    jobs, reports = [], []
    with ThreadPoolExecutor(max_workers=5) as pool:
        for matches, report in pool.map(lambda b: _board(b, settings), targets.values()):
            reports.append(report)
            jobs.extend(matches)
    oldest = datetime.min.replace(tzinfo=timezone.utc)
    jobs.sort(key=lambda job: (job["gate"] == "Pass", _time(job["posted"]) or oldest), reverse=True)
    return {"jobs": jobs[:MAX_JOBS], "reports": reports}
