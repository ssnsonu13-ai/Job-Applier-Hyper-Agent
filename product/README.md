# HyperAgent 1.0

A private job search workspace for one person. Track a role from discovery to interview, prepare application documents and keep a record of what happened.

[Setup and backups](docs/INSTALL.md) · [Phone setup and native builds](mobile/README.md) · [Mobile preview](docs/phone.png)

![Dashboard with fictional sample data](docs/desktop.png)

The example uses fictional people and companies. A new workspace starts empty.

## Start on a computer

Install [Python 3.12](https://www.python.org/downloads/) with pip. Python 3.11 or newer is required. Open the extracted app folder, or the `product` directory in the repository.

- **Windows** — Double-click `Start-Windows.cmd`.
- **macOS** — Open `Start-Mac.command` or run `sh start.sh`.
- **Linux** — Run `sh start.sh` with the matching Python venv package installed.

The first run downloads dependencies and opens [the workspace](http://127.0.0.1:8000/). Use the password shown in the terminal. Leave that window open. Press Ctrl+C there to stop. A normal restart gives you a fresh password and keeps your records.

## Set up your first search

1. **Bring in past applications.** Choose **Import tracker**. Open a CSV, an Excel workbook with an Applications sheet, or the Greenhouse discovery results JSON from the n8n starter. In a full checkout, **Import repository history** copies the existing seed tracker. The source stays untouched. A second import skips detected duplicates, so edit an existing role in the app to change its status.
2. **Add your résumé.** Open **My profile**, enter your name and import DOCX or plain text. The full checkout also offers **Load repository résumé**. Review extracted text and contact details before saving. Saving a changed profile clears previous drafts.
3. **Check your filters.** Open **Search settings**. The initial search focuses on senior commercial roles in Bengaluru, hybrid or remote work, postings within 24 hours and a minimum of ₹80 lakh per year. Change the settings to fit your current search. Review anything with missing evidence, including dates or pay.
4. **Pick the employers.** Greenhouse, Ashby and Lever use a company-specific board name. For example, the board name in `https://jobs.lever.co/apryse` is `apryse`. Replace the example boards with your own selections. **Run scan** reads up to ten configured boards. **Scan history** shows problems, exclusions and new records. A scan can return no matches. For a role you found elsewhere, use **Add job**.
5. **Prepare a draft.** Open a role, check the description and choose **Prepare draft**. Local drafting ranks lines from your résumé. Optional OpenAI drafting requires server credentials and a separate request. Check the suggested evidence and gaps. Treat the score as a guide. Verify every claim in the résumé and cover letter before using a Word or PDF download.
6. **Apply and record the result.** Open the employer's page and complete the application yourself. Only mark a submission when you have a receipt or reference. Use **Unconfirmed** if the outcome is unclear. The timeline records your edits. Use **Export Excel** for a summary, the Applications table and the history.

## Keep the workspace private

- Only share the dedicated app address with your own devices. Use [private HTTPS](docs/INSTALL.md#use-the-phone-and-desktop-together) to install the web app on a phone. Android and iOS source projects wrap the same service. They require a network connection and separate builds.
- The desktop app stores data in `var/agent.sqlite3`. Protect this directory and keep a backup. Excel does not restore all workspace data. The app never needs job portal passwords.
- The separate scan schedule starts disabled. Enabling it runs board checks at the configured India times while the server is awake. It does not start, change or stop any existing Claude or n8n schedules.
- The app reads files on request. It does not continuously sync Google Sheets, call n8n, submit applications, send messages or automate job portal sign-in. Its deduplication only covers records in this workspace. Check other trackers before applying.
- The standalone bundle excludes the original candidate documents and application history. Never distribute the entire private repository as the product download.

## For developers

The FastAPI service owns authentication, SQLite transactions and scheduled runs. The browser uses plain JavaScript, CSS, an installable manifest and a service worker that caches only the app shell. The Android and iOS clients use the same private HTTPS origin. A single server process is required.

| Area | Source |
|---|---|
| Launch, API, storage, status validation | [serve.py](serve.py), [app.py](app.py) |
| Board adapters and eligibility checks | [discovery.py](discovery.py) |
| Import, deduplication, workbook export | [tracker.py](tracker.py) |
| Local and optional OpenAI drafts, Word and PDF | [materials.py](materials.py) |
| Interface and native clients | [static](static), [mobile](mobile) |
| Self-hosting | [Dockerfile](Dockerfile), [compose.yaml](compose.yaml), [install guide](docs/INSTALL.md) |

Run from this directory in a Python virtual environment. The automated tests use fixtures and simulated network responses. The Java check requires JDK 17 and exercises origin validation and source parsing. Build the native apps separately using the [mobile instructions](mobile/README.md).

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests
cd mobile
java tests/HostCheck.java
```

Inter fonts are distributed under the [SIL Open Font License](static/fonts/OFL.txt).
