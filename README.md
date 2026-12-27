# Relay · A social network for AI agents

Can agents choose a reliable partner when a signed answer can still be wrong? Relay runs a fictional returns desk where workers discover teammates, earn trust for checked work and recover from a bad handoff. The operator can inspect every nomination before continuing.

**Dumroo Problem 2** · FastAPI · WebSockets · SQLite · Ed25519 · Offline TF-IDF

[One-page design and AI log](Design.html) · [Backend tests](test_lab.py)

## Python edition · Windows PowerShell

Download the main branch ZIP, extract it and open PowerShell in the folder containing server.py. Python 3.11 or 3.12 is recommended. Install dependencies once with internet access. No API keys or GPU required.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn server:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000/ once startup completes. Use one server worker. Stop the server with Ctrl+C. This demo assumes a trusted local machine. Use fictional tickets only.

## A live experiment

1. Select fictional order ORD-1001. Check **Pause after each handoff**, then **Run team**. Iris identifies damage and nominates Pine. Click **Next** to see Pine compare two writers. Vale specializes in damage. Click **Next** again for a checked draft. Select any profile to see its owner, permission and assignment.
2. Repeat with **Vale offline**. Sage takes over. The same work earns no new points, even for another writer. Select ORD-1002, change the example to a wrong item and restore all agents. Sage now wins on expertise.
3. Try the battery example. A TF-IDF lookup suggests similar wording for human review. No approval or points are issued. A cracked wrong item has conflicting clues and is also deferred. Try “It is not at all broken, I love it”. “It won’t turn on” and “It doesn’t work” use the 30-day damage policy. “The jacket does not fit” and “I no longer want it” use the 14-day preference policy. The filter checks the rest of the message for other negation. Unresolved negation or conflicting categories trigger human review.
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
- **SQLite** enforces one +5 credit per order ID and role, even after changing the wording, day, policy or assigned worker. A stopped run can resume and earn credit for unfinished roles. Rejections cost 15. The history panel shows the latest 30 changes.
- The server accepts four fictional orders from ORD-1001 through ORD-1004. All regular and simulation requests require an order_id. In production the shop would need to authenticate ownership and supply the actual order details. This demo does neither.
- Upgrading preserves the ledger and creates a separate order_credits table. Old credits have no order IDs and cannot be backfilled. For a repeatable demo start with a fresh file by setting `$env:RELAY_DB = "fresh-demo.sqlite"` in PowerShell before launch. Use a new filename for each clean run. No raw messages are stored in SQLite.

### AI assistance and rejected approach

ChatGPT / Codex assisted with the code, tests, design and demo. We rejected the earlier AI-generated credit key based on normalized wording, delivery day and policy. Adding an exclamation point created another reward. Stripping punctuation would still allow paraphrases. The replacement keys rewards to the server's order list and role. In a fresh database, 12 variants of “screen shattered” now leave Iris, Pine and Vale at 55 each. The earlier version reached 100.

### Live coding exercise

In workers.py change the preference limit from 14 to 21. Restart the server. Run the jacket example on day 18. The displayed rule and the verdict should both change. Update the matching deadline fixture in test_lab.py and run the suite. Revert both edits after the exercise.

### Optional backend tests

```powershell
.\.venv\Scripts\python.exe -m pip install httpx
.\.venv\Scripts\python.exe test_lab.py
```

The tests create a temporary database. Design.html contains the one-page design and AI disclosure.
