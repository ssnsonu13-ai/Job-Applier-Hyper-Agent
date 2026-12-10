# Operations

## Daily routine

| Time (IST) | What happens | What Suman does |
|---|---|---|
| 09:46 | Run 1. Target is at least 25 submissions, or the share of 100 still left | Keep the laptop on, Chrome open and the Claude in Chrome extension signed in |
| 13:46 | Run 2 | Same |
| 17:46 | Run 3 | Same |
| 21:46 | Run 4. Adds the daily Excel tracker and a summary of all four runs | Review "Needs my action" and "Answers to check" on the phone |

## Getting the most submissions

- **Chrome:** about 80% of verified submissions on 9 Dec went through LinkedIn, Naukri and iimjobs in Chrome. Runs with Chrome offline can only use email and account-free employer forms.
- **Portal résumés:** Naukri and iimjobs attach the résumé saved on the profile, so keep `Resume-Suman Nanda.pdf` uploaded there.
- **Approvals:** set Gmail, Google Drive and Google Sheets to "always allow" in claude.ai so no run pauses waiting for approval.
- **Volume levers:** if counts stay well under 100, lower the INR 80 lakh pay floor or add more cities for hybrid roles.

## Reading the phone report

Each run report has these parts:
- Run time and Chrome status
- Sources searched and any access failures
- New qualifying matches
- Confirmed submissions (employer, title, source)
- Unconfirmed
- Needs my action (link, tailored résumé, blocker, one next step)
- Answers to check
- Count against target, with the reason for any shortfall

## Changing the agent

1. Edit `prompts/01-scheduled-agent-prompt.txt` and update its version line.
2. Ask Claude to update scheduled task `trig_01P4MB2qaioeRTEqxa6RRcZ8` with the new prompt.
3. Commit the change here so the repo and the live task match.

To pause the agent, ask Claude to disable the scheduled task, or turn it off in the Claude scheduled tasks list.
