# Relay | Dumroo Problem 2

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
- index.html contains the interface and fictional requests. Design.html is the one-page design and AI log. Print at A4 with browser headers disabled.
- Optional developer tests require Python, Playwright and Chromium. Run python -m pip install playwright, python -m playwright install chromium, then python checks.py. The tests shorten the simulated work delay except for Stop.
