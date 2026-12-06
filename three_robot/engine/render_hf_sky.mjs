#!/usr/bin/env node
/**
 * Transparent HyperFrames / HFKit Sky-Stage Renderer for Vagent (`engine: "hyperframes"`).
 *
 * Captures an HTML5 + CSS Glassmorphism + GSAP + HFKit timeline via Headless Chrome CDP
 * with true alpha transparency (`omitBackground: true` + transparent background override)
 * and pipes PNG frames directly to FFmpeg (`qtrle` ARGB `.mov`) with zero PNG disk bloat.
 *
 * Usage:
 *   node render_hf_sky.mjs --html /abs/sky_zh.html --out-mov /abs/sky_zh.mov --duration 60 --fps 30 --width 1000 --height 600
 *   node render_hf_sky.mjs --html /abs/card.html --out-mp4 /abs/card.mp4 --duration 4.5 --fps 30 --width 1080 --height 1920
 *   node render_hf_sky.mjs --html /abs/sky_zh.html --out-dir /abs/stills --times 2.5,14.0,32.0 --width 1000 --height 600
 */
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { once } from 'node:events';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, '..', '..');
const KIT_DIR = path.join(REPO_ROOT, 'grace', 'kit');

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.mjs': 'application/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.webp': 'image/webp',
  '.woff2': 'font/woff2',
};

function parseArgs(argv) {
  const opts = {
    html: null,
    outMov: null,
    outMp4: null,
    outDir: null,
    width: 1000,
    height: 600,
    fps: 30,
    duration: 10,
    times: null,
    opaque: false,
  };
  for (let i = 2; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--html') opts.html = path.resolve(argv[++i]);
    else if (a === '--out-mov') opts.outMov = path.resolve(argv[++i]);
    else if (a === '--out-mp4') { opts.outMp4 = path.resolve(argv[++i]); opts.opaque = true; }
    else if (a === '--out-dir') opts.outDir = path.resolve(argv[++i]);
    else if (a === '--width') opts.width = Number(argv[++i]);
    else if (a === '--height') opts.height = Number(argv[++i]);
    else if (a === '--fps') opts.fps = Number(argv[++i]);
    else if (a === '--duration') opts.duration = Number(argv[++i]);
    else if (a === '--opaque') opts.opaque = true;
    else if (a === '--times') opts.times = argv[++i].split(',').map((s) => Number(s.trim())).filter((n) => !Number.isNaN(n));
  }
  if (!opts.html || !fs.existsSync(opts.html)) {
    throw new Error(`Missing or invalid --html file: ${opts.html}`);
  }
  if (!opts.outMov && !opts.outMp4 && (!opts.outDir || !opts.times)) {
    throw new Error('Specify --out-mov <path>, --out-mp4 <path>, or (--out-dir <dir> --times t1,t2)');
  }
  return opts;
}

function findChromeBinary() {
  const candidates = [
    process.env.CHROME_BIN,
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/Applications/Chromium.app/Contents/MacOS/Chromium',
    '/Applications/Brave Browser.app/Contents/MacOS/Brave Browser',
    '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
  ].filter(Boolean);
  for (const p of candidates) {
    if (fs.existsSync(p)) return p;
  }
  throw new Error('No Chrome/Chromium binary found (set CHROME_BIN)');
}

function startStaticServer(htmlPath) {
  const htmlDir = path.dirname(htmlPath);
  const htmlName = path.basename(htmlPath);
  const server = http.createServer((req, res) => {
    const cleanUrl = decodeURIComponent((req.url || '/').split('?')[0]);
    let filePath = null;
    if (cleanUrl === '/' || cleanUrl === '/index.html') {
      filePath = htmlPath;
    } else if (cleanUrl.startsWith('/kit/')) {
      const rel = cleanUrl.slice('/kit/'.length);
      const cand = path.resolve(KIT_DIR, rel);
      if (cand.startsWith(KIT_DIR)) filePath = cand;
    } else {
      const rel = cleanUrl.replace(/^\/+/, '');
      const cand = path.resolve(htmlDir, rel);
      if (cand.startsWith(htmlDir) && fs.existsSync(cand)) {
        filePath = cand;
      } else {
        const kitCand = path.resolve(KIT_DIR, rel);
        if (kitCand.startsWith(KIT_DIR) && fs.existsSync(kitCand)) filePath = kitCand;
      }
    }
    if (!filePath || !fs.existsSync(filePath) || fs.statSync(filePath).isDirectory()) {
      res.writeHead(404);
      res.end('Not found');
      return;
    }
    const ext = path.extname(filePath).toLowerCase();
    res.writeHead(200, { 'Content-Type': MIME[ext] || 'application/octet-stream' });
    fs.createReadStream(filePath).pipe(res);
  });
  return new Promise((resolve, reject) => {
    server.on('error', reject);
    server.listen(0, '127.0.0.1', () => {
      const addr = server.address();
      resolve({ server, port: addr.port, htmlName });
    });
  });
}

class CDPClient {
  constructor(wsUrl) {
    this.ws = new WebSocket(wsUrl);
    this.nextId = 1;
    this.pending = new Map();
    this.ready = new Promise((resolve, reject) => {
      this.ws.addEventListener('open', resolve, { once: true });
      this.ws.addEventListener('error', (err) => reject(new Error(`CDP WS error: ${err.message || err}`)), { once: true });
    });
    this.ws.addEventListener('message', (ev) => {
      const msg = JSON.parse(typeof ev.data === 'string' ? ev.data : ev.data.toString());
      if (msg.id && this.pending.has(msg.id)) {
        const { resolve, reject } = this.pending.get(msg.id);
        this.pending.delete(msg.id);
        if (msg.error) reject(new Error(msg.error.message || JSON.stringify(msg.error)));
        else resolve(msg.result);
      }
    });
  }
  async send(method, params = {}) {
    await this.ready;
    const id = this.nextId++;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }
  close() {
    try { this.ws.close(); } catch {}
  }
}

function launchChrome(tmpDir, width, height) {
  const chromeBin = findChromeBinary();
  const proc = spawn(
    chromeBin,
    [
      '--headless=new',
      '--remote-debugging-port=0',
      `--user-data-dir=${tmpDir}`,
      `--window-size=${width},${height}`,
      '--force-device-scale-factor=1',
      '--disable-background-timer-throttling',
      '--disable-renderer-backgrounding',
      '--disable-backgrounding-occluded-windows',
      '--no-first-run',
      '--no-default-browser-check',
      'about:blank',
    ],
    { stdio: ['ignore', 'ignore', 'pipe'] }
  );
  return new Promise((resolve, reject) => {
    let stderrBuf = '';
    const timer = setTimeout(() => {
      proc.kill('SIGKILL');
      reject(new Error(`Chrome startup timeout. stderr: ${stderrBuf.slice(-500)}`));
    }, 15000);
    proc.stderr.on('data', (chunk) => {
      stderrBuf += chunk.toString();
      const m = stderrBuf.match(/DevTools listening on ws:\/\/127\.0\.0\.1:(\d+)\//);
      if (m) {
        clearTimeout(timer);
        resolve({ proc, debugPort: Number(m[1]) });
      }
    });
    proc.on('exit', (code) => {
      clearTimeout(timer);
      reject(new Error(`Chrome exited early (${code}). stderr: ${stderrBuf.slice(-500)}`));
    });
  });
}

function spawnMp4Encoder(outMp4, fps) {
  fs.mkdirSync(path.dirname(outMp4), { recursive: true });
  const proc = spawn(
    'ffmpeg',
    [
      '-y', '-v', 'error',
      '-f', 'image2pipe',
      '-vcodec', 'png',
      '-framerate', String(fps),
      '-i', 'pipe:0',
      '-c:v', 'libx264',
      '-pix_fmt', 'yuv420p',
      '-crf', '18',
      '-preset', 'veryfast',
      '-movflags', '+faststart',
      '-r', String(fps),
      outMp4,
    ],
    { stdio: ['pipe', 'ignore', 'pipe'] }
  );
  let stderr = '';
  proc.stderr.on('data', (c) => { stderr += c.toString(); });
  const done = new Promise((resolve, reject) => {
    proc.on('error', reject);
    proc.on('exit', (code) => {
      if (code === 0) resolve();
      else reject(new Error(`ffmpeg mp4 encoder failed (${code}): ${stderr.slice(-800)}`));
    });
  });
  return { proc, done };
}

function spawnAlphaMovEncoder(outMov, fps) {
  fs.mkdirSync(path.dirname(outMov), { recursive: true });
  const proc = spawn(
    'ffmpeg',
    [
      '-y', '-v', 'error',
      '-f', 'image2pipe',
      '-vcodec', 'png',
      '-framerate', String(fps),
      '-i', 'pipe:0',
      '-c:v', 'qtrle',
      '-pix_fmt', 'argb',
      '-r', String(fps),
      outMov,
    ],
    { stdio: ['pipe', 'ignore', 'pipe'] }
  );
  let stderr = '';
  proc.stderr.on('data', (c) => { stderr += c.toString(); });
  const done = new Promise((resolve, reject) => {
    proc.on('error', reject);
    proc.on('exit', (code) => {
      if (code === 0) resolve();
      else reject(new Error(`ffmpeg qtrle encoder failed (${code}): ${stderr.slice(-800)}`));
    });
  });
  return { proc, done };
}

async function main() {
  const opts = parseArgs(process.argv);
  const t0 = Date.now();
  const { server, port } = await startStaticServer(opts.html);
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'vagent-hf-sky-'));
  let chromeProc = null;
  let cdp = null;

  try {
    const launched = await launchChrome(tmpDir, opts.width, opts.height);
    chromeProc = launched.proc;
    const targets = await fetch(`http://127.0.0.1:${launched.debugPort}/json/list`).then((r) => r.json());
    const pageTarget = targets.find((t) => t.type === 'page') || targets[0];
    if (!pageTarget?.webSocketDebuggerUrl) throw new Error('No Chrome CDP page target');

    cdp = new CDPClient(pageTarget.webSocketDebuggerUrl);
    await cdp.send('Page.enable');
    await cdp.send('Runtime.enable');
    await cdp.send('Emulation.setDeviceMetricsOverride', {
      width: opts.width,
      height: opts.height,
      deviceScaleFactor: 1,
      mobile: false,
    });
    if (!opts.opaque) {
      await cdp.send('Emulation.setDefaultBackgroundColorOverride', {
        color: { r: 0, g: 0, b: 0, a: 0 },
      });
    }

    await cdp.send('Page.navigate', { url: `http://127.0.0.1:${port}/index.html` });
    const deadline = Date.now() + 15000;
    while (Date.now() < deadline) {
      const r = await cdp.send('Runtime.evaluate', {
        expression: 'Boolean(window.__ready && typeof window.__seek === "function")',
        returnByValue: true,
      });
      if (r?.result?.value === true) break;
      await new Promise((res) => setTimeout(res, 60));
    }

    const omitBg = !opts.opaque;
    if (opts.times && opts.times.length > 0) {
      fs.mkdirSync(opts.outDir, { recursive: true });
      for (let i = 0; i < opts.times.length; i++) {
        const ts = opts.times[i];
        await cdp.send('Runtime.evaluate', { expression: `window.__seek(${ts.toFixed(6)})`, returnByValue: true });
        const shot = await cdp.send('Page.captureScreenshot', { format: 'png', omitBackground: omitBg });
        const outPng = path.join(opts.outDir, `hf_sky_${String(i).padStart(3, '0')}.png`);
        fs.writeFileSync(outPng, Buffer.from(shot.data, 'base64'));
      }
      console.log(`HF-Sky rendered ${opts.times.length} stills in ${((Date.now() - t0) / 1000).toFixed(2)}s`);
    } else {
      const nFrames = Math.max(1, Math.ceil(opts.duration * opts.fps));
      const outPath = opts.outMp4 || opts.outMov;
      const enc = opts.outMp4
        ? spawnMp4Encoder(opts.outMp4, opts.fps)
        : spawnAlphaMovEncoder(opts.outMov, opts.fps);
      for (let f = 0; f < nFrames; f++) {
        const ts = f / opts.fps;
        await cdp.send('Runtime.evaluate', { expression: `window.__seek(${ts.toFixed(6)})`, returnByValue: true });
        const shot = await cdp.send('Page.captureScreenshot', { format: 'png', omitBackground: omitBg });
        const buf = Buffer.from(shot.data, 'base64');
        if (!enc.proc.stdin.write(buf)) {
          await once(enc.proc.stdin, 'drain');
        }
      }
      enc.proc.stdin.end();
      await enc.done;
      const elapsed = (Date.now() - t0) / 1000;
      console.log(`HF-Sky complete: ${nFrames} frames in ${elapsed.toFixed(2)}s (${(nFrames / Math.max(0.01, elapsed)).toFixed(1)} fps) -> ${outPath}`);
    }
  } finally {
    if (cdp) cdp.close();
    if (chromeProc) {
      try { chromeProc.kill('SIGKILL'); } catch {}
    }
    try { server.closeAllConnections?.(); } catch {}
    try { server.close(); } catch {}
    try { fs.rmSync(tmpDir, { recursive: true, force: true }); } catch {}
  }
}

main()
  .then(() => process.exit(0))
  .catch((err) => {
    console.error(err?.stack || String(err));
    process.exit(1);
  });
