# Reproduce the analysis

## Offline replay

Use Python 3.9+ from the repository root. All commands in this section run offline with the standard library.

```sh
python3 replay.py
python3 replay.py --case implicit_theme_online
python3 replay.py --json
python3 -m unittest discover -s tests -v
python3 report.py
```

The first command should return 49/60, 42/60 and 54/60 for A, B and C. The diagnostic row `B*` should return 50/60. The case view shows extraction errors and reference conflicts for both versions. JSON output includes all fields and the original token counts and call times. The last command regenerates [the figure](results.svg) and [the CSV](decisions.csv) from the archive. The CSV has 24 original decisions and eight post-hoc rows marked `post_hoc=True`. Filter those eight out for the primary comparison.

## What is preserved

The source is one completed local run on 22 December 2026. All events, notices and contact details are fictional. The archived data has three parts.

| File | Contents |
| --- | --- |
| [drafts.json](../data/drafts.json) | Chinese drafts in run order, fictional reference facts, gold quotes, edited field, sampling options and strategy order |
| [protocol.json](../data/protocol.json) | Qwen tag and digest, field partitions and seven original Chinese system prompts |
| [responses.jsonl](../data/responses.jsonl) | One row per call, with the original unmodified response string, input and output token counts, and elapsed seconds |

The instruction asks for the shortest complete, literal spans from the draft. An absent field takes an empty array. The model should avoid inference, normalization and review decisions. A strict JSON schema specifies the fields for each call.

| Chinese key | Meaning | Chinese key | Meaning |
| --- | --- | --- | --- |
| 活动名称 | Event title | 主题 | Topic |
| 日期 | Date | 时间 | Time |
| 讲者 | Speaker | 地点 | Venue or delivery channel |
| 报名方式 | Registration method | 名额 | Capacity |
| 费用 | Fee | 赠品 | Gift |
| 联系方式 | Contact | | |

[replay.py](../replay.py) joins by `case`, `variant`, `group` and zero-based `subset_index`. Missing, duplicate and unexpected calls stop the replay. Malformed model JSON in a recorded call yields an invalid decision. The replay rebuilds the scores from text. It reads no precomputed marks or verdicts.

[scoring.py](../scoring.py) contains the original experiment’s closed-field checks in standalone form. It checks for literal quotes before comparing normalized values. The comparison handles Unicode width, whitespace, punctuation, Chinese date and clock forms, and phrases meaning “pending.” These rules cover a narrow set of expressions. A generic date parser or a broader definition of an acceptable quote could change the numbers.

The original script loaded earlier experiments in the order 01I → 01H → 01G → 01F → 01E → 01C. The reusable pieces were the prompt and schema, extraction checks, normalization, review rule and request format. This repository contains those pieces and the 01I records only. It omits earlier corpora, runtime context arrays, machine logs and model weights.

The [tests](../tests) check the original ordered requests and response strings against separate fingerprints, verify each one-fact edit and pass perfect extractions through all 24 draft/strategy combinations. Those 24 checks validate the program and contribute no model observations. Tests also cover missing calls, malformed subsets and a simulated local service failure.

## Optional new inference

This path is independent of the replay. It assumes an existing local Ollama service on `127.0.0.1:11434` with the original model already available. The script checks the tag `qwen2.5:3b` and digest `357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b` before generation. It has no model download step or remote fallback.

Preview the request count without contacting Ollama.

```sh
python3 rerun.py
```

To perform **56 new local model calls** on the eight synthetic drafts, explicitly run the following command.

```sh
python3 rerun.py --generate
```

[rerun.py](../rerun.py) rebuilds the JSON schemas and sends independent, non-streaming requests in the recorded order. Temperature is 0.3, context size 4,096 and output limit 600. Seeds 12100–12103 are shared within each pair. The prompts contain the draft and extraction instructions only.

A successful run prints a `python3 replay.py --responses …` command with its new file under `runs/`. Use that exact command to score the new responses separately. The runner stops on request failure and preserves any partial file. The archived responses stay untouched. Matching the tag, digest and seeds does not guarantee identical generations or timings across runtimes. The published figures here use only the saved run.
