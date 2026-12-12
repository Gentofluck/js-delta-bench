import hashlib
import json
import os
import platform
import shutil
import subprocess
import tempfile
from pathlib import Path


def git(repo, *args):
	return subprocess.check_output(['git', '-C', repo, *args], text=True).strip()


def build_version(repo, commit, work, config, previous_lock):
	dependency_dir = Path(config['project'].get('dependencyDir', 'node_modules'))
	if dependency_dir.is_absolute() or '..' in dependency_dir.parts:
		raise ValueError('dependencyDir должен находиться внутри проекта')

	saved = work.parent / 'dependencies'
	current = work / dependency_dir
	if current.exists():
		shutil.move(str(current), saved)

	for item in work.iterdir():
		if item.is_dir() and not item.is_symlink():
			shutil.rmtree(item)
		else:
			item.unlink()

	archive = subprocess.check_output(['git', '-C', repo, 'archive', commit])
	subprocess.run(['tar', '-xf', '-'], cwd=work, input=archive, check=True)

	if saved.exists():
		current.parent.mkdir(parents=True, exist_ok=True)
		shutil.move(str(saved), current)

	lock_path = work / config['project']['lockFile']
	lock_hash = hashlib.sha256(lock_path.read_bytes()).hexdigest()
	if lock_hash != previous_lock or not current.exists():
		subprocess.run(config['project']['install'], cwd=work, check=True)

	subprocess.run(config['project']['build'], cwd=work, check=True)
	output = work / config['project']['outputDir']
	matches = list(output.glob(config['project']['bundleGlob']))
	if len(matches) != 1:
		raise ValueError(f'Найдено {len(matches)} файлов по шаблону {config["project"]["bundleGlob"]}')

	return lock_hash, output, matches[0]


def collect():
	repo = Path(os.environ['TEST_PROJECT']).resolve()
	cache = Path(os.environ['BUNDLE_CACHE']).resolve()
	cache.mkdir(parents=True, exist_ok=True)
	config = json.loads(Path('configs/experiment.json').read_text())
	revision = git(repo, 'rev-parse', config['revision'])
	history_args = ['rev-list', '--reverse', '--first-parent']
	limit = config['project'].get('historyLimit')
	if limit is not None:
		history_args.extend(['--max-count', str(limit)])

	history_args.append(revision)
	history = git(repo, *history_args).splitlines()
	watch_paths = config['project'].get('watchPaths', [])
	if watch_paths:
		changed = git(repo, 'rev-list', '--first-parent', revision, '--', *watch_paths)
		selected = set(changed.splitlines())
	else:
		selected = set(history)

	build_settings = dict(config['project'])
	build_settings.pop('historyLimit', None)
	build_settings.pop('watchPaths', None)
	cache_key = {
		'project': build_settings,
		'format': 2,
		'node': subprocess.check_output(['node', '--version'], text=True).strip(),
		'npm': subprocess.check_output(['npm', '--version'], text=True).strip(),
		'architecture': platform.machine(),
		'baseImage': os.environ.get('BENCH_BASE_IMAGE'),
	}
	fingerprint = hashlib.sha256(json.dumps(cache_key, sort_keys=True).encode()).hexdigest()[:16]
	cache = cache / fingerprint
	cache.mkdir(exist_ok=True)
	lock_hash = None
	current = None

	with tempfile.TemporaryDirectory() as directory:
		work = Path(directory) / 'work'
		work.mkdir()
		with (cache / 'history.jsonl').open('w') as inventory:
			for commit in history:
				error_message = None
				if commit in selected or current is None:
					target = cache / commit
					if not (target / 'common.js').exists() or not (target / 'bundle-path.txt').exists():
						try:
							lock_hash, output, bundle = build_version(repo, commit, work, config, lock_hash)
							shutil.copytree(output, target, dirs_exist_ok=True)
							shutil.copyfile(bundle, target / 'common.js')
							(target / 'bundle-path.txt').write_text(str(bundle.relative_to(output)))
						except (subprocess.CalledProcessError, OSError, ValueError) as error:
							lock_hash = None
							shutil.rmtree(target, ignore_errors=True)
							error_message = str(error)
							print(f'{commit}: {error}', flush=True)

					current = commit if (target / 'common.js').exists() else None

				row = {'commit': commit, 'build': current, 'error': error_message}
				inventory.write(json.dumps(row) + '\n')
				inventory.flush()

	Path(os.environ['SERIES_DIR']).mkdir(parents=True, exist_ok=True)
	(Path(os.environ['SERIES_DIR']) / 'cache-path.txt').write_text(str(cache))


if __name__ == '__main__':
	collect()
