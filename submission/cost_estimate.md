# Cost estimate

| | |
|---|---|
| Model | `gpt-6-luna` (OpenAI), prompt `explain_v2` |
| Run date | 7 December 2026 |
| Questions in the run log | 11 AI answers (5 with prompt v1, 6 with prompt v2) + 2 runs without AI (`logs/run_log.jsonl`) |
| Price (standard tier) | **USD 0.10 per 1M input tokens, USD 0.50 per 1M output tokens** |
| Pricing source | OpenAI API pricing page, https://developers.openai.com/api/docs/pricing, read 7 December 2026. Several independent price trackers list the same standard rate. The OpenAI page also shows a lower USD 0.05 / 0.25 row whose tier (batch or flex) is not clearly labelled; we use the higher standard rate so the estimate is not too low. |

## Tokens per question (from `logs/`)

Prompt v2 (the current one), 6 calls on 4 products:

| | Average | Range |
|---|---|---|
| Input tokens | 10,294 | 10,061 to 11,201 |
| Output tokens (incl. the model's reasoning) | 3,797 | 3,449 to 4,262 |
| Time | 17.9 s | 15.2 to 21.8 s |

The input is the prompt (about 1,100 tokens) plus the evidence for one product: only the items that
changed, and only this year's reasons and next year's quotes (no price history, no file paths).
Products with more items or more mid-year changes cost a little more.

## Cost of one question

10,294 x 0.10 / 1,000,000 + 3,797 x 0.50 / 1,000,000 = 0.00103 + 0.00190 = **USD 0.0029 (about RM 0.013)**

Check against the run log: the six v2 calls cost USD 0.0176 in total, **USD 0.00293 on average**
(the program multiplies each call's actual token counts by the same prices). Difference from the estimate: 0%.

## Cost per month

Assumption: 12 finished products. Distributor and customer questions come mostly after the yearly price
change (January) and after mid-year changes. We assume **about 100 questions in a normal month and 300 in
a peak month**, with procurement re-asking after each new supplier price list.

| Volume | Cost per month |
|---|---|
| 100 questions (normal) | USD 0.29 (about RM 1.25) |
| 300 questions (January peak) | USD 0.88 (about RM 3.80) |
| 1,000 questions (far above expected) | USD 2.93 |

The AI cost is negligible next to the staff time saved (see the time-saved table in the README).
The second model in the evaluation is about 20 times more expensive per token; see `evaluation.md`.

## Failure and load

- If the AI is slow (over 60 s), unavailable or the key is rejected, the user still gets the full comparison
  and every supplier reason, grouped by keyword, with a clear banner (tested in `tests/test_ai.py`).
- The comparison itself (no AI) takes under 1 second per product. The data are loaded once and cached.
- The program runs on each procurement user's own PC, so load is one user per installation. Each
  question needs one AI call of about 18 s; OpenAI's rate limits for a normal paid account allow far more
  than a procurement team of 5 to 10 people would send.
