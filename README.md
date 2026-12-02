# Exchange4Health claims check

Predicts which home care claims will be denied before they are submitted, shows why, and suggests the fix. AI turns payer bulletins into rules a human approves.

**AI reads text. Code decides claims. People approve.** Synthetic data only.


https://github.com/user-attachments/assets/2126482d-0326-4342-a5be-259d52c32e1b


## Quickstart

**Requirements**
- [uv](https://docs.astral.sh/uv/getting-started/installation/) (Python package manager). It installs Python 3.13 for you.
- [Node.js](https://nodejs.org/) 20.19 or newer, with npm.
- Optional: a Claude API key, for reading a bulletin and the assistant. Everything else works without it.

**Run** (from the repository folder, two terminals)

Terminal 1, the backend:
```bash
cd backend
cp .env.example .env   # then add your key, or leave it empty
uv sync
uv run --env-file .env api --demo
```
Terminal 2, the frontend:
```bash
cd frontend
npm install
npm run dev
```
Open http://localhost:5173.

The demo starts Northwind and Harbor **before** their bulletins. Under Payers, choose **Add bulletin** and pick `data/payers/PY02_harbor_bulletin_2026-08.md`, then approve. `--demo --reset` starts over.

Without `--demo` (both bulletins already in): run `uv run ingest` once, then `uv run --env-file .env api`.

Other commands:
```bash
cd backend
uv run pytest        # tests
uv run backtest      # score the older past claims
uv run predict       # write predictions.csv
```
More in [`backend/README.md`](backend/README.md) and [`frontend/README.md`](frontend/README.md).

## Evaluation

| | Held-out: 792 past claims, scored once | Older: 3,038 past claims |
|---|---|---|
| Paid or denied right | **785 (99.1%)** | 2,983 (98.2%) |
| False alarms (said denied, was paid) | **0** | 1 |
| Missed denials (said paid, was denied) | **7**, all "D99, contact payer" with no reason | 54, same kind |
| Right denial code, of those caught | 289 of 291 | 736 of 747 |

The older claims were used to build the rules; the held-out ones (submitted from 2026-10-13) were not looked at until the one final run. Details: [`context/backtest.md`](context/backtest.md).

[`predictions.csv`](predictions.csv): `claim_id,status,denial_code` for the 546 claims to check (169 denied, 377 paid).

## How it works

| Job | Who |
|---|---|
| Check every claim | **Code** runs the payer's rules: paid or denied, why, evidence, fix. The **biller** accepts the fix and submits. |
| A payer changes a rule | **AI** reads the bulletin and proposes rules. **Code** checks them and shows which open claims change. A **human** approves or denies. |
| The biller has a question | The **AI assistant** answers with read-only lookups. It cannot change anything. |

No AI call decides a claim. The ten checks (one per denial code) are code; what differs by payer is settings in a YAML file per payer, versioned with an approval trail.

## Architecture

### Code

Records and rules take separate paths and meet in the engine. AI touches only documents; a human stands between it and the rules.

![Code architecture: records and rules take separate paths and meet in the engine](docs/architecture.svg)

### AI assistant

The biller asks, Claude answers using six read-only lookups (search claims, one claim, authorizations, rules, a document, bulletin proposals). Code does the counting.

![The AI assistant and its read-only lookups](docs/assistant.svg)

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
