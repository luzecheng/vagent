"""Production entry for the local 60 s Half Face film."""
from __future__ import annotations
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile,ZIP_STORED
import hashlib
import json
import subprocess
from ..cinema_v3.workflow import _lock
from ..v2.cache import digest,fingerprint,save
from .publish import HERE,board_at,checks,film_key,publish,read
from .story import plan

def verify(root,preview=False):
    name='preview.mp4' if preview else 'animation_zh.mp4'
    report=read(root/('build/preview_review.json' if preview else 'review.json'))
    board=read(root/('build/preview_board.json' if preview else 'rendered.json'))
    if film_key(board)!=film_key(plan()) or report['board_key']!=fingerprint(board):
        raise ValueError('Saved board changed since delivery')
    movie=root/name
    if digest(movie)!=report['sha256'] or digest(root/'HalfFace.blend')!=report['source_sha256']:
        raise ValueError('Saved movie or scene changed since delivery')
    if report.get('audio_hash')!=digest(root/'build/mix.wav'):
        raise ValueError('Mix changed since delivery')
    fresh=checks(root,board,movie,preview)
    for key in ('motion','rig','sound','aac_shift_samples','duration','sha256','source_sha256'):
        if fresh[key]!=report[key]:raise ValueError('Recheck failed: '+key)
    return root/('build/preview_review.json' if preview else 'review.json')

def scene_lock(root):
    """Freeze a blend identity, preventing silent reuse of frames from another take."""
    return dict(scene_sha256=digest(root/'HalfFace.blend'),camera_key=film_key(board_at(root)),
        pose_sha256=digest(root/'build/poses.json'),worker_sha256=digest(HERE/'play.py'))

def _prepare(root):
    check=root/'build/take.json'
    current=scene_lock(root)
    if check.exists():
        if read(check)!=current:raise ValueError('Scene changed. Start a new take in a new directory.')
    elif any((root/'build'/f).exists() for f in ['frames','rush']):
        raise ValueError('Untagged plate folder. Preserve it and start a new take.')
    else:save(check,current)

def _zip(root):
    verify(root)
    board=board_at(root)
    if read(root/'rendered.json')!=board:raise ValueError('Save the current edit by composing first')
    from ..publishing import write_notes

    files=['animation_zh.mp4',write_notes(root).name,'animation.json','rendered.json','script_zh.txt','HalfFace.blend',
           'review.json','portrait.jpg','shots.jpg','studio.html','build/cover.jpg','build/board.json',
           'build/frame-0001.jpg','build/mix.wav','build/sound.json','build/poses.json','build/take.json',
           'build/readback.json','build/retake.json','制作说明.md']
    files.extend('build/thumbs/'+row['id']+'.jpg' for row in board['shots'])
    from ...qa.v2.prop_preflight import archive_files
    files.extend(archive_files(root))
    names=[(root,p,'HalfFace/'+p) for p in files]
    names.extend((HERE,p+'.py','HalfFace/source/cinema_ep2/'+p+'.py') for p in
        ['__init__','story','cast2','avenue','tower','unit','record','play','music','screening','finish2','publish','workflow'])
    with TemporaryDirectory(dir=root/'build') as folder:
        tmp=Path(folder)/'film.zip'
        with ZipFile(tmp,'w',ZIP_STORED) as z:
            hashes=[]
            for parent,p,key in names:
                src=parent/p
                if src.resolve()!=src or not src.is_file():raise ValueError('Unexpected file '+p)
                hashes.append(digest(src)+'  '+key.removeprefix('HalfFace/')+'\n')
                z.write(src,key)
            z.writestr('HalfFace/SHA256SUMS',''.join(hashes))
        with ZipFile(tmp) as z:
            if z.testzip():raise ValueError('Archive checksum failure')
            for line in hashes:
                sha,p=line.rstrip().split('  ')
                if hashlib.sha256(z.read('HalfFace/'+p)).hexdigest()!=sha:raise ValueError('Archive copy error')
        target=root/'Curly-S01E02-Cinema.zip'
        tmp.replace(target)
    return target

def run(folder,phase):
    root=Path(folder).resolve()
    with _lock(root):
        if phase=='verify':return verify(root)
        if phase=='pack':return _zip(root)
        if phase not in ('render','preview','compose'):
            raise ValueError('Episode 02 accepts preview, render, compose, verify or pack')
        _prepare(root)
        preview=phase=='preview'
        from ...qa.v2.prop_preflight import gate
        gate(root, board_at(root), "HalfFace.blend", preview=preview)
        if phase!='compose':
            board=board_at(root)
            cache=root/'build'/('rush' if preview else 'frames')
            width,samples,step=(384,1,3) if preview else (1280,board['samples'],1)
            command=['blender','-b','--factory-startup','--disable-autoexec',str(root/'HalfFace.blend'),
                     '-t','8','--python-exit-code','1','-P',str(HERE/'play.py'),'--',str(cache),str(width),
                     str(samples),'cpu',f'0:1440:{step}']
            with (root/'build'/('rush.log' if preview else 'frames.log')).open('ab') as log:
                subprocess.run(command,check=True,stdout=log,stderr=subprocess.STDOUT)
        return publish(root,preview)
