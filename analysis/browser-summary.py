import json
import statistics
import sys
from pathlib import Path


def median(samples, key):
	return statistics.median(sample[key] for sample in samples)


folder = Path(sys.argv[1])
rows = [json.loads(line) for line in (folder / "samples.jsonl").read_text().splitlines()]

print("| Канал, Мбит/с | Полностью, мс | Дельта, мс | Выигрыш дельты в паре, мс | Модуль полностью / дельта, мс |")
print("|---|---:|---:|---:|---:|")

for speed in sorted({row["mbps"] for row in rows}):
	samples = [row for row in rows if row["mbps"] == speed]
	full = {row["run"]: row for row in samples if row["mode"] == "full"}
	delta = {row["run"]: row for row in samples if row["mode"] == "delta"}
	if full.keys() != delta.keys():
		raise ValueError("Неполная пара измерений")

	gains = [full[key]["total"] - delta[key]["total"] for key in full]
	full_ms = median(full.values(), "total")
	delta_ms = median(delta.values(), "total")
	full_module = median(full.values(), "module")
	delta_module = median(delta.values(), "module")
	label = speed or "без ограничения"

	print(
		f"| {label} | {full_ms:.1f} | {delta_ms:.1f} | "
		f"{statistics.median(gains):+.1f} | {full_module:.1f} / {delta_module:.1f} |"
	)

if any(row["mode"] == "native" for row in rows):
	print()
	print("| Канал, Мбит/с | Обычный script src, мс | Выигрыш дельты относительно script src в паре, мс |")
	print("|---|---:|---:|")
	for speed in sorted({row["mbps"] for row in rows}):
		samples = [row for row in rows if row["mbps"] == speed]
		native = {row["run"]: row["total"] for row in samples if row["mode"] == "native"}
		delta = {row["run"]: row["total"] for row in samples if row["mode"] == "delta"}
		gains = [time - delta[key] for key, time in native.items()]
		print(f"| {speed or 'без ограничения'} | {statistics.median(native.values()):.1f} | {statistics.median(gains):+.1f} |")
