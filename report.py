"""Rebuild the public figure and per-draft table from the archived strings only."""

import csv
import io
from pathlib import Path

from replay import LABELS, load, replay

DOCS = Path(__file__).resolve().parent / "docs"
CASES = {
    "implicit_theme_online": "Online",
    "registration_no_topic_contact": "Meetup",
    "time_conflict_pending": "Forum",
    "full_fields_contact_conflict": "Camp",
}
COLORS = {
    "PASS": ("#cef1e5", "#075847"),
    "REJECT": ("#fae4d9", "#913713"),
    "INVALID": ("#e6e8ee", "#454e66"),
}


def decisions(report):
    output = io.StringIO()
    table = csv.writer(output, lineterminator="\n")
    table.writerow(["case", "variant", "group", "correct_present", "present", "false_fills",
                    "expected", "decision", "strict_hit", "post_hoc"])
    for group, rows in report["results"].items():
        for row in sorted(rows, key=lambda r: (r["case"], r["variant"] == "bad")):
            fields = list(row["fields"].values())
            present = [f for f in fields if f["gold"]]
            table.writerow([row["case"], row["variant"], group,
                            sum(f["correct"] for f in present), len(present),
                            sum(bool(f["quotes"]) and not f["gold"] for f in fields),
                            "PASS" if row["variant"] == "clean" else "REJECT",
                            row["decision"], row["strict_hit"], group == "B*"])
    return output.getvalue()


def figure(report):
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="322" viewBox="0 0 1080 322" '
        'font-family="Arial, Helvetica, sans-serif" fill="#172c40">',
        '<title>Field extraction across eight drafts and decisions on the four clean drafts</title>',
        '<rect width="1080" height="322" fill="#f7f9fb"/>',
    ]

    def text(x, y, label, size=18, weight=400, color="#172c40", anchor="start"):
        svg.append(f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" '
                   f'font-weight="{weight}" text-anchor="{anchor}">{label}</text>')

    def rect(x, y, width, height, color, radius=0):
        svg.append(f'<rect x="{x}" y="{y}" width="{width}" height="{height}" '
                   f'rx="{radius}" fill="{color}"/>')

    gray = "#526378"
    text(28, 38, "Grouping", 21, 700)
    text(212, 38, "Present fields correct", 21, 700)
    text(597, 38, "Clean draft decisions", 21, 700)
    text(28, 70, "Calls per draft", 17, color=gray)
    text(212, 70, "All eight drafts", 17, color=gray)
    for i, label in enumerate(CASES.values()):
        text(644 + 105 * i, 70, label, 17, color=gray, anchor="middle")
    text(1030, 70, "Pass", 17, color=gray, anchor="middle")

    for i, group in enumerate("ABC"):
        s = report["summary"][group]
        y = 122 + 76 * i
        rect(28, y - 37, 1024, 1, "#d7dee7")
        text(28, y, f"{group}   {LABELS[group]}", 21, 700)
        count = s["calls"] // (s["clean"] + s["bad"])
        text(28, y + 22, "1 call" if count == 1 else f"{count} calls", 16, color=gray)
        ratio = s["correct_present"] / s["present"]
        rect(212, y - 8, 250, 18, "#dce3ed", 3)
        rect(212, y - 8, round(250 * ratio, 2), 18, "#2360a1", 3)
        text(478, y, f'{s["correct_present"]}/{s["present"]}', 21, 700)
        text(478, y + 22, f"{ratio:.1%}", 16, color=gray)
        clean = {r["case"]: r["decision"] for r in report["results"][group] if r["variant"] == "clean"}
        for j, case in enumerate(CASES):
            decision = clean[case]
            bg, fg = COLORS[decision]
            x = 644 + 105 * j
            rect(x - 48, y - 17, 96, 39, bg, 5)
            text(x, y + 9, decision.title(), 18, 700, fg, "middle")
        text(1030, y + 9, f'{s["clean_pass"]}/{s["clean"]}', 20, 700, anchor="middle")
    return "\n".join(svg + ["</svg>", ""])


if __name__ == "__main__":
    results = replay(*load())
    (DOCS / "results.svg").write_bytes(figure(results).encode("utf-8"))
    (DOCS / "decisions.csv").write_bytes(decisions(results).encode("utf-8"))
