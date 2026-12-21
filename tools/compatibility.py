"""Regenerate the public summary from the vehicle register and plugin configuration."""
import argparse
import csv
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIELDS = ("dsc", "lmv", "egs", "eme")
START = "<!-- vehicles:start -->"
END = "<!-- vehicles:end -->"


def load():
    groups = defaultdict(list)
    ids = set()
    with (ROOT / "VEHICLES.csv").open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            key = row["id"]
            if not key or key in ids or None in row or None in row.values():
                raise ValueError(f"Duplicate ID or malformed record: {key}")
            ids.add(key)
            if row["evidence"] not in {"cycle", "read", "owner", "pending", "developer"}:
                raise ValueError(f"Invalid evidence: {key}")
            if not re.fullmatch(r"[A-Z]\d\d|Unknown", row["chassis"]):
                raise ValueError(f"Invalid chassis: {key}")
            if not re.fullmatch(r"(?:https://github[.]com/SFGtoha/NBTxDrive/issues/\d+(?:#issuecomment-\d+)?)?", row["source"]):
                raise ValueError(f"Invalid source: {key}")
            if not re.fullmatch(r"(?:\d{4}(?:-(?:0[1-9]|1[0-2]))?)?", row["year"]):
                raise ValueError(f"Invalid year: {key}")
            for field in FIELDS:
                if row[field] and not re.fullmatch("[0-9A-F]{6}", row[field]):
                    raise ValueError(f"Invalid {field}: {key}")
            if row["evidence"] != "developer":
                groups[{"F10": "F10 / F11", "F11": "F10 / F11"}.get(row["chassis"], row["chassis"])].append(row)
    return groups


def profiles():
    source = (ROOT / "src/diagnostics/compatibility.hpp").read_text(encoding="utf8")
    block = source.split("verified[] = {", 1)[1].split("};", 1)[0]
    rows = []
    for line in block.splitlines():
        line = line.partition("//")[0].strip()
        if not line:
            continue
        match = re.fullmatch(r"\{([^{}]+)\},?", line)
        if not match:
            raise ValueError(line)
        ids = tuple(int(item.strip(), 0) for item in match[1].split(","))
        if len(ids) != 4 or ids in rows or not all(ids[:3]):
            raise ValueError(line)
        rows.append(ids)
    if not rows:
        raise ValueError("Missing verified profiles")
    return rows


def summary(groups):
    counts = Counter(r["evidence"] for rows in groups.values() for r in rows)
    logs = counts["read"] + counts["cycle"]
    lines = [
        f'**Отзывы владельцев / Owner reports · {sum(counts.values())}**',
        "",
        "| BMW | Всего / Total | С логом / Logged | OFF + ON¹ | Без лога / Owner only | Ждём данные / Pending |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for name, rows in sorted(groups.items()):
        c = Counter(r["evidence"] for r in rows)
        label = {"F15": "X5 F15", "F25": "X3 F25", "F34": "3 GT F34", "Unknown": "Кузов уточняется / Unknown"}.get(name, name)
        if name == "F10 / F11":
            n = Counter(r["chassis"] for r in rows)
            label = f'F10 ({n["F10"]}) / F11 ({n["F11"]})'
        lines.append(f'| {label} | {len(rows)} | {c["read"]+c["cycle"]} | {c["cycle"]} | {c["owner"]} | {c["pending"]} |')
    lines += [f'| **Итого / Total** | **{sum(counts.values())}** | **{logs}** | **{counts["cycle"]}** | **{counts["owner"]}** | **{counts["pending"]}** |',
              "", "¹ Обе команды есть в логе. Этот столбец входит в «С логом». Ответы блоков сами по себе не подтверждают отключение передней оси.",
              "", "¹ Both commands appear in the log. This is a subset of Logged. ECU responses alone cannot confirm front axle disengagement.",
              "", '<a id="profiles"></a>', "", "## Verified · Комбинации ПО / Software profiles", "",
              "Сверьте все ID в одной строке. Для 40e обязателен EME. Прочерк означает обычную конфигурацию без EME.",
              "", "Match all IDs in one row. The 40e requires EME. A dash denotes a conventional drivetrain without EME.",
              "", "| DSC | LMV | EGS | EME |", "| --- | --- | --- | --- |"]
    for ids in profiles():
        lines.append("| " + " | ".join(f"`{item:06X}`" if item else "—" for item in ids) + " |")
    return "\n".join(lines)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    path = ROOT / "COMPATIBILITY.md"
    original = path.read_text(encoding="utf8")
    before, body = original.split(START)
    _, after = body.split(END)
    updated = before + START + "\n\n" + summary(load()) + "\n\n" + END + after
    if args.check:
        if original != updated:
            raise SystemExit("Run python tools/compatibility.py to refresh COMPATIBILITY.md")
    else:
        path.write_text(updated, encoding="utf8")
