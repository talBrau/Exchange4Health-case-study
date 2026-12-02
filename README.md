# Exchange4Health claims check

Checks home care claims **before** they are submitted. For each claim it predicts paid or denied and the denial code, shows why with the evidence and the payer's own words, and suggests a fix when the records prove one. When a payer sends a bulletin, AI turns it into proposed rules that a person approves. An AI assistant answers the biller's questions.

**AI reads text. Code decides claims. People approve.**

Synthetic data only (the data pack in `data/`).

## Results

| | Held-out: 792 past claims, scored once | Older: 3,038 past claims |
|---|---|---|
| Paid or denied right | **785 (99.1%)** | 2,983 (98.2%) |
| False alarms (said denied, was paid) | **0** | 1 |
| Missed denials (said paid, was denied) | **7**, all "D99, contact payer" with no reason | 54, same kind |
| Right denial code, of those caught | 289 of 291 | 736 of 747 |

The older claims were used to build the rules; the held-out ones (submitted from 2026-10-13) were not looked at until the one final run. Details: [`context/backtest.md`](context/backtest.md).

[`predictions.csv`](predictions.csv): `claim_id,status,denial_code` for the 546 claims to check (169 denied, 377 paid).

## How it works

| Job | How often | Who |
|---|---|---|
| Check every claim | many times a day | **Code** runs the payer's rules: paid or denied, why, evidence, fix. The **biller** accepts the fix and submits. |
| A payer changes a rule | a few times a year | **AI** reads the bulletin and proposes rules. **Code** checks them and shows which open claims change. A **person** approves or denies. |
| The biller has a question | any time | The **AI assistant** answers with read-only lookups. It cannot change anything. |

No AI call decides a claim. The ten checks (one per denial code) are code; what differs by payer is settings in a YAML file per payer, versioned with an approval trail.

![Code architecture: records and rules take separate paths and meet in the engine](docs/architecture.svg)

The assistant: the biller asks, Claude answers using six read-only lookups (search claims, one claim, authorizations, rules, a document, bulletin proposals). Code does the counting.

![The AI assistant and its read-only lookups](docs/assistant.svg)

## Run it

Needs [uv](https://docs.astral.sh/uv/) and Node. For the AI parts (reading a bulletin, the assistant), put a Claude API key in `backend/.env` as `ANTHROPIC_API_KEY=...`. Everything else works without it.

Terminal 1, in `backend/`:
```bash
uv sync
uv run --env-file .env api --demo
```
Terminal 2, in `frontend/`:
```bash
npm install
npm run dev
```
Open http://localhost:5173.

The demo starts Northwind and Harbor **before** their bulletins. Under Payers, choose **Add bulletin** and pick `data/payers/PY02_harbor_bulletin_2026-08.md`, then approve. `--demo --reset` starts over.

Without `--demo` (both bulletins already in): run `uv run ingest` once, then `uv run --env-file .env api`.

Other commands (from `backend/`):
```bash
uv run pytest        # tests
uv run backtest      # score the older past claims
uv run predict       # write predictions.csv
```
More in [`backend/README.md`](backend/README.md) and [`frontend/README.md`](frontend/README.md).

## Assumptions

Where the documents leave something open, we assumed and wrote it down with the evidence: [`context/assumptions.md`](context/assumptions.md). The main ones:
- A "D99, contact payer" denial with no reason cannot be predicted.
- Summit's whole-hours rule (D10) is in no document; it was learned from 41 past denials with the same remark.
- When several codes apply, the order the payer reports them in was learned from older claims.
- Open claims count earlier open claims by our prediction, for authorized units and duplicates.

Design choices and why: [`context/decisions.md`](context/decisions.md).

## Built with

Claude Code for planning, building and reviewing; several sessions in parallel, one per part, each on its own branch and pull request. Claude Sonnet 5.5 in the app (bulletin reader, assistant). Python (FastAPI, Pydantic, SQLite), React with Vite and TypeScript.

How the work was planned and tracked: [`CLAUDE.md`](CLAUDE.md) and [`context/`](context/).
