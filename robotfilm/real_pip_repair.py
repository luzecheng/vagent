"""Local MuseTalk inference for a continuous take or selected repair intervals."""
from __future__ import annotations

import gc
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time


def _clear_mps():
    import torch

    gc.collect()
    if torch.backends.mps.is_available():
        torch.mps.empty_cache()


def _load_unet(models, device, dtype):
    """Open the shared v1.5 weights without importing a separate layout or rendering """
    import torch
    from diffusers import UNet2DConditionModel
    from safetensors.torch import load_file, save_file

    base = models / "musetalkV15"
    config = json.loads((base / "musetalk.json").read_text(encoding="utf-8"))
    half = base / "unet_fp16.safetensors"
    if dtype == torch.float16 and half.is_file():
        state = load_file(str(half), device="cpu")
    else:
        state = torch.load(base / "unet.pth", map_location="cpu", weights_only=True)
        if dtype == torch.float16:
            for key, value in state.items():
                state[key] = (value.half() if value.is_floating_point() else value).contiguous()
            # Never expose a partially written cache to another render.
            with tempfile.TemporaryDirectory(dir=base) as scratch:
                target = Path(scratch) / half.name
                save_file(state, str(target))
                target.replace(half)
    with torch.device("meta"):
        model = UNet2DConditionModel(**config)
    model.load_state_dict(state, assign=True)
    del state
    model = model.to(device=device, dtype=dtype).eval()
    return model, {"weight_format": "safetensors_fp16" if dtype == torch.float16 else "pth_fp32"}


def _windows(repairs, fps):
    """Keep ordinary episodes intact. Limit long windows to 120s plus audio handles."""
    limit = 120 * fps
    for span in repairs:
        ids = span["source_frames"]
        for offset in range(0, len(ids), limit):
            yield span["start_frame"] + offset, ids[offset:offset + limit]


def run(job_path: Path) -> None:
    job = json.loads(job_path.read_text(encoding="utf-8"))
    lab, pack = Path(job["lab"]), Path(job["pack"])
    out = job_path.parent
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", TOKENIZERS_PARALLELISM="false",
                      PYTORCH_ENABLE_MPS_FALLBACK="1")
    sys.path.insert(0, str(lab / "MuseTalk"))
    os.chdir(lab / "MuseTalk")
    import cv2
    import numpy as np
    import torch
    from transformers import WhisperModel
    from musetalk.models.unet import PositionalEncoding
    from musetalk.models.vae import VAE
    from musetalk.utils.audio_processor import AudioProcessor
    from musetalk.utils.blending import get_image_blending

    device = torch.device("mps" if torch.backends.mps.is_available() else
                          "cuda" if torch.cuda.is_available() else "cpu")
    dtype = torch.float32 if device.type == "cpu" else torch.float16
    models = lab / "MuseTalk/models"
    fps = int(job["fps"])
    windows = list(_windows(job["repairs"], fps))
    total = sum(len(ids) for _, ids in windows)
    batch_size = 4 if device.type == "mps" else 1
    started = time.monotonic()

    def progress(stage, count):
        if count == total or count % 64 == 0:
            print(f"MuseTalk {stage} {count}/{total} on {device.type}, "
                  f"elapsed {time.monotonic() - started:.1f}s", flush=True)

    cv2.setNumThreads(1)
    with torch.inference_mode(), tempfile.TemporaryDirectory(dir=out) as tmp:
        # Load only one model at a time. Intermediate tensors are local to this job.
        proc = AudioProcessor(feature_extractor_path=str(models / "whisper"))
        wh = WhisperModel.from_pretrained(str(models / "whisper")).to(device, dtype).eval()
        for part, (start, ids) in enumerate(windows):
            # Short original-audio handles let Whisper hear the neighboring syllables.
            left = min(start, 6)
            length = (left + len(ids) + 8) / fps
            wav = Path(tmp) / "drive.wav"
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", str((start-left)/fps),
                            "-i", job["audio"], "-t", str(length), "-af", "apad", "-ar", "16000",
                            "-ac", "1", str(wav)], check=True)
            sound, samples = proc.get_audio_feature(str(wav))
            chunks = proc.get_whisper_chunk(sound, device, dtype, wh, samples, fps=fps,
                                            audio_padding_length_left=2, audio_padding_length_right=2)
            audio = chunks[left:left+len(ids)].cpu()
            if len(audio) != len(ids):
                raise RuntimeError(f"Incomplete audio context for MuseTalk at frame {start}")
            torch.save(audio, Path(tmp) / f"audio-{part}.pt")
            del chunks, sound, audio
        del wh, proc
        _clear_mps()
        progress("Whisper", total)
        latents = torch.load(pack / "avatar_latents_25fps.pt", map_location="cpu", weights_only=True)
        unet, meta = _load_unet(models, device, dtype)
        pe = PositionalEncoding(d_model=384).to(device, dtype).eval()
        step = torch.tensor([0], device=device)
        count = 0
        for part, (start, ids) in enumerate(windows):
            audio = torch.load(Path(tmp) / f"audio-{part}.pt", map_location="cpu", weights_only=True)
            predicted = []
            for i in range(0, len(ids), batch_size):
                sources = ids[i:i+batch_size]
                embedding = pe(audio[i:i+batch_size].to(device, dtype))
                latent = latents[sources].to(device, dtype)
                pred = unet(latent, step, encoder_hidden_states=embedding).sample.cpu()
                if len(pred) != len(sources) or not torch.isfinite(pred).all():
                    raise RuntimeError(f"Invalid MuseTalk UNet prediction at frame {start+i}")
                predicted.append(pred)
                count += len(pred)
                progress("UNet", count)
            torch.save(torch.cat(predicted), Path(tmp) / f"pred-{part}.pt")
            del predicted, audio
        del unet, pe, latents
        _clear_mps()
        vae = VAE(model_path=str(models / "sd-vae"), use_float16=dtype == torch.float16)
        vae.vae = vae.vae.to(device, dtype).eval()
        vae.device = device
        boxes = np.load(pack / "face_bboxes_25fps.npy")
        blend = np.load(pack / "blend_crop_boxes_25fps.npy")
        circles = np.load(pack / "circle_crops_25fps.npy")
        count = 0
        for part, (start, ids) in enumerate(windows):
            predicted = torch.load(Path(tmp) / f"pred-{part}.pt", map_location="cpu", weights_only=True)
            for i in range(0, len(ids), 4):
                sources = ids[i:i+4]
                faces = vae.decode_latents(predicted[i:i+4].to(device, dtype))
                if len(faces) != len(sources):
                    raise RuntimeError(f"Incomplete MuseTalk VAE output at frame {start+i}")
                for index, (src, face) in enumerate(zip(sources, faces), start+i):
                    original = cv2.imread(str(pack / "frames_25fps" / f"{src+1:05d}.jpg"))
                    mask = cv2.imread(str(pack / "bisenet_masks_25fps" / f"{src:05d}.png"), 0)
                    if original is None or mask is None:
                        raise RuntimeError(f"Missing MuseTalk source image or mask for frame {src}")
                    x, y, r, b = boxes[src].tolist()
                    patch = cv2.resize(face, (r-x, b-y), interpolation=cv2.INTER_LANCZOS4)
                    blended = get_image_blending(original, patch, [x, y, r, b], mask, blend[src].tolist())
                    x, y, side, _ = circles[src]
                    crop = blended[y:y+side, x:x+side]
                    if crop.shape[:2] != (side, side) or not np.ptp(crop):
                        raise RuntimeError(f"Invalid MuseTalk crop at frame {index}")
                    if not cv2.imwrite(str(out / f"{index}.png"), crop, [cv2.IMWRITE_PNG_COMPRESSION, 1]):
                        raise OSError(f"Could not save MuseTalk frame {index}")
                    count += 1
                    progress("Blend", count)
            del predicted
        (out / "result.json").write_text(json.dumps({"frames": count, "weights": meta["weight_format"]}))


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve())
