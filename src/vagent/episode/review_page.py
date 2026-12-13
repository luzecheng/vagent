"""Write a local review index. No browser upload, API calls or absolute media URLs."""

from html import escape
import json
from pathlib import Path
from urllib.parse import quote


def write_page(root, entries, *, introduction="", sample=None):
    root = Path(root).resolve()

    def url(path):
        return quote(path.resolve().relative_to(root).as_posix(), safe="/")

    cards = []
    for name, lang, meta, frames, srt in entries:
        data = json.loads(meta.read_text(encoding="utf-8"))
        clip = url(meta.parent / data["highlight_mp4"])
        a, b = [url(meta.parent / f) for f in data["covers"]]
        text = escape(data["full_text"])
        label = "中文" if lang == "zh" else "English"
        extra = ""
        if srt.is_file():
            extra += f'<a href="{url(srt)}" download>下载字幕</a>'
        if frames.is_file():
            extra += f'<a href="{url(frames)}">正片抽帧</a>'
        cards.append(
            f"""<article data-lang="{lang}">
        <header><h2>{escape(name.replace("_","  "))}</h2><span>{label}</span></header>
        <div class="media"><video controls playsinline preload="none" poster="{a}" src="{clip}"></video>
        <a href="{b}"><img loading="lazy" src="{b}" alt="封面 B"></a></div>
        <p class="meter">正片 {data['start']:.2f} – {data['end']:.2f} 秒　·　短片 {data['duration']:.1f} 秒</p>
        <nav><a href="{clip}">打开短片</a><a href="{a}">封面 A</a><a href="{b}">封面 B</a>{extra}</nav>
        <details><summary>查看选段全文</summary><p>{text}</p></details></article>"""
        )
    hero = f'<a class="hero" href="{url(sample)}">观看新版英文正片 ↗</a>' if sample else ""
    doc = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>分集审片 · vagent</title><style>
*{box-sizing:border-box}body{background:#f3f5f4;color:#112b39;font:16px/1.68 system-ui,sans-serif;margin:0}
main{max-width:1300px;margin:auto;padding:40px 4%}h1,h2,p{margin:.4em 0}h1{font-size:clamp(28px,4vw,46px)}
h2{font-size:19px}small,span,a{color:#006957;font-weight:650}small{letter-spacing:.1em}a{text-decoration:none}
a:hover{text-decoration:underline}main>p{max-width:800px;color:#4b6170}.hero{display:inline-block;margin:9px 0}
section{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,345px),1fr));gap:20px}
article{padding:16px;background:white;border-radius:15px;box-shadow:0 1px 6px #1133240b}
header,nav{display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap}
nav{margin:12px 0;font-size:14px}.media{display:grid;grid-template-columns:1fr 1fr;gap:8px}
video,img{display:block;width:100%;aspect-ratio:9/16;background:#0a1628;border-radius:8px}
button{border:none;border-radius:50px;padding:9px 20px;color:#34525a;cursor:pointer;margin:14px 5px 20px 0}
button[aria-pressed=true]{background:#075d50;color:white}summary{cursor:pointer;font-size:14px}
details{border-top:1px solid #dae4e2;padding-top:10px}.meter{font-size:13px;color:#647581;font-variant-numeric:tabular-nums}
</style><main><small>VAGENT　/　SERIES REVIEW</small>"""
    doc += f"""<h1>分集审片</h1><p>{len(cards)} 条短片　·　每条附两版封面</p>
<p>{escape(introduction)}</p>{hero}<div><button aria-pressed="true" data-filter="">全部</button>
<button data-filter="zh">中文</button><button data-filter="en">English</button></div>
<section>{''.join(cards)}</section></main>"""
    doc += """<script>
const buttons = document.querySelectorAll('button');
for (const b of buttons) b.onclick = () => {
 for (const x of buttons) x.setAttribute('aria-pressed', String(x===b));
 for (const a of document.querySelectorAll('article')) {
   a.hidden = !!b.dataset.filter && a.dataset.lang!==b.dataset.filter;
   if (a.hidden) a.querySelector('video').pause();
 }
};
document.addEventListener('play', e => {
 for (const v of document.querySelectorAll('video')) if(v!==e.target) v.pause();
}, true);
</script></html>"""
    (root / "分集审片.html").write_text(doc, encoding="utf-8")
