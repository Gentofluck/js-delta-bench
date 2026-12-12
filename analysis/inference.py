import csv
import itertools
import json
import random
import statistics
import sys
from pathlib import Path


randomizer = random.Random(42)
results = []
root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('results/processed/browser')
output = Path(sys.argv[2]) if len(sys.argv) > 2 else Path('results/processed/inference.csv')

for folder in sorted(root.glob('q*')):
	rows = [json.loads(line) for line in (folder / 'samples.jsonl').read_text().splitlines()]
	for speed in sorted({row['mbps'] for row in rows}):
		native = {row['run']: row['total'] for row in rows if row['mbps'] == speed and row['mode'] == 'native'}
		delta = {row['run']: row['total'] for row in rows if row['mbps'] == speed and row['mode'] == 'delta'}
		if native.keys() != delta.keys():
			raise ValueError(f'Неполные пары в {folder}')

		differences = [native[run] - delta[run] for run in sorted(native)]
		observed = statistics.median(differences)
		bootstrap = []
		for _ in range(10000):
			sample = randomizer.choices(differences, k=len(differences))
			bootstrap.append(statistics.median(sample))
		bootstrap.sort()

		extreme = 0
		total = 0
		for signs in itertools.product((-1, 1), repeat=len(differences)):
			permuted = [value * sign for value, sign in zip(differences, signs)]
			if abs(statistics.median(permuted)) >= abs(observed) - 1e-12:
				extreme += 1
			total += 1

		results.append({
			'case': folder.name,
			'mbps': speed,
			'n': len(differences),
			'median_ms': round(observed, 3),
			'ci_low_ms': round(bootstrap[249], 3),
			'ci_high_ms': round(bootstrap[9749], 3),
			'p_raw': extreme / total,
		})

ordered = sorted(results, key=lambda row: row['p_raw'])
adjusted = 0
for index, row in enumerate(ordered):
	adjusted = max(adjusted, min(1, row['p_raw'] * (len(ordered) - index)))
	row['p_holm'] = round(adjusted, 5)
	row['p_raw'] = round(row['p_raw'], 5)

with output.open('w', newline='') as file:
	writer = csv.DictWriter(file, fieldnames=list(results[0]), lineterminator='\n')
	writer.writeheader()
	writer.writerows(results)
