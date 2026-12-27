# Relay | Dumroo Problem 2

## Python edition · Windows PowerShell

Extract the archive and open PowerShell inside the Relay folder. Python 3.11 or 3.12 is recommended. Install dependencies once with internet access. No API keys or GPU required.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn server:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000/ once startup completes. Use one server worker. Stop the server with Ctrl+C. This demo assumes a trusted local machine. Use fictional tickets only.

1. Press Run team. Day 18 qualifies under the 30-day damage rule. Select Iris, Pine or Vale to inspect the evidence. Save run JSON before the next test.
2. Try “Screen shattered” or “I got red instead of green”. Try “cracked and wrong item” to see a human referral. Matching uses phrase rules with limited negation handling. It can misinterpret unusual wording.
3. Press Impersonation. Ash claims Vale's identity and loses 15 points. Vale stays at 50.
4. Press Fake reviews. Three signed ratings fail to increase Ash's trust. Each reviewer drops to 35.
5. Press Bad work on day 31. Ash reverses the decision. Vale takes over and returns Outside. Unknown tickets use a visible fallback example in this test.
6. Press Run team and then Stop between steps. Completed work stays in the ledger. Reload or restart to see saved scores. The 30 most recent changes appear on screen.

FastAPI coordinates seven local processes through workers.py. Each signs its own outputs. server.py validates replies and selects agents. lab.js shows WebSocket updates. Normal runs append scores to relay.sqlite without storing ticket text. Attack scores are temporary. Use a new RELAY_DB file path to start a fresh ledger. Keys rotate on startup. These are local test identities with no isolation against malicious host code.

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
