#!/usr/bin/env node
/**
 * High-Speed Parallel Transparent HyperFrames / HFKit Renderer for Vagent (`engine: "hyperframes"`).
 *
 * Captures HTML5 + CSS Glassmorphism + GSAP + HFKit timelines via Headless Chrome CDP
 * with true alpha transparency (`--out-mov`, `qtrle` ARGB) or opaque hardware-encoded MP4
 * (`--out-mp4`, `h264_videotoolbox` / `libx264`), plus exact PNG stills (`--times`).
 *
 * Speed Optimizations:
 *   1. Apple Metal / ANGLE GPU acceleration in Headless Chrome (eliminates CPU software rasterization).
 *   2. Multi-worker parallel frame sharding (`--workers N`) with lossless FFmpeg `-c copy` shard concat
 *      for both opaque `.mp4` and intra-frame alpha `qtrle` `.mov`.
 *   3. Fast capture formats: JPEG->VideoToolbox for opaque `--out-mp4`; `optimizeForSpeed: true` PNG for alpha `.mov`.
 *   4. Zero-loss DOM Visual-State Static Frame Reuse: skips redundant `Page.captureScreenshot` calls
 *      when an HTML+GSAP page is on a static hold (automatically disabled on `<canvas>`/`<video>` or
 *      running CSS/Web Animations).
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
import { spawn, spawnSync } from 'node:child_process';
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

function defaultWorkers() {
  const envVal = Number(process.env.VAGENT_HF_WORKERS || process.env.VAGENT_THREE3D_WORKERS || '');
  if (Number.isFinite(envVal) && envVal >= 1) return Math.min(8, Math.floor(envVal));
  const cpus = os.cpus()?.length || 4;
  const memGB = os.totalmem() / (1024 ** 3);
  const memCap = memGB <= 10 ? 3 : 4;
  return Math.max(1, Math.min(memCap, Math.floor(cpus / 2)));
}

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
    workers: defaultWorkers(),
    jpegQuality: 92,
    fastPng: true,
    dedup: true,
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
    else if (a === '--workers') opts.workers = Math.max(1, Math.min(8, Number(argv[++i]) || 1));
    else if (a === '--jpeg-quality') opts.jpegQuality = Math.max(75, Math.min(98, Number(argv[++i]) || 92));
    else if (a === '--no-fast-png') opts.fastPng = false;
    else if (a === '--no-dedup') opts.dedup = false;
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

function hasVideoToolbox() {
  if (process.platform !== 'darwin') return false;
  if (process.env.VAGENT_DISABLE_VIDEOTOOLBOX === '1') return false;
  try {
    const res = spawnSync('ffmpeg', ['-hide_banner', '-encoders'], { encoding: 'utf-8', timeout: 4000 });
    return res.status === 0 && (res.stdout || '').includes('h264_videotoolbox');
  } catch {
    return false;
  }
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
  const gpuArgs = process.platform === 'darwin'
    ? ['--ignore-gpu-blocklist', '--use-gl=angle', '--use-angle=metal']
    : ['--ignore-gpu-blocklist'];
  const proc = spawn(
    chromeBin,
    [
      '--headless=new',
      '--no-sandbox',
      '--disable-dev-shm-usage',
      '--hide-scrollbars',
      '--mute-audio',
      '--remote-debugging-port=0',
      `--user-data-dir=${tmpDir}`,
      `--window-size=${width},${height}`,
      '--force-device-scale-factor=1',
      ...gpuArgs,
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
      try { proc.kill('SIGKILL'); } catch {}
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

function spawnMp4Encoder(outMp4, fps, useVt, inputCodec = 'mjpeg') {
  fs.mkdirSync(path.dirname(outMp4), { recursive: true });
  const codecArgs = useVt
    ? ['-c:v', 'h264_videotoolbox', '-b:v', '16M', '-profile:v', 'high', '-allow_sw', '1']
    : ['-c:v', 'libx264', '-crf', '18', '-preset', 'veryfast'];
  const proc = spawn(
    'ffmpeg',
    [
      '-y', '-v', 'error',
      '-f', 'image2pipe',
      '-vcodec', inputCodec,
      '-framerate', String(fps),
      '-i', 'pipe:0',
      '-vf', 'scale=in_range=full:out_range=tv,format=yuv420p',
      ...codecArgs,
      '-pix_fmt', 'yuv420p',
      '-colorspace', 'bt709',
      '-color_primaries', 'bt709',
      '-color_trc', 'bt709',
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

function concatShardVideos(shardPaths, finalOutPath, isMp4) {
  if (shardPaths.length === 1) {
    fs.renameSync(shardPaths[0], finalOutPath);
    return;
  }
  const ext = path.extname(finalOutPath) || (isMp4 ? '.mp4' : '.mov');
  const tmpFinal = `${finalOutPath}.part${ext}`;
  const listPath = `${finalOutPath}.shards.txt`;
  const lines = shardPaths.map((p) => `file '${p.replace(/'/g, "'\\''")}'`).join('\n') + '\n';
  fs.writeFileSync(listPath, lines, 'utf-8');
  try {
    const args = ['-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', listPath, '-c', 'copy'];
    if (isMp4) args.push('-movflags', '+faststart');
    args.push(tmpFinal);
    const res = spawnSync('ffmpeg', args, { encoding: 'utf-8' });
    if (res.status !== 0) {
      throw new Error(`ffmpeg concat failed (${res.status}): ${res.stderr}`);
    }
    fs.renameSync(tmpFinal, finalOutPath);
  } finally {
    try { fs.unlinkSync(listPath); } catch {}
    for (const p of shardPaths) {
      try { fs.unlinkSync(p); } catch {}
    }
  }
}

const INSTALL_SEEK_AND_SIG_JS = `(() => {
  if (typeof window.__hfSeekAndSig === 'function') return true;
  window.__hfSeekAndSig = function(sec, allowDedup) {
    window.__seek(sec);
    if (typeof window.__hfSeekLotties === 'function') {
      window.__hfSeekLotties(sec);
    }
    if (!allowDedup) return null;
    if (document.querySelector('canvas, video')) return null;
    if (typeof document.getAnimations === 'function') {
      const anims = document.getAnimations();
      for (let i = 0; i < anims.length; i++) {
        if (anims[i].playState === 'running') return null;
      }
    }
    let h1 = 0x811c9dc5 >>> 0;
    let h2 = 0x9e3779b9 >>> 0;
    const mix = (s) => {
      for (let i = 0; i < s.length; i++) {
        const c = s.charCodeAt(i);
        h1 = Math.imul(h1 ^ c, 0x01000193) >>> 0;
        h2 = Math.imul(h2 ^ ((c + i) & 0xffff), 0x85ebca6b) >>> 0;
      }
      h1 = Math.imul(h1 ^ 0xff, 0x01000193) >>> 0;
    };
    if (typeof window.__hfLottieFrameSig === 'function') {
      mix('lottie:' + window.__hfLottieFrameSig());
    }
    const els = document.getElementsByTagName('*');
    for (let i = 0; i < els.length; i++) {
      const el = els[i];
      const attrs = el.attributes;
      for (let j = 0; j < attrs.length; j++) {
        const a = attrs[j];
        mix(a.name);
        mix(a.value);
      }
      if (el.scrollTop) mix('st:' + el.scrollTop);
      if (el.scrollLeft) mix('sl:' + el.scrollLeft);
    }
    if (document.body) mix(document.body.textContent || '');
    return h1.toString(16) + ':' + h2.toString(16);
  };
  return true;
})()`;

async function runWorker(workerIdx, jobs, opts, port, modeInfo, stats) {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), `vagent-hf-sky-w${workerIdx}-`));
  let chromeProc = null;
  let cdp = null;
  let enc = null;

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
    let ready = false;
    while (Date.now() < deadline) {
      const r = await cdp.send('Runtime.evaluate', {
        expression: 'Boolean(window.__ready && typeof window.__seek === "function" && (!window.__hfLottiePending || window.__hfLottiePending <= 0))',
        returnByValue: true,
      });
      if (r?.result?.value === true) {
        ready = true;
        break;
      }
      await new Promise((res) => setTimeout(res, 50));
    }
    if (!ready) throw new Error(`Worker ${workerIdx}: timed out waiting for window.__ready`);

    // Ensure web/system fonts settle before frame 0 and install static-state fingerprint helper
    await cdp.send('Runtime.evaluate', {
      expression: '(document.fonts && document.fonts.ready) ? document.fonts.ready.then(() => true) : true',
      awaitPromise: true,
      returnByValue: true,
    });
    await cdp.send('Runtime.evaluate', {
      expression: INSTALL_SEEK_AND_SIG_JS,
      returnByValue: true,
    });

    if (modeInfo.kind === 'stills') {
      const shotParams = { format: 'png', omitBackground: !opts.opaque, fromSurface: true };
      for (const job of jobs) {
        await cdp.send('Runtime.evaluate', {
          expression: `window.__seek(${job.t.toFixed(6)})`,
          returnByValue: true,
        });
        const shot = await cdp.send('Page.captureScreenshot', shotParams);
        fs.writeFileSync(job.outPng, Buffer.from(shot.data, 'base64'));
        stats.captured++;
      }
    } else {
      const isMp4 = modeInfo.kind === 'mp4';
      enc = isMp4
        ? spawnMp4Encoder(modeInfo.shardOut, opts.fps, modeInfo.useVt, 'mjpeg')
        : spawnAlphaMovEncoder(modeInfo.shardOut, opts.fps);
      const shotParams = isMp4
        ? { format: 'jpeg', quality: opts.jpegQuality, fromSurface: true }
        : { format: 'png', omitBackground: true, fromSurface: true, optimizeForSpeed: opts.fastPng };

      let lastSig = null;
      let lastBuf = null;
      const allowDedup = Boolean(opts.dedup);

      for (const job of jobs) {
        const evalRes = await cdp.send('Runtime.evaluate', {
          expression: `window.__hfSeekAndSig(${job.t.toFixed(6)}, ${allowDedup ? 'true' : 'false'})`,
          returnByValue: true,
        });
        const sig = evalRes?.result?.value ?? null;
        let buf;
        if (allowDedup && sig !== null && sig === lastSig && lastBuf !== null) {
          buf = lastBuf;
          stats.reused++;
        } else {
          const shot = await cdp.send('Page.captureScreenshot', shotParams);
          buf = Buffer.from(shot.data, 'base64');
          lastSig = sig;
          lastBuf = buf;
          stats.captured++;
        }
        if (!enc.proc.stdin.write(buf)) {
          await once(enc.proc.stdin, 'drain');
        }
      }
      enc.proc.stdin.end();
      await enc.done;
      enc = null;
    }
  } finally {
    if (enc) {
      try { enc.proc.stdin.end(); } catch {}
      try { enc.proc.kill('SIGTERM'); } catch {}
    }
    if (cdp) cdp.close();
    if (chromeProc) {
      try { chromeProc.kill('SIGKILL'); } catch {}
    }
    try { fs.rmSync(tmpDir, { recursive: true, force: true, maxRetries: 6, retryDelay: 80 }); } catch {}
  }
}

async function main() {
  const opts = parseArgs(process.argv);
  const t0 = Date.now();
  const { server, port } = await startStaticServer(opts.html);
  const stats = { captured: 0, reused: 0 };

  try {
    if (opts.times && opts.times.length > 0) {
      fs.mkdirSync(opts.outDir, { recursive: true });
      const jobs = opts.times.map((t, i) => ({
        t,
        outPng: path.join(opts.outDir, `hf_sky_${String(i).padStart(3, '0')}.png`),
      }));
      const workerCount = jobs.length <= 24 ? 1 : Math.min(opts.workers, Math.ceil(jobs.length / 12));
      const chunkSize = Math.ceil(jobs.length / workerCount);
      const activeShards = [];
      for (let w = 0; w < workerCount; w++) {
        const s = jobs.slice(w * chunkSize, (w + 1) * chunkSize);
        if (s.length > 0) activeShards.push(s);
      }
      await Promise.all(
        activeShards.map((shard, idx) =>
          runWorker(idx, shard, opts, port, { kind: 'stills' }, stats)
        )
      );
      console.log(`HF-Sky rendered ${opts.times.length} stills in ${((Date.now() - t0) / 1000).toFixed(2)}s (workers=${activeShards.length})`);
    } else {
      const nFrames = Math.max(1, Math.ceil(opts.duration * opts.fps));
      const isMp4 = Boolean(opts.outMp4);
      const outPath = opts.outMp4 || opts.outMov;
      const ext = isMp4 ? '.mp4' : '.mov';
      fs.mkdirSync(path.dirname(outPath), { recursive: true });

      const jobs = Array.from({ length: nFrames }, (_, f) => ({ t: f / opts.fps }));
      const workerCount = nFrames <= 24 ? 1 : Math.min(opts.workers, Math.ceil(nFrames / 24));
      const chunkSize = Math.ceil(jobs.length / workerCount);
      const activeShards = [];
      for (let w = 0; w < workerCount; w++) {
        const s = jobs.slice(w * chunkSize, (w + 1) * chunkSize);
        if (s.length > 0) activeShards.push(s);
      }
      const useVt = isMp4 ? hasVideoToolbox() : false;
      const shardPaths = activeShards.map((_, idx) => `${outPath}.shard_${String(idx).padStart(2, '0')}${ext}`);

      await Promise.all(
        activeShards.map((shard, idx) =>
          runWorker(
            idx,
            shard,
            opts,
            port,
            { kind: isMp4 ? 'mp4' : 'mov', shardOut: shardPaths[idx], useVt },
            stats
          )
        )
      );
      concatShardVideos(shardPaths, outPath, isMp4);

      const elapsed = (Date.now() - t0) / 1000;
      const codecLabel = isMp4 ? (useVt ? 'h264_videotoolbox' : 'libx264') : 'qtrle';
      console.log(
        `HF-Sky complete: ${nFrames} frames in ${elapsed.toFixed(2)}s ` +
        `(${(nFrames / Math.max(0.01, elapsed)).toFixed(1)} fps, workers=${activeShards.length}, ` +
        `captured=${stats.captured}, reused=${stats.reused}, codec=${codecLabel}) -> ${outPath}`
      );
    }
  } finally {
    try { server.closeAllConnections?.(); } catch {}
    try { server.close(); } catch {}
  }
}

main()
  .then(() => process.exit(0))
  .catch((err) => {
    console.error(err?.stack || String(err));
    process.exit(1);
  });
