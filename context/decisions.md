# Decisions

The main design choices and why. Smaller code-level choices are in the git history.

1. **Check before submission.** Preventing a denial beats fixing one, and the data supports it.
2. **Code decides claims, AI reads documents.** The brief's "AI assistant" could mean an AI that gets each claim and the rules. We use AI where the input is text (new rule documents) and code where it is numbers and lookups (claims):
   - Minutes, units left, dates and modifiers are arithmetic and lookups. Code caught all 747 older denials that had a reason.
   - Same claim, same answer. Our AI reader gave different answers on one sentence between runs (Summit 9.5).
   - Every finding traces to a rule, its source and a record.
   - Claims depend on earlier ones (units left, daily total, duplicates): code has to keep the running totals anyway.
   - An AI mistake in a rule is caught once, at approval. A mistake per claim would spread over thousands of claims.

   A small test (100 older claims, Haiku 5.5 given the documents and code's sums) got paid or denied as right as the checker, but missed the whole-hours rule and suggested fixes against our policy. AI per claim is not less accurate here; most of the system is needed anyway, and code is traceable.
3. **Rule types in code, settings in YAML.** A free-form condition language would need joins, sums and running balances, so it would become a programming language. A bulletin usually changes only YAML.
4. **No payer classes.** Payers differ by rules, not by code. No payer names in code.
5. **The model only says what it read; code builds the proposal.** It gives rules to add, rules to end, each with an exact quote. Ids, denial codes and checks come from code.
6. **A human approves every rule change**, after code checks it and shows which open claims change. The review page is simple: the new policy, the bulletin text, Approve or Deny.
7. **Each rule set version is a complete file**, and old versions are kept. Rules carry dates, so a claim is checked with the rule in force on its service date.
8. **Show every finding.** Fixing one of two problems still gets the claim denied.
9. **A fix only when the records prove it:** D04, D07, D08, and D09 for rounding mistakes. "Wrong modifier, must be U2" has one known answer. Anything else is shown with a next step, not a value.
10. **No fix that lowers units to fit a limit** (D02, D06, D10). The documents do not say it is allowed.
11. **Nothing is submitted automatically.** The biller may submit a claim that still has findings, after a confirmation that names them: our prediction can be wrong.
12. **No model training.** Rules come from documents; D10 and the priority order come from past claims.
13. **Priority order per payer, in config.** When several codes apply, which one the payer reports differs by payer.
14. **Open claims stay in the ledger with our prediction**, although one wrong prediction can cause a wrong D02 (see `backtest.md`). Leaving them out is worse.
15. **Held-out claims scored once.** Rules were built on claims submitted before 2026-10-13; the later 792 were scored once, at the end.
16. **The assistant only reads.** Six lookups, no tool that changes anything, so no instruction in a document or message can make it. Code counts and adds up, not the model.
17. **FastAPI and React, not Streamlit**, to build the screens we wanted.
