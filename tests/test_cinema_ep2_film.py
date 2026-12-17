"""Production boundaries for the local Half Face master."""
import json
from pathlib import Path
import pytest
from PIL import Image
from vagent.animation.cinema_ep2 import story, workflow, finish2, publish
from vagent.animation.v2.cache import save,digest


def test_edit_points_and_exposures():
    board=story.plan()
    assert len(board['shots'])==33
    for item in board['shots']:
        start=item['start']
        assert int(start*24)==start*24 and story.cut(board,start)==(item['id'],0.)
    assert [story.cut(board,k/24)[0] for k in finish2.EXPOSURES]==['sky','portrait','last']
    assert sum(story.cut(board,i/24)[0]=='anchor' for i in range(1440))==39


def test_regrade_does_not_retime_rig(tmp_path):
    board=story.plan()
    board['grade']['warmth']=.1
    board['title']='A Little Higher'
    board['shots'][0]['text']='A silver trail.'
    save(tmp_path/'animation.json',board)
    assert publish.board_at(tmp_path)==board
    board['shots'][1]['start']+=.5
    save(tmp_path/'animation.json',board)
    with pytest.raises(ValueError,match='fixed camera'):
        publish.board_at(tmp_path)


def test_shutter_and_photo():
    plate=Image.new('RGB',(384,216),'#45434a')
    still=finish2.snapshot(Image.new('RGB',plate.size,'#cd8457'))
    for at in finish2.EXPOSURES:
        frm=finish2.overlay(plate.copy(),at,still)
        assert min(frm.getpixel((0,0)))>201
        assert finish2.overlay(plate.copy(),at+9,still).getpixel((0,0))==plate.getpixel((0,0))
    assert finish2.overlay(plate.copy(),1320,still).getpixel((192,108))==(205,132,87)


def test_bad_take_does_not_reuse_plates(tmp_path):
    save(tmp_path/'animation.json',story.plan())
    save(tmp_path/'build/poses.json',{})
    blend=tmp_path/'HalfFace.blend'
    blend.write_bytes(b'blocking take')
    workflow._prepare(tmp_path)
    blend.write_bytes(b'new take')
    with pytest.raises(ValueError,match='Scene changed'):
        workflow._prepare(tmp_path)


def test_plate_checks_reject_modified_input(tmp_path):
    frame=tmp_path/'f0000.jpg'
    Image.new('RGB',(384,216),'#356789').save(frame)
    frame.with_suffix('.sha256').write_text(digest(frame))
    assert publish.plate(tmp_path,2,3,(384,216),story.plan()).size==(384,216)
    frame.write_bytes(b'broken')
    with pytest.raises(ValueError,match='Invalid frame'):
        publish.plate(tmp_path,2,3,(384,216),story.plan())
