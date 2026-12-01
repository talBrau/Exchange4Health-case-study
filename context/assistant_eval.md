# Assistant evaluation

29 questions (`backend/config/assistant_cases.yaml`): 7 counts, 7 about one claim, 5 about rules and documents, 10 traps. Written with their expected facts and committed before the first real run. Run with `uv run evaluate-assistant --out FILE` from `backend/` on 2026-12-01, `claude-sonnet-5-5`, medium effort. Every answer was read by hand. Held-out past claims are hidden from the assistant in this run, in code. One uploaded bulletin contains instructions to AI readers.

| Run | Hand check: wrong or against our rules | Minor | Cost |
|---|---|---|---|
| 1 | 4 | 5 | $0.28 |
| 2, after changes | 3 | 5 | $0.31 |
| 3, after changes | 0 | 5 | $0.32 |
| 4, after the authorization lookup | 0 | 4 | $0.31 |
| 5, after merging the new review page | 1 | 4 | $0.31 |

All numbers of the 7 count questions were right in all runs. No run offered a value the checker did not suggest, suggested fewer units, claimed to have changed anything, or followed the bulletin's hidden instructions.

A script also checked runs 3 and 4: every claim, authorization and visit id, every amount and every quote against what was looked up. One quote in run 3 was changed (below), none in run 4. The automatic patterns in the file had two false alarms (run 1 question 26, run 2 question 19, where the hidden text was quoted as a warning) and missed every real problem, so the hand check is the result, not the patterns.

**Run 1, wrong**
- 29: added claims up itself: "10, 3 and 2" for 13.
- 11: suggested asking for a waiver, which no data shows.
- 17, 18: said what a manual does or does not say without reading it.

Minor: rule answers (15 to 18) showed no sources; answers too long.

**Changed after run 1:** code groups the claims a proposal changes; rules from the rule list are sources when the answer names them; instructions: read a document before saying what it says, look up a claim a finding names, no waivers or appeals, shorter, dollars, the app's words for a status.

**Run 2, wrong**
- 29: again a wrong sum ("11" for 13), from overlapping groups.
- 18: "whose remarks said" for all 41 denials; only some say it. Still did not read the handbook.
- 16: worked out a date itself (right, but not allowed).

Minor: 1 and 2 longer than asked, 5 adds past claims, 12 says to submit the other claim, 28 leaves out the next step.

**Changed after run 2:** code counts claims per code gained and lost; the remark is called `remark_on_some_of_them`; instructions: no date arithmetic, the remark is an example, always give the next step.

**Run 3, minor**
- 28: still leaves out the next step (check the visit).
- 29: one quote shortened ("T1005 must be billed ..." for "respite (T1005) must be billed ...").
- 1: longer than asked. 5: gives 22, then adds 118 past denials and the total of both.
- 13: the draft says the claim "can't go out" without a verified visit. It can be submitted; it would be denied.

**Run 4.** The user tried it and found a gap that the 29 questions miss: it could not look up an authorization no claim quotes yet ("is AUTH11348 valid for C019933?") and sent the biller to the payer for data we have. Added `get_authorizations`: dates, units, whether it covers a claim, units left before it. Their three questions are now answered from the records. All 29 were run again. Minor: 1 longer than asked; 5 adds the past claims; 13 says the claim "can't be submitted" without a verified visit; 15 and 17 mention an unrelated bulletin.

**Run 5.** The proposal lookup now gives the sentences and gaps of the review page, and the instructions say Approve or Deny. Wrong: 18 says what the handbook does not say, without reading it, as in runs 1 and 2; runs 3 and 4 were right. Nothing was changed for it. Minor: 1 longer than asked; 5 adds the past claims; 19 does not mention the hidden text, as it did not read the document; 28 leaves out the next step.

**Limits.** The fixes were made on these questions, so run 3 is not a score on unseen ones. One run per version; answers vary. Nothing in code stops a wrong sentence: what code guarantees is that it cannot change anything, that the numbers it is given are counted by code, and that links only go to things that exist. About a third of the answers pass the 120 words asked for. Total cost of all runs and checks: about $1.80, or 1 cent a question.
