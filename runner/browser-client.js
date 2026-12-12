import { applyDelta } from '/decoder.js';

const decoder = new TextDecoder();
let previous;

window.prepare = async function ()
{
	const response = await fetch('/old');
	previous = new Uint8Array(await response.arrayBuffer());
};

function startModule({ source, url, trial })
{
	return new Promise((resolve, reject) =>
	{
		const script = document.createElement('script');
		script.type = 'module';
		const timeout = setTimeout(() => reject(new Error('Модуль не начал выполнение')), 10000);
		script.onerror = () =>
		{
			clearTimeout(timeout);
			reject(new Error('Ошибка загрузки модуля'));
		};
		window.moduleReady = () =>
		{
			clearTimeout(timeout);
			resolve();
		};

		if (url)
		{
			script.src = url;
		}
		else
		{
			script.textContent = 'window.moduleReady(); throw "bench-stop";\n' + source + '\n//' + trial;
		}

		document.head.append(script);
		script.remove();
	});
}

window.measureNative = async function (trial)
{
	const start = performance.now();
	await startModule({ url: new URL('native.js?trial=' + trial, document.baseURI).href });
	return { total: performance.now() - start };
};

window.measure = async function (mode, trial)
{
	const start = performance.now();
	const response = await fetch('/' + mode, { cache: 'no-store' });
	const received = new Uint8Array(await response.arrayBuffer());
	const downloaded = performance.now();

	let bytes = received;
	if (mode === 'delta')
	{
		bytes = applyDelta(previous, received);
	}

	const restored = performance.now();
	const source = decoder.decode(bytes);
	const decoded = performance.now();

	await startModule({ source, trial });

	const finished = performance.now();
	const hash = await crypto.subtle.digest('SHA-256', bytes);
	const sha256 = Array.from(new Uint8Array(hash), byte => byte.toString(16).padStart(2, '0')).join('');

	return {
		download: downloaded - start,
		restore: restored - downloaded,
		decode: decoded - restored,
		module: finished - decoded,
		total: finished - start,
		sha256
	};
};
