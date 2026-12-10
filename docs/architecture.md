# Architecture

## Runtime

| Layer | What it is | Notes |
|---|---|---|
| Scheduler | Claude cloud scheduled task `Suman Job Agent` | Cron `CRON_TZ=Asia/Kolkata 46 9,13,17,21 * * *`. Each run starts 14 minutes before 10:00, 14:00, 18:00 and 22:00 to avoid on-the-hour queueing |
| Agent | A fresh Claude session per run | Reads `prompts/01-scheduled-agent-prompt.txt` as its full instruction set. No memory between runs except the tracker and Drive files |
| Approval mode | Automatic | Connector tools set to "ask each time" in claude.ai would still pause a run. Keep Gmail, Drive and Sheets on "always allow" |
| Notifications | Push to the Claude phone app | Email notifications are off |

## Data stores

| Store | Purpose |
|---|---|
| Google Sheet "Suman Job Agent Tracker" (tab "Untitled", columns A to N) | Single record of every job across runs and portals. Used for duplicate checks and the daily count |
| Drive folder "Resumes" | Master résumé (9 Dec 2026), GCC résumé (8 Dec 2026), cover letter template |
| Drive folder "Tailored" | One subfolder per application, "YYYY-MM-DD Employer - Title", holding the tailored résumé and cover letter |
| Older résumés in Drive | Indexed for role-family matching. Facts in the 9 Dec master win |

Tracker columns: Employer, Title, Requisition ID, Role family, Posting date, Work location and mode, Pay, Source, Direct application URL, Resume filename, Reason for match, Latest status, Run time IST, Confirmation or blocker.

Statuses: Submitted, Unconfirmed, Needs my action, Skipped (with reason), Already applied.

## Sources

| Source | Needs laptop on | Use |
|---|---|---|
| Claude in Chrome: LinkedIn Jobs, Naukri, iimjobs, foundit, Instahyre, Hirist, Cutshort, Wellfound | Yes | Search and submit (Easy Apply, quick apply, account-free ATS forms) |
| Indeed connector | No | Search |
| Web search and Firecrawl (jobs_search, firecrawl_search, Alexandria job providers) | No | Search across boards and employer career pages |
| Public ATS APIs: Greenhouse, Lever, Ashby | No | Find openings and verify first-published dates |
| Gmail connector | No | Submit by email when the job description asks for it |

## Submission paths

1. **Chrome connected.** LinkedIn Easy Apply, Naukri quick apply, iimjobs apply, and Greenhouse, Lever, Ashby, Workable or SmartRecruiters forms that need no account.
2. **Email.** Only to an address published in the job description or on the employer's own site. Résumé and cover letter attached.
3. **Needs my action.** Everything else, with the vacancy link, the tailored résumé link, the exact blocker and one step to finish on the phone.

## Files produced per day

- Tailored résumé and cover letter per application, in Drive
- Tracker rows, in the Google Sheet
- One push report per run
- `Suman_Job_Tracker_YYYY-MM-DD.xlsx` from the 21:46 run (Summary with COUNTIFS, Today, Needs my action, All applications)
