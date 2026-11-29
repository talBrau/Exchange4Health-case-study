# Decisions

1. **Check before submission.** Preventing a denial beats fixing one, and the data supports it.
2. **Code decides claims, AI reads documents.** Exact, testable, no per-claim cost.
3. **Rule types in code, settings in YAML.** A free-form condition language would need joins, sums and running balances, so it would become a programming language. A bulletin usually changes only YAML; settings schemas stop YAML and code drifting apart.
4. **No payer classes.** Payers differ by rules, not by code.
5. **AI proposals are checked by code first** (schema, exact quote), then approved by a person who sees which claims change.
6. **Show every finding.** Fixing one of two problems still gets the claim denied.
7. **Two outcomes per finding:** suggest a fix, or show only. No severity levels.
8. **No fix that lowers units to fit a limit** (D02, D06, D10). The documents do not say it is allowed. D09 is different: it corrects the claim to match the visits.
9. **Nothing is submitted automatically.** The biller may submit a claim that still has findings, after a confirmation that names them: our prediction can be wrong.
10. **No model training.** Rules come from documents; D10 and the priority order come from history.
11. **Priority order per payer, in config.** One global order does not fit: where D07 or D08 occur with D09, the reported code varies.
12. **Not Streamlit.** FastAPI + React fits the screens we want.
13. **Docs are read on demand** through the table in `CLAUDE.md`.

Open: the priority order per payer, settled during the backtest. `propose-payer-rule` skill, when we build the AI part.
