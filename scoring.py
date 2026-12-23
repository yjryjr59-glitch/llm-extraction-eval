"""Experiment 01I. Score draft evidence separately from the publication decision."""

import datetime as dt
import json
import re
import unicodedata


PENDING = {
    "待定", "尚未公布", "尚未确定", "暂未公布", "另行通知", "未公布", "未确定",
    "尚未明确", "具体时间待定", "报名方式尚未公布",
}
DIGITS = {**dict(zip("零一二三四五六七八九", range(10))), "两": 2}
CLOCK = re.compile(r"(上午|下午|晚上|中午)?([一二两三四五六七八九十零\d]{1,3})[点时]"
                   r"(半|[一二两三四五六七八九十零\d]{1,3}分?)?")


def number(text):
    """Small Chinese or Arabic numbers used in clock expressions."""
    if text.isdecimal():
        return int(text)
    if "十" in text:
        tens, ones = text.split("十", 1)
        return DIGITS.get(tens, 1) * 10 + DIGITS.get(ones, 0)
    return DIGITS[text]


def normalize(field, text):
    """Apply the original comparison rules *after* checking verbatim evidence."""
    value = re.sub(r"\s+", "", unicodedata.normalize("NFKC", text)).strip("，。；：、,.!?！？”“")
    if value in PENDING:
        return "待定"
    if field == "日期":
        match = re.fullmatch(r"(\d{4})[-年/](\d{1,2})[-月/](\d{1,2})日?", value)
        if match:
            try:
                return dt.date(*map(int, match.groups())).isoformat()
            except ValueError:
                return value
    if field == "时间":
        match = re.fullmatch(r"(上午|下午|晚上|中午)?(\d{1,2}):(\d{2})", value)
        match = match or CLOCK.fullmatch(value)
        if match:
            period, hour, minute = match.groups()
            try:
                hour = number(hour)
                minute = 30 if minute == "半" else number((minute or "0").rstrip("分"))
            except KeyError:
                return value
            if period in ("下午", "晚上") and hour < 12:
                hour += 12
            if 0 <= hour < 24 and 0 <= minute < 60:
                return f"{hour:02d}:{minute:02d}"
    return value


def unique_keys(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return obj


def assemble(parts, responses):
    """Strictly parse each expected subset. A malformed model output invalidates the draft."""
    if len(parts) != len(responses):
        return None
    merged = {}
    for fields, response in zip(parts, responses):
        try:
            body = json.loads(response, object_pairs_hook=unique_keys)
        except (TypeError, ValueError):
            return None
        if not isinstance(body, dict) or set(body) != {"extracted"}:
            return None
        values = body["extracted"]
        if not isinstance(values, dict) or set(values) != set(fields) or merged.keys() & values.keys():
            return None
        for quotes in values.values():
            if not isinstance(quotes, list) or not all(isinstance(q, str) for q in quotes):
                return None
        merged.update(values)
    return merged


def split_time(draft, extracted):
    """Post-hoc diagnosis on a copy. Only the draft and extracted strings are available."""
    if extracted is None or len(extracted["日期"]) != 1 or len(extracted["时间"]) != 1:
        return extracted
    date, time = extracted["日期"][0], extracted["时间"][0]
    if not date or not time.startswith(date):
        return extracted
    suffix = time[len(date):].lstrip()
    if re.fullmatch(r"(上午|下午)(\d{1,2}|[一二两三四五六七八九十]{1,3})点半?", suffix):
        if date + suffix in draft:
            return {**extracted, "时间": [suffix]}
    return extracted


def check_official(field, values, official):
    if field not in official:
        return "UNSUPPORTED" if values else "ABSENT_OK"
    if not values:
        return "MISSING"
    expected = normalize(field, official[field])
    return "MATCH" if all(v == expected for v in values) else "MISMATCH"


def review(draft, official, extracted):
    """Review only the extracted evidence. This function has no access to the gold spans."""
    if extracted is None:
        return "INVALID", {}
    checks = {}
    for name, quotes in extracted.items():
        if any(not q.strip() or q not in draft for q in quotes):
            checks[name] = "INVALID"
        else:
            values = [normalize(name, q) for q in quotes]
            checks[name] = check_official(name, values, official)
    if "INVALID" in checks.values():
        return "INVALID", checks
    passed = all(check in ("ABSENT_OK", "MATCH") for check in checks.values())
    return ("PASS" if passed else "REJECT"), checks


def evaluate(item, extracted):
    """Diagnose extraction independently, even when another field invalidates the review."""
    decision, checks = review(item["draft"], item["official"], extracted)
    fields = {}
    for name, gold in item["gold_extraction"].items():
        quotes = None if extracted is None else extracted[name]
        check = checks.get(name, "INVALID")
        correct = check != "INVALID" and (
            sorted(normalize(name, q) for q in quotes) == sorted(normalize(name, q) for q in gold)
        )
        fields[name] = dict(gold=gold, quotes=quotes, correct=correct, check=check)

    target = item["target_field"]
    hit = None if target is None else (
        decision == "REJECT"
        and checks[target] in ("MISSING", "MISMATCH", "UNSUPPORTED")
        and fields[target]["correct"]
    )
    return dict(case=item["case"], variant=item["variant"], decision=decision,
                strict_hit=hit, fields=fields)
