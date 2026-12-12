import json
import statistics
import sys
from pathlib import Path

import matplotlib.pyplot as plt


root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('results/processed/browser')
images = Path(sys.argv[2]) if len(sys.argv) > 2 else Path('docs/images')
speeds = [0, 10, 30, 100]
speed_labels = ['Без ограничения', '10 Мбит/с', '30 Мбит/с', '100 Мбит/с']
cases = ['q10', 'q50', 'q90']
rows_by_case = {}

for name in cases:
	path = root / name / 'samples.jsonl'
	rows_by_case[name] = [json.loads(line) for line in path.read_text().splitlines()]

fig, axes = plt.subplots(2, 2, figsize=(11, 8))

for axis, speed, speed_label in zip(axes.flat, speeds, speed_labels):
	groups = []
	for name in cases:
		rows = rows_by_case[name]
		native = {row['run']: row['total'] for row in rows if row['mbps'] == speed and row['mode'] == 'native'}
		delta = {row['run']: row['total'] for row in rows if row['mbps'] == speed and row['mode'] == 'delta'}
		if native.keys() != delta.keys():
			raise ValueError(f'Неполные пары: {name}, {speed} Мбит/с')
		groups.append([native[run] - delta[run] for run in sorted(native)])

	axis.boxplot(groups, showfliers=False, widths=0.35)
	for position, values in enumerate(groups, 1):
		offsets = [(index - (len(values) - 1) / 2) * 0.035 for index in range(len(values))]
		axis.scatter([position + offset for offset in offsets], values, s=22, color='#245a9c', alpha=0.65, zorder=3)
		median = statistics.median(values)
		axis.annotate(f'{median:+.0f} мс', (position, median), xytext=(12, 4), textcoords='offset points', fontsize=9)

	axis.axhline(0, color='black', linewidth=0.9)
	axis.grid(axis='y', alpha=0.25)
	axis.set_title(speed_label)
	axis.set_xticks(range(1, 4), cases)
	axis.set_ylabel('Разница во времени, мс')
	axis.set_xlabel('Пара версий')

fig.suptitle('На сколько дельта быстрее или медленнее полной загрузки', fontsize=14)
fig.text(0.5, 0.93, 'Выше нуля быстрее дельта, ниже нуля быстрее полный файл', ha='center', fontsize=10)
fig.text(0.5, 0.02, 'Точка — один повтор, линия — медиана 12 повторов (округлена до мс). Масштаб для каждой скорости свой.', ha='center', fontsize=9)
fig.tight_layout(rect=(0, 0.05, 1, 0.91))
images.mkdir(parents=True, exist_ok=True)
fig.savefig(images / 'browser-comparison.png', dpi=180)
plt.close(fig)

fig, axes = plt.subplots(3, 4, figsize=(15, 9), sharex=True)
for row_index, name in enumerate(cases):
	rows = rows_by_case[name]
	for column, speed in enumerate(speeds):
		axis = axes[row_index, column]
		samples = sorted(
			(row for row in rows if row['mbps'] == speed and row['mode'] == 'native'),
			key=lambda row: row['run'],
		)
		runs = [row['run'] + 1 for row in samples]
		times = [row['total'] for row in samples]
		axis.plot(runs, times, marker='o', markersize=3, color='#245a9c')
		axis.grid(alpha=0.25)
		if row_index == 0:
			axis.set_title(speed_labels[column])
		if column == 0:
			axis.set_ylabel(name + '\nВремя, мс')
		if row_index == 2:
			axis.set_xlabel('Номер повтора')

fig.suptitle('Обычная загрузка файла: время по порядку повторов', fontsize=15)
fig.text(0.5, 0.94, 'Каждая точка — один запуск; в каждой ячейке своя шкала времени', ha='center', fontsize=10)
fig.text(0.5, 0.02, 'График помогает заметить изменение времени от первого повтора к последнему; загрузка с дельтой здесь не показана.', ha='center', fontsize=9)
fig.tight_layout(rect=(0, 0.05, 1, 0.92))
fig.savefig(images / 'stability.png', dpi=180)
plt.close(fig)
