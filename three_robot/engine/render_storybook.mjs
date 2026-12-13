#!/usr/bin/env node
/**
 * Parallel Multi-Worker Headless Chrome CDP WebGL Renderer for Vagent 3D Storybook Scenes (Route B).
 *
 * Serves:
 *   - `/three_nm/*`          -> `<vagent>/three_robot/node_modules/*`
 *   - `/engine/*`            -> `<vagent>/three_robot/engine/*` (reuses PMREM environment map, helpers)
 *   - `/storybook_assets/*`  -> `<vagent>/three_robot/storybook_assets/*` (shared reusable GLBs)
 *   - `/plan.json`           -> `--plan <abs path>` (episode timeline / choreography spec)
 *   - `/*`                   -> directory containing `--html`
 *
 * Usage:
 *   node render_storybook.mjs --html /abs/storybook_3d.html --plan /abs/timeline.json \
 *        --out /abs/story3d.mp4 --duration 71.2 --fps 30 --workers 3
 */
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { spawn, spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const THREE_ROOT = path.resolve(__dirname, '..');
const THREE_NM = path.join(THREE_ROOT, 'node_modules');
const ASSETS_DIR = path.join(THREE_ROOT, 'storybook_assets');
const CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';

function parseArgs(argv) {
  const opts = {
    html: null,
    plan: null,
    out: null,
    width: 1080,
    height: 1920,
    fps: 30,
    duration: 20.0,
    workers: Math.min(3, Math.max(1, Math.floor((os.cpus()?.length || 4) / 2))),
    lang: 'zh',
  };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--html') opts.html = path.resolve(argv[++i]);
    else if (a === '--plan') opts.plan = path.resolve(argv[++i]);
    else if (a === '--out') opts.out = path.resolve(argv[++i]);
    else if (a === '--width') opts.width = Number(argv[++i]);
    else if (a === '--height') opts.height = Number(argv[++i]);
    else if (a === '--fps') opts.fps = Number(argv[++i]);
    else if (a === '--duration') opts.duration = Number(argv[++i]);
    else if (a === '--workers') opts.workers = Math.max(1, Math.min(6, Number(argv[++i]) || 3));
    else if (a === '--lang') opts.lang = String(argv[++i] || 'zh');
  }
  if (!opts.html || !opts.out) {
    throw new Error('Required: --html <file> --out <mp4>');
  }
  return opts;
}

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.mjs': 'application/javascript; charset=utf-8',
  '.glb': 'model/gltf-binary',
  '.json': 'application/json; charset=utf-8',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
};

function hasVideoToolbox() {
  if (process.platform !== 'darwin') return false;
  try {
    const r = spawnSync('ffmpeg', ['-hide_banner', '-encoders'], { encoding: 'utf-8', timeout: 4000 });
    return r.status === 0 && (r.stdout || '').includes('h264_videotoolbox');
  } catch {
    return false;
  }
}

function startServer(htmlPath, planPath) {
  const htmlDir = path.dirname(htmlPath);
  const htmlBase = path.basename(htmlPath);
  return new Promise((resolve) => {
    const srv = http.createServer((req, res) => {
      const urlPath = (req.url || '/').split('?')[0];
      let fp = null;
      if (urlPath === '/plan.json' && planPath && fs.existsSync(planPath)) {
        fp = planPath;
      } else if (urlPath.startsWith('/three_nm/')) {
        fp = path.join(THREE_NM, urlPath.slice('/three_nm/'.length));
      } else if (urlPath.startsWith('/node_modules/')) {
        fp = path.join(THREE_NM, urlPath.slice('/node_modules/'.length));
      } else if (urlPath.startsWith('/engine/')) {
        fp = path.join(__dirname, urlPath.slice('/engine/'.length));
      } else if (urlPath.startsWith('/storybook_assets/')) {
        fp = path.join(ASSETS_DIR, urlPath.slice('/storybook_assets/'.length));
      } else {
        fp = path.join(htmlDir, urlPath === '/' ? htmlBase : urlPath.slice(1));
      }
      if (!fp || !fs.existsSync(fp) || fs.statSync(fp).isDirectory()) {
        res.writeHead(404);
        res.end('Not found');
        return;
      }
      const ext = path.extname(fp).toLowerCase();
      res.writeHead(200, { 'Content-Type': MIME[ext] || 'application/octet-stream' });
      fs.createReadStream(fp).pipe(res);
    });
    srv.listen(0, '127.0.0.1', () => resolve({ srv, port: srv.address().port, htmlBase }));
  });
}

class CDP {
  constructor(wsUrl) {
    this.ws = new WebSocket(wsUrl);
    this.id = 0;
    this.pending = new Map();
    this.ready = new Promise((res, rej) => {
      this.ws.addEventListener('open', res);
      this.ws.addEventListener('error', rej);
    });
    this.ws.addEventListener('message', (ev) => {
      const msg = JSON.parse(ev.data);
      if (msg.id && this.pending.has(msg.id)) {
        const { res, rej } = this.pending.get(msg.id);
        this.pending.delete(msg.id);
        if (msg.error) rej(new Error(JSON.stringify(msg.error)));
        else res(msg.result);
      }
    });
  }
  send(method, params = {}) {
    const id = ++this.id;
    return new Promise((res, rej) => {
      this.pending.set(id, { res, rej });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }
  close() { try { this.ws.close(); } catch {} }
}

async function renderShard({ workerIdx, startF, endF, fps, width, height, url, shardOut, useVt }) {
  const cdpPort = 9400 + workerIdx * 17 + Math.floor(Math.random() * 10);
  const chrome = spawn(CHROME, [
    '--headless=new',
    `--remote-debugging-port=${cdpPort}`,
    '--use-gl=angle',
    '--use-angle=metal',
    '--enable-webgl',
    '--ignore-gpu-blocklist',
    '--no-sandbox',
    `--window-size=${width},${height}`,
    'about:blank',
  ], { stdio: 'ignore' });

  let pageTarget = null;
  for (let i = 0; i < 80; i++) {
    await new Promise((r) => setTimeout(r, 120));
    try {
      const list = await fetch(`http://127.0.0.1:${cdpPort}/json/list`).then((r) => r.json());
      const p = list.find((t) => t.type === 'page' && t.webSocketDebuggerUrl);
      if (p) { pageTarget = p; break; }
    } catch {}
  }
  if (!pageTarget) {
    chrome.kill('SIGKILL');
    throw new Error(`Worker ${workerIdx}: Chrome CDP failed to start`);
  }

  const cdp = new CDP(pageTarget.webSocketDebuggerUrl);
  await cdp.ready;
  await cdp.send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: false });
  await cdp.send('Page.navigate', { url });

  let isReady = false;
  for (let i = 0; i < 160; i++) {
    const r = await cdp.send('Runtime.evaluate', { expression: 'Boolean(window.__ready)', returnByValue: true });
    if (r?.result?.value === true) { isReady = true; break; }
    await new Promise((res) => setTimeout(res, 100));
  }
  if (!isReady) {
    const errProbe = await cdp.send('Runtime.evaluate', { expression: 'String(window.__bootError || "timeout")', returnByValue: true });
    throw new Error(`Worker ${workerIdx}: Storybook scene never became ready (${errProbe?.result?.value})`);
  }

  const vcodec = useVt
    ? ['-c:v', 'h264_videotoolbox', '-b:v', '10M']
    : ['-c:v', 'libx264', '-crf', '18', '-preset', 'fast'];
  const ff = spawn('ffmpeg', [
    '-v', 'error', '-y',
    '-f', 'image2pipe', '-vcodec', 'mjpeg', '-framerate', String(fps), '-i', 'pipe:0',
    ...vcodec,
    '-pix_fmt', 'yuv420p',
    '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709',
    shardOut,
  ], { stdio: ['pipe', 'inherit', 'inherit'] });

  try {
    for (let f = startF; f < endF; f++) {
      const sec = f / fps;
      const frame = await cdp.send('Runtime.evaluate', { expression: `window.__seek(${sec.toFixed(5)})`, returnByValue: true });
      if (frame.exceptionDetails) {
        throw new Error(`Frame ${f} failed: ${frame.exceptionDetails.exception?.description || frame.exceptionDetails.text}`);
      }
      const shot = await cdp.send('Page.captureScreenshot', { format: 'jpeg', quality: 92 });
      const buf = Buffer.from(shot.data, 'base64');
      if (!ff.stdin.write(buf)) {
        await new Promise((r) => ff.stdin.once('drain', r));
      }
    }
    ff.stdin.end();
    await new Promise((res, rej) => ff.on('close', (c) => (c === 0 ? res() : rej(new Error(`ffmpeg shard ${workerIdx} exit ${c}`)))));
  } finally {
    if (!ff.stdin.writableEnded) ff.stdin.end();
    cdp.close();
    chrome.kill('SIGTERM');
  }
}

async function main() {
  const opts = parseArgs(process.argv.slice(2));
  fs.mkdirSync(path.dirname(opts.out), { recursive: true });
  const totalFrames = Math.max(1, Math.round(opts.duration * opts.fps));
  const nWorkers = Math.min(opts.workers, Math.max(1, Math.ceil(totalFrames / 60)));
  const useVt = hasVideoToolbox();
  const { srv, port, htmlBase } = await startServer(opts.html, opts.plan);
  const url = `http://127.0.0.1:${port}/${htmlBase}?lang=${encodeURIComponent(opts.lang)}`;

  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'vagent_sb3d_'));
  const t0 = Date.now();
  try {
    const shards = [];
    const chunk = Math.ceil(totalFrames / nWorkers);
    const tasks = [];
    for (let w = 0; w < nWorkers; w++) {
      const s = w * chunk;
      const e = Math.min(totalFrames, s + chunk);
      if (s >= e) continue;
      const shardOut = path.join(tmpDir, `shard_${w}.mp4`);
      shards.push(shardOut);
      tasks.push(renderShard({
        workerIdx: w, startF: s, endF: e,
        fps: opts.fps, width: opts.width, height: opts.height,
        url, shardOut, useVt,
      }));
    }
    await Promise.all(tasks);

    if (shards.length === 1) {
      fs.copyFileSync(shards[0], opts.out);
    } else {
      const listFile = path.join(tmpDir, 'concat.txt');
      fs.writeFileSync(listFile, shards.map((p) => `file '${p.replace(/'/g, "'\\''")}'`).join('\n'));
      const res = spawnSync('ffmpeg', [
        '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', listFile,
        '-c', 'copy', '-movflags', '+faststart', opts.out,
      ], { encoding: 'utf-8' });
      if (res.status !== 0) {
        throw new Error(`Concat failed: ${res.stderr}`);
      }
    }
    const elapsed = (Date.now() - t0) / 1000;
    console.log(`Storybook3D complete: ${totalFrames} frames in ${elapsed.toFixed(1)}s (${(totalFrames / elapsed).toFixed(1)} fps, workers=${shards.length}) -> ${opts.out}`);
  } finally {
    srv.close();
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
}

main().catch((err) => { console.error(err); process.exit(1); });
