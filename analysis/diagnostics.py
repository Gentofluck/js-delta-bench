import json
import statistics
import sys
from pathlib import Path


root = Path(sys.argv[1])
print('| Серия | Прогонов | Лимит CPU, ядер | Медиана CPU, % одного ядра | Максимум, % одного ядра | Доля выше 80% лимита |')
print('|---|---:|---:|---:|---:|---:|')
for folder in sorted(root.glob('*')):
	path = folder / 'samples.jsonl'
	if not path.exists():
		continue

	rows = [json.loads(line) for line in path.read_text().splitlines()]
	values = [row['cpuPercent'] for row in rows if 'cpuPercent' in row]
	if not values:
		continue

	manifest = json.loads((folder / 'manifest.json').read_text())
	quota, period = manifest['machine']['cpuQuota'].split()
	if quota == 'max':
		raise ValueError(f'Нет лимита CPU в {folder}')

	cores = int(quota) / int(period)
	threshold = 80 * cores
	above_limit = sum(value > threshold for value in values)
	print(f'| {folder.name} | {len(values)} | {cores:g} | {statistics.median(values):.1f} | {max(values):.1f} | {above_limit / len(values):.1%} |')
