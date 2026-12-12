import csv
import json
import statistics
import subprocess
import sys
from pathlib import Path


cache = Path(sys.argv[1])
output = Path(sys.argv[2])
rows = [json.loads(line) for line in (output / 'history.jsonl').read_text().splitlines()]
config = json.loads(Path('configs/experiment.json').read_text())
eligible = [index for index, row in enumerate(rows) if row['status'] == 'changed']
limit = config['screening'].get('maxTransitions')
if limit is not None and limit < 1:
	raise ValueError('maxTransitions должен быть положительным')
if limit is not None and len(eligible) > limit:
	if limit == 1:
		eligible = [eligible[len(eligible) // 2]]
	else:
		positions = [round(index * (len(eligible) - 1) / (limit - 1)) for index in range(limit)]
		eligible = [eligible[position] for position in positions]
selected = set(eligible)

folder = output / 'screening'
folder.mkdir(exist_ok=True)
results = []
previous = None

for index, row in enumerate(rows):
	if index not in selected:
		previous = row
		continue

	case = folder / f'{index:05d}'
	if not case.exists():
		subprocess.run([
			'node', 'runner/browser.mjs', cache, previous['build'], row['build'], case, 'screening', str(index),
		], check=True)

	manifest = json.loads((case / 'manifest.json').read_text())
	if (manifest['config'] != config or manifest['runMode'] != 'screening' or
		manifest['oldCommit'] != previous['build'] or manifest['newCommit'] != row['build']):
		raise ValueError(f'Версии не совпали: {case}')

	samples = [json.loads(line) for line in (case / 'samples.jsonl').read_text().splitlines()]
	full = {sample['run']: sample for sample in samples if sample['mode'] == 'native'}
	delta = {sample['run']: sample for sample in samples if sample['mode'] == 'delta'}
	if len(full) != config['screening']['pairs'] or full.keys() != delta.keys():
		raise ValueError(f'Неполные пары: {case}')

	differences = [full[run]['total'] - delta[run]['total'] for run in sorted(full)]
	results.append({
		'index': index,
		'old_commit': previous['build'],
		'new_commit': row['build'],
		'full_bytes': row['full'],
		'delta_bytes': row['delta'],
		'pairs': len(differences),
		'median_gain_ms': round(statistics.median(differences), 3),
	})
	previous = row

if not results:
	raise ValueError('Нет изменившихся бандлов для проверки')

with (output / 'screening.csv').open('w', newline='') as file:
	writer = csv.DictWriter(file, fieldnames=list(results[0]), lineterminator='\n')
	writer.writeheader()
	writer.writerows(results)

print(f'Проверено изменений в браузере: {len(results)}. Результаты: {output / "screening.csv"}')
