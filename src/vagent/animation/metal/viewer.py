"""Offline chapter navigation for the exact Metal cut shown in the gallery."""

from html import escape
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import quote

from ...delivery import _inside
from ..v2.cache import save
from .scene import validate

_PREVIEW = "build/series/preview.mp4"
_MARK = "<!doctype html><!-- vagent.metal.viewer/1 -->"


def _label(root, board, name):
    if name not in (_PREVIEW, f"animation_{board['lang']}.mp4") or not _inside(root, name).is_file():
        raise ValueError("Metal 播放页只能使用本工程的预演或高清片")
    return "静音预演" if name == _PREVIEW else "高清片"


def gallery_card(folder, snapshot):
    data = dict(snapshot)
    name = data.pop("movie", None)
    board = validate(data)
    label = _label(folder, board, name)
    prefix = quote(folder.name)
    title = escape(board["title"])
    count = len(board["shots"])
    view = f"{prefix}/studio.html"
    still = ""
    if _inside(folder, "build/cover.jpg").is_file():
        ratio = f"{board['width']}/{board['height']}"
        still = f'<a href="{view}"><img style="aspect-ratio:{ratio}" alt="{title}" src="{prefix}/build/cover.jpg"></a>'
    return count, f"""<article>{still}
        <div><small>Metal　/　{count} 镜　/　{board['fps']} fps</small><h2>{title}</h2>
        <nav><a href="{view}">分镜播放</a>
        <a class="play" href="{prefix}/{name}">▶ {label}</a></nav></div></article>"""


def write_viewer(root: Path, board: dict, movie: Path):
    """Publish only navigation and a board snapshot. Never write review or release data."""
    board = validate(board)
    name = movie.relative_to(root).as_posix()
    label = _label(root, board, name)
    page = _inside(root, "studio.html")
    path = _inside(root, "build/board.json")
    save(path, dict(board, movie=name))
    if page.exists():
        with page.open("rb") as f:
            if f.read(len(_MARK)) != _MARK.encode():
                return page  # Keep the author's custom screening page.
    title = escape(board["title"])
    fps = board["fps"]
    width, height = board["width"], board["height"]
    if name == _PREVIEW:
        width, height = width // 2, height // 2
    buttons = []
    frame = 0
    for shot in board["shots"]:
        text = escape(shot["text"] or shot["id"])
        seconds, sub = divmod(frame, fps)
        at = f"{seconds//60:02}:{seconds%60:02}.{sub:02}"
        buttons.append(f'<button data-frame="{frame}"><time>{at}</time>{text}</button>')
        frame += shot["frames"]
    body = f"""{_MARK}<html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title} · VAgent</title><style>{_STYLE}</style>
<main>
<section><small>VAGENT　/　METAL</small><h1>{title}</h1>
<p>{label}　·　{width} × {height}　·　{fps} fps　·　{frame/fps:.2f} s</p>
<video controls playsinline preload="metadata" style="aspect-ratio:{width}/{height}" src="{name}"></video></section>
<nav aria-label="分镜导航"><p>镜头　/　分:秒.帧</p>{''.join(buttons)}</nav>
</main><script>
const player = document.querySelector('video'), cues = Array.from(document.querySelectorAll('button'));
const fps = {fps};
{_SCRIPT}</script></html>"""
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=root, delete=False) as temp:
        temp.write(body)
    Path(temp.name).replace(page)
    return page


_STYLE = """
*{box-sizing:border-box}body{background:#0e191b;color:#fff9ea;font:16px/1.5 system-ui;margin:0}
main{display:grid;align-items:center;grid-template-columns:2fr 1fr;gap:4vw;max-width:1450px;
margin:auto;padding:5vh 5vw;min-height:100svh}section,nav{min-width:0;overflow-wrap:anywhere}
small,time{color:#ffc783}h1{font-size:clamp(24px,4vw,42px);margin:8px 0}
p{font-size:14px;color:#aac7c4}video{background:black;display:block;width:100%;max-height:70vh}
nav{max-height:80vh;overflow:auto}button{padding:14px 8px;display:flex;gap:16px;align-items:baseline;
width:100%;text-align:left;cursor:pointer;color:inherit;background:none;font:inherit;border:0;
border-top:1px solid #314546}button:hover,button[aria-current=true]{background:#1c3836}
time{font:14px monospace;flex:none}@media(max-width:730px){main{display:block}nav{max-height:none}}
"""
_SCRIPT = """
function sync() {
 const frame = Math.floor(player.currentTime * fps + 1e-5);
 const current = cues.filter(b => +b.dataset.frame <= frame).pop();
 for (const button of cues) button.setAttribute('aria-current', String(button === current));
}
for (const button of cues) button.onclick = () => {
 player.currentTime = Number(button.dataset.frame) / fps;
 player.play();
};
player.addEventListener('timeupdate', sync);
sync();
"""
