"""Re-score saved 01I responses locally. No model, network, or third-party packages."""

import argparse
import json
from pathlib import Path

from scoring import assemble, evaluate, split_time, unique_keys

DATA = Path(__file__).resolve().parent / "data"
ARCHIVE = DATA / "responses.jsonl"
LABELS = {"A": "Joint", "B": "Mixed", "C": "Related", "B*": "Time split"}
FIELD_NAMES = {
    "活动名称": "Title", "主题": "Topic", "日期": "Date", "时间": "Time",
    "讲者": "Speaker", "地点": "Venue", "报名方式": "Registration",
    "名额": "Capacity", "费用": "Fee", "赠品": "Gift", "联系方式": "Contact",
}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)


def load(path=ARCHIVE):
    drafts = read_json(DATA / "drafts.json")
    parts = read_json(DATA / "protocol.json")["partitions"]
    responses = []
    for line in path.read_text(encoding="utf-8").split("\n"):
        if not line.strip():
            continue
        responses.append(json.loads(line, object_pairs_hook=unique_keys))
    return drafts, parts, responses


def index_calls(drafts, parts, responses):
    """Join on stable IDs. Never silently drop a failed or duplicated call."""
    expected = set()
    for item in drafts:
        for group, subsets in parts.items():
            fields = [f for subset in subsets for f in subset]
            if sorted(fields) != sorted(item["gold_extraction"]):
                raise ValueError(f"Invalid field partition in {group}")
            for index in range(len(subsets)):
                key = item["case"], item["variant"], group, index
                if key in expected:
                    raise ValueError(f"Duplicate draft: {key[:2]}")
                expected.add(key)

    calls = {}
    for row in responses:
        key = row["case"], row["variant"], row["group"], row["subset_index"]
        if type(key[-1]) is not int or key not in expected or key in calls:
            raise ValueError(f"Unexpected or duplicate response: {key}")
        if not isinstance(row["response"], str):
            raise ValueError(f"Missing response text: {key}")
        calls[key] = row
    missing = expected - calls.keys()
    if missing:
        raise ValueError(f"Incomplete run: {len(missing)} calls missing")
    return calls


def summarize(rows):
    fields = [field for row in rows for field in row["fields"].values()]
    present = [f for f in fields if f["gold"]]
    clean = [r for r in rows if r["variant"] == "clean"]
    bad = [r for r in rows if r["variant"] == "bad"]
    passed = {r["case"] for r in clean if r["decision"] == "PASS"}
    rejected = sum(r["decision"] == "REJECT" for r in bad)
    hits = {r["case"] for r in bad if r["strict_hit"]}
    return dict(
        present=len(present), correct_present=sum(f["correct"] for f in present),
        total=len(fields), correct_all=sum(f["correct"] for f in fields),
        omitted=sum(f["quotes"] == [] for f in present),
        false_fills=sum(not f["gold"] and bool(f["quotes"]) for f in fields),
        clean=len(clean), clean_pass=len(passed),
        clean_reject=sum(r["decision"] == "REJECT" for r in clean),
        bad=len(bad), bad_reject=rejected, strict_hits=len(hits),
        invalid=sum(r["decision"] == "INVALID" for r in rows),
        correct_decisions=len(passed) + rejected, pairs_solved=len(passed & hits),
    )


def replay(drafts, parts, responses):
    calls = index_calls(drafts, parts, responses)
    results = {g: [] for g in LABELS}
    for item in drafts:
        for group, subsets in parts.items():
            texts = [calls[item["case"], item["variant"], group, i]["response"]
                     for i in range(len(subsets))]
            extracted = assemble(subsets, texts)
            results[group].append(evaluate(item, extracted))
            if group == "B":
                adjusted = split_time(item["draft"], extracted)
                results["B*"].append(evaluate(item, adjusted))

    summary = {g: summarize(rows) for g, rows in results.items()}
    for group in parts:
        group_calls = [r for r in responses if r["group"] == group]
        summary[group].update(
            calls=len(group_calls),
            input_tokens=sum(r["input_tokens"] for r in group_calls),
            output_tokens=sum(r["output_tokens"] for r in group_calls),
            wall_seconds=round(sum(r["wall_seconds"] for r in group_calls), 6),
        )
    return {"summary": summary, "results": results}


def show_summary(summary):
    print("Group          Present fields    Clean PASS    Bad REJECT   Strict hits   Invalid   Correct decisions")
    for group, s in summary.items():
        correct, total = s["correct_present"], s["present"]
        n = s["clean"] + s["bad"]
        print(f"{group:2} {LABELS[group]:11} {correct}/{total} {correct/total:6.1%}"
              f"        {s['clean_pass']}/{s['clean']}           {s['bad_reject']}/{s['bad']}"
              f"           {s['strict_hits']}/{s['bad']}         {s['invalid']}/{n}"
              f"         {s['correct_decisions']}/{n}")
    print("B* reuses B after splitting date prefixes from times. No new inference.")


def show_case(drafts, results, case):
    for item in drafts:
        if item["case"] != case:
            continue
        print(f"\n{case} / {item['variant']}\n{item['draft']}")
        for group, rows in results.items():
            row = next(r for r in rows if (r["case"], r["variant"]) == (case, item["variant"]))
            print(f"  {group:2} {row['decision']}")
            for name, field in row["fields"].items():
                show_time = group == "B*" and name == "时间"
                if show_time or not field["correct"] or field["check"] not in ("MATCH", "ABSENT_OK"):
                    source = "after_split" if show_time else "model"
                    print(f"     {FIELD_NAMES[name]} ({name})  {source}={field['quotes']}"
                          f"  draft={field['gold']}"
                          f"  reference={item['official'].get(name)!r}  {field['check']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--responses", type=Path, default=ARCHIVE, help="Alternative complete JSONL run")
    view = parser.add_mutually_exclusive_group()
    view.add_argument("--json", action="store_true", help="Emit all field checks and run totals")
    view.add_argument("--case", help="Trace one case pair by ID")
    args = parser.parse_args()
    try:
        drafts, parts, responses = load(args.responses)
        report = replay(drafts, parts, responses)
    except (KeyError, OSError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return
    if args.case and args.case not in {d["case"] for d in drafts}:
        parser.error("Unknown case ID. See data/drafts.json")
    print(f"Offline replay of {len(responses)} saved responses from {args.responses.name}")
    show_summary(report["summary"])
    if args.case:
        show_case(drafts, report["results"], args.case)


if __name__ == "__main__":
    main()
