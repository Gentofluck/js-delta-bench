import { readFileSync, writeFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { gzipSync } from 'node:zlib';
import { createDelta, applyDelta } from 'fossil-delta';

const [cache, output] = process.argv.slice(2);
const config = JSON.parse(readFileSync('configs/experiment.json'));

function mainBundle(directory)
{
	const plain = join(directory, 'common.js');
	try
	{
		return readFileSync(plain);
	}
	catch
	{
		const files = readdirSync(directory).filter(name => /^common\..+\.js$/.test(name));
		if (files.length !== 1)
		{
			throw new Error(`В ${directory} найдено ${files.length} основных бандлов`);
		}
		return readFileSync(join(directory, files[0]));
	}
}
const inventory = readFileSync(join(cache, 'history.jsonl'), 'utf8').trim().split('\n').map(JSON.parse);
if (inventory.length === 0)
{
	throw new Error('Сборка истории ещё не закончена');
}

const rows = [];
let previousBytes;
let previousBuild;
for (const snapshot of inventory)
{
	let bytes;
	if (snapshot.build === previousBuild)
	{
		bytes = previousBytes;
	}
	else if (snapshot.build)
	{
		bytes = mainBundle(join(cache, snapshot.build));
	}

	let status = 'missing';
	let full = null;
	let delta = null;
	if (bytes && previousBytes)
	{
		if (bytes.equals(previousBytes))
		{
			status = 'unchanged';
			full = 0;
			delta = 0;
		}
		else
		{
			status = 'changed';
			const patch = createDelta(new Uint8Array(previousBytes), new Uint8Array(bytes));
			const restored = Buffer.from(applyDelta(previousBytes, patch));
			if (!restored.equals(bytes))
			{
				throw new Error(snapshot.commit);
			}

			const options = { level: config.gzipLevel };
			full = gzipSync(bytes, options).length;
			delta = gzipSync(patch, options).length;
		}
	}

	if (rows.length === 0)
	{
		status = 'initial';
	}
	rows.push({ ...snapshot, status, full, delta });
	previousBuild = snapshot.build;
	previousBytes = bytes;
}
writeFileSync(output, rows.map(row => JSON.stringify(row)).join('\n') + '\n');
