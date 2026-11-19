"""Local human-review UI for the VAgent V0.4 visual dataset.

Only serves local files and writes review_state.json beside the V0.4 report.
It never calls a model or touches the rendering pipeline.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_V04 = ROOT / "output/vlm_v04_2026-11-17"
SOURCE_DATASET = ROOT / "output/vlm_spike_2026-11-17/dataset.json"


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path, fallback):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else fallback


def default_state() -> dict:
    return {"schema_version": "human-review-state-v0.1", "reviewer": "", "items": {}, "revisions": []}


def metrics(state: dict, samples: list[dict]) -> dict:
    by_id = state.get("items", {})
    confirmed = [by_id.get(s["sample_id"], {}) for s in samples
                 if by_id.get(s["sample_id"], {}).get("status") == "confirmed"]
    known = [r for r in confirmed if r.get("semantic_alignment") in {"aligned", "partial", "mismatch"}]
    model_known = []
    for s in samples:
        r = by_id.get(s["sample_id"], {})
        m = ((s.get("model_output") or {}).get("details") or {}).get("comparison", {})
        if r.get("status") == "confirmed" and r.get("semantic_alignment") in {"aligned", "partial", "mismatch"} and m.get("alignment") in {"aligned", "partial", "mismatch"}:
            model_known.append((m["alignment"], r["semantic_alignment"]))
    errors = [(m, h) for m, h in model_known if m != h]
    binary = [(m, h) for m, h in model_known if m in {"aligned", "mismatch"} and h in {"aligned", "mismatch"}]
    false_positive = sum(m == "aligned" and h == "mismatch" for m, h in binary)
    false_negative = sum(m == "mismatch" and h == "aligned" for m, h in binary)
    return {
        "total_samples": len(samples),
        "confirmed_samples": len(confirmed),
        "human_known_alignment": len(known),
        "model_and_human_known": len(model_known),
        "coverage": round(len(model_known) / len(samples), 4) if samples else 0,
        "accuracy_on_scored": round(sum(m == h for m, h in model_known) / len(model_known), 4) if model_known else None,
        "errors": len(errors),
        "binary_alignment_denominator": len(binary),
        "false_positives": None if not binary else false_positive,
        "false_negatives": None if not binary else false_negative,
        "denominator_note": "多分类准确率统计 aligned/partial/mismatch；FP/FN 仅统计 aligned↔mismatch 二分类子集。未确认、跳过、unknown 和 partial 不进入 FP/FN 分母。",
    }


class Handler(BaseHTTPRequestHandler):
    v04: Path
    frame_root: Path
    source: dict
    report: dict
    state: dict

    def log_message(self, fmt, *args):
        pass

    def send_json(self, value: dict, status=200):
        data = json.dumps(value, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/data":
            samples = self.source.get("samples", [])
            self.send_json({"samples": samples, "model_report": self.report, "state": self.state,
                            "metrics": metrics(self.state, samples)})
            return
        if parsed.path == "/api/metrics":
            self.send_json(metrics(self.state, self.source.get("samples", [])))
            return
        if parsed.path.startswith("/frames/"):
            base = self.frame_root.resolve()
            target = (base / parsed.path.removeprefix("/frames/")).resolve()
            if target.is_file() and target.parent == base:
                data = target.read_bytes()
                self.send_response(200); self.send_header("Content-Type", "image/jpeg"); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
                return
            self.send_error(404); return
        if parsed.path == "/" or parsed.path == "/index.html":
            data = UI.encode("utf-8")
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data); return
        self.send_error(404)

    def do_POST(self):
        if self.path != "/api/review":
            self.send_error(404); return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length))
            sid = str(payload["sample_id"])
            action = payload.get("action", "save")
            allowed = {"aligned", "partial", "mismatch", "unknown", ""}
            alignment = payload.get("semantic_alignment", "")
            if alignment not in allowed:
                raise ValueError("invalid semantic_alignment")
            old = self.state.get("items", {}).get(sid, {})
            status = "confirmed" if action == "confirm" else "skipped" if action == "skip" else "draft"
            item = {"sample_id": sid, "status": status, "semantic_alignment": alignment,
                    "visual_repetition": payload.get("visual_repetition", "unknown"),
                    "motion_issue": payload.get("motion_issue", "unknown"),
                    "visual_content": payload.get("visual_content", ""),
                    "evidence": payload.get("evidence", ""), "notes": payload.get("notes", ""),
                    "confidence": payload.get("confidence", ""), "reviewer": payload.get("reviewer", ""),
                    "updated_at": now(), "revision": int(old.get("revision", 0)) + 1}
            self.state.setdefault("items", {})[sid] = item
            self.state.setdefault("revisions", []).append({"at": item["updated_at"], "sample_id": sid, "action": action, "item": item})
            (self.v04 / "review_state.json").write_text(json.dumps(self.state, ensure_ascii=False, indent=2), encoding="utf-8")
            self.send_json({"ok": True, "item": item, "metrics": metrics(self.state, self.source.get("samples", []))})
        except Exception as exc:
            self.send_json({"ok": False, "error": str(exc)}, 400)


UI = r'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>VAgent Visual Review</title>
<style>body{font:14px system-ui,sans-serif;margin:0;background:#101522;color:#e9eef8}header{position:sticky;top:0;background:#182237;padding:14px 22px;z-index:2;display:flex;justify-content:space-between}main{max-width:1400px;margin:auto;padding:18px}.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}.grid img{width:100%;border-radius:6px;background:#222}.card{background:#182237;border:1px solid #2b3c5b;border-radius:10px;padding:16px;margin:14px 0}.two{display:grid;grid-template-columns:1fr 1fr;gap:18px}.muted{color:#9eabc2}.label{display:block;margin:8px 0 4px;color:#aebbd3}textarea{width:100%;min-height:60px;background:#0e1523;color:#fff;border:1px solid #405273;border-radius:5px;padding:8px;box-sizing:border-box}select,input{background:#0e1523;color:#fff;border:1px solid #405273;border-radius:5px;padding:7px}button{padding:8px 12px;margin:8px 6px 0 0;border:0;border-radius:5px;cursor:pointer;background:#3678d4;color:#fff}button.secondary{background:#56657d}button.good{background:#168a68}button.warn{background:#9b6b20}.status{padding:4px 8px;border-radius:12px;background:#34435e}.ok{color:#7ee2b8}.bad{color:#ffb1a8}@media(max-width:800px){.two,.grid{grid-template-columns:1fr}}</style></head><body><header><div><strong>VAgent V0.4 · 人工视觉复核</strong> <span id="progress" class="status"></span></div><div id="metrics" class="muted"></div></header><main><div class="card"><b>使用规则</b><p class="muted">“接受 AI”只复制建议，不算人工确认；只有点击“确认人工标注”才进入指标。跳过和 unknown 不进入准确率分母。原始模型结果不会被覆盖。</p></div><div id="app"></div></main><script>
let data, samples, index=0;
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
async function load(){data=await (await fetch('/api/data')).json();samples=data.samples;render()}
function model(s){let m=s.model_output||{},c=(m.details||{}).comparison||{};return `模型：${esc(m.model||'unknown')} · status=${esc(m.status||'unknown')} · alignment=${esc(c.alignment||'unknown')} · confidence=${esc(m.confidence||'unknown')}<br><span class="muted">${esc(m.evidence||'无')}</span>`}
function render(){let s=samples[index], old=(data.state.items||{})[s.sample_id]||{}, draft=window.draft||{}; document.querySelector('#progress').textContent=`${index+1}/${samples.length} · ${old.status||'未开始'}`;document.querySelector('#metrics').textContent=`已确认 ${data.metrics.confirmed_samples} · 可评分 ${data.metrics.model_and_human_known}`;
document.querySelector('#app').innerHTML=`<div class="card"><div class="muted">${esc(s.sample_id)} · 镜头 ${s.shot_id} · ${s.time.start}s–${s.time.end}s</div><h2>${esc(s.source_narration)}</h2><div class="two"><div><b>Storyboard</b><p>${esc(s.storyboard.visual)}</p><b>图解计划</b><p class="muted">${esc((s.diagram_plan||{}).concept||'unknown')} · ${esc(((s.diagram_plan||{}).labels||[]).join('、'))}</p></div><div><b>AI 判断（只读）</b><p>${model(s)}</p></div></div></div><div class="card"><div class="grid">${['before','mid','after'].map(k=>`<div><img src="/${esc(s.keyframes[k])}"><div class="muted">${k}</div></div>`).join('')}</div></div><div class="card"><button class="secondary" onclick="acceptAI()">接受 AI 建议（仅填表）</button><button class="good" onclick="save('confirm')">确认人工标注</button><button class="warn" onclick="save('skip')">跳过此样本</button><button class="secondary" onclick="prev()">上一条</button><button class="secondary" onclick="next()">下一条</button><label class="label">人工 reviewer</label><input id="reviewer" value="${esc(draft.reviewer??old.reviewer??'')}" placeholder="姓名或标识"><label class="label">语义匹配</label><select id="alignment"><option value="">未选择</option>${['aligned','partial','mismatch','unknown'].map(v=>`<option ${((draft.semantic_alignment??old.semantic_alignment)==v)?'selected':''} value="${v}">${v}</option>`).join('')}</select><label class="label">视觉重复</label><select id="repetition"><option value="unknown">unknown</option><option value="meaningful">meaningful</option><option value="meaningless">meaningless</option></select><label class="label">动作问题</label><select id="motion"><option value="unknown">unknown</option><option value="no_issue">no_issue</option><option value="supported_issue">supported_issue</option></select><label class="label">实际可见内容</label><textarea id="content">${esc(draft.visual_content??old.visual_content??'')}</textarea><label class="label">证据与备注</label><textarea id="evidence">${esc(draft.evidence??old.evidence??'')}</textarea><label class="label">自由备注</label><textarea id="notes">${esc(draft.notes??old.notes??'')}</textarea><label class="label">置信度</label><select id="confidence"><option value="">未选择</option><option>high</option><option>medium</option><option>low</option></select></div>`}
function form(){return {sample_id:samples[index].sample_id,reviewer:document.querySelector('#reviewer').value,semantic_alignment:document.querySelector('#alignment').value,visual_repetition:document.querySelector('#repetition').value,motion_issue:document.querySelector('#motion').value,visual_content:document.querySelector('#content').value,evidence:document.querySelector('#evidence').value,notes:document.querySelector('#notes').value,confidence:document.querySelector('#confidence').value}}
async function save(action){let r=await (await fetch('/api/review',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...form(),action})})).json();if(!r.ok)return alert(r.error);data.state.items[r.item.sample_id]=r.item;data.metrics=r.metrics;window.draft=null;render();if(action!=='skip')alert(action==='confirm'?'已确认，已计入可用指标。':'已保存草稿。')}
function acceptAI(){let s=samples[index],m=s.model_output||{},c=(m.details||{}).comparison||{};window.draft={semantic_alignment:c.alignment||'unknown',visual_repetition:c.repetition||'unknown',motion_issue:c.motion||'unknown',evidence:`AI 建议：${m.evidence||'unknown'}`,confidence:m.confidence||'unknown'};render()}
function next(){window.draft=null;index=Math.min(samples.length-1,index+1);render()}function prev(){window.draft=null;index=Math.max(0,index-1);render()}load();</script></body></html>'''


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--v04", type=Path, default=DEFAULT_V04)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    Handler.v04 = args.v04.resolve()
    Handler.report = read_json(Handler.v04 / "report.json", {})
    # V0.4 report contains the same scene metadata plus the real local-model
    # output. Prefer it over the older spike dataset (whose model_output is
    # intentionally unavailable), while retaining the source dataset as a
    # fallback for older reports.
    Handler.source = {"samples": Handler.report.get("samples") or
                      read_json(SOURCE_DATASET, {"samples": []}).get("samples", [])}
    if (Handler.v04 / "frames").exists():
        Handler.frame_root = Handler.v04 / "frames"
    elif (Handler.v04 / "review" / "frames").exists():
        Handler.frame_root = Handler.v04 / "review" / "frames"
    else:
        Handler.frame_root = ROOT / "output/vlm_spike_2026-11-17/frames"
    Handler.state = read_json(Handler.v04 / "review_state.json", default_state())
    print(f"VAgent review UI: http://127.0.0.1:{args.port}/")
    ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
