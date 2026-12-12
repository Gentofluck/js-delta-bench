import json
import statistics
import sys
from pathlib import Path

folder = Path(sys.argv[1])
rows = [json.loads(line) for line in (folder / "samples.jsonl").read_text().splitlines()]

transitions = {}
for row in rows:
	pair = transitions.setdefault(row["to"], {})
	mode = pair.setdefault(row["mode"], {"bytes": row["bytes"], "times": []})
	mode["times"].append(row["ms"])

print("| Новая версия | Полная, байт | Дельта, байт | Распаковка полной, мс | Распаковка и применение дельты, мс |")
print("|---|---:|---:|---:|---:|")

for commit, pair in transitions.items():
	full = pair["full"]
	delta = pair["delta"]
	full_ms = statistics.median(full["times"])
	delta_ms = statistics.median(delta["times"])

	print(
		f"| {commit[:8]} | {full['bytes']} | {delta['bytes']} | "
		f"{full_ms:.3f} | {delta_ms:.3f} |"
	)
