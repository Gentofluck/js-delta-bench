import json
import itertools
import random
import statistics
import sys
from pathlib import Path


folder = Path(sys.argv[1])
rows = [json.loads(line) for line in (folder / "samples.jsonl").read_text().splitlines()]
manifest = json.loads((folder / "manifest.json").read_text())
randomizer = random.Random(manifest["config"]["seed"])

print("| Канал, Мбит/с | Прогонов | Медиана группы A1, мс | Медиана группы A2, мс | Разница медиан, мс | Перестановочное p |")
print("|---|---:|---:|---:|---:|---:|")

for speed in sorted({row["mbps"] for row in rows}):
	values = [row["total"] for row in rows if row["mbps"] == speed and row["mode"] == "native"]
	if len(values) < 10:
		raise ValueError("Для A/A необходимо не менее 10 прогонов")

	randomizer.shuffle(values)
	midpoint = len(values) // 2
	first = statistics.median(values[:midpoint])
	second = statistics.median(values[midpoint:])
	observed = abs(first - second)
	indices = range(len(values))
	extreme = 0
	total = 0
	for group in itertools.combinations(indices, midpoint):
		selected = set(group)
		left = [values[index] for index in indices if index in selected]
		right = [values[index] for index in indices if index not in selected]
		if abs(statistics.median(left) - statistics.median(right)) >= observed:
			extreme += 1
		total += 1

	print(f"| {speed or 'без ограничения'} | {len(values)} | {first:.1f} | {second:.1f} | {first - second:+.1f} | {extreme / total:.3f} |")
