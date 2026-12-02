# Talking points

For the presentation. Reasons for the design: `decisions.md` 2.

## "Rules can't cover everything. Why not an AI per claim that always works?"
> AI per claim isn't a solution that always works. It's a solution that always **answers**. When our rules can't express something, the system says so and a person sees it. When an AI misunderstands, it gives a confident wrong answer on every claim, and nobody notices until the denials arrive.

- Most changes need no new code: a number, a date, a modifier. Both real bulletins fit our 10 rule types.
- The thinking is done once, tested and approved once, then reused on every claim.
- AI can write a missing rule type with tests, as a PR a developer reviews and we backtest. (Future.)
- Weak spot: until that PR is merged, the new rule is not checked. Bridge: a "not covered yet" warning on that payer's claims, or an AI check of only that rule, marked as unverified. AI per claim as a temporary fallback, not the engine. (Future.)
- Do not claim that rules catch everything (three payers, synthetic data), or that AI per claim is worse before the test in `plan.md` is run.

## "99.1% on held-out. Is there leakage?"
> Little. The score is high because the synthetic data follows its written rules; the only misses are D99 denials with no reason.

- Code priority was set on older claims only, and held up on held-out (no case the other way round).
- D10 was first spotted on the full history, but it is also in the older claims (30 D10, 11 D99), so we'd have found it anyway.
- Numbers in `backtest.md`, "Held-out run": 0 false alarms, 7 missed, right code on 289 of 291.

## "If one prediction is wrong, does it affect the next claim?"
> It can. Claims share authorized units. If we wrongly predict claim 1 denied, its units look free, so claim 2 can look fine when it isn't.

- The held-out score uses real outcomes for earlier claims, so it doesn't measure this. For the claims to check, earlier open claims count with our prediction (assumption 12).
- In the app: when the biller fixes claim 1, every open claim is re-checked. Claim 2 gets the real finding and shows under "Also changed".
- Future: score held-out with predictions instead of real outcomes, to measure the knock-on effect.

## "Can it learn from real results, without a bulletin?"
> Not yet automatically, but half of it is built. We did it once by hand: Summit's whole-hours rule (D10) is in no document; we learned it from 41 past denials with the same remark.

- Already there: the backtest groups misses (same payer, code, remark), and a rule can have "Learned from past denials" as its source, with its claims.
- Future loop: outcomes come back → compare with our prediction → group misses (about 5 or more) → AI drafts a rule or a change, or proposes ending a rule the payer no longer enforces → code shows how many misses it fixes and which open claims change → a person approves, same page as bulletins.
- Watch false alarms and missed denials per payer each week. A sudden drop often means an unannounced payer change.
- Line: "Today AI turns payer documents into rules. The same flow can turn payer denials into rules. Same guardrails: code measures, a person approves."
