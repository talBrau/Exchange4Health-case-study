# Backend

Python package `claimcheck`, one subpackage per component (see `../context/architecture.md`):

| Package | What it does |
|---|---|
| `domain` | Pydantic entities and their simple methods. No I/O. |
| `ingestion` | CSV adapter → normalizer → validator → dedupe, plus the import report |
| `storage` | Saves entities to SQLite and reads them back |
| `engine` | Context, ledger, the 10 rule types, and the checker that runs them in submission order |
| `fixes` | Tries the corrections rule types propose and keeps those that only help |
| `rules` | Loads and validates `config/rules/`, and generates `context/rule_types.md` |
| `authoring` | The AI reader: payer document → checked, pending `RuleProposal`. AI |
| `assistant` | The AI assistant: answers questions from read-only lookups. AI |
| `service` | What the screens can do: claims, edits, suggestions, submit, payers, documents, bulletins and proposals |
| `api` | FastAPI routes over `service`. Contract: `../context/api.md` |
| `evaluation` | Backtest on past claims. Refuses held-out ones without a flag. Compares the AI reader with the handwritten rules |

Payer ids, names and the aliases claim files use live in `config/payers.yaml`, not in code.

## Run

From this folder, with [uv](https://docs.astral.sh/uv/):

```bash
uv sync
uv run ingest          # reads ../data into claims.db (gitignored) and prints the import report
uv run api             # http://localhost:8000/api, needs claims.db
uv run backtest        # scores past claims submitted before 2026-10-13
uv run predict         # writes ../predictions.csv: claim_id,status,denial_code for the 546 claims to check
# uv run backtest --score-held-out   # claims from 2026-10-13: already run once (2026-12-02), see ../context/backtest.md. Do not tune after it
uv run rule-types      # regenerates ../context/rule_types.md
uv run evaluate-reader # reads the payer documents with the real model (needs ANTHROPIC_API_KEY)
uv run evaluate-assistant --out answers.json # 29 questions to the real model, about $0.30 (needs the key)
uv run pytest
uv run mypy
```

`ingest` rebuilds the database each time, so running it twice gives the same content.
Options: `--data`, `--payers`, `--db`.

**Whole app:** `uv run ingest` and `uv run api` here, then in a second terminal `npm install` and `npm run dev` in `../frontend`, and open http://localhost:5173.

Edits, dismissed suggestions, submissions and proposals are in `claims.db` too and survive a new `ingest`. Approved rules are in `claims.rules/` (a gitignored copy; `config/rules` is never written). To start over, delete both and ingest again.

## Demo

```bash
uv run --env-file .env api --demo
```
Northwind and Harbor before their bulletins; Summit as usual. Add `../data/payers/PY01_northwind_bulletin_2026-07.md` and `PY02_harbor_bulletin_2026-08.md` under Payers, review, approve or deny. Stop and start again to continue where it was. Back to the start:
```bash
uv run --env-file .env api --demo --reset
```
Or press **Reset demo** on Claims: the same reset, without a restart (`POST /api/demo/reset`, only with `--demo`).
It uses `demo.db` and `demo.rules/` only. Without a key everything works except reading a bulletin.

## AI reader

The network is used by the assistant, by adding a bulletin in the app (one call) and by `evaluate-reader`: 11 calls to Claude, with the key from the environment variable
`ANTHROPIC_API_KEY`, e.g. from a `.env` file (gitignored): `uv run --env-file .env evaluate-reader`. Without it, it prints NOT RUN and no score. It prints how each reading differs from the handwritten
rules, in rules and in claims, with the raw answer. Tests use a fake model and need no key.

## Import report

Per file: rows read, loaded, dropped as fully identical, and set aside with the line number (header is line 1) and reason.
Read = loaded + identical + set aside, always.
Rows are set aside for an unknown payer or service, an unreadable value, or the same id with different content (every copy).
A missing authorization number is not an import error: it is a claim problem (D07) for the checker.
