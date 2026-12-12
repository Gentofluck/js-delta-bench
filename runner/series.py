import json
import os
import subprocess
from collections import Counter
from pathlib import Path


def read_rows(path):
	return [json.loads(line) for line in path.read_text().splitlines()]


def compare_corpus(rows):
	counts = Counter(row["status"] for row in rows)
	changed = [row for row in rows if row["status"] == "changed"]
	full = sum(row["full"] for row in changed)
	delta = sum(row["delta"] for row in changed)
	print(f"Коммитов: {len(rows)}. Переходов: {len(rows) - 1}.")
	print(f"Изменились байты: {len(changed)}. Без изменений: {counts['unchanged']}. Пропуск: {counts['missing']}.")
	print(f"Полностью: {full} байт. Патчи: {delta} байт. Экономия: {100 * (1 - delta / full):.2f}%.")

	previous = None
	pairs = []
	for row in rows:
		if row["status"] == "changed":
			pairs.append((row["delta"] / row["full"], previous["build"], row["build"]))
		previous = row
	return sorted(pairs)


def run_series():
	config = json.loads(Path("configs/experiment.json").read_text())
	output = Path(os.environ.get("SERIES_DIR", "results/local-browser"))
	output.mkdir(parents=True, exist_ok=True)
	cache = Path((output / "cache-path.txt").read_text().strip())
	history = output / "history.jsonl"
	subprocess.run(["node", "runner/compare-history.mjs", cache, history], check=True)

	pairs = compare_corpus(read_rows(history))
	if not pairs:
		raise ValueError("Нет двух соседних сборок с изменениями")

	for percentile in (10, 50, 90):
		index = round((len(pairs) - 1) * percentile / 100)
		ratio, old, new = pairs[index]
		folder = output / f"q{percentile}"
		if not folder.exists():
			subprocess.run(["node", "runner/browser.mjs", cache, old, new, folder], check=True)

		samples = read_rows(folder / "samples.jsonl")
		manifest = json.loads((folder / "manifest.json").read_text())
		expected = len(config["browserMbps"]) * config["browserPairs"] * 3
		if (manifest["config"] != config or len(samples) != expected or
			manifest["newCommit"] != new or manifest["oldCommit"] != old):
			raise ValueError(f"Неполная или устаревшая серия: {folder}")

		print(f"\nПереход {old[:8]} / {new[:8]}, q{percentile}, отношение размеров {ratio:.3f}.", flush=True)
		subprocess.run(["python3", "analysis/browser-summary.py", folder], check=True)

	_, old, new = pairs[round((len(pairs) - 1) * 0.5)]
	control = output / "aa"
	if not control.exists():
		subprocess.run(["node", "runner/browser.mjs", cache, old, new, control, "aa"], check=True)

	control_manifest = json.loads((control / "manifest.json").read_text())
	control_samples = read_rows(control / "samples.jsonl")
	expected_control = len(config["browserMbps"]) * config["aaRuns"]
	if (control_manifest["config"] != config or control_manifest["runMode"] != "aa" or
		control_manifest["oldCommit"] != old or control_manifest["newCommit"] != new or
		len(control_samples) != expected_control):
		raise ValueError(f"Неполная или устаревшая A/A-серия: {control}")

	checks = [
		(["python3", "analysis/aa.py", control], output / "aa.md"),
		(["python3", "analysis/diagnostics.py", output], output / "cpu.md"),
	]
	for command, destination in checks:
		result = subprocess.run(command, check=True, text=True, capture_output=True)
		destination.write_text(result.stdout)
		print(result.stdout, flush=True)

	subprocess.run(["python3", "analysis/inference.py", output, output / "inference.csv"], check=True)
	subprocess.run(["python3", "analysis/plot.py", output, output / "images"], check=True)

	if config.get("screening", {}).get("enabled"):
		subprocess.run(["python3", "runner/screening.py", cache, output], check=True)



if __name__ == "__main__":
	run_series()
