import puppeteer from 'puppeteer-core';
import { createServer } from 'node:http';
import { readFileSync, appendFileSync, writeFileSync, mkdirSync, readdirSync, existsSync } from 'node:fs';
import { join } from 'node:path';
import { gzipSync } from 'node:zlib';
import { createHash } from 'node:crypto';
import { createDelta } from 'fossil-delta';
import { cpus, totalmem, platform, release, arch } from 'node:os';

const [cache, oldCommit, newCommit, output, runMode, seedOffset] = process.argv.slice(2);
const isControl = runMode === 'aa';
const isScreening = runMode === 'screening';
const config = JSON.parse(readFileSync('configs/experiment.json'));
function readMainBundle(commit)
{
	const directory = join(cache, commit);
	const main = join(directory, 'common.js');
	if (existsSync(main))
	{
		return readFileSync(main);
	}

	const files = readdirSync(directory).filter(name => /^common\..+\.js$/.test(name));
	if (files.length !== 1)
	{
		throw new Error(`В сборке ${commit.slice(0, 8)} найдено ${files.length} основных бандлов`);
	}
	return readFileSync(join(directory, files[0]));
}

const bundlePath = readFileSync(join(cache, newCommit, 'bundle-path.txt'), 'utf8').trim();
const bundleDir = bundlePath.includes('/') ? bundlePath.slice(0, bundlePath.lastIndexOf('/') + 1) : '';
const oldBytes = readMainBundle(oldCommit);
const newBytes = readMainBundle(newCommit);
const options = { level: config.gzipLevel };

function cpuUsage()
{
	const text = readFileSync('/sys/fs/cgroup/cpu.stat', 'utf8');
	const line = text.split('\n').find(item => item.startsWith('usage_usec '));
	return Number(line.split(' ')[1]);
}
const full = gzipSync(newBytes, options);
const delta = gzipSync(createDelta(new Uint8Array(oldBytes), new Uint8Array(newBytes)), options);
const expected = createHash('sha256').update(newBytes).digest('hex');
const guard = Buffer.from('window.moduleReady(); throw "bench-stop";\n');
const native = gzipSync(Buffer.concat([guard, newBytes]), options);
const assets = new Map([
	['/', ['text/html', '<base href="/' + bundleDir + '"><script type="module" src="/client.js"></script>']],
	['/client.js', ['text/javascript', readFileSync('runner/browser-client.js')]],
	['/decoder.js', ['text/javascript', readFileSync('node_modules/fossil-delta/fossil-delta.js')]],
	['/' + bundleDir + 'native.js', ['text/javascript', native]],
	['/old', ['application/octet-stream', oldBytes]],
	['/full', ['application/octet-stream', full]],
	['/delta', ['application/octet-stream', delta]]
]);

const server = createServer((request, response) =>
{
	const path = request.url.split('?')[0];
	let asset = assets.get(path);
	if (!asset && /^\/(?:[\w.-]+\/)*[\w.-]+\.js$/.test(path) && !path.includes('..'))
	{
		try
		{
			asset = ['text/javascript', readFileSync(join(cache, newCommit, path.slice(1)))];
		}
		catch
		{}
	}

	if (!asset)
	{
		response.writeHead(404);
		response.end();
		return;
	}

	response.setHeader('content-type', asset[0]);
	if (path === '/full' || path === '/delta' || path === '/' + bundleDir + 'native.js')
	{
		response.setHeader('content-encoding', 'gzip');
		response.setHeader('cache-control', 'no-store');
	}
	response.end(asset[1]);
});

mkdirSync(output, { recursive: false });
await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
const browser = await puppeteer.launch({ executablePath: process.env.CHROME, headless: true, args: process.env.CHROME_NO_SANDBOX === '1' ? ['--no-sandbox'] : [] });
try
{
	const page = await browser.newPage();
	const origin = 'http://127.0.0.1:' + server.address().port;
	await page.setRequestInterception(true);
	page.on('request', request =>
	{
		if (new URL(request.url()).origin === origin)
		{
			request.continue();
		}
		else
		{
			request.abort();
		}
	});
	await page.goto(origin);
	await page.evaluate(() => window.prepare());
	const session = await page.createCDPSession();
	await session.send('Network.enable');
	const version = await browser.version();
	let modes = ['full', 'delta', 'native'];
	if (isControl)
	{
		modes = ['native'];
	}
	else if (isScreening)
	{
		modes = ['delta', 'native'];
	}

	const manifest = {
		oldCommit,
		newCommit,
		benchCommit: process.env.BENCH_COMMIT || null,
		benchDirty: process.env.BENCH_DIRTY || null,
		baseImage: process.env.BENCH_BASE_IMAGE || null,
		imageId: process.env.BENCH_IMAGE_ID || null,
		startedAt: new Date().toISOString(),
		node: process.version,
		browser: version,
		machine: { platform: platform(), release: release(), arch: arch(), cpu: cpus()[0]?.model, cpuCount: cpus().length, memoryBytes: totalmem(), cpuQuota: readFileSync('/sys/fs/cgroup/cpu.max', 'utf8').trim() },
		config,
		fullBytes: full.length,
		deltaBytes: delta.length,
		nativeBytes: native.length,
		modes,
		runMode: runMode || 'experiment',
		seedOffset: Number(seedOffset || 0)
	};
	writeFileSync(join(output, 'manifest.json'), JSON.stringify(manifest, null, 2));
	let state = (config.seed + Number(seedOffset || 0)) >>> 0;
	console.log('Начало измерений: ' + new Date().toISOString());
	const speeds = isScreening ? [config.screening.mbps] : config.browserMbps;
	for (const mbps of speeds)
	{
		const throughput = mbps === 0 ? -1 : mbps * 1000000 / 8;
		await session.send('Network.emulateNetworkConditions', {
			offline: false,
			latency: config.latencyMs,
			downloadThroughput: throughput,
			uploadThroughput: -1
		});
		let repetitions = config.browserPairs;
		let warmup = config.browserWarmup;
		if (isControl)
		{
			repetitions = config.aaRuns;
		}
		else if (isScreening)
		{
			repetitions = config.screening.pairs;
			warmup = config.screening.warmup;
		}
		for (let run = -warmup; run < repetitions; run++)
		{
			state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
			const order = state < 2147483648 ? ['full', 'delta'] : ['delta', 'full'];
			state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
			const nativePosition = Math.floor(state / 4294967296 * 3);
			order.splice(nativePosition, 0, 'native');
			if (isControl)
			{
				order.splice(0, order.length, 'native');
			}
			else if (isScreening)
			{
				order.splice(order.indexOf('full'), 1);
			}

			for (const mode of order)
			{
				const trial = [mbps, run, mode].join('-');
				const startedAt = new Date().toISOString();
				const cpuBefore = cpuUsage();
				const wallBefore = process.hrtime.bigint();
				let sample;
				if (mode === 'native')
				{
					sample = await page.evaluate(trial => window.measureNative(trial), trial);
				}
				else
				{
					sample = await page.evaluate((mode, trial) => window.measure(mode, trial), mode, trial);
				}
				const elapsedUs = Number(process.hrtime.bigint() - wallBefore) / 1000;
				const cpuPercent = (cpuUsage() - cpuBefore) / elapsedUs * 100;

				if (mode !== 'native' && sample.sha256 !== expected)
				{
					throw new Error('В браузере восстановились другие байты');
				}
				if (run >= 0)
				{
					const row = { mbps, run, mode, startedAt, cpuPercent, ...sample };
					appendFileSync(join(output, 'samples.jsonl'), JSON.stringify(row) + '\n');
				}
			}
		}
	}
}
finally
{
	await browser.close();
	server.close();
}
