#!/usr/bin/env node
/**
 * Parallel Multi-Worker Headless Chrome CDP transparent-RGBA renderer for Vagent's Three.js 3D Actor Engine v2.
 * Zero external npm dependencies (Node 22 built-in http, WebSocket, fetch, child_process).
 *
 * Optimizations:
 *   1. Parallel frame sharding across N Chrome workers (`--workers N`, auto 3 on 8GB / 4 on >=16GB Macs).
 *   2. Optional CDP ROI clip (`--clip x,y,w,h`) so stage-mode renders only capture the active robot band
 *      (e.g. 1080x816 instead of 1080x1920 -> ~2.3x fewer pixels to read back, compress, and composite).
 *   3. Fast PNG encoding (`optimizeForSpeed: true`) on Chrome CDP `Page.captureScreenshot`.
 *
 * Usage:
 *   node render_actor.mjs --plan /abs/speech_plan.json --out-dir /abs/cache --width 1080 --height 1920 --fps 30 --workers 3 --clip 0,768,1080,816
 *   node render_actor.mjs --plan /abs/speech_plan.json --out-dir /abs/cache --times 0.8,5.2,12.0
 */
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const SERVE_ROOT = path.resolve(__dirname, '..'); // serves three_robot/ including node_modules/three
const CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';

function defaultWorkers() {
  const envVal = Number(process.env.VAGENT_THREE3D_WORKERS || '');
  if (Number.isFinite(envVal) && envVal >= 1) return Math.min(8, Math.floor(envVal));
  const cpus = os.cpus()?.length || 4;
  const memGB = os.totalmem() / (1024 ** 3);
  // Keep memory footprint comfortable on 8GB Apple Silicon (3 headless Chrome GPU tabs ~1.2GB total)
  const memCap = memGB <= 10 ? 3 : 4;
  return Math.max(1, Math.min(memCap, Math.floor(cpus / 2)));
}

function parseClip(raw) {
  if (!raw) return null;
  const parts = raw.split(',').map((s) => Number(s.trim()));
  if (parts.length !== 4 || parts.some((n) => !Number.isFinite(n))) {
    throw new Error(`Invalid --clip ${JSON.stringify(raw)}: expected x,y,w,h`);
  }
  const [x, y, width, height] = parts;
  if (width <= 0 || height <= 0) {
    throw new Error(`Invalid --clip dimensions: ${raw}`);
  }
  return { x, y, width, height, scale: 1 };
}

function parseArgs(argv) {
  const opts = {
    plan: null,
    outDir: null,
    width: 1080,
    height: 1920,
    fps: 30,
    transparent: true,
    times: null,
    startFrame: 0,
    endFrame: null,
    workers: defaultWorkers(),
    clip: null,
    fastPng: true,
  };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--plan') opts.plan = path.resolve(argv[++i]);
    else if (a === '--out-dir') opts.outDir = path.resolve(argv[++i]);
    else if (a === '--width') opts.width = Number(argv[++i]);
    else if (a === '--height') opts.height = Number(argv[++i]);
    else if (a === '--fps') opts.fps = Number(argv[++i]);
    else if (a === '--opaque') opts.transparent = false;
    else if (a === '--times') opts.times = argv[++i].split(',').map((s) => Number(s.trim())).filter((n) => !Number.isNaN(n));
    else if (a === '--start-frame') opts.startFrame = Number(argv[++i]);
    else if (a === '--end-frame') opts.endFrame = Number(argv[++i]);
    else if (a === '--workers') opts.workers = Math.max(1, Math.min(8, Number(argv[++i]) || 1));
    else if (a === '--clip') opts.clip = parseClip(argv[++i]);
    else if (a === '--no-fast-png') opts.fastPng = false;
  }
  if (!opts.plan || !opts.outDir) {
    throw new Error('Required arguments: --plan <path> --out-dir <dir>');
  }
  return opts;
}

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.png': 'image/png',
};

function startServer(planPath, glbPath) {
  const planBytes = fs.readFileSync(planPath);
  const resolvedGlb = glbPath && fs.existsSync(glbPath) ? path.resolve(glbPath) : null;
  return new Promise((resolve) => {
    const server = http.createServer((req, res) => {
      const urlPath = (req.url || '/').split('?')[0];
      if (urlPath === '/__plan.json') {
        res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
        res.end(planBytes);
        return;
      }
      if (urlPath === '/__custom_robot.glb' && resolvedGlb) {
        res.writeHead(200, { 'Content-Type': 'model/gltf-binary' });
        fs.createReadStream(resolvedGlb).pipe(res);
        return;
      }
      const filePath = path.join(SERVE_ROOT, decodeURIComponent(urlPath));
      if (!filePath.startsWith(SERVE_ROOT) || !fs.existsSync(filePath) || fs.statSync(filePath).isDirectory()) {
        res.writeHead(404);
        res.end('Not found');
        return;
      }
      const ext = path.extname(filePath).toLowerCase();
      res.writeHead(200, { 'Content-Type': MIME[ext] || 'application/octet-stream' });
      fs.createReadStream(filePath).pipe(res);
    });
    server.listen(0, '127.0.0.1', () => resolve({ server, port: server.address().port }));
  });
}

function launchChrome(tmpDir, width, height) {
  return new Promise((resolve, reject) => {
    const args = [
      '--headless=new',
      '--no-sandbox',
      '--disable-dev-shm-usage',
      '--hide-scrollbars',
      '--mute-audio',
      `--window-size=${width},${height}`,
      '--force-device-scale-factor=1',
      '--remote-debugging-port=0',
      '--enable-webgl',
      '--ignore-gpu-blocklist',
      '--use-gl=angle',
      '--use-angle=metal',
      `--user-data-dir=${tmpDir}`,
      'about:blank',
    ];
    const proc = spawn(CHROME, args, { stdio: ['ignore', 'pipe', 'pipe'] });
    let stderrBuf = '';
    const onData = (chunk) => {
      stderrBuf += chunk.toString();
      const m = stderrBuf.match(/DevTools listening on ws:\/\/127\.0\.0\.1:(\d+)\//);
      if (m) {
        proc.stderr.off('data', onData);
        resolve({ proc, debugPort: Number(m[1]) });
      }
    };
    proc.stderr.on('data', onData);
    proc.on('exit', (code) => reject(new Error(`Chrome exited early (${code}): ${stderrBuf}`)));
  });
}

class CDPClient {
  constructor(wsUrl) {
    this.wsUrl = wsUrl;
    this.id = 0;
    this.pending = new Map();
  }
  async connect() {
    this.ws = new WebSocket(this.wsUrl);
    await new Promise((resolve, reject) => {
      this.ws.addEventListener('open', resolve, { once: true });
      this.ws.addEventListener('error', reject, { once: true });
    });
    this.ws.addEventListener('message', (ev) => {
      const msg = JSON.parse(ev.data.toString());
      if (msg.id && this.pending.has(msg.id)) {
        const { resolve, reject } = this.pending.get(msg.id);
        this.pending.delete(msg.id);
        if (msg.error) reject(new Error(`CDP ${msg.error.message}`));
        else resolve(msg.result);
      } else if (msg.method === 'Runtime.exceptionThrown') {
        console.error('[Three3D Browser Exception]', JSON.stringify(msg.params.exceptionDetails));
      }
    });
  }
  send(method, params = {}) {
    const id = ++this.id;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }
  close() {
    try { this.ws.close(); } catch {}
  }
}

async function runWorker(workerIdx, jobs, opts, port, progress) {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), `vagent-three3d-w${workerIdx}-`));
  let chromeProc;
  try {
    const launched = await launchChrome(tmpDir, opts.width, opts.height);
    chromeProc = launched.proc;
    const targets = await fetch(`http://127.0.0.1:${launched.debugPort}/json/list`).then((r) => r.json());
    const pageTarget = targets.find((t) => t.type === 'page') || targets[0];
    const cdp = new CDPClient(pageTarget.webSocketDebuggerUrl);
    await cdp.connect();

    await cdp.send('Page.enable');
    await cdp.send('Runtime.enable');
    await cdp.send('Emulation.setDeviceMetricsOverride', {
      width: opts.width,
      height: opts.height,
      deviceScaleFactor: 1,
      mobile: false,
    });
    if (opts.transparent) {
      await cdp.send('Emulation.setDefaultBackgroundColorOverride', {
        color: { r: 0, g: 0, b: 0, a: 0 },
      });
    }

    const url = `http://127.0.0.1:${port}/engine/index.html?w=${opts.width}&h=${opts.height}&transparent=${opts.transparent ? 1 : 0}&plan=/__plan.json`;
    await cdp.send('Page.navigate', { url });

    let ready = false;
    for (let tries = 0; tries < 200; tries++) {
      const res = await cdp.send('Runtime.evaluate', {
        expression: 'Boolean(window.__ready)',
        returnByValue: true,
      });
      if (res.result?.value === true) {
        ready = true;
        break;
      }
      await new Promise((r) => setTimeout(r, 50));
    }
    if (!ready) throw new Error(`Worker ${workerIdx}: timed out waiting for Three3D engine __ready`);

    const shotParams = {
      format: 'png',
      fromSurface: true,
      optimizeForSpeed: opts.fastPng,
    };
    if (opts.clip) {
      shotParams.clip = opts.clip;
    }

    for (const job of jobs) {
      await cdp.send('Runtime.evaluate', {
        expression: `window.__seek(${job.t.toFixed(5)})`,
        returnByValue: true,
      });
      const shot = await cdp.send('Page.captureScreenshot', shotParams);
      // Atomic write via temp suffix prevents partially written PNGs if interrupted
      const tmpOut = `${job.outPath}.part`;
      fs.writeFileSync(tmpOut, Buffer.from(shot.data, 'base64'));
      fs.renameSync(tmpOut, job.outPath);
      progress.done++;
      if (progress.total >= 30 && (progress.done % 90 === 0 || progress.done === progress.total)) {
        const dt = ((Date.now() - progress.t0) / 1000).toFixed(1);
        const fps = (progress.done / Math.max(0.01, (Date.now() - progress.t0) / 1000)).toFixed(1);
        console.log(
          `Three3D actor ${progress.done}/${progress.total} frames ` +
          `(${dt}s, ${fps} fps, workers=${progress.workers}` +
          (opts.clip ? `, roi=${opts.clip.width}x${opts.clip.height}` : '') + ')'
        );
      }
    }

    cdp.close();
  } finally {
    if (chromeProc) {
      chromeProc.kill('SIGTERM');
      await new Promise((r) => setTimeout(r, 200));
    }
    try {
      fs.rmSync(tmpDir, { recursive: true, force: true, maxRetries: 6, retryDelay: 100 });
    } catch {}
  }
}

async function main() {
  const opts = parseArgs(process.argv.slice(2));
  const plan = JSON.parse(fs.readFileSync(opts.plan, 'utf-8'));
  fs.mkdirSync(opts.outDir, { recursive: true });

  const jobs = [];
  if (opts.times && opts.times.length > 0) {
    for (let i = 0; i < opts.times.length; i++) {
      jobs.push({
        t: opts.times[i],
        outPath: path.join(opts.outDir, `qa_${String(i).padStart(3, '0')}.png`),
      });
    }
  } else {
    const totalFrames = opts.endFrame !== null ? opts.endFrame : Math.max(1, Math.ceil(plan.duration * opts.fps));
    for (let i = opts.startFrame; i < totalFrames; i++) {
      const outPath = path.join(opts.outDir, `frame_${String(i).padStart(5, '0')}.png`);
      if (!fs.existsSync(outPath)) {
        jobs.push({ t: i / opts.fps, outPath });
      }
    }
  }

  if (jobs.length === 0) {
    console.log('Three3D actor: 0 missing frames (all cached)');
    return;
  }

  // Clamp workers so tiny batches (e.g. 8 QA frames) never pay extra Chrome launch overhead
  const workerCount = jobs.length <= 24 ? 1 : Math.min(opts.workers, Math.ceil(jobs.length / 16));
  const shards = Array.from({ length: workerCount }, () => []);
  const chunkSize = Math.ceil(jobs.length / workerCount);
  for (let w = 0; w < workerCount; w++) {
    shards[w] = jobs.slice(w * chunkSize, (w + 1) * chunkSize);
  }
  const activeShards = shards.filter((s) => s.length > 0);

  const { server, port } = await startServer(opts.plan, plan.glb_model || null);
  const progress = { done: 0, total: jobs.length, t0: Date.now(), workers: activeShards.length };

  try {
    await Promise.all(activeShards.map((shard, idx) => runWorker(idx, shard, opts, port, progress)));
    const elapsed = ((Date.now() - progress.t0) / 1000).toFixed(1);
    if (opts.times && opts.times.length > 0) {
      console.log(`Three3D rendered ${jobs.length} QA frames in ${elapsed}s`);
    } else {
      const fps = (jobs.length / Math.max(0.01, (Date.now() - progress.t0) / 1000)).toFixed(1);
      console.log(
        `Three3D actor complete: ${jobs.length} frames in ${elapsed}s (${fps} fps, ` +
        `workers=${activeShards.length}` +
        (opts.clip ? `, roi=${opts.clip.width}x${opts.clip.height}` : '') + ')'
      );
    }
  } finally {
    server.close();
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
