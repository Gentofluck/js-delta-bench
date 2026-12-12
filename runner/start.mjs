import { execFileSync, spawnSync } from 'node:child_process';

const commit = execFileSync('git', ['rev-parse', 'HEAD'], { encoding: 'utf8' }).trim();
const changes = execFileSync('git', ['status', '--porcelain'], { encoding: 'utf8' }).trim();
const env = {
	...process.env,
	BENCH_COMMIT: commit,
	BENCH_DIRTY: changes ? 'true' : 'false'
};

execFileSync('docker', ['compose', 'build'], { stdio: 'inherit', env });
env.BENCH_IMAGE_ID = execFileSync(
	'docker',
	['image', 'inspect', '--format', '{{.Id}}', 'delta-benchmark:local'],
	{ encoding: 'utf8' }
).trim();

const result = spawnSync('docker', ['compose', 'run', '--rm', 'experiment'], { stdio: 'inherit', env });
if (result.error)
{
	throw result.error;
}
process.exitCode = result.status ?? 1;
