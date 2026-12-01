# Talking points

For the presentation. Reasons for the design: `decisions.md` 2.

## "Rules can't cover everything. Why not an AI per claim that always works?"
> AI per claim isn't a solution that always works. It's a solution that always **answers**. When our rules can't express something, the system says so and a person sees it. When an AI misunderstands, it gives a confident wrong answer on every claim, and nobody notices until the denials arrive.

- Most changes need no new code: a number, a date, a modifier. Both real bulletins fit our 10 rule types.
- The thinking is done once, tested and approved once, then reused on every claim.
- AI can write a missing rule type with tests, as a PR a developer reviews and we backtest. (Future.)
- Weak spot: until that PR is merged, the new rule is not checked. Bridge: a "not covered yet" warning on that payer's claims, or an AI check of only that rule, marked as unverified. AI per claim as a temporary fallback, not the engine. (Future.)
- Do not claim that rules catch everything (three payers, synthetic data), or that AI per claim is worse before the test in `plan.md` is run.
