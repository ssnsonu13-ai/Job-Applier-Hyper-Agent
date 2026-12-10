# Build history

How the Job Applier Hyper Agent was built with Claude, step by step. Dates are in 2026, times in IST.

## Phase 1. Documents (8 Dec)

- Tailored résumé and cover letter for a GCC and enterprise sales application campaign.
- GCC version of the résumé saved as `Resume-Suman Nanda-GCC Sales-8 Dec`.

## Phase 2. Prompts for other assistants (9 Dec, 15:34 and 15:37)

- Master prompt for ChatGPT and Gemini scheduled tasks, with setup guides in Word (`prompts/04-...` and the two setup files).

## Phase 3. Live applications (9 Dec, afternoon)

- 8 applications submitted through Claude in Chrome as a first test.

## Phase 4. The 50-job run (9 Dec, from 17:32)

Request: apply to 50 jobs posted in the last 30 days, skip anything already applied to, use only the supplied résumé and cover letter, redesign them and name them "Resume-Suman Nanda" and "Cover Letter-Suman Nanda", and report back.

Decisions made with Suman during the run:
- Approvals in batches. Screening answers follow the résumé.
- Notice period: serving notice, available immediately.
- Current CTC 75 lakh. Expected "open for discussion", 75 lakh where a form needs a number (later set to 80 lakh for the scheduled agent).
- English C1. Driver's licence Yes. Power Bridge role choice: Project-Manager.
- Requests to invent deal facts for a specific application were declined, and that role stayed under "Needs your input".

Result: 80 jobs reviewed. 13 submitted and verified, 4 need input, 30 already applied, 33 skipped. The supply of fresh roles that met the fit rules was the limit, and the report said so.

Tracker: `data/Suman_Job_Applications_9_Dec_2026_final.xlsx`.

## Phase 5. Scheduled agent (9 Dec, 22:23)

Request: run the executive agent prompt every day at 10 AM, 2 PM, 6 PM and 10 PM IST, even with the laptop offline, and report to the phone.

Built:
- Cloud scheduled task `Suman Job Agent`, independent of the laptop.
- Google Drive folder with résumés, a Tailored folder and the tracker sheet, seeded with 335 rows of history for duplicate checks.
- Prompt version 2026-12-09a.

## Phase 6. Tuning (9 Dec, 22:31 to 22:50)

| Time | Change | Prompt version |
|---|---|---|
| 22:31 | On-site roles allowed, but only in Bengaluru and Bhubaneswar. Answers positive and aligned to the job description | b |
| 22:41 | Real deal facts added: USD 2 million largest deal, run independently from lead generation to closure, 6 to 9 month cycle, high-tech GCC buyers (German manufacturing, German automotive, US retail). Industry per JD mapped to the closest real account, not invented | c |
| 22:47 | Industries sold into confirmed: high-tech, manufacturing, automotive, retail, BFSI, healthcare, government. Quotas added: Wibu 5M, RWS 3M, Intel 2M, iDivyam 1M (USD). Industry is never a reason to skip | d |
| 22:50 | Daily target of at least 100 submissions across the four runs. Per-run quota and a widening posting window | e |

## Phase 7. GitHub repo and flow diagram (10 Dec, 10:04)

- This repository, holding every prompt, document, tool, data file and decision.
- Structural flow diagram and build timeline in PDF (`diagrams/`).
