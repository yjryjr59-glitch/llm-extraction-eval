# Can an LLM check an event notice before publication?

**AI Agent Lab · 01I** &nbsp; | &nbsp; Qwen2.5 3B · 8 fictional Chinese drafts · 56 saved responses

Qwen extracted quotes from Chinese event notices. A Python rule checked them against reference facts that Qwen never saw.

I thought the model might distinguish similar fields better if it had to fill them together. Would it put just the clock time in the time slot if the same request also asked for the date? I compared three ways to ask for the same 11 facts.

At three calls per draft, grouping related fields (C) got **54 of 60 present fields right**, compared with **42 of 60** for mixed groups (B). Using C's quotes, the review rule caught all four planted errors. It also **rejected two of the four correct drafts**.

![Joint, mixed and related extraction scored 49, 42 and 54 out of 60. The review rule passed one, zero and two clean drafts respectively.](docs/results.svg)

**Product decision.** I would use the extracted quotes to help a reviewer check a draft. I would keep publication and rejection in human hands. In this run, even the best grouping would have sent half the correct drafts back for unnecessary edits.

## Replay in one command

From the repository root, run with Python 3.9 or newer. The replay uses the standard library and the saved response text. It needs no model, network access or API key.

```sh
python3 replay.py
```

The extra row `B*` is a post-hoc check. Splitting a date prefix off the time in **the same B answers** changed the score from **42/60 (70.0%) to 50/60 (83.3%)**. There was no training or new generation.

That accounts for eight of the twelve extra fields C got right. The remaining four were topics. B copied the event title into the topic slot on every draft, so even after the time fix the rule rejected all four clean drafts.

## Inspect a failure

The phrase **通过网络直播举行** means “held via livestream.” Group C copied **网络直播** exactly, put it under **registration**, and left **venue** empty. One misplaced quote triggered two flags on a correct notice.

```sh
python3 replay.py --case implicit_theme_online
```

[Experimental design and error analysis](docs/experiment.md) · [Draft-level results](docs/decisions.csv) · [Data, tests and optional local inference](docs/reproduction.md)

## My contribution and AI assistance

I proposed splitting the task by how the fields relate to each other. My recommendation above draws on the false rejections as well as the extraction scores. An AI assistant helped turn that idea into a controlled comparison, prepare synthetic inputs, write the code, check the results and document the experiment.

These are four closely matched pairs, one run per condition and one fixed grouping per strategy. The result supports another test on unseen drafts. It gives no reliable estimate of production accuracy.
