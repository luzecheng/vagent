"""Exercise the worker's actual job protocol without loading Torch or a camera pack."""
from contextlib import nullcontext
import json
from pathlib import Path
import sys
from types import SimpleNamespace as Stub

import numpy as np
from PIL import Image
import pytest

from robotfilm import real_pip_repair as worker


class Tensor(np.ndarray):
    def to(self, *args):
        return self

    def cpu(self):
        return self


@pytest.fixture
def simulation(monkeypatch, tmp_path):
    """Every decoded test pixel records the camera index and original audio time."""
    state = Stub(device='mps', calls=[], fault=None, seeks=[], markers=None)
    model = Stub()
    model.to = lambda *args: model
    model.eval = lambda: model

    def predict(latent, step, encoder_hidden_states):
        state.calls.append(len(latent))
        pred = 10. * latent + encoder_hidden_states
        if state.fault == 'nan':
            pred[0] = np.nan
        return Stub(sample=pred)

    def decode(batch):
        if state.fault == 'short':
            batch = batch[:-1]
        return [np.full((8, 8, 3), value, dtype=np.uint8) for value in batch]

    def blend(original, patch, *args):
        if state.fault != 'blank':
            patch[2:4, 1:3] = 255
        return patch

    def command(args, check):
        state.seeks.append(round(float(args[args.index('-ss')+1]) * 25))

    def load(path, **kwargs):
        if path.name == 'avatar_latents_25fps.pt':
            return np.arange(8).view(Tensor)
        return np.load(path).view(Tensor)

    def save(values, path):
        with Path(path).open('wb') as stream:
            np.save(stream, np.asarray(values))

    def whisper(*args, **kwargs):
        # A periodic numeric time code keeps our test pixels in uint8 range.
        return ((state.seeks[-1] + np.arange(3020)) % 100).view(Tensor)

    audio = Stub(get_audio_feature=lambda path: (None, 0), get_whisper_chunk=whisper)
    engine = Stub(AudioProcessor=lambda **kw: audio, WhisperModel=Stub(from_pretrained=lambda path: model),
                  clear_mps=lambda: None, load_unet_fast=lambda *a, **kw: (predict, {'weight_format':'fp16'}),
                  PositionalEncoding=lambda **kw: Stub(to=lambda *a: Stub(eval=lambda: lambda x: x)),
                  VAE=lambda **kw: Stub(vae=model, decode_latents=decode), get_image_blending=blend)
    torch = Stub(device=lambda kind: Stub(type=kind), float32='float32', float16='float16',
                 backends=Stub(mps=Stub(is_available=lambda: state.device == 'mps')),
                 cuda=Stub(is_available=lambda: False), inference_mode=nullcontext,
                 load=load, save=save, cat=lambda tensors: np.concatenate(tensors).view(Tensor),
                 tensor=lambda *a, **kw: None, isfinite=np.isfinite)

    def write(path, crop, *args):
        if state.markers is None:
            Image.fromarray(crop).save(path)
        else:
            state.markers[int(Path(path).stem)] = int(crop[-1, -1, 0])
        return True

    cv2 = Stub(imread=lambda *a: np.ones((8,8,3), np.uint8), imwrite=write,
               resize=lambda img, *a, **kw: img, INTER_LANCZOS4=4, IMWRITE_PNG_COMPRESSION=16,
               setNumThreads=lambda n: None)
    monkeypatch.setattr(worker, 'os', Stub(environ={}, chdir=lambda path: None))
    monkeypatch.setattr(worker, 'subprocess', Stub(run=command))
    monkeypatch.setattr(sys, 'path', list(sys.path))
    monkeypatch.setitem(sys.modules, "musetalk_avatar_engine", None)
    for module in ("transformers", "musetalk.models.vae", "musetalk.models.unet",
                   "musetalk.utils.audio_processor", "musetalk.utils.blending"):
        monkeypatch.setitem(sys.modules, module, engine)
    monkeypatch.setattr(worker, "_load_unet", engine.load_unet_fast, raising=False)
    monkeypatch.setattr(worker, "_clear_mps", engine.clear_mps, raising=False)
    for name, module in [('torch', torch), ('cv2', cv2)]:
        monkeypatch.setitem(sys.modules, name, module)
    for name, region in [('circle_crops', [1,2,4,0]), ('face_bboxes', [0,0,8,8]),
                         ('blend_crop_boxes', [0,0,8,8])]:
        np.save(tmp_path / (name + '_25fps.npy'), np.tile(region, (8,1)))

    def run(*ranges):
        job = dict(lab=str(tmp_path), pack=str(tmp_path), audio='drive.wav', fps=25,
                   repairs=[dict(start_frame=start, source_frames=ids) for start, ids in ranges])
        path = tmp_path / 'job.json'
        path.write_text(json.dumps(job))
        worker.run(path)
        return json.loads((tmp_path / 'result.json').read_text())

    state.run = run
    return state


def test_full_take_batches_keep_source_mapping_and_tail(simulation, tmp_path, capsys):
    report = simulation.run((0, [6,7,1,2,2,7,6,4,3]))
    assert simulation.calls == [4, 4, 1]
    assert report == {'frames': 9, 'weights': 'fp16'}
    assert '9/9' in capsys.readouterr().out
    for i, expected in enumerate([60,71,12,23,24,75,66,47,38]):
        with Image.open(tmp_path / f'{i}.png') as crop:
            assert crop.size == (4,4)
            assert crop.getpixel((3,3))[0] == expected


def test_local_repairs_preserve_handles_and_output_numbers(simulation, tmp_path):
    simulation.device = 'cpu'
    simulation.run((2, [2,3]), (16, [5]))
    assert simulation.seeks == [0, 10]
    assert sorted(f.name for f in tmp_path.glob('*.png')) == ['16.png','2.png','3.png']
    with Image.open(tmp_path / '16.png') as image:
        assert image.getpixel((3,3))[0] == 66


def test_long_take_keeps_audio_clock_across_window_boundary(simulation):
    simulation.markers = {}
    report = simulation.run((0, [3] * 3003))
    assert simulation.seeks == [0, 2994]  # 120s @ 25 fps, then a six-frame left handle
    assert report['frames'] == 3003
    assert simulation.markers == {i: 30 + i % 100 for i in range(3003)}


@pytest.mark.parametrize('fault,reason', [('nan','UNet'), ('short','VAE'), ('blank','crop')])
def test_bad_inference_does_not_report_success(simulation, tmp_path, fault, reason):
    simulation.fault = fault
    with pytest.raises(RuntimeError, match=reason):
        simulation.run((0, [1,2,3]))
    assert not (tmp_path / 'result.json').exists()
