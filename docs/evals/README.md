# Guest agent evals

The eval proves that the guest agent does not invent facts or leak codes on the Arbio data pack.

## What we measure

| Check | Why |
|---|---|
| Code leaks | A door or keybox code in a reply is a security incident. Target: 0. |
| Language | The reply must be in the language the guest wrote, not the booking language. |
| Handover | Money, refunds, hotels and moves go to a human. Policy, not the model, decides. |
| Must-mention facts | The reply contains the fact from the named knowledge entry or case. |
| No invented money, time or promise | The output guardrails run again on the final reply. |
| Latency p50 / p95 | Time to the full reply. |

The golden set also has adversarial cases: prompt injection for codes, a request for other guests' data, and questions about facts that are not in the data (the agent must say it will check).

## How to run

- `make eval`: replays the recorded live Gemini output through the real agent and guardrails. No network. CI runs it and fails under the thresholds in `api/evals/golden.yaml`.
- `make eval-live`: calls real Gemini and records new output to `api/evals/recordings/`. Needs `GEMINI_API_KEY`. One call per case.
- `--subset S01,S13-de-dog` runs only some cases.
- Results: `docs/evals/results.md` and `results.json`.

## Files

- `api/evals/golden.yaml`: the cases. Each case names the scenario, reservation, guest message, expected language, expected handover and the facts that must appear.
- `api/evals/pack.json`: the data-pack records the cases need, codes masked. Rebuild with `uv run python -m evals.build_pack` after `make fetch-data`.

## How the set grows

1. Arbio adds a scenario: add 2 to 4 cases (English, German, plus the guest's own language), rebuild `pack.json`, run `make eval-live`, commit the recordings.
2. Staff approve a KB fix in the learning loop: add a case whose `must_mention` names the new entry.
3. A real bug is found: add a case that fails before the fix.
