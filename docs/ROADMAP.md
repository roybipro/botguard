# Roadmap

The full plan is in the [PRD](PRD.md).

## Release 1: core

| Feature | State |
| --- | --- |
| Sample shop bot | Done |
| Add a bot, with clear errors | Done |
| Upload, split, index and search documents | Done. 10 MB of plain text is slow to index |
| Draft, edit, approve and reject questions | Done. The Claude provider is tested only with fake replies |
| Run tests | Done. 50 questions took 58 seconds with a 5-second bot and a 3-second judge, both simulated |
| Check answers with a verdict, reason and source | Done, with the same note about the Claude provider |
| Results page with filters and corrections | Done |
| First test set: 100 answers labelled by hand | **To do**, by a person. See [Evaluation](EVALUATION.md) |

Before calling release 1 finished: run it once with a real LLM key, label the 100 answers, measure the judge and fix its worst errors.

## Release 2: product

Accounts, nightly runs, email alerts, run comparison, monthly report and public demo. Also from the PRD's risks: ask failed questions again, and flag results that change.

Where to start: replace `current_agency()` in `backend/botguard/api/deps.py`. Every route already filters by agency.

## Release 3: model and sales

Trained checker, plan limits and billing. The monthly check limit works already, but deleting a bot gives its checks back, so billing needs its own usage record.

## Open decisions

These belong to the owner:

- [ ] Which LLM provider to use. Claude is built first, and others can be added
- [ ] Where to host it, and the monthly budget
- [ ] Whether to open-source everything or only the checker. This decides the licence
- [ ] The final product name, after a trademark and domain check
