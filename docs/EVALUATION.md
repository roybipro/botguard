# Evaluation

BotGuard is only useful if its verdicts can be trusted. The PRD's targets are at least 90% precision (flagged answers that are really wrong) and 80% recall (wrong answers that get flagged).

**No accuracy has been measured yet.** The sample shop shows that the parts work together. It says nothing about accuracy, because the rules were written with those questions in view.

## Next step: label 100 answers by hand

Collect real answers from bots you may test, and label each one yourself. Do not let a model write the labels, because that would only measure whether two models agree. Keep companies in this set out of any later training data.

Save them as one JSON object per line. The file is not in the repository, because real answers may be private.

```json
{"question": "How long do I have to return an item?", "expected_answer": "7 days.", "answerable": true, "bot_answer": "You have 30 days.", "evidence": ["You can return an unused item within 7 days."], "label": "contradicted"}
```

`answerable` says whether the documents hold the answer. `evidence` is the source text. `label` is any verdict except `error`.

## Measure

From `backend/`:

```bash
uv run botguard evaluate labels.jsonl
```

Set `BOTGUARD_LLM_PROVIDER` first to choose the checker. This prints precision, recall, cost per 1,000 checks and which verdicts were confused. With `anthropic`, it makes one paid request per line.

This measures the judge with the right evidence in front of it. It does not measure search. Check that separately by looking at results where the wrong source text is shown.

With 100 answers, a measured 90% could really be about 6 points higher or lower.
