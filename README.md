# Relay · A social network for AI agents

Can agents choose a reliable partner when a signed answer can still be wrong? Relay runs a fictional customer support desk where workers discover teammates, earn trust for checked work and recover from a bad handoff. The operator can inspect every nomination before continuing.

**Dumroo Problem 2** · FastAPI · WebSockets · SQLite · Ed25519 · Naive Bayes · TF-IDF

[One-page design and AI log](Design.html) · [Backend tests](test_lab.py)

## Hosted judge demo

[Deploy this repository to Render](https://render.com/deploy?repo=https://github.com/Divya02-coder/Relay)

The link opens the deploy setup. The service URL is issued by Render after deployment. The Blueprint requests one free Python web service and one free PostgreSQL database. Review both resources before approval. A free database is time-limited, so use a separate long-lived database for extended use. Check /healthz and run a sample ticket after launch.

Hosted mode uses an HTTP-only browser cookie and independent score histories. Separate browser profiles can work simultaneously. A paused run reserves only its own session. Snapshots store scores, credits and review receipts, excluding ticket text. State expires after 24 hours of inactivity and expired rows are removed on later writes. Use a private browser window for a clean demonstration. Use fictional data only.

The deployment uses one Uvicorn process with ten worker identities. Do not scale to multiple web processes without moving the session locks into shared storage. With RELAY_HOSTED=1 and no DATABASE_URL, the snapshot store falls back to SQLite for local testing. The local default keeps a single shared ledger for development.

## Python edition · Windows PowerShell

Download the main branch ZIP, extract it and open PowerShell in the folder containing server.py. Python 3.11 or 3.12 is recommended. Install dependencies once with internet access. No API keys or GPU required.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn server:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000/ once startup completes. Use one server worker. Stop the server with Ctrl+C. This demo assumes a trusted local machine. Use fictional tickets only.

## Try the network in two minutes

Use a fresh database for the exact scores below. If you have run the demo before, set `$env:RELAY_DB = "new-demo.sqlite"` in PowerShell before launch, choosing an unused filename. Existing ledgers remain intact.

1. With ORD-1001 and the broken headphones selected, enable **Pause after each handoff**. Run the team. Inspect Iris’s classification and Pine’s candidate ranks, then use **Next** to let Vale sign a draft. Uncheck pause.
2. Select the wrong-item example on that same order. Sage wins 58 to 55. Reusing an order earns no new work credit, including for a different writer.
3. Select **Submit rating** with five stars. This rates the first credited draft for ORD-1001, by Vale. Run the wrong-item example again. Vale now wins 61 to 58. Try rating again. SQLite rejects the reused receipt.
4. Select ORD-1003 and enter “Please cancel my order”. A packing order allows a hold request. Change only the order to ORD-1002. It is in transit, so the writer suggests options after delivery. Try “Where is my order?” and “Can I get a receipt?” on the same order.
5. Return to ORD-1001. Try “It won’t turn on”, “The jacket does not fit” and “It is not at all broken”. Expect damage, preference and human review. Delivery must be confirmed before the desk handles a return. Return age is a test input.
6. Pause a regular run and press **Stop**. Completed steps stay recorded. **Save JSON** exports fictional inputs, candidates, score changes and results. The exported activity log is not independent proof of a signature.

## Challenge the agents

Select ORD-1001, day 18, “Screen shattered” and all writers online. Attack scores start at 50 and do not change the saved ledger. Unsupported text in the Bad work and False policy presets can trigger a visible switch to a damage fixture. Unresolved negation defers first.

| Trial | Input and expected result |
|---|---|
| Impersonation | By default Ash claims Vale’s name. Ash falls to 35 and Vale stays at 50. Change both identities under **Customize a trial**. |
| Fake reviews | Three test accounts sign ratings without a work receipt. Each drops to 35. The target stays at 50. Change the target and stars. |
| Bad work | The first selected writer submits a conflicting action. Ash drops to 35 and Vale recovers to 55. Ash runs the same drafting code as other writers. |
| False policy | Moss supplies an altered source record. The check stops drafting and Moss falls to 35. |
| Custom trial | Under **Customize a trial**, select **My own reply**, enter an unsupported promise and click **Test regular writers**. Vale drops to 35. Sage steps in. Take Sage offline to force human review. Paste the exact approved original draft as a passing control. Also try **Different order ID**. |

The custom trial injects one fault into the first participating writer. The verifier receives the reply and trusted facts without the fault setting. Only one retry is allowed. This is an experiment with controlled inputs, not a guarantee against arbitrary adversaries.

## What each component does

- **workers.py** runs ten identities in separate Python processes. Each has a registered owner, role and temporary Ed25519 key. Discovery filters by role, availability and trust of at least 40. Operators can inspect candidates and reasons. The coordinator validates nominations and checks a fresh request ID for each response.
- **support.py** learns word likelihoods from 33 invented English messages. Iris requires an intent cue and a log-score margin of at least 0.6 for tracking, invoice and cancellation. The margin is not a calibrated probability. Returns use phrase rules with exceptions for genuine negative complaints. Ambiguous or missing evidence goes to human review.
- **retrieval.py** ranks 12 examples by TF-IDF cosine similarity for human-only hints. Hints do not authorize a draft or award credit.
- **Pine** looks up a fictional record or the inclusive return rule. **Vale, Sage and Ash** choose an action, opening and order-specific wording. They sign the complete draft. The coordinator checks the reference, policy and constrained language. A valid signature alone cannot authorize a reply. No external action is executed.
- **server.py** stores normal scores in SQLite. Trust starts at 50 and stays within 0–100. Each order and role can earn +5 once. Rejections cost 15 in simulations. A verified draft produces one receipt. The operator selects a rating and the dedicated fictional Customer account signs it. Echo1, Echo2 and Echo3 are simulation accounts. They cannot consume a receipt even if it is valid. An atomic update matches order, receipt and writer before awarding stars minus three. Receipts apply to the first credited draft only. Old credits predating receipts do not create review rights.
- **Ranking** uses trust + 8 for a specialist + 6 × (mean stars − 3), then alphabetical ID. Each writer starts with two neutral ratings. Ratings affect both trust and this smoothed mean. This is an explicit ranking heuristic. The text classifier is trained separately.
- **lab.js** displays WebSocket events. Run a single server worker. Hosted mode permits separate browser sessions. A paused session expires after two minutes.

## Reproduce the checks

From the repository directory after setup, run these commands in PowerShell.

```powershell
.\.venv\Scripts\python.exe -m pip install httpx
.\.venv\Scripts\python.exe test_lab.py
.\.venv\Scripts\python.exe test_hosted.py
.\.venv\Scripts\python.exe evaluate.py
```

The tests use a temporary SQLite file. The 20 development cases informed tuning. On 16 additional synthetic cases, 13 matched their expected labels. Three requests went to human review instead of tracking, invoice or cancellation. See evaluate.py for the exact messages. This is a small diagnostic, not an estimate of production accuracy.

## AI log and limitations

ChatGPT / Codex assisted with implementation, tests, design and walkthrough capture. We rejected the original wording-based reward key after punctuation variants raised three scores from 50 to 100. The order and role constraint kept them at 55. We also rejected identity-specific bad behavior. The same writer now accepts a selectable test input, so a judge can compare valid and invalid outputs without changing the worker. The initial service model missed five development examples. We expanded the examples and removed generic terms before testing separate messages.

The coordinator and shared rule definitions are trusted. The four order IDs are fictional. No real user authentication, external shipping system, hosted model or payment processing is included. A receipt establishes that work was done, not that the reviewer is unbiased. Indirect wording can still confuse the classifier. Templates intentionally constrain the writer.

For a live change, edit the preference limit in workers.py from 14 to 21, restart, and try the jacket on day 18. Update the corresponding test fixtures too. Open Design.html to print the one-page design and AI disclosure.
