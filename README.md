# Job Applier Hyper Agent

## HyperAgent 1.0 for web and mobile

[Start the app](product/README.md) · [Windows, Mac and server setup](product/docs/INSTALL.md) · [Android and iOS](product/mobile/README.md)

Track applications, scan selected company boards and prepare Word or PDF drafts in a password-protected workspace. The web app runs on your computer. To use the same data on a phone, connect both devices to your own private HTTPS server.

**First run on Windows** — Install Python 3.11 or newer, open `product` and double-click `Start-Windows.cmd`. Sign in with the password printed in that window. Choose **Import tracker → Import repository history** to copy the existing records into the app. Use **My profile → Load repository résumé** to preview the source résumé before saving.

The app starts with scheduled scans off. It keeps a separate database and leaves the existing automation below in place. Application submission remains a separate step. Keep the full repository private.

**Package a release on GitHub** — In [Package HyperAgent](https://github.com/ssnsonu13-ai/Job-Applier-Hyper-Agent/actions/workflows/package-hyperagent.yml), choose **Run workflow** on `main`. The workflow tests and packages `product/`. Leave Android selected to build a test APK. Select the iOS option for a simulator compile check. After a successful run, open **Artifacts** on the run page and download the workspace or Android package. The Android APK is for testing. iPhones require a separate signed build. Runs can use GitHub Actions minutes. Updating `product/VERSION` on `main` also starts the workspace tests and Android build for that release. The macOS check is manual.

[![HyperAgent on desktop with fictional records](product/docs/desktop.png)](product/README.md)

## Existing job application automation

An AI job application agent for **Suman Saurabh Nanda**, a senior enterprise B2B sales, business development and partnerships leader based in Bengaluru, India.

It runs on Claude as a cloud scheduled task four times a day. Each run finds senior roles that fit, tailors a résumé copy to the job description, submits where it can, verifies every outcome, logs it in one tracker, and sends a report to the phone.

> This repository is private. It holds personal contact details, compensation figures and application history. Do not make it public.

## At a glance

| Item | Value |
|---|---|
| Runs | Daily at 09:46, 13:46, 17:46 and 21:46 IST (Asia/Kolkata), weekends included |
| Where it runs | Anthropic's cloud. It runs whether the laptop is on or off |
| Scheduled task | `Suman Job Agent` (Claude scheduled task `trig_01P4MB2qaioeRTEqxa6RRcZ8`) |
| Approval setting | Automatic. Runs submit without waiting for approval, within the rules |
| Daily target | At least 100 unique submissions across the four runs, at least 25 per run |
| Notifications | Push to the Claude phone app after every run. The 21:46 run also sends the daily Excel tracker |
| Prompt version | 2026-12-09e (see `prompts/01-scheduled-agent-prompt.txt`) |

## How it works

See `diagrams/Job_Applier_Hyper_Agent_Flow.pdf` for the full structural flow diagram and the build timeline.

1. **Trigger.** The cloud scheduler starts a fresh Claude session at each run time.
2. **Load context.** The run reads the résumé folder and the tracker sheet in Google Drive, and works out today's submitted count and this run's target.
3. **Search.** It searches with Claude in Chrome when the laptop is on (LinkedIn, Naukri, iimjobs and other signed-in boards), plus cloud sources that always work (Indeed connector, web search, Firecrawl job data and public Greenhouse, Lever and Ashby job lists). The window starts at 24 hours and widens to 7 and then 30 days if the target is not met.
4. **Screen.** Location (Bengaluru, Bhubaneswar, or remote from Bengaluru), pay floor (INR 80 lakh, or undisclosed), seniority (about 10+ years) and the duplicate check against the tracker and the portals' "Applied" labels.
5. **Tailor.** It picks the closest résumé by role family, adapts the headline, summary, skills and bullets to the job description using only confirmed facts, and saves the PDF and DOCX to `Tailored` in Drive.
6. **Submit.** By Chrome (Easy Apply, quick apply and account-free employer forms), by Gmail when the job description asks for email applications, or it routes the role to "Needs my action".
7. **Verify.** A role is marked Submitted only after a confirmation page, a portal status, a reference number or the sent email.
8. **Log and report.** Every job goes into the tracker sheet. Each run pushes a report with the count against target, submissions, unconfirmed items, actions needed and "Answers to check". The evening run also sends the Excel tracker and a daily summary.

## Repository layout

```
prompts/
  01-scheduled-agent-prompt.txt          The live prompt the scheduled task runs (v2026-12-09e)
  02-original-executive-agent-prompt.txt Suman's original executive agent brief (source document)
  03-one-role-six-step-workflow.txt      The one-role, six-step manual workflow with approval gates
  04-chatgpt-gemini-master-prompt.txt    Master prompt prepared for ChatGPT and Gemini scheduled tasks
  Suman Job Agent ChatGPT Setup.docx     Setup guide for ChatGPT
  Suman Job Agent Gemini Setup.docx      Setup guide for Gemini
docs/
  architecture.md          Components, data stores, connectors and IDs
  answer-bank.md           Confirmed screening answers used on forms
  rules-and-guardrails.md  Eligibility rules, hard stops and honesty rules
  operations.md            How to run, monitor and change the agent
  build-history.md         How the agent was built, decision by decision
diagrams/
  Job_Applier_Hyper_Agent_Flow.pdf   Structural flow diagram and timeline (PDF)
  flow.dot, timeline.dot             Graphviz sources
resumes/                   Master résumé, GCC résumé and cover letter template (PDF and DOCX)
tools/
  build_resume_and_cover_letter.js   docx-js builder for the designed résumé and per-role cover letters
  build_tracker_xlsx.py              Builds the Excel tracker with COUNTIF summary formulas
  log_application.py                 Appends one application record to the JSON log
  browser-helpers/linkedin_easy_apply_helpers.js  Page helpers used with Claude in Chrome for LinkedIn Easy Apply
data/
  application_history_seed.csv       History used to seed the tracker sheet (335 rows)
  Suman_Job_Applications_9_Dec_2026_final.xlsx  Report from the 9 Dec manual run
```

## Google Drive (live data)

| Item | ID |
|---|---|
| Folder "Suman Job Agent" | `16pE2m5CqpZrGhTi1BF6EZmgC9PE4AiMS` |
| Résumés folder | `10Warnd_v10qp444yJ-w7wpo8rKme0o9a` |
| Tailored output folder | `1WAbgAIT5V9A8-FpMCWehc0AC-ExxYY0r` |
| Tracker sheet "Suman Job Agent Tracker" | `1P5JlFAUV0VfzcjWwegKNYMam2FgWxTW8-nFxEatWlhU` |
| Schedule notes | `1WgepezQhlWmL43GwGWUrOj9V-4D_pzqUXZ_UhslFHzI` |

## Limits to know

- LinkedIn, Naukri and iimjobs need the signed-in Chrome on the laptop. When the laptop is off, runs can only apply by email and on account-free employer forms, so the count drops.
- The agent never types passwords or one-time codes, never creates accounts and never solves CAPTCHAs. Workday, iCIMS, Taleo and SuccessFactors roles go to "Needs my action".
- The daily count depends on how many roles meet the rules. The report always shows the real number and the reason for any shortfall.

## Changing the agent

Edit `prompts/01-scheduled-agent-prompt.txt`, then ask Claude to update scheduled task `trig_01P4MB2qaioeRTEqxa6RRcZ8` with the new prompt. Keep the version line at the top in step with the repo.
