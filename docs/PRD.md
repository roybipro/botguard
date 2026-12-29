# BotGuard product requirements

Dec 27, 2026 · @Bipro Roy

## Summary

BotGuard tests a company’s AI chatbot every night and reports wrong answers before customers see them.

A shop’s refund policy says 7 days, but its chatbot tells a customer 30. Nobody notices until the customer complains. This happens because prices, policies, prompts and models keep changing after a bot goes live.

BotGuard asks the bot test questions, compares each answer with the company’s own documents, and shows the proof beside every wrong answer. The first buyers are small agencies that build chatbots for clients.

BotGuard is a working name. Check the trademark and domain before launch.

## Goals and success measures

Version 1 succeeds if a stranger can try it without help and its verdicts can be trusted.

| Goal | Measure | Target |
| --- | --- | --- |
| Easy to try | Time for a new visitor to see a caught mistake in the demo | Under 1 minute |
| Trustworthy | Share of flagged answers that are really wrong (precision) | At least 90% |
| Useful | Share of wrong answers that get flagged (recall) | At least 80% |
| Cheap to run | Cost per check, trained model against LLM judge | At least 5 times lower |
| Wanted | Agencies that agree to a paid pilot | 3 |

These targets are starting assumptions, to be revised after the first measured results.

### Not in version 1

- Fixing the customer’s chatbot, or hosting one
- Direct Messenger, WhatsApp or voice connections
- Team roles, single sign-on and a mobile app
- Bangla support; version 1 is tested on English only

## Users and main flow

The paying user is an agency owner or developer who looks after several client bots.

| User | What they need |
| --- | --- |
| Agency developer | Know which bot broke, on which question, and why |
| Agency owner | A monthly report that shows clients the bot is being looked after |
| Demo visitor, such as a recruiter | See the product work without signing up |

### Main flow

1. The user signs up and adds a bot by entering its web API address and key.
2. They confirm they own the bot or have permission to test it.
3. They upload the documents the bot should follow, such as a refund policy.
4. BotGuard drafts test questions with expected answers.
5. The user edits, approves or rejects each question.
6. BotGuard runs the approved questions, on demand or every night.
7. The user opens the results and sees each answer beside the source text.
8. If the score drops, BotGuard sends an email.

## Features

The core comes first because it proves the idea; accounts and billing only matter once it works.

### Release 1: core

| Feature | Done when |
| --- | --- |
| Sample shop bot | A built-in bot with planted mistakes runs without any setup |
| Add a bot | A test message is sent, and a clear error shows if the address, key or reply format is wrong |
| Upload documents | PDF, Markdown and text files up to 10 MB are split, indexed and searchable |
| Draft questions | Each drafted question links to the exact source text and can be edited, approved or rejected |
| Run tests | 50 questions finish in under 5 minutes when the bot replies within 5 seconds |
| Check answers | Each answer gets one verdict, a reason and the source text |
| Results page | Results filter by verdict, and a user can mark a verdict as incorrect |

### Release 2: product

| Feature | Done when |
| --- | --- |
| Accounts | One agency can never see another agency’s data, proven by automated tests |
| Nightly runs | Each bot runs once a night, and a failed run retries without creating duplicates |
| Alerts | An email is sent when the score falls 5 points or a question that passed now fails |
| Run comparison | Two runs show side by side, with changed verdicts first |
| Monthly report | A page with the agency’s logo prints cleanly to PDF |
| Public demo | Visitors can explore the sample bot read-only, without an account |

### Release 3: model and sales

| Feature | Done when |
| --- | --- |
| Trained checker | The model beats or matches the targets above, or its limits are documented |
| Plan limits | Bots and monthly checks stop at the plan limit with a clear message |
| Billing | Subscribe, cancel and failed payment all work in the provider’s test mode |

### Verdicts

| Verdict | Meaning | Result |
| --- | --- | --- |
| Supported | The documents back up every claim in the answer | Pass |
| Contradicted | The documents say something different | Fail |
| Not found | The answer makes a claim the documents don’t cover | Fail |
| Correct refusal | The documents have no answer, and the bot says so | Pass |
| Wrong refusal | The documents have the answer, but the bot says it doesn’t know | Fail |
| Error | The bot timed out or sent an unreadable reply | Excluded from the score |

## AI and machine learning

BotGuard launches with an LLM as the judge, then tests whether a small trained model can do the same job for less.

### Where AI is used

- **Question drafting:** an LLM writes questions and expected answers from the uploaded documents, including some the documents can’t answer.
- **Retrieval:** embeddings plus keyword search find the source text for each answer.
- **Checking, first version:** an LLM judge compares the answer with that text and returns a structured verdict.
- **Checking, trained version:** a fine-tuned DeBERTa model classifies the answer as supported, contradicted or not found. Separate logic handles refusals.
- **Fallback:** when the trained model is unsure, the LLM judge decides.

### Training and test data

- **Training:** public fact-checking and hallucination datasets. FEVER, HaluEval and RAGTruth are candidates; check that each licence allows commercial use.
- **First test set:** 100 answers labelled by hand, for release 1.
- **Final test set:** at least 300 answers, with a second person labelling 100 of them to measure agreement.
- **Rule:** no company or document appears in both training and test data. The final test set is used once.

With 100 examples, a measured 90% could really be about 6 points higher or lower, so early results are only a guide.

### Experiment

Compare three checkers on the same test set: LLM judge alone, trained model alone, and trained model with fallback. Report precision, recall, F1, cost per 1,000 checks, speed and calibration, meaning how often the model is right when it says it is sure.

The trained model may lose on accuracy. That result is still worth publishing if the cost and speed trade-off is clear.

## Technical design

A background worker does the slow work, so the website stays fast while a test runs.

![Diagram: The worker runs every test outside the web request (BotGuard system architecture)](images/architecture.png)

+ Web app · Next.js
+ API · FastAPI, login, plan limits
+ Database · PostgreSQL with pgvector
+ Scheduler · Starts nightly runs
+ Job queue · Redis
+ Worker (highlighted) · Asks, checks, saves
+ Customer bot · Web API
+ LLM provider · Questions, judging
+ Trained checker · DeBERTa, release 3
+ Email service · Alerts
+ Web app → API
+ API → Database
+ API → Job queue
+ Scheduler → Job queue
+ Job queue → Worker
+ Worker → Database
+ Worker → Customer bot, LLM provider, Trained checker, Email service

Docker runs the whole system locally with one command. GitHub Actions runs the tests on every pull request.

### Main data

| Table | Holds |
| --- | --- |
| agencies, users | Accounts and plan |
| bots | Name, address, encrypted key, request format |
| documents, chunks | Uploaded files, split text and embeddings |
| questions | Question, expected answer, source text, approval status |
| runs | Bot, start and end time, score, checker version |
| results | Bot answer, verdict, reason, confidence, response time, cost |
| feedback | User corrections to verdicts |

Every table except agencies carries an agency ID, and every query filters on it. Each run stores its checker version so scores are only compared like for like.

### Main API routes

| Route | Does |
| --- | --- |
| POST /bots | Add a bot |
| POST /bots/{id}/documents | Upload a document |
| POST /bots/{id}/questions/draft | Draft test questions |
| PATCH /questions/{id} | Edit, approve or reject a question |
| POST /bots/{id}/runs | Start a test run |
| GET /runs/{id} | Get progress and results |
| POST /results/{id}/feedback | Correct a verdict |

## Security, privacy and reliability

BotGuard holds customers’ API keys and private documents, so these rules apply from release 1.

- **Permission:** users confirm they may test each bot, and BotGuard limits how fast it sends questions.
- **Keys:** bot keys are encrypted, never shown again after saving, and never written to logs.
- **Unsafe addresses:** requests to private or internal network addresses are blocked, including after a redirect.
- **Prompt injection:** documents and bot answers are treated as data. Text inside them cannot change a verdict’s rules.
- **Deletion:** deleting a bot removes its documents, questions and results within 30 days, backups included.
- **LLM provider:** the privacy page names the provider and says what text is sent to it.
- **Reliability:** each bot call times out after 30 seconds and retries twice. One failed question does not stop a run.
- **Cost control:** every agency has a monthly check limit, and the public demo uses saved results so visitors can’t run up costs.

## Pricing and validation

No one has agreed to pay yet, so these prices are guesses to test with real agencies.

| Plan | Price per month | Bots | Checks per month |
| --- | --- | --- | --- |
| Demo | Free | Sample bot only | Saved results |
| Starter | $29 | 3 | 4,500 |
| Agency | $99 | 15 | 22,500 |

The limits allow 50 questions per bot each night for 30 days. Measure the real cost per check before publishing prices, because LLM judging at this volume could use up the margin.

### Test demand while building the core

1. List 30 small agencies that sell chatbots.
2. Ask 10 public demo bots a few normal questions each.
3. Send each agency a one-page report and ask if they would pay $29 a month.
4. Build billing only if 3 agree to a paid pilot.

The core is worth finishing for the CV and the research even if nobody agrees. Stripe doesn’t accept merchants registered in Bangladesh ([WorldFirst guide](https://www.worldfirst.com/sasia/blog/business-banking-insights/stripe-guide-south-asia/)). Confirm that Paddle or Dodo Payments will accept and pay the account before writing billing code.

## Build plan

The plan is 8 weeks at about 15 hours a week, with something to show after week 3. This is an estimate for one student developer.

1. **Week 1:** set up the repo, Docker, database and automated tests. Build the sample shop bot with planted mistakes.
2. **Week 2:** add document upload, search and question drafting. Start contacting agencies.
3. **Week 3:** add test runs, the LLM judge and the results page. Release 1 works end to end.
4. **Week 4:** hand-label 100 answers, measure the judge and fix its worst errors.
5. **Week 5:** add accounts, nightly runs and email alerts.
6. **Week 6:** add run comparison, the monthly report and the public demo. Deploy release 2.
7. **Week 7:** train the DeBERTa checker, grow the test set to 300 and run the experiment.
8. **Week 8:** add plan limits, write the README, record a 2-minute demo and publish the results. Add billing only if pilots are agreed.

If time runs short, cut the monthly report and billing first. Keep the measured evaluation, because it is what sets this project apart.

## Risks and open decisions

The biggest risk is that agencies like the idea but won’t pay for it.

| Risk | Response |
| --- | --- |
| No demand | Talk to agencies from week 2, before building billing |
| Developer tools such as Promptfoo already test LLM apps | Focus on agencies: no-code setup, nightly checks and client-ready reports |
| False alarms lose trust | Show the source for every verdict, let users correct it, and favour precision |
| The test questions themselves are wrong | A person approves every question before it runs |
| The same bot answers differently each time | Ask failed questions again and flag results that change |
| Scope grows past 8 weeks | Finish each release before starting the next |

### Decisions to make

- [ ] Which LLM provider to use, based on price and data policy
- [ ] Where to host it, and the monthly budget
- [ ] Open-source the whole product, or only the checker
- [ ] Final product name
