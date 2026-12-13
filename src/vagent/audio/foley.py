"""Studio-grade procedural Foley SFX library and melody-free spatial room tone synthesizer.

Design principles (2026 Cinema 3-Track Audio):
  - Zero copyright risk, 100% deterministic local synthesis at 48 kHz stereo.
  - Zero melody / zero musical chords in room tone — strictly atmospheric textures
    calibrated to -30 LUFS so users can freely add any BGM on WeChat Channels / Douyin.
  - Semantic Foley cues for editorial storytelling:
      * paper_turn        (纸张翻页)
      * highlighter_sweep (荧光笔划线沙沙声)
      * key_tap           (机械键盘敲击)
      * glass_tap         (全息/玻璃清脆敲击)
      * sub_drop          (低频 Sub-Bass Drop)
  - 0.25s pre-quote breath vacuum envelope for dramatic stillness before soul quotes.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf

SR = 48000

SEMANTIC_FOLEY_NAMES: tuple[str, ...] = (
    "paper_turn",
    "highlighter_sweep",
    "key_tap",
    "glass_tap",
    "sub_drop",
)

ROOM_TONE_THEMES: tuple[str, ...] = (
    "quantum_vault",
    "rainy_metropolis",
    "morning_metropolis",
    "warm_atelier",
    "midnight_forest",
    "editorial_studio",
    "macro_warroom",
    "zen_ink_pavilion",
    "bio_horizon",
    "cloud_observatory",
)


def _fft_bandpass(x: np.ndarray, lo_hz: float, hi_hz: float, sr: int = SR) -> np.ndarray:
    """Zero-phase FFT brickwall-tapered bandpass filter (fast, crisp, zero scipy dependency)."""
    n = len(x)
    if n < 8:
        return x.astype(np.float32, copy=True)
    spec = np.fft.rfft(x.astype(np.float64))
    freqs = np.fft.rfftfreq(n, d=1.0 / sr)
    mask = np.ones_like(freqs)
    if lo_hz > 0.0:
        # Smooth raised-cosine high-pass roll-in
        w_lo = max(20.0, lo_hz * 0.35)
        ramp_lo = np.clip((freqs - (lo_hz - w_lo)) / (2.0 * w_lo), 0.0, 1.0)
        mask *= 0.5 - 0.5 * np.cos(np.pi * ramp_lo)
    if hi_hz < sr * 0.49:
        w_hi = max(40.0, hi_hz * 0.25)
        ramp_hi = np.clip(((hi_hz + w_hi) - freqs) / (2.0 * w_hi), 0.0, 1.0)
        mask *= 0.5 - 0.5 * np.cos(np.pi * ramp_hi)
    y = np.fft.irfft(spec * mask, n=n)
    return y.astype(np.float32)


def _pink_noise(rng: np.random.Generator, n: int) -> np.ndarray:
    """Generate 1/f pink noise via FFT spectral shaping."""
    white = rng.standard_normal(n)
    spec = np.fft.rfft(white)
    freqs = np.fft.rfftfreq(n, d=1.0 / SR)
    scale = 1.0 / np.sqrt(np.maximum(freqs, 18.0))
    scale[0] = 0.0
    pink = np.fft.irfft(spec * scale, n=n)
    peak = float(np.max(np.abs(pink))) + 1e-9
    return (pink / peak).astype(np.float32)


def _normalize_stereo(arr: np.ndarray, peak_target: float = 0.89) -> np.ndarray:
    peak = float(np.max(np.abs(arr))) if len(arr) else 0.0
    if peak > 1e-6:
        arr = arr * np.float32(peak_target / peak)
    return arr.astype(np.float32)


def synth_paper_turn(sr: int = SR, seed: int = 101) -> np.ndarray:
    """Crisp archival paper page-turn Foley (~0.42s stereo)."""
    rng = np.random.default_rng(seed)
    n = int(0.42 * sr)
    t = np.linspace(0.0, 0.42, n, dtype=np.float32)

    # Dual-channel slightly decorrelated parchment rustle
    l_n = _fft_bandpass(_pink_noise(rng, n), 950.0, 5200.0, sr)
    r_n = _fft_bandpass(_pink_noise(rng, n), 1100.0, 5600.0, sr)
    # Two-phase flutter envelope: lift-off brush + settle snap
    env1 = np.exp(-((t - 0.11) / 0.068) ** 2) * 0.78
    env2 = np.exp(-((t - 0.25) / 0.075) ** 2) * 1.00
    body = _fft_bandpass(_pink_noise(rng, n), 180.0, 620.0, sr) * np.exp(-((t - 0.23) / 0.032) ** 2) * 0.55
    env = env1 + env2
    # Gentle left-to-right stereo page sweep
    pan_l = np.linspace(1.0, 0.65, n, dtype=np.float32)
    pan_r = np.linspace(0.65, 1.0, n, dtype=np.float32)
    stereo = np.stack([l_n * env * pan_l + body, r_n * env * pan_r + body], axis=1)
    fade = int(0.012 * sr)
    stereo[:fade] *= np.linspace(0.0, 1.0, fade, dtype=np.float32)[:, None]
    stereo[-fade:] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)[:, None]
    return _normalize_stereo(stereo, 0.85)


def synth_highlighter_sweep(sr: int = SR, seed: int = 202) -> np.ndarray:
    """Warm felt-tip highlighter sweeping across textured newsprint (~0.46s stereo)."""
    rng = np.random.default_rng(seed)
    n = int(0.46 * sr)
    t = np.linspace(0.0, 0.46, n, dtype=np.float32)

    # Smooth S-curve felt friction band + subtle high fiber grain
    friction_l = _fft_bandpass(_pink_noise(rng, n), 1400.0, 4200.0, sr)
    friction_r = _fft_bandpass(_pink_noise(rng, n), 1550.0, 4400.0, sr)
    # Subtle micro-ripple mimicking textured paper weave (~42 Hz modulation)
    weave = 0.86 + 0.14 * np.sin(2.0 * np.pi * 42.0 * t)
    # Smooth onset, steady press, quick lift-off
    attack = np.clip(t / 0.065, 0.0, 1.0) ** 1.4
    release = np.clip((0.46 - t) / 0.095, 0.0, 1.0) ** 1.6
    # Subtle initial pen touch transient
    touch = _fft_bandpass(_pink_noise(rng, n), 420.0, 1200.0, sr) * np.exp(-((t - 0.025) / 0.015) ** 2) * 0.45
    env = attack * release * weave
    pan_l = np.linspace(0.95, 0.72, n, dtype=np.float32)
    pan_r = np.linspace(0.72, 0.95, n, dtype=np.float32)
    stereo = np.stack([friction_l * env * pan_l + touch, friction_r * env * pan_r + touch], axis=1)
    return _normalize_stereo(stereo, 0.82)


def synth_key_tap(sr: int = SR, seed: int = 303) -> np.ndarray:
    """Crisp tactile mechanical keycap thock + click (~0.11s stereo)."""
    rng = np.random.default_rng(seed)
    n = int(0.11 * sr)
    t = np.linspace(0.0, 0.11, n, dtype=np.float32)

    # Sharp tactile switch click + warm PBT keycap body thock
    click = _fft_bandpass(rng.standard_normal(n).astype(np.float32), 2600.0, 6800.0, sr) * np.exp(-t / 0.0045)
    thock = np.sin(2.0 * np.pi * (460.0 * np.exp(-t * 14.0) + 180.0) * t) * np.exp(-t / 0.018)
    wood = _fft_bandpass(_pink_noise(rng, n), 320.0, 1100.0, sr) * np.exp(-t / 0.014) * 0.55
    mono = click * 0.85 + thock * 0.72 + wood
    stereo = np.stack([mono, mono * 0.96], axis=1)
    return _normalize_stereo(stereo, 0.86)


def synth_glass_tap(sr: int = SR, seed: int = 404) -> np.ndarray:
    """Luminous crystal glass / holographic panel tap (~0.28s stereo)."""
    rng = np.random.default_rng(seed)
    n = int(0.28 * sr)
    t = np.linspace(0.0, 0.28, n, dtype=np.float32)

    # Pure glassy inharmonic partials (clean, airy, refined)
    p1 = np.sin(2.0 * np.pi * 2340.0 * t) * np.exp(-t / 0.055)
    p2 = np.sin(2.0 * np.pi * 4685.0 * t + 0.4) * np.exp(-t / 0.032) * 0.42
    p3 = np.sin(2.0 * np.pi * 7120.0 * t + 1.1) * np.exp(-t / 0.018) * 0.18
    attack_tick = _fft_bandpass(rng.standard_normal(n).astype(np.float32), 3200.0, 8200.0, sr) * np.exp(-t / 0.003) * 0.35
    l_ch = p1 + p2 + p3 + attack_tick
    r_ch = (
        np.sin(2.0 * np.pi * 2344.0 * t) * np.exp(-t / 0.056)
        + np.sin(2.0 * np.pi * 4690.0 * t + 0.6) * np.exp(-t / 0.031) * 0.40
        + p3 * 0.9
        + attack_tick * 0.92
    )
    fade_in = int(0.0015 * sr)
    stereo = np.stack([l_ch, r_ch], axis=1).astype(np.float32)
    stereo[:fade_in] *= np.linspace(0.0, 1.0, fade_in, dtype=np.float32)[:, None]
    return _normalize_stereo(stereo, 0.84)


def synth_sub_drop(sr: int = SR, seed: int = 505) -> np.ndarray:
    """Cinematic low-frequency Sub-Bass Drop (94Hz -> 34Hz, ~0.78s stereo)."""
    rng = np.random.default_rng(seed)
    n = int(0.78 * sr)
    t = np.linspace(0.0, 0.78, n, dtype=np.float32)

    # Exponential pitch glide from 94Hz down to deep 34Hz
    f_t = 34.0 + 60.0 * np.exp(-t / 0.18)
    phase = 2.0 * np.pi * np.cumsum(f_t) / float(sr)
    sub = np.sin(phase)
    # Subtle 2nd harmonic warmth so phone speakers still feel the drop
    warm = 0.24 * np.sin(2.0 * phase) * np.exp(-t / 0.24)
    # Soft punch transient at t=0
    punch = _fft_bandpass(_pink_noise(rng, n), 60.0, 320.0, sr) * np.exp(-t / 0.028) * 0.32
    env = np.clip(t / 0.012, 0.0, 1.0) * np.exp(-t / 0.31)
    sig = np.tanh((sub + warm) * env * 1.25) + punch
    fade_out = int(0.05 * sr)
    sig[-fade_out:] *= np.linspace(1.0, 0.0, fade_out, dtype=np.float32)
    stereo = np.stack([sig, sig], axis=1).astype(np.float32)
    return _normalize_stereo(stereo, 0.88)


_SYNTH_MAP = {
    "paper_turn": synth_paper_turn,
    "highlighter_sweep": synth_highlighter_sweep,
    "key_tap": synth_key_tap,
    "glass_tap": synth_glass_tap,
    "sub_drop": synth_sub_drop,
}


def ensure_foley_library(sfx_dir: Path, *, overwrite: bool = False) -> dict[str, Path]:
    """Ensure all 5 semantic Foley WAV assets exist inside ``robotfilm/sfx/``."""
    sfx_dir = Path(sfx_dir)
    sfx_dir.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}
    for name, fn in _SYNTH_MAP.items():
        out = sfx_dir / f"{name}.wav"
        if overwrite or not out.is_file() or out.stat().st_size < 1024:
            arr = fn(SR)
            sf.write(out, arr, SR, subtype="PCM_16")
        paths[name] = out
    return paths


def synthesize_room_tone(
    duration: float,
    world_theme: str = "midnight_forest",
    *,
    seed: int = 19,
    sr: int = SR,
) -> np.ndarray:
    """Synthesize a strictly melody-free, theme-matched spatial room tone bed (48kHz stereo).

    Zero musical notes or chords — designed to sit quietly at -30 LUFS beneath voice
    and stay 100% compatible with user-selected BGM on publishing platforms.
    """
    n = max(1, int(round(max(0.5, float(duration)) * sr)))
    theme = str(world_theme or "midnight_forest").strip().lower()
    rng = np.random.default_rng(seed + sum(ord(c) for c in theme) * 17)
    t = np.linspace(0.0, n / float(sr), n, dtype=np.float32)

    p_l = _pink_noise(rng, n)
    p_r = _pink_noise(rng, n)

    if theme == "quantum_vault":
        # Deep quiet chamber air + gentle non-pitched shimmering electrostatic pulse breath
        air_l = _fft_bandpass(p_l, 95.0, 520.0, sr)
        air_r = _fft_bandpass(p_r, 105.0, 540.0, sr)
        shimmer_l = _fft_bandpass(p_l, 1600.0, 3600.0, sr) * (0.20 + 0.16 * np.sin(2.0 * np.pi * 0.22 * t))
        shimmer_r = _fft_bandpass(p_r, 1650.0, 3700.0, sr) * (0.20 + 0.16 * np.sin(2.0 * np.pi * 0.22 * t + 1.1))
        stereo = np.stack([air_l + shimmer_l * 0.32, air_r + shimmer_r * 0.32], axis=1)
    elif theme in {"morning_metropolis", "cloud_observatory"}:
        # Crisp open-air morning rooftop breeze + distant airy sunlit city hum (zero rain)
        breeze_l = _fft_bandpass(p_l, 220.0, 1400.0, sr) * (0.72 + 0.28 * np.sin(2.0 * np.pi * 0.11 * t))
        breeze_r = _fft_bandpass(p_r, 240.0, 1480.0, sr) * (0.72 + 0.28 * np.sin(2.0 * np.pi * 0.11 * t + 0.7))
        low_l = _fft_bandpass(p_l, 70.0, 210.0, sr) * 0.30
        low_r = _fft_bandpass(p_r, 75.0, 220.0, sr) * 0.30
        stereo = np.stack([breeze_l + low_l, breeze_r + low_r], axis=1)
    elif theme == "rainy_metropolis":
        # Soft distant rooftop drizzle + sparse micro raindrop patters
        rain_l = _fft_bandpass(p_l, 620.0, 4400.0, sr) * (0.88 + 0.12 * np.sin(2.0 * np.pi * 0.14 * t))
        rain_r = _fft_bandpass(p_r, 660.0, 4600.0, sr) * (0.88 + 0.12 * np.sin(2.0 * np.pi * 0.14 * t + 0.9))
        # Distant muted city low air
        low_l = _fft_bandpass(p_l, 70.0, 260.0, sr) * 0.45
        low_r = _fft_bandpass(p_r, 75.0, 270.0, sr) * 0.45
        # Soft sparse droplets
        drops = np.zeros((n, 2), dtype=np.float32)
        n_drops = max(8, int(duration * 3.5))
        drop_len = int(0.018 * sr)
        dt_arr = np.linspace(0.0, 0.018, drop_len, dtype=np.float32)
        drop_env = np.exp(-dt_arr / 0.004)
        for _ in range(n_drops):
            pos = int(rng.integers(0, max(1, n - drop_len)))
            ch = int(rng.integers(0, 2))
            amp = float(rng.uniform(0.08, 0.24))
            d_noise = _fft_bandpass(rng.standard_normal(drop_len).astype(np.float32), 1800.0, 5200.0, sr)
            drops[pos:pos + drop_len, ch] += d_noise * drop_env * amp
        stereo = np.stack([rain_l + low_l, rain_r + low_r], axis=1) + drops
    elif theme == "warm_atelier":
        # Quiet sunlit wooden room air with soft low-mid acoustic warmth
        air_l = _fft_bandpass(p_l, 85.0, 1100.0, sr) * (0.90 + 0.10 * np.sin(2.0 * np.pi * 0.11 * t))
        air_r = _fft_bandpass(p_r, 90.0, 1150.0, sr) * (0.90 + 0.10 * np.sin(2.0 * np.pi * 0.11 * t + 0.7))
        stereo = np.stack([air_l, air_r], axis=1)
    elif theme == "editorial_studio":
        # Ultra-clean acoustically treated broadcast studio air (velvety low-mid floor, zero distractions)
        air_l = _fft_bandpass(p_l, 70.0, 440.0, sr) * (0.95 + 0.05 * np.sin(2.0 * np.pi * 0.08 * t))
        air_r = _fft_bandpass(p_r, 74.0, 455.0, sr) * (0.95 + 0.05 * np.sin(2.0 * np.pi * 0.08 * t + 0.6))
        stereo = np.stack([air_l, air_r], axis=1)
    elif theme == "macro_warroom":
        # Deep operations-room air + muted non-pitched shortwave radar telemetry breath
        low_l = _fft_bandpass(p_l, 80.0, 380.0, sr)
        low_r = _fft_bandpass(p_r, 85.0, 395.0, sr)
        pulse_l = _fft_bandpass(p_l, 1100.0, 2600.0, sr) * (0.16 + 0.14 * np.sin(2.0 * np.pi * 0.18 * t))
        pulse_r = _fft_bandpass(p_r, 1150.0, 2650.0, sr) * (0.16 + 0.14 * np.sin(2.0 * np.pi * 0.18 * t + 1.2))
        stereo = np.stack([low_l + pulse_l * 0.28, low_r + pulse_r * 0.28], axis=1)
    elif theme == "zen_ink_pavilion":
        # Gentle bamboo wind swell + soft distant mountain stream shimmer (melody-free)
        swell_l = 0.78 + 0.22 * np.sin(2.0 * np.pi * 0.10 * t)
        swell_r = 0.78 + 0.22 * np.sin(2.0 * np.pi * 0.10 * t + 1.1)
        bamboo_l = _fft_bandpass(p_l, 180.0, 1450.0, sr) * swell_l
        bamboo_r = _fft_bandpass(p_r, 190.0, 1500.0, sr) * swell_r
        brook_l = _fft_bandpass(p_l, 1500.0, 3800.0, sr) * (0.18 + 0.08 * np.sin(2.0 * np.pi * 0.31 * t))
        brook_r = _fft_bandpass(p_r, 1550.0, 3900.0, sr) * (0.18 + 0.08 * np.sin(2.0 * np.pi * 0.31 * t + 0.9))
        stereo = np.stack([bamboo_l + brook_l * 0.30, bamboo_r + brook_r * 0.30], axis=1)
    elif theme == "bio_horizon":
        # Silky laminar-flow cleanroom laboratory air
        lam_l = _fft_bandpass(p_l, 110.0, 920.0, sr) * (0.93 + 0.07 * np.sin(2.0 * np.pi * 0.13 * t))
        lam_r = _fft_bandpass(p_r, 118.0, 960.0, sr) * (0.93 + 0.07 * np.sin(2.0 * np.pi * 0.13 * t + 0.8))
        stereo = np.stack([lam_l, lam_r], axis=1)
    else:
        # midnight_forest: serene nocturnal cedar breeze gently swelling and receding
        swell_l = 0.76 + 0.24 * np.sin(2.0 * np.pi * 0.09 * t)
        swell_r = 0.76 + 0.24 * np.sin(2.0 * np.pi * 0.09 * t + 1.3)
        breeze_l = _fft_bandpass(p_l, 160.0, 1750.0, sr) * swell_l
        breeze_r = _fft_bandpass(p_r, 170.0, 1800.0, sr) * swell_r
        stereo = np.stack([breeze_l, breeze_r], axis=1)

    fade_in = min(n // 4, int(1.2 * sr))
    fade_out = min(n // 4, int(1.5 * sr))
    if fade_in > 1:
        stereo[:fade_in] *= np.linspace(0.0, 1.0, fade_in, dtype=np.float32)[:, None]
    if fade_out > 1:
        stereo[-fade_out:] *= np.linspace(1.0, 0.0, fade_out, dtype=np.float32)[:, None]
    return _normalize_stereo(stereo, 0.50)


def build_breath_vacuum_envelope(
    n_samples: int,
    breath_vacuums: list[float] | None,
    *,
    sr: int = SR,
    pre_s: float = 0.25,
    depth_db: float = 18.0,
) -> np.ndarray:
    """Create a smooth 0.25s pre-quote acoustic vacuum gain envelope (-18 dB drop before soul quotes)."""
    env = np.ones(n_samples, dtype=np.float32)
    if not breath_vacuums or n_samples <= 0:
        return env
    floor = float(10.0 ** (-abs(depth_db) / 20.0))
    fade_down = max(1, int(0.025 * sr))
    fade_up = max(1, int(0.045 * sr))
    for t_q in breath_vacuums:
        end_i = int(round(float(t_q) * sr))
        start_i = int(round(max(0.0, float(t_q) - float(pre_s)) * sr))
        if end_i <= 0 or start_i >= n_samples or end_i <= start_i:
            continue
        s0 = max(0, start_i)
        s1 = min(n_samples, end_i)
        # Apply deep stillness floor across [s0, s1] with smooth cosine ramps
        d_len = min(fade_down, max(1, (s1 - s0) // 3))
        if d_len > 1:
            ramp_dn = 1.0 - (1.0 - floor) * (0.5 - 0.5 * np.cos(np.linspace(0.0, np.pi, d_len, dtype=np.float32)))
            env[s0:s0 + d_len] = np.minimum(env[s0:s0 + d_len], ramp_dn)
        env[s0 + d_len:s1] = np.minimum(env[s0 + d_len:s1], floor)
        u_end = min(n_samples, s1 + fade_up)
        u_len = u_end - s1
        if u_len > 1:
            ramp_up = floor + (1.0 - floor) * (0.5 - 0.5 * np.cos(np.linspace(0.0, np.pi, u_len, dtype=np.float32)))
            env[s1:u_end] = np.minimum(env[s1:u_end], ramp_up)
    return env
