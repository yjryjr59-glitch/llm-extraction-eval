"""Offline checks on the archived experiment and the rules behind the scores."""

import hashlib
import json
import unittest

from replay import load, replay
from scoring import assemble, evaluate, split_time


class ReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.drafts, cls.parts, cls.calls = load()
        cls.report = replay(cls.drafts, cls.parts, cls.calls)
        cls.results = cls.report["results"]

    def test_original_response_text_in_execution_order(self):
        texts = [call["response"] for call in self.calls]
        self.assertEqual(len(texts), 56)
        packed = json.dumps(texts, ensure_ascii=False, separators=(",", ":"))
        self.assertEqual(
            hashlib.sha256(packed.encode("utf-8")).hexdigest(),
            "907381d0074a837776951f8c739ad63fa225efb38e25bae282aa6e6ce9c7b9ad",
        )

    def test_reproduce_scores_and_decisions(self):
        metrics = ("correct_present", "correct_all", "omitted", "false_fills", "clean_pass",
                   "clean_reject", "bad_reject", "strict_hits", "invalid", "correct_decisions")
        expected = {
            "A":  (49, 77, 8, 0, 1, 3, 4, 3, 0, 5),
            "B":  (42, 67, 4, 3, 0, 3, 2, 1, 3, 2),
            "C":  (54, 80, 6, 2, 2, 2, 4, 4, 0, 6),
            "B*": (50, 75, 4, 3, 0, 4, 4, 3, 0, 4),
        }
        for group, counts in expected.items():
            with self.subTest(group=group):
                s = self.report["summary"][group]
                self.assertEqual((s["present"], s["total"], s["clean"], s["bad"]), (60, 88, 4, 4))
                self.assertEqual(tuple(s[k] for k in metrics), counts)

    def test_pairs_change_one_fact_and_share_a_reference(self):
        pairs = {(d["case"], d["variant"]): d for d in self.drafts}
        self.assertEqual(len(pairs), 8)
        for case in {d["case"] for d in self.drafts}:
            clean, bad = pairs[case, "clean"], pairs[case, "bad"]
            self.assertEqual(clean["official"], bad["official"])
            a, b = clean["gold_extraction"], bad["gold_extraction"]
            target = bad["target_field"]
            self.assertEqual([f for f in a if a[f] != b[f]], [target])
            self.assertEqual(clean["draft"].replace(a[target][0], b[target][0], 1), bad["draft"])

    def test_perfect_extractions_through_all_24_merges(self):
        for draft in self.drafts:
            gold = draft["gold_extraction"]
            for group, parts in self.parts.items():
                with self.subTest(case=draft["case"], variant=draft["variant"], group=group):
                    texts = [json.dumps({"extracted": {f: gold[f] for f in part}}) for part in parts]
                    merged = assemble(parts, texts)
                    self.assertEqual(merged, gold)
                    row = evaluate(draft, merged)
                    self.assertTrue(all(f["correct"] for f in row["fields"].values()))
                    bad = draft["variant"] == "bad"
                    self.assertEqual(row["decision"], "REJECT" if bad else "PASS")
                    self.assertIs(row["strict_hit"], True if bad else None)

    def test_verbatim_livestream_in_the_wrong_field_rejects_a_clean_draft(self):
        row = next(r for r in self.results["C"]
                   if r["case"] == "implicit_theme_online" and r["variant"] == "clean")
        self.assertEqual(row["decision"], "REJECT")
        self.assertEqual(row["fields"]["地点"]["check"], "MISSING")
        registration = row["fields"]["报名方式"]
        self.assertEqual(registration["quotes"], ["网络直播"])
        self.assertEqual(registration["check"], "UNSUPPORTED")

    def test_rejection_alone_is_not_a_strict_hit(self):
        row = next(r for r in self.results["A"]
                   if r["case"] == "implicit_theme_online" and r["variant"] == "bad")
        self.assertEqual(row["decision"], "REJECT")
        self.assertEqual(row["fields"]["主题"]["quotes"], ["围绕用户留存"])
        self.assertFalse(row["strict_hit"])

    def test_only_the_eight_time_fields_change(self):
        for raw, adjusted in zip(self.results["B"], self.results["B*"]):
            a, b = raw["fields"], adjusted["fields"]
            self.assertEqual([k for k in a if a[k] != b[k]], ["时间"])
            self.assertFalse(a["时间"]["correct"])
            self.assertTrue(b["时间"]["correct"])

    def test_time_split_leaves_title_confusion_and_all_clean_rejections(self):
        for row in self.results["B*"]:
            fields = row["fields"]
            self.assertEqual(fields["主题"]["quotes"], fields["活动名称"]["gold"])
            self.assertFalse(fields["主题"]["correct"])
            if row["variant"] == "clean":
                self.assertEqual(row["decision"], "REJECT")

    def test_archived_workload_counts_each_call_once(self):
        expected = {
            "A": (8, 2425, 840, 2.390),
            "B": (24, 6835, 1132, 3.274),
            "C": (24, 6835, 1029, 3.039),
        }
        summary = self.report["summary"]
        for group, usage in expected.items():
            row = summary[group]
            observed = (row["calls"], row["input_tokens"], row["output_tokens"],
                        round(row["wall_seconds"] / len(self.drafts), 3))
            self.assertEqual(observed, usage)
        workload = {"calls", "input_tokens", "output_tokens", "wall_seconds"}
        self.assertTrue(workload.isdisjoint(summary["B*"]))

    def test_time_split_requires_one_date_and_time_and_joint_evidence(self):
        values = {"日期": ["8月14日"], "时间": ["8月14日 下午两点半"]}
        draft = "8月14日下午两点半"
        self.assertEqual(split_time(draft, values)["时间"], ["下午两点半"])
        self.assertEqual(values["时间"], ["8月14日 下午两点半"])
        self.assertEqual(split_time("8月14日，下午两点半", values), values)
        multiple = {**values, "日期": ["8月14日", "8月15日"]}
        self.assertEqual(split_time(draft, multiple), multiple)
        unsupported = {**values, "时间": ["8月14日14:30"]}
        self.assertEqual(split_time("8月14日14:30", unsupported), unsupported)

    def test_join_uses_ids_and_requires_exactly_one_of_each_call(self):
        self.assertEqual(replay(self.drafts, self.parts, self.calls[::-1]), self.report)
        for rows in (self.calls[:-1], self.calls + self.calls[:1]):
            with self.assertRaises(ValueError):
                replay(self.drafts, self.parts, rows)

    def test_malformed_subsets_fail_closed(self):
        for response in ('{}', '{"extracted":{"x":[]}}', '{"extracted":{"时间":"12"}}',
                         '{"extracted":{"时间":[],"时间":[]}}'):
            self.assertIsNone(assemble([["时间"]], [response]))
        self.assertEqual(evaluate(self.drafts[0], None)["decision"], "INVALID")

    def test_normalization_cannot_rescue_a_nonverbatim_quote(self):
        draft = next(d for d in self.drafts
                     if d["case"] == "implicit_theme_online" and d["variant"] == "clean")
        rewritten = {**draft["gold_extraction"], "时间": ["14:30"]}
        row = evaluate(draft, rewritten)
        self.assertFalse(row["fields"]["时间"]["correct"])
        self.assertEqual(row["decision"], "INVALID")

    def test_present_field_gap_is_all_time_and_topic(self):
        changes = {}
        for mixed, related in zip(self.results["B"], self.results["C"]):
            delta = 0
            for key, field in mixed["fields"].items():
                if field["gold"]:
                    diff = related["fields"][key]["correct"] - field["correct"]
                    delta += diff
                    if diff:
                        changes[key] = changes.get(key, 0) + diff
            self.assertGreater(delta, 0)
        self.assertEqual(changes, {"时间": 8, "主题": 4})

    def test_saved_chart_and_csv_match_replay(self):
        from report import DOCS, decisions, figure

        self.assertEqual(figure(self.report), (DOCS / "results.svg").read_text(encoding="utf-8"))
        self.assertEqual(decisions(self.report), (DOCS / "decisions.csv").read_text(encoding="utf-8"))
