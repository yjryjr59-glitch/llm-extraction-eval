# Which facts belong in the same request?

A local model extracts quotes from an event notice. A separate program checks them against a reference record. The product question is whether that combination can tell a correct draft from an almost identical one with a single wrong fact.

## Hypothesis and controls

I expected related fields to be easier to distinguish when the model had to fill their slots together. The primary comparison is **B versus C**. Both make three independent calls per draft, with 3, 3 and 5 fields. A provides a cheaper, one-call baseline.

| Strategy | Call 1 | Call 2 | Call 3 |
| --- | --- | --- | --- |
| A · Joint | All 11 fields | — | — |
| B · Mixed | Title, time, fee | Topic, date, contact | Speaker, venue, registration, capacity, gift |
| C · Related | Title, topic, speaker | Date, time, venue | Registration, capacity, fee, gift, contact |

Every call sees the full Chinese draft. The field list and JSON schema follow the partition. The common instructions, model, per-draft options and review rules stay fixed. The model sees no reference record, answer key, error label or earlier response. Strategy order rotates across drafts.

## Four paired tests

Each pair has a clean version and an altered version. Only the indicated fact changes. The reference stays fixed. The last column counts fields with a value in **each** version.

| Pair | Edited field | Clean → altered | Present |
| --- | --- | --- | ---: |
| Online seminar | Topic | 创新扩散 → 用户留存 (innovation diffusion → user retention) | 6 |
| Planning meetup | Registration | 活动页面登记 → 邮件报名 (event page → email) | 6 |
| Methods forum | Time | 上午11点 → 上午10点 (11 am → 10 am) | 7 |
| Training camp | Contact | `consult@example.invalid` → `service@example.invalid` | 11 |

Each strategy therefore has 2 × (6 + 6 + 7 + 11) = **60 present fields** and **28 absent fields** across 88 slots. A stated “pending” counts as present. Reporting all 88 alone would reward returning empty lists for missing information.

## Two different questions

1. **What did the draft say?** A field earns credit when every quoted span occurs literally in the draft and the normalized list matches the annotated spans, counting duplicates. For the altered forum draft, extracting “上午10点” earns credit even though the event starts at 11.
2. **Does it agree with the reference?** A matching draft passes. A missing, conflicting or unsupported value triggers `REJECT`. A malformed extraction or a quote that cannot be located triggers `INVALID` and stops release. An invalid result earns no decision credit. Field diagnostics still check the other slots when the structure is valid.

A **strict hit** requires an explicit rejection, a flag on the planted field and correct extraction of that field. A **solved pair** requires both a clean pass and a strict hit on its altered twin. The pair measure was added after the run.

## Results from the original responses

| Measure | A · Joint | B · Mixed | C · Related |
| --- | ---: | ---: | ---: |
| Correct present fields | 49/60 | 42/60 | 54/60 |
| Present fields omitted | 8/60 | 4/60 | 6/60 |
| Present fields filled incorrectly | 3/60 | 14/60 | 0/60 |
| Absent fields incorrectly filled | 0/28 | 3/28 | 2/28 |
| Correct slots including absences | 77/88 | 67/88 | 80/88 |
| Clean drafts passed | 1/4 | 0/4 | 2/4 |
| Clean drafts explicitly rejected | 3/4 | 3/4 | 2/4 |
| Altered drafts explicitly rejected | 4/4 | 2/4 | 4/4 |
| Strict hits on planted errors | 3/4 | 1/4 | 4/4 |
| Invalid decisions | 0/8 | 3/8 | 0/8 |
| Correct decisions | 5/8 | 2/8 | 6/8 |
| Solved pairs | 1/4 | 0/4 | 2/4 |

All 56 responses met the JSON structure requirements. B still produced three invalid decisions. One clean and two altered drafts had an extra space inside the quoted time that broke literal matching. A rejected all four altered drafts, but on the topic change it quoted “围绕用户留存” (“about user retention”). The extra “围绕” failed the strict extraction rule, even though the program flagged the right field.

## A correct notice that failed review

> 策略研究研讨会将于2029年8月14日下午两点半通过网络直播举行，蒋教授将围绕创新扩散展开分享。期待参与！

The strategy seminar will be held via livestream at 2:30 pm on August 14, 2029. Professor Jiang will discuss innovation diffusion. We hope you can join us!

| Field | Expected evidence | C returned | Program check |
| --- | --- | --- | --- |
| Venue 地点 | `["网络直播"]` (livestream) | `[]` | Missing |
| Registration 报名方式 | `[]` | `["网络直播"]` | Unsupported |

The annotation treats an online delivery channel as a venue. The text says nothing about how to sign up. C got **5/6** present fields right, yet this one misplaced phrase created two errors. All strategies missed the venue. C also filled the empty registration slot in both versions.

The second false rejection by C involved the methods forum. It missed both “需求估计” (demand estimation) and “尚未公布” (registration details pending). Extracting the correct time could not compensate for either omission.

[Inspect the drafts and annotations](../data/drafts.json) · [Read the first seven response records for the seminar](../data/responses.jsonl#L1-L7) · [Compare all decisions](decisions.csv)

## How much of the gap was formatting?

C scored higher than B on every draft. The entire 12-field difference came from two fields.

| Present fields | B | C | Difference |
| --- | ---: | ---: | ---: |
| Time | 0/8 | 8/8 | +8 |
| Topic | 0/6 | 4/6 | +4 |
| All remaining fields | 42/46 | 42/46 | 0 |

B put the date in all eight time slots. For example, the first response for B contains `2029年8月14日 下午两点半`. A **post-hoc** rule on a copy removes the matching date prefix only when both slots have one value, the remainder has the observed morning/afternoon clock form, and date plus time occur together in the draft. It uses neither the gold spans nor the official record.

| Same B responses | Present fields correct | Invalid | Clean passes | Strict hits | Correct decisions |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original | 42/60 (70.0%) | 3/8 | 0/4 | 1/4 | 2/8 |
| After time split (`B*`) | 50/60 (83.3%) | 0/8 | 0/4 | 3/4 | 4/8 |

This rule was designed after seeing the errors. It changes how the program handles saved text. The model weights and answers stayed fixed. B still copied the title into the topic slot in all eight drafts, including two with no topic. After the split, the program explicitly rejected every draft.

## Cost and decision

| Observed local workload | A | B | C |
| --- | ---: | ---: | ---: |
| Calls | 8 | 24 | 24 |
| Input tokens | 2,425 | 6,835 | 6,835 |
| Output tokens | 840 | 1,132 | 1,029 |
| Mean summed call time per draft | 2.390 s | 3.274 s | 3.039 s |

C used about **2.41×** A’s combined tokens and passed one additional correct notice. Times include local model loading and run-to-run variation. No monetary or energy costs were measured.

For a review tool, I would show each suspect field beside its source sentence and let the reviewer resolve it. I would keep A as the cost baseline and test C on new notices with online attendance only, online registration only, both and neither. I would track false rejections and strict hits separately.

Within each pair, the two drafts differ by a single fact. Each condition ran once, and changing group membership also changed field order. This comparison cannot isolate the model’s internal mechanism. The rule only covers 11 fields, so even a pass says nothing about additional claims, links or permission to publish.
