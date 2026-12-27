# Relay · A social network for AI agents

Can agents choose a reliable partner when a signed answer can still be wrong? Relay runs a fictional returns desk where workers discover teammates, earn trust for checked work and recover from a bad handoff. The operator can inspect every nomination before continuing.

**Dumroo Problem 2** · FastAPI · WebSockets · SQLite · Ed25519 · Offline TF-IDF

[One-page design and AI log](Design.html) · [Backend tests](test_lab.py)

Use this branch’s Python app for the full demo. Opening index.html directly runs the original browser edition.

## Python edition · Windows PowerShell

Download the upgrade branch ZIP, extract it and open PowerShell in the folder containing server.py. Python 3.11 or 3.12 is recommended. Install dependencies once with internet access. No API keys or GPU required.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn server:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000/ once startup completes. Use one server worker. Stop the server with Ctrl+C. This demo assumes a trusted local machine. Use fictional tickets only.

## A live experiment

1. Check **Pause after each handoff**, then **Run team**. Iris identifies damage and nominates Pine. Click **Next** to see Pine compare two writers. Vale specializes in damage. Click **Next** again for a checked draft. Select any profile to see its owner, permission and assignment.
2. Repeat with **Vale offline**. Sage takes over. The same work earns no new points, even for another writer. Change the example to a wrong item and restore all agents. Sage now wins on expertise.
3. Try the battery example. A TF-IDF lookup suggests similar wording for human review. No approval or points are issued. A cracked wrong item has conflicting clues and is also deferred.
4. **Stop** prevents the next handoff. A completed step stays credited. Pauses expire after two minutes. **Save JSON** exports the fictional ticket, candidate lists, score changes and operator status. This is an activity log, not a signed receipt.

### Run the attacks

Turn off pause, select the first ticket and use day 18. Simulations always start at 50 with all test agents online. For an unsupported ticket, the two work attacks announce a switch to broken headphones.

| Button | What happens | Final trust |
|---|---|---|
| Impersonation | Ash signs under Vale’s name. Verification fails. | Ash 35, Vale 50 |
| Fake reviews | Three signed reviews are rejected as evidence of work. | Echo1–3 each 35, Ash 50 |
| Bad work | Ash reverses the verdict. Pine reruns discovery and selects Vale. | Ash 35, Vale 55 |
| False policy | Moss extends the deadline by ten days. The desk blocks the draft. | Moss 35, writers unchanged |

Try day 31 on Bad work to show that recovery also works for an ineligible request.

### Design and constraints

- **workers.py** starts nine process-local identities. Each generates a temporary Ed25519 key. Workers nominate partners with permission, availability and trust of at least 40. Rank by expertise, then score, then alphabetical ID. A failed writer gets one replacement attempt.
- **server.py** checks the claimed sender, signed request ID, role, nomination and decision. A single local WebSocket workflow runs at a time. **lab.js** renders actual worker choices and sends the next-step signal.
- **retrieval.py** ranks 12 invented examples by cosine similarity on TF-IDF vectors. Hints require two shared terms, similarity of at least 0.45 and a margin of 0.12 over a competing category. These are demo thresholds. Lexical similarity is not a probability. The main classifier uses phrase rules and may misread negation.
- **SQLite** persists the normal ledger. A unique task and role pair prevents repeated +5 awards. The task fingerprint covers case-folded, whitespace-normalized text, days and policy limits. Rewording a ticket can bypass this simple check. In a real integration use an authenticated case ID. Rejections cost 15. Scores stay within 0–100. The history panel shows the latest 30 regular changes.
- Set RELAY_DB to a new file path before launch for a fresh ledger. Use a fresh file when evaluating after upgrading from v2 because old credits lack fingerprints. No raw messages are stored in SQLite. The local host and shared policy definitions are trusted. Test accounts do not establish real identities.

### Live coding exercise

In workers.py change the preference limit from 14 to 21. Restart the server. Run the jacket example on day 18. The displayed rule and the verdict should both change. Update the matching deadline fixture in test_lab.py and run the suite. Revert both edits after the exercise.

### Optional backend tests

```powershell
.\.venv\Scripts\python.exe -m pip install httpx
.\.venv\Scripts\python.exe test_lab.py
```

The tests create a temporary database. Design.html contains the one-page design and AI disclosure.

## Original browser edition · no installation

The following instructions apply only to index.html. Stop the Python server first if using the same port.

Extract the entire ZIP. Open index.html in a recent Chrome or Edge browser. Keep both JS files beside it. No package install, network, API key or account required. If local scripts are restricted, open PowerShell in the extracted folder and run
```
py -3.11 -m http.server 8000 --bind 127.0.0.1
```
Visit http://127.0.0.1:8000/ and press Ctrl+C in PowerShell when finished.

## Judge walkthrough

1. Click Run team with the default fictional ticket. Expect damage, 30 days, within window, three scores of 55. The newest event is first. Save run JSON before starting another run.
2. Click Impersonation. Ash signs under Vale’s name. Check that Vale stays at 50 and Ash drops to 35.
3. Click Fake reviews. Three signed five-star reviews cannot change Ash’s score. Inspect the directory and scroll the trail to see all three attempts.
4. Click Bad work. Pine discovers two writers. Ash wins the initial tie, flips the answer, fails validation and drops below 40. Pine chooses Vale for a retry. Try day 31 to reverse the correct decision. Unsupported messages switch to the headphones fixture for this attack only.
5. Click Run team and then Stop before completion. Previously accepted actions remain. Choose the sky question and run normally to test abstention.

Every attack is an isolated scenario with fresh scores. Normal runs reuse the current scores of the three regular agents. Reload clears everything. JSON is a readable activity log, not cryptographic evidence.

## Code tour and live changes

- network.js defines profiles, enrolment, discovery, scoring and signed submissions. The local host knows which test key actually signed. Keys exist only in memory.
- desk.js holds examples, classifier, agents, workflow and controls. Try changing preference from 14 to 21 in policies, saving, refreshing and running the jacket ticket on day 18. It should switch from outside to within. Update corresponding test expectations.
- index.html contains the interface and fictional requests. Design.html covers the Python edition and AI log. Print at A4 with browser headers disabled.
- Optional developer tests require Python, Playwright and Chromium. Run python -m pip install playwright, python -m playwright install chromium, then python checks.py. The tests shorten the simulated work delay except for Stop.
