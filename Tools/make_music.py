#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
make_music.py - ORIGINAL procedural music and stings for "Heroes of Egypt".

Synthesizes, in an Egyptian / Arabic idiom (maqamat with true quarter tones,
oud, qanun, ney, darbuka, riq, claps, lantern bells, string pad, drone):

  MenuTheme.wav        title loop   Rast on C,   ~98 BPM maqsum
  Music_Day.wav        free roam    Bayati on D, ~90 BPM maqsum (sparse)
  Music_Night.wav      Ramadan night Ajam on F,  ~104 BPM baladi
  Music_Rush.wav       timed missions Hijaz on D, ~128 BPM fast maqsum / ayoub
  MissionComplete.wav  sting (44.1 kHz)
  ChapterCard.wav      sting (44.1 kHz)
  MissionFailed.wav    sting (44.1 kHz)

All melodies are original motifs written below as scale-degree lists.
Only numpy, scipy and the standard library are used for audio (PIL only for
the optional spectrogram check images).  Fully deterministic (fixed seeds).

Loops are seamless: their length is an exact number of bars, everything
(including reverb and ringing notes) is rendered past the end and the tail is
folded back onto the start, and the limiter works circularly.

Usage:
  python make_music.py [--out DIR] [--check-dir DIR] [--only NAME ...] [--no-png]
"""
import argparse
import math
import os
import tempfile
import time

import numpy as np
from scipy import signal
from scipy.io import wavfile
from scipy.ndimage import minimum_filter1d, uniform_filter1d

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_DIR = os.path.dirname(TOOLS_DIR)
OUT_DIR = os.path.join(REPO_DIR, "HeroesOfEgypt", "Assets", "_Project", "Audio",
                       "Resources", "HoE_Audio")
CHECK_DIR = os.path.join(tempfile.gettempdir(), "hoe_music_check")

TWO_PI = 2.0 * np.pi


# =============================================================================
# Small helpers
# =============================================================================
def cents(c):
    return 2.0 ** (c / 1200.0)


def db(x):
    return 20.0 * math.log10(max(float(x), 1e-12))


def undb(d):
    return 10.0 ** (d / 20.0)


def rms(x):
    return float(np.sqrt(np.mean(np.square(x, dtype=np.float64))))


def midi_hz(m):
    return 440.0 * 2.0 ** ((m - 69) / 12.0)


def pan_gains(p):
    """Constant-power pan, p in [-1, 1]."""
    p = min(1.0, max(-1.0, float(p)))
    th = (p + 1.0) * np.pi / 4.0
    return math.cos(th), math.sin(th)


def fade_out_from(y, i0):
    """Raised-cosine fade from sample i0 to the end (in place)."""
    n = y.shape[0]
    i0 = max(0, min(int(i0), n - 1))
    m = n - i0
    if m > 0:
        w = 0.5 * (1.0 + np.cos(np.pi * np.arange(m) / m))
        if y.ndim == 1:
            y[i0:] *= w
        else:
            y[i0:] *= w[:, None]
    return y


def fade_in(y, m):
    m = min(int(m), y.shape[0])
    if m > 0:
        w = 0.5 - 0.5 * np.cos(np.pi * np.arange(m) / m)
        if y.ndim == 1:
            y[:m] *= w
        else:
            y[:m] *= w[:, None]
    return y


def normalize_peak(y):
    return y / (np.max(np.abs(y)) + 1e-12)


# =============================================================================
# Tuning: maqamat in cents above the tonic (quarter tones = 12-TET -50 cents)
# =============================================================================
MAQAM = {
    "rast":     [0, 200, 350, 500, 700, 900, 1050],   # C D E-half-flat F G A B-half-flat
    "bayati":   [0, 150, 300, 500, 700, 800, 1000],   # D E-half-flat F G A Bb C
    "nahawand": [0, 200, 300, 500, 700, 800, 1100],   # D E F G A Bb C#
    "ajam":     [0, 200, 400, 500, 700, 900, 1100],   # major
    "hijaz":    [0, 100, 400, 500, 700, 800, 1000],   # D Eb F# G A Bb C
}


def deg_hz(tonic, scale, d):
    """Scale degree -> Hz.  d is an int (0 = tonic, 7 = octave, negative below)
    or a tuple (degree, cents_alteration), e.g. (6, -50) for B-flat in Rast."""
    alt = 0.0
    if isinstance(d, tuple):
        d, alt = d
    o, k = divmod(int(d), 7)
    return tonic * cents(scale[k] + 1200.0 * o + alt)


def shift_deg(d, s):
    if isinstance(d, tuple):
        return (d[0] + s, d[1])
    return d + s


def seq(spec, start_beat):
    """[(degree|None, beats), ...] -> [(start_beat, dur_beats, degree), ...]"""
    out, b = [], float(start_beat)
    for d, du in spec:
        if d is not None:
            out.append((b, float(du), d))
        b += du
    return out


def spec_beats(spec):
    return sum(du for _, du in spec)


def simplify(notes, grid=1.0, max_hold=2.0):
    """Heterophonic reduction: keep notes on the beat grid (or long ones) and
    sustain each until the next kept note (up to max_hold beats)."""
    def on_grid(b):
        return abs(b / grid - round(b / grid)) < 1e-6
    kept = [n for n in notes if on_grid(n[0]) or n[1] >= grid]
    out = []
    for i, (b, d, g) in enumerate(kept):
        end = b + d
        if i + 1 < len(kept):
            nb = kept[i + 1][0]
            if nb - b <= max_hold + 1e-9:
                end = max(end, nb)
        out.append((b, end - b, g))
    return out


# =============================================================================
# Filters
# =============================================================================
def sos_lp(fc, sr, order=2):
    return signal.butter(order, min(fc, 0.45 * sr), "lowpass", fs=sr, output="sos")


def sos_hp(fc, sr, order=2):
    return signal.butter(order, fc, "highpass", fs=sr, output="sos")


def sos_bp(lo, hi, sr, order=2):
    return signal.butter(order, [lo, min(hi, 0.45 * sr)], "bandpass", fs=sr, output="sos")


def sos_peak(fc, gain_db, q, sr):
    """RBJ peaking EQ biquad."""
    a = 10.0 ** (gain_db / 40.0)
    w0 = TWO_PI * fc / sr
    alpha = math.sin(w0) / (2.0 * q)
    cw = math.cos(w0)
    b0, b1, b2 = 1 + alpha * a, -2 * cw, 1 - alpha * a
    a0, a1, a2 = 1 + alpha / a, -2 * cw, 1 - alpha / a
    return np.array([[b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0]])


def sos_shelf_hi(fc, gain_db, sr, s=0.8):
    """RBJ high-shelf biquad."""
    a = 10.0 ** (gain_db / 40.0)
    w0 = TWO_PI * fc / sr
    cw = math.cos(w0)
    alpha = math.sin(w0) / 2.0 * math.sqrt((a + 1.0 / a) * (1.0 / s - 1.0) + 2.0)
    sa = 2.0 * math.sqrt(a) * alpha
    b0 = a * ((a + 1) + (a - 1) * cw + sa)
    b1 = -2 * a * ((a - 1) + (a + 1) * cw)
    b2 = a * ((a + 1) + (a - 1) * cw - sa)
    a0 = (a + 1) - (a - 1) * cw + sa
    a1 = 2 * ((a - 1) - (a + 1) * cw)
    a2 = (a + 1) - (a - 1) * cw - sa
    return np.array([[b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0]])


def filt(sos, x):
    return signal.sosfilt(sos, x, axis=0)


# =============================================================================
# Karplus-Strong plucked string (block-vectorized)
# =============================================================================
_KS = {}


def qlen(sec, sr, q=0.05):
    """Length in samples, rounded up to a multiple of q seconds (cache friendly)."""
    return int(math.ceil(max(sec, q) / q) * q * sr)


def ks_string(sr, freq, n, p, t60, bright, pos, var):
    """Karplus-Strong string.  Loop filter = symmetric lowpass [p, 1-2p, p]
    convolved with a linear fractional delay, so tuning is exact to well
    under a cent (quarter tones stay in tune).  Every dependency is at least
    N samples back, so the recursion is evaluated N samples at a time."""
    key = (sr, round(freq, 3), n, p, round(t60, 3), bright, pos, var)
    hit = _KS.get(key)
    if hit is not None:
        return hit
    dly = sr / freq
    N = int(math.floor(dly - 1.0))
    fr = dly - 1.0 - N
    taps = np.array([p * (1 - fr), (1 - 2 * p) * (1 - fr) + p * fr,
                     p * (1 - fr) + (1 - 2 * p) * fr, p * fr])
    w = TWO_PI * freq / sr
    hmag = abs(np.sum(taps * np.exp(-1j * w * np.arange(4))))
    g = min(0.99995, 10.0 ** (-3.0 / (t60 * freq)) / hmag)
    tg = taps * g
    rng = np.random.default_rng(7919 * (var + 1) + 31 * N + int(bright * 1000))
    exc = rng.uniform(-1.0, 1.0, N)
    a = 1.0 - bright
    if a > 1e-3:
        exc = signal.lfilter([1.0 - a], [1.0, -a], exc)
    d = max(1, int(round(pos * N)))            # pluck position comb
    e2 = exc.copy()
    e2[d:] -= exc[:-d]
    exc = e2 - e2.mean()
    r = max(1, min(6, N // 4))
    exc[:r] *= np.linspace(0.0, 1.0, r, endpoint=False)
    exc = normalize_peak(exc)
    m = min(N, n)
    if N < 96:   # short delay: scipy's C loop is faster than many tiny blocks
        acoef = np.zeros(N + 4)
        acoef[0] = 1.0
        acoef[N:N + 4] = -tg
        x = np.zeros(n)
        x[:m] = exc[:m]
        y = signal.lfilter([1.0], acoef, x)
    else:
        pad = N + 4
        buf = np.zeros(pad + n)
        buf[pad:pad + m] = exc[:m]
        t0, t1, t2, t3 = tg
        s, end = pad + N, pad + n
        while s < end:
            e = min(s + N, end)
            buf[s:e] = (t0 * buf[s - N:e - N] + t1 * buf[s - N - 1:e - N - 1]
                        + t2 * buf[s - N - 2:e - N - 2] + t3 * buf[s - N - 3:e - N - 3])
            s = e
        y = buf[pad:]
    y = normalize_peak(y)
    _KS[key] = y
    return y


# =============================================================================
# Sample banks (pre-rendered, seeded variants)
# =============================================================================
_BANKS = {}


def bank(sr, name):
    key = (sr, name)
    if key not in _BANKS:
        _BANKS[key] = BANK_BUILDERS[name](sr)
    return _BANKS[key]


def _build_pick(sr):
    """Plectrum (risha) transients."""
    rng = np.random.default_rng(1234 + sr)
    out = []
    n = int(0.006 * sr)
    t = np.arange(n) / sr
    sos = sos_bp(1400, 6500, sr)
    for _ in range(6):
        y = filt(sos, rng.standard_normal(n)) * np.exp(-t / 0.0012)
        fade_in(y, int(0.0003 * sr))
        out.append(normalize_peak(y))
    return out


def _build_ney_noise(sr):
    rng = np.random.default_rng(555 + sr)
    w = rng.standard_normal(int(12 * sr))
    low = filt(sos_lp(2200, sr), w)
    air = filt(sos_bp(1800, 6500, sr), w[::-1].copy())
    return {"low": low / np.std(low), "air": air / np.std(air)}


def _doum(sr, rng, p, tau, length=0.8):
    n = int(length * sr)
    t = np.arange(n) / sr
    f = p * (1.0 + 0.55 * np.exp(-t / 0.02))        # membrane pitch drop
    ph = TWO_PI * np.cumsum(f) / sr
    y = (np.sin(ph) * np.exp(-t / tau)
         + 0.35 * np.sin(1.59 * ph + 0.4) * np.exp(-t / (tau * 0.4))
         + 0.16 * np.sin(2.14 * ph + 1.1) * np.exp(-t / (tau * 0.25))
         + 0.08 * np.sin(2.65 * ph + 2.0) * np.exp(-t / (tau * 0.18)))
    y = y + 0.5 * filt(sos_lp(900, sr), rng.standard_normal(n)) * np.exp(-t / 0.006)
    fade_in(y, int(0.0008 * sr))
    return normalize_peak(y)


def _tek(sr, rng, soft):
    n = int(0.3 * sr)
    t = np.arange(n) / sr
    base = rng.uniform(690, 760)
    ratios = (1.0, 1.59, 2.14, 2.30, 2.65, 2.92, 3.16, 3.50)
    amps = (0.45, 0.8, 0.65, 0.5, 0.45, 0.35, 0.25, 0.18)
    taus = (0.06, 0.045, 0.04, 0.035, 0.03, 0.026, 0.022, 0.018)
    tsc = 0.65 if soft else 1.0
    y = np.zeros(n)
    for r, a, ta in zip(ratios, amps, taus):
        fr = base * r * rng.uniform(0.995, 1.005)
        y += a * np.sin(TWO_PI * fr * t + rng.uniform(0, TWO_PI)) * np.exp(-t / (ta * tsc))
    noise = rng.standard_normal(n)
    if soft:
        click = filt(sos_bp(800, 4000, sr), noise) * np.exp(-t / 0.002)
    else:
        click = 1.6 * filt(sos_hp(2200, sr), noise) * np.exp(-t / 0.0022)
    y = 0.55 * y + click
    fade_in(y, int(0.0004 * sr))
    y = normalize_peak(y)
    return y * (0.62 if soft else 1.0)


def _build_darbuka(sr):
    rng = np.random.default_rng(424242 + sr)
    out = {"D": [], "T": [], "K": [], "DD": []}
    for _ in range(6):
        out["D"].append(_doum(sr, rng, 92.0 * rng.uniform(0.97, 1.03), 0.10))
        out["T"].append(_tek(sr, rng, soft=False))
        out["K"].append(_tek(sr, rng, soft=True))
    for _ in range(2):
        out["DD"].append(_doum(sr, rng, 63.0 * rng.uniform(0.99, 1.01), 0.22, length=1.8))
    return out


def _jingle(sr, rng, n_sub, spread, tau, length=0.4):
    """Riq sagat: inharmonic metal partials + sizzle, several collisions."""
    n = int(length * sr)
    t = np.arange(n) / sr
    ring = np.zeros(n)
    for fr in rng.uniform(3200, 8800, 10):
        ring += np.sin(TWO_PI * fr * t + rng.uniform(0, TWO_PI)) * \
            np.exp(-t / (tau * rng.uniform(0.6, 1.4)))
    ring /= math.sqrt(10.0)
    siz = filt(sos_bp(3500, 10000, sr), rng.standard_normal(n)) * np.exp(-t / (tau * 0.45))
    one = 0.55 * ring + 0.7 * siz
    out = np.zeros(n)
    times = np.sort(rng.uniform(0, spread, n_sub))
    times[0] = 0.0
    for k, tk in enumerate(times):
        i = int(tk * sr)
        out[i:] += (1.0 if k == 0 else rng.uniform(0.5, 1.0)) * one[:n - i]
    fade_in(out, int(0.0005 * sr))
    return normalize_peak(out)


def _riq_skin(sr, rng, length=0.4):
    n = int(length * sr)
    t = np.arange(n) / sr
    f = 175.0 * (1.0 + 0.3 * np.exp(-t / 0.01))
    ph = TWO_PI * np.cumsum(f) / sr
    y = np.sin(ph) * np.exp(-t / 0.045) + 0.3 * np.sin(2.3 * ph) * np.exp(-t / 0.02)
    y += 0.4 * filt(sos_lp(1500, sr), rng.standard_normal(n)) * np.exp(-t / 0.004)
    fade_in(y, int(0.0005 * sr))
    return normalize_peak(y)


def _build_riq(sr):
    rng = np.random.default_rng(777 + sr)
    out = {"d": [], "t": [], "j": []}
    for _ in range(6):
        out["d"].append(0.8 * _riq_skin(sr, rng) + 0.45 * _jingle(sr, rng, 3, 0.012, 0.07))
        out["t"].append(_jingle(sr, rng, 4, 0.016, 0.085) + 0.15 * _riq_skin(sr, rng))
        out["j"].append(0.7 * _jingle(sr, rng, 2, 0.008, 0.05))
    return out


def _build_clap(sr):
    rng = np.random.default_rng(9090 + sr)
    out = []
    n = int(0.22 * sr)
    t = np.arange(n) / sr
    for _ in range(8):
        c = rng.uniform(950, 1500)
        nb = filt(sos_bp(c * 0.55, c * 1.9, sr), rng.standard_normal(n))
        env = np.zeros(n)
        for tk, a in ((0.0, 0.6), (0.006 + rng.uniform(0, 0.002), 0.8),
                      (0.013 + rng.uniform(0, 0.003), 1.0)):
            env += a * np.exp(-np.maximum(t - tk, 0) / 0.0035) * (t >= tk)
        env += 0.9 * np.exp(-np.maximum(t - 0.015, 0) / 0.045) * (t >= 0.015)
        y = nb * env
        fade_in(y, int(0.0004 * sr))
        out.append(normalize_peak(y))
    return out


BANK_BUILDERS = {
    "pick": _build_pick,
    "ney_noise": _build_ney_noise,
    "darbuka": _build_darbuka,
    "riq": _build_riq,
    "clap": _build_clap,
}


# =============================================================================
# Instruments (each returns a mono or stereo numpy array)
# =============================================================================
def oud_note(sr, f, dur, vel, var, ring=0.3):
    """Oud: double course (two slightly detuned KS strings), mellow loop
    filter, plectrum transient.  Body resonance is applied on the oud bus."""
    total = min(dur + ring, 2.6)
    n = qlen(total, sr)
    t60 = float(np.clip(2.2 * (110.0 / f) ** 0.4, 0.7, 3.0))
    a = ks_string(sr, f * cents(+2.2), n, 0.23, t60, 0.55, 0.17, var)
    b = ks_string(sr, f * cents(-2.2), n, 0.25, t60 * 0.92, 0.5, 0.22, var + 5)
    y = 0.55 * a + 0.45 * b
    pk = bank(sr, "pick")[var % 6]
    m = min(len(pk), n)
    y[:m] += 0.18 * pk[:m]
    fade_out_from(y, min(int(dur * sr), n - int(0.12 * sr)))
    return y * vel


def qanun_pluck(sr, f, total, var):
    n = qlen(total, sr)
    t60 = float(np.clip(3.2 * (220.0 / f) ** 0.35, 1.0, 4.0))
    return ks_string(sr, f, n, 0.07, t60, 0.85, 0.12, var)


def qanun_note(sr, f, dur, vel, var, rng, trem=False, octave=0.3, ring=0.7):
    """Qanun: bright pluck, octave doubling, fast tremolo on long notes
    (each tremolo stroke re-plucks and damps the previous one)."""
    if trem and dur >= 0.36:
        rate = 12.0 + rng.uniform(-0.8, 0.8)
        step = 1.0 / rate
        k_n = max(2, int(dur / step))
        total = dur + ring
        y = np.zeros(qlen(total, sr))
        for k in range(k_n):
            tk = k * step + (rng.uniform(-0.004, 0.004) if k else 0.0)
            i0 = int(tk * sr)
            if k == k_n - 1:
                s = qanun_pluck(sr, f, total - tk, var + k % 3).copy()
                fade_out_from(s, min(int((dur - tk + 0.25) * sr), len(s) - int(0.1 * sr)))
            else:
                s = qanun_pluck(sr, f, step + 0.045, var + k % 3).copy()
                fade_out_from(s, int(step * sr))
            amp = (1.0 if k % 2 == 0 else 0.78) * (0.85 + 0.15 * rng.random())
            m = min(len(s), len(y) - i0)
            y[i0:i0 + m] += amp * s[:m]
        if octave > 0:
            o = qanun_pluck(sr, 2 * f, total, var + 7).copy()
            fade_out_from(o, min(int((dur + 0.2) * sr), len(o) - int(0.1 * sr)))
            m = min(len(o), len(y))
            y[:m] += octave * o[:m]
    else:
        total = min(dur + ring, 3.0)
        y = qanun_pluck(sr, f, total, var).copy()
        if octave > 0:
            o = qanun_pluck(sr, 2 * f, total, var + 7)
            m = min(len(o), len(y))
            y[:m] += octave * o[:m]
        fade_out_from(y, min(int((dur + 0.25) * sr), len(y) - int(0.1 * sr)))
    pk = bank(sr, "pick")[(var + 3) % 6]
    m = min(len(pk), len(y))
    y[:m] += 0.10 * pk[:m]
    return y * vel


def ney_note(sr, f, dur, vel, rng, prev_f=None, attack=None, release=0.16):
    """Ney: soft harmonic tone + breath noise shaped by the tone phase,
    slide into the note, delayed vibrato, slow attack."""
    nb = bank(sr, "ney_noise")
    n = int((dur + release) * sr)
    t = np.arange(n) / sr
    if prev_f is not None:
        c0, tg = 1200.0 * math.log2(prev_f / f), 0.03
    else:
        c0, tg = -(30.0 + 30.0 * rng.random()), 0.07
    c = c0 * np.exp(-t / tg)
    vd = 15.0 * np.clip((t - 0.25) / 0.5, 0.0, 1.0)
    c += vd * np.sin(TWO_PI * (5.0 + 0.7 * rng.random()) * t + rng.uniform(0, TWO_PI))
    c += 3.0 * np.sin(TWO_PI * 0.6 * t + rng.uniform(0, TWO_PI))
    c += 2.0 * np.sin(TWO_PI * 1.37 * t + rng.uniform(0, TWO_PI))
    ph = TWO_PI * np.cumsum(f * 2.0 ** (c / 1200.0)) / sr + rng.uniform(0, TWO_PI)
    tone = np.zeros(n)
    for k, a in enumerate((1.0, 0.36, 0.16, 0.09, 0.05, 0.03), 1):
        if k * f > min(7500.0, 0.4 * sr):
            break
        tone += a * np.sin(k * ph + 0.7 * k)
    o1 = int(rng.integers(0, len(nb["low"]) - n - 1))
    o2 = int(rng.integers(0, len(nb["air"]) - n - 1))
    breath = 0.30 * nb["low"][o1:o1 + n] * (0.5 + 0.5 * np.cos(ph)) + 0.09 * nb["air"][o2:o2 + n]
    if attack is None:
        attack = min(0.22, 0.5 * dur) if prev_f is None else min(0.05, 0.3 * dur)
    a_n = max(1, min(n, int(attack * sr)))
    env = np.ones(n)
    env[:a_n] = 0.5 - 0.5 * np.cos(np.pi * np.arange(a_n) / a_n)
    env *= 1.0 + 0.10 * np.sin(np.pi * np.clip(t / max(dur, 1e-3), 0.0, 1.0))
    fade_out_from(env, int(dur * sr))
    benv = 1.0 + (0.8 * np.exp(-t / 0.12) if prev_f is None else 0.3 * np.exp(-t / 0.06))
    return (tone + breath * benv) * env * (0.6 * vel)


def saw_blep(freq, n, sr, phase0):
    """Band-limited (polyBLEP) sawtooth, vectorized."""
    dt = freq / sr
    t = (phase0 + dt * np.arange(n)) % 1.0
    y = 2.0 * t - 1.0
    m = t < dt
    x = t[m] / dt
    y[m] -= x + x - x * x - 1.0
    m = t > 1.0 - dt
    x = (t[m] - 1.0) / dt
    y[m] -= x * x + x + x + 1.0
    return y


def pad_note(sr, f, dur, vel, rng, attack=0.6, release=1.0,
             detune=(-9.0, 0.0, 8.0), pans=(-0.6, 0.0, 0.6)):
    """Warm string pad: detuned saws spread in stereo (bus is low-passed)."""
    n = int((dur + release) * sr)
    y = np.zeros((n, 2))
    for c, p in zip(detune, pans):
        s = saw_blep(f * cents(c), n, sr, rng.random())
        gl, gr = pan_gains(p)
        y[:, 0] += s * gl
        y[:, 1] += s * gr
    env = np.ones(n)
    a_n = max(1, min(n, int(attack * sr)))
    env[:a_n] = 0.5 - 0.5 * np.cos(np.pi * np.arange(a_n) / a_n)
    fade_out_from(env, int(dur * sr))
    return y * (env * vel / len(detune))[:, None]


def bass_note(sr, f, dur, vel):
    n = int((dur + 0.12) * sr)
    t = np.arange(n) / sr
    s = (np.sin(TWO_PI * f * t) + 0.35 * np.sin(TWO_PI * 2 * f * t)
         + 0.12 * np.sin(TWO_PI * 3 * f * t))
    s = np.tanh(1.3 * s) / math.tanh(1.3)
    env = (1.0 - np.exp(-t / 0.004)) * (0.35 + 0.65 * np.exp(-t / 0.25))
    fade_out_from(env, int(dur * sr))
    return s * env * vel


_BELL = {}


def bell_note(sr, f):
    """Small lantern bell (free-bar partials), cached per pitch."""
    key = (sr, round(f, 2))
    if key in _BELL:
        return _BELL[key]
    n = int(1.8 * sr)
    t = np.arange(n) / sr
    y = np.zeros(n)
    for r, a, ta in ((1.0, 1.0, 0.6), (2.76, 0.30, 0.20), (5.40, 0.12, 0.09), (8.93, 0.05, 0.05)):
        if f * r < min(11000.0, 0.42 * sr):
            y += a * np.sin(TWO_PI * f * r * t) * np.exp(-t / ta)
    y += 0.25 * np.sin(TWO_PI * f * 1.0021 * t + 1.0) * np.exp(-t / 0.5)
    fade_in(y, int(0.0015 * sr))
    _BELL[key] = normalize_peak(y)
    return _BELL[key]


# =============================================================================
# Track: timeline + stereo buses
# =============================================================================
class Track:
    def __init__(self, name, sr, bpm, bars=None, length_s=None, loop=True,
                 tail_s=4.0, pre_s=0.25, seed=1):
        self.name, self.sr, self.loop, self.seed = name, sr, loop, seed
        if loop:
            self.beats = bars * 4
            # exact integer number of samples; beats are spread evenly over it
            self.L = int(round(self.beats * 60.0 / bpm * sr))
            self.spb = self.L / self.beats
        else:
            self.L = int(round(length_s * sr))
            self.spb = 60.0 / bpm * sr
            self.beats = self.L / self.spb
            tail_s = 0.3
        self.bars = bars
        self.bpm = 60.0 * sr / self.spb
        self.pre = int(round(pre_s * sr))
        self.tail = int(round(tail_s * sr))
        self.N = self.pre + self.L + self.tail
        self.buses = {}
        self.rng = np.random.default_rng(seed)

    def s(self, beat):
        return beat * self.spb / self.sr

    def bus(self, name):
        if name not in self.buses:
            self.buses[name] = np.zeros((self.N, 2), np.float32)
        return self.buses[name]

    def add(self, name, sig, t, pan=0.0, gain=1.0):
        b = self.bus(name)
        i0 = self.pre + int(round(t * self.sr))
        n = sig.shape[0]
        a0, a1 = max(0, i0), min(self.N, i0 + n)
        if a1 <= a0:
            return
        seg = sig[a0 - i0:a1 - i0]
        if sig.ndim == 1:
            gl, gr = pan_gains(pan)
            b[a0:a1, 0] += seg * (gain * gl)
            b[a0:a1, 1] += seg * (gain * gr)
        else:
            b[a0:a1] += seg * gain

    def hum_t(self, t, sd=0.004, lim=0.009):
        """Timing humanization (a few ms, clipped to +-lim)."""
        return t + float(np.clip(self.rng.normal(0.0, sd), -lim, lim))

    def hum_v(self, v, sd=0.08):
        return v * float(np.clip(1.0 + self.rng.normal(0.0, sd), 0.75, 1.25))


# =============================================================================
# Players
# =============================================================================
def play_oud(tr, notes, tonic, scale, vel=0.7, pan=-0.3, ring=0.3, bus="oud"):
    for b, du, d in notes:
        f = deg_hz(tonic, scale, d)
        y = oud_note(tr.sr, f, tr.s(du), tr.hum_v(vel), int(tr.rng.integers(4)), ring)
        tr.add(bus, y, tr.hum_t(tr.s(b)), pan + float(tr.rng.uniform(-0.05, 0.05)))


def play_qanun(tr, notes, tonic, scale, vel=0.8, pan=0.25, trem_beats=1.5,
               octave=0.3, bus="qanun"):
    for b, du, d in notes:
        f = deg_hz(tonic, scale, d)
        trem = du >= trem_beats - 1e-9
        y = qanun_note(tr.sr, f, tr.s(du), tr.hum_v(vel), int(tr.rng.integers(4)),
                       tr.rng, trem=trem, octave=octave)
        # qanun strings are spread left->right with pitch
        p = pan + 0.2 * float(np.clip(math.log2(f / tonic), -1.0, 1.5)) / 1.5
        tr.add(bus, y, tr.hum_t(tr.s(b)), p)


def play_ney(tr, notes, tonic, scale, vel=0.7, pan=0.08, bus="ney", attack_first=None):
    prev_end, prev_f = -99.0, None
    for i, (b, du, d) in enumerate(notes):
        f = deg_hz(tonic, scale, d)
        legato = abs(b - prev_end) < 0.02
        nxt_legato = i + 1 < len(notes) and abs(notes[i + 1][0] - (b + du)) < 0.02
        att = attack_first if (not legato and attack_first is not None) else None
        y = ney_note(tr.sr, f, tr.s(du), tr.hum_v(vel, 0.05), tr.rng,
                     prev_f if legato else None, attack=att,
                     release=0.07 if nxt_legato else 0.18)
        tr.add(bus, y, tr.hum_t(tr.s(b), 0.003, 0.006), pan)
        prev_end, prev_f = b + du, f


def play_bells(tr, notes, tonic, scale, vel=0.5, pans=(-0.45, 0.45), bus="bells"):
    for i, (b, du, d) in enumerate(notes):
        y = bell_note(tr.sr, deg_hz(tonic, scale, d))
        tr.add(bus, y, tr.hum_t(tr.s(b)), pans[i % len(pans)], tr.hum_v(vel, 0.1))


def harmony_chords(harm, voicing, bar0=0):
    """Per-bar chord symbols -> merged (start_beat, dur_beats, [Hz]) list."""
    out, i = [], 0
    while i < len(harm):
        j = i
        while j + 1 < len(harm) and harm[j + 1] == harm[i]:
            j += 1
        out.append(((bar0 + i) * 4.0, (j - i + 1) * 4.0, voicing[harm[i]]))
        i = j + 1
    return out


def play_pad(tr, chords, vel=0.5, attack=0.7, release=1.2, bus="pad"):
    for b, du, fs in chords:
        for f in fs:
            tr.add(bus, pad_note(tr.sr, f, tr.s(du), vel, tr.rng, attack, release), tr.s(b))


def add_loop_drone(tr, bus, voices, env_bars, shimmer=0.12):
    """Continuous drone whose partials complete an integer number of cycles
    over the loop, with a periodic envelope: seamless by construction."""
    L, sr = tr.L, tr.sr
    ls = L / sr
    n = np.arange(L)
    t = n / sr
    xp = np.arange(len(env_bars)) * 4.0 + 2.0
    env = np.interp(n / tr.spb, xp, env_bars, period=tr.beats)
    env = uniform_filter1d(env, size=int(1.5 * sr), mode="wrap")
    out = np.zeros((L, 2))
    for f, a in voices:
        fs = max(1, round(f * ls)) / ls
        ph = tr.rng.uniform(0, TWO_PI, 3)
        s = (np.sin(TWO_PI * fs * t + ph[0]) + 0.3 * np.sin(TWO_PI * 2 * fs * t + ph[1])
             + 0.12 * np.sin(TWO_PI * 3 * fs * t + ph[2]))
        for ch in range(2):
            m = int(tr.rng.integers(3, 9))
            am = 1.0 + shimmer * np.sin(TWO_PI * m * t / ls + tr.rng.uniform(0, TWO_PI))
            out[:, ch] += a * s * am
    out *= env[:, None]
    tr.bus(bus)[tr.pre:tr.pre + L] += out.astype(np.float32)


def add_drone(tr, bus, voices, t0, t1, attack, release):
    """Drone for stings (not loop-synchronous)."""
    sr = tr.sr
    n = int((t1 - t0 + release) * sr)
    t = np.arange(n) / sr
    env = np.ones(n)
    a_n = max(1, min(n, int(attack * sr)))
    env[:a_n] = 0.5 - 0.5 * np.cos(np.pi * np.arange(a_n) / a_n)
    fade_out_from(env, int((t1 - t0) * sr))
    y = np.zeros(n)
    for f, a in voices:
        y += a * (np.sin(TWO_PI * f * t) + 0.3 * np.sin(TWO_PI * 2 * f * t + 0.5)
                  + 0.12 * np.sin(TWO_PI * 3 * f * t + 1.0))
    tr.add(bus, y * env, t0, 0.0)


def hit(tr, t, kit, typ, vel, bus, pan=0.0, sd=0.003):
    lst = kit[typ]
    smp = lst[int(tr.rng.integers(len(lst)))]
    tr.add(bus, smp, tr.hum_t(t, sd, 0.007), pan + float(tr.rng.uniform(-0.03, 0.03)),
           tr.hum_v(vel, 0.07))


def drums(tr, bar, pattern, kit, bus, vel=1.0, pan=0.0):
    """pattern: [(sixteenth_slot 0..15, stroke, velocity), ...]"""
    for slot, typ, v in pattern:
        hit(tr, tr.s(bar * 4 + slot * 0.25), kit, typ, v * vel, bus, pan)


def riq_roll(tr, b0, b1, v0, v1, bus="riq", pan=0.35, rate=26.0):
    """Riq jingle shimmer / roll from beat b0 to b1 (velocity ramp v0->v1)."""
    kit = bank(tr.sr, "riq")["j"]
    t0, t1 = tr.s(b0), tr.s(b1)
    t = t0
    while t < t1 - 1e-9:
        a = (t - t0) / (t1 - t0)
        tr.add(bus, kit[int(tr.rng.integers(len(kit)))], t + float(tr.rng.uniform(-0.003, 0.003)),
               pan + float(tr.rng.uniform(-0.05, 0.05)), (v0 + (v1 - v0) * a) * tr.hum_v(1.0, 0.12))
        t += 1.0 / rate


def claps(tr, beat, vel):
    """Three people clapping, spread across the stereo field."""
    kit = bank(tr.sr, "clap")
    for k, p in enumerate((-0.55, 0.05, 0.6)):
        t = tr.s(beat) + float(np.clip(tr.rng.normal(0, 0.006), -0.012, 0.012))
        tr.add("claps", kit[int(tr.rng.integers(len(kit)))], t, p,
               vel * tr.hum_v(1.0, 0.15) * (0.8 if k == 1 else 1.0))


def bass(tr, beat, f, dur_beats, vel):
    tr.add("bass", bass_note(tr.sr, f, tr.s(dur_beats), tr.hum_v(vel, 0.05)),
           tr.hum_t(tr.s(beat), 0.002, 0.005), 0.0)


# =============================================================================
# Rhythms (16 sixteenth slots per 4/4 bar).  D = doum, T = tek, K = ka.
# =============================================================================
MAQSUM = [(0, "D", 1.0), (2, "T", .8), (6, "T", .75), (8, "D", .9), (12, "T", .8)]   # D T - T D - T -
MAQSUM_KA = MAQSUM + [(4, "K", .4), (10, "K", .38), (14, "K", .45)]
MAQSUM_DRIVE = MAQSUM + [(3, "K", .33), (4, "K", .45), (5, "K", .3), (7, "K", .35), (10, "K", .45),
                         (11, "K", .3), (13, "K", .35), (14, "K", .5), (15, "K", .38)]
BALADI = [(0, "D", 1.0), (2, "D", .85), (6, "T", .8), (8, "D", .9), (12, "T", .8)]   # D D - T D - T -
BALADI_KA = BALADI + [(4, "K", .4), (10, "K", .4), (14, "K", .45)]
AYOUB_DRIVE = [(0, "D", 1.0), (3, "K", .5), (4, "D", .75), (6, "T", .85), (7, "K", .35),   # D - k D T - (x2)
               (8, "D", .95), (11, "K", .5), (12, "D", .75), (14, "T", .85), (15, "K", .4)]
SPARSE = [(0, "D", .8), (6, "T", .5), (8, "D", .6), (12, "T", .55)]
FILL2 = [(8, "T", .65), (9, "K", .45), (10, "T", .7), (11, "K", .5), (12, "T", .75),
         (13, "K", .55), (14, "T", .85), (15, "T", .95)]          # beats 3-4
FILL1 = [(12, "T", .7), (13, "K", .5), (14, "T", .8), (15, "K", .65)]   # beat 4
BIGFILL = [(0, "D", 1.0), (2, "T", .7), (4, "T", .6), (5, "K", .45), (6, "T", .65), (7, "K", .5),
           (8, "T", .7), (9, "K", .5), (10, "T", .75), (11, "K", .55), (12, "T", .8),
           (13, "K", .6), (14, "T", .9), (15, "T", 1.0)]

# riq: d = skin + jingles, t = jingle accent, j = light jingle
RIQ_MAQSUM = [(0, "d", .8), (2, "t", .7), (4, "j", .3), (6, "t", .7), (8, "d", .7),
              (10, "j", .3), (12, "t", .75), (14, "j", .35)]
RIQ_ODD16 = [(s, "j", .16) for s in (1, 3, 5, 7, 9, 11, 13, 15)]
RIQ_16 = RIQ_MAQSUM + RIQ_ODD16
RIQ_BALADI = [(0, "d", .8), (2, "d", .6), (4, "j", .3), (6, "t", .75), (8, "d", .7),
              (10, "j", .3), (12, "t", .75), (14, "j", .35)]
RIQ_LIGHT = [(2, "j", .25), (6, "j", .3), (10, "j", .25), (14, "j", .3)]


def with_fill(base, fill):
    return [e for e in base if e[0] < fill[0][0]] + fill


# =============================================================================
# Compositions.  Melodies: (scale degree, beats); None = rest;
# (degree, cents) = altered degree.  All motifs are original.
# =============================================================================
def check_bars(name, *specs):
    for i, sp in enumerate(specs):
        nb = spec_beats(sp)
        assert abs(nb / 4.0 - round(nb / 4.0)) < 1e-9, f"{name}: phrase {i} has {nb} beats"


# -----------------------------------------------------------------------------
# MenuTheme - Rast on C, maqsum, ~98 BPM, 32 bars
# -----------------------------------------------------------------------------
def compose_menu():
    sr = 32000
    tr = Track("MenuTheme", sr, 98.0, bars=32, seed=1101)
    S = MAQAM["rast"]
    C2, G2, F2 = midi_hz(36), midi_hz(43), midi_hz(41)
    C3, C4 = midi_hz(48), midi_hz(60)
    Bb = (6, -50)                       # B-flat (Rast descending)

    NEY_INTRO = [(None, .5), (4, 2.5), (5, .5), (4, .5),
                 (3, .5), (2, .5), (3, 1), (4, 2),
                 (7, 1.5), (Bb, .5), (5, .5), (4, .5), (3, .5), (2, .5),
                 (1, 1), (2, .5), (1, .5), (0, 2)]
    Q = [(4, 1), (5, .5), (4, .5), (3, .5), (2, .5), (3, 1),           # question
         (4, 1.5), (2, .5), (1, 1), (None, 1)]
    Q_ORN = [(4, .5), (5, .25), (4, .25), (5, .5), (4, .5), (3, .5), (2, .5), (3, 1),
             (4, 1.5), (2, .5), (1, 1), (None, 1)]
    Q_HIGH = [(7, 1), (8, .5), (7, .5), (Bb, .5), (5, .5), (Bb, 1),
              (7, 1.5), (5, .5), (4, 1), (None, 1)]
    ANS_OPEN = [(2, .5), (3, .5), (4, 1), (5, .5), (Bb, .5), (5, 1),  # answer, ends on D
                (4, .5), (3, .5), (2, 1), (1, 2)]
    ANS_CLOSE = [(2, .5), (3, .5), (4, 1), (7, 1), (6, .5), (5, .5),  # answer, ends on C
                 (4, .75), (3, .25), (2, .5), (1, .5), (0, 2)]
    CALL1 = [(4, .5), (5, .5), (6, .5), (7, .5), (8, 1.5), (7, .5),
             (6, 1), (5, .5), (6, .5), (4, 2)]
    RESP1 = [(8, .5), (7, .5), (6, .5), (5, .5), (4, 1), (3, .5), (4, .5),
             (5, 1.5), (4, .5), (3, .5), (2, .5), (3, 1)]
    CALL2 = [(7, .5), (8, .5), (9, 1), (8, .5), (7, .5), (Bb, 1),
             (5, .5), (Bb, .5), (5, .5), (4, .5), (3, 1), (None, 1)]
    RESP2 = [(2, .5), (3, .5), (4, .5), (3, .5), (2, 1), (1, 1),
             (2, .5), (1, .5), (0, 1), (-3, 1), (None, 1)]
    A_MEL = Q + ANS_OPEN + Q_ORN + ANS_CLOSE
    A2_MEL = Q_HIGH + ANS_OPEN + Q + ANS_CLOSE
    A3_MEL = Q + ANS_CLOSE
    check_bars("menu", NEY_INTRO, Q, Q_ORN, Q_HIGH, ANS_OPEN, ANS_CLOSE,
               CALL1, RESP1, CALL2, RESP2)

    # ---- melody ---------------------------------------------------------------
    play_ney(tr, seq(NEY_INTRO, 0), C4, S, vel=0.85)                  # bars 0-3
    a = seq(A_MEL, 16)                                                # bars 4-11
    play_qanun(tr, a, C4, S, vel=0.8)
    play_oud(tr, simplify(a), C3, S, vel=0.42)
    a2 = seq(A2_MEL, 48)                                              # bars 12-19
    play_qanun(tr, a2, C4, S, vel=0.85)
    play_ney(tr, simplify(a2), C4, S, vel=0.45)
    play_qanun(tr, seq(CALL1, 80), C4, S, vel=0.82)                   # bars 20-27
    play_oud(tr, seq(RESP1, 88), C3, S, vel=0.8)
    play_qanun(tr, seq(CALL2, 96), C4, S, vel=0.82)
    play_oud(tr, seq(RESP2, 104), C3, S, vel=0.8)
    play_qanun(tr, seq([(0, .25), (1, .25), (2, .25), (3, .25)], 111), C4, S, vel=0.6)
    a3 = seq(A3_MEL, 112)                                             # bars 28-31
    play_qanun(tr, a3, C4, S, vel=0.88)
    play_ney(tr, simplify(a3), C4, S, vel=0.5)
    play_oud(tr, simplify(a3), C3, S, vel=0.4)

    # ---- harmony: pad, drone, bass, oud roots ---------------------------------
    H = (["C"] * 4 + ["C", "G", "F", "G", "C", "G", "F", "C"]
         + ["F", "C", "F", "G", "C", "G", "F", "C"]
         + ["G", "G", "G", "F", "C", "F", "C", "G"] + ["C", "G", "F", "C"])
    assert len(H) == 32
    VOICE = {"C": [C3, midi_hz(55), C4], "F": [F2, C3, midi_hz(53)],
             "G": [G2, midi_hz(50), midi_hz(55)]}
    ROOT = {"C": C2, "F": F2, "G": G2}
    OUD_ROOT = {"C": 0, "F": -4, "G": -3}          # degrees relative to C3
    play_pad(tr, harmony_chords(H, VOICE), vel=0.45, attack=0.8, release=1.3)
    add_loop_drone(tr, "drone", [(C2, 1.0), (G2, 0.5), (C3, 0.3)],
                   [1.0] * 4 + [0.7] * 8 + [0.6] * 8 + [0.75] * 8 + [0.6] * 4)
    for b in (0, 8):                                   # soft plucks under the ney
        play_oud(tr, [(b, 4.0, 0), (b, 4.0, -3)], C3, S, vel=0.45, ring=0.6)
    answer_bars = (22, 23, 26, 27)
    for bar in range(4, 32):
        r = ROOT[H[bar]]
        if bar == 31:
            bass(tr, bar * 4, C2, 3.5, 0.8)
            continue
        bass(tr, bar * 4, r, 1.6, 0.8)
        if bar not in answer_bars:
            bass(tr, bar * 4 + 2, r, 1.6, 0.62)
        if 12 <= bar < 20:
            play_oud(tr, [(bar * 4, 2.0, OUD_ROOT[H[bar]]), (bar * 4 + 2.5, 1.5, OUD_ROOT[H[bar]])],
                     C3, S, vel=0.38)
        elif bar in (20, 21, 24, 25):
            play_oud(tr, [(bar * 4, 3.0, OUD_ROOT[H[bar]])], C3, S, vel=0.35)

    # ---- percussion -------------------------------------------------------------
    darb, riq = bank(sr, "darbuka"), bank(sr, "riq")
    riq_roll(tr, 0.0, 2.0, 0.16, 0.03)                  # continues the end shimmer
    drums(tr, 3, [(8, "D", .55), (12, "T", .45), (13, "K", .35), (14, "T", .6), (15, "K", .5)],
          darb, "darb")
    riq_roll(tr, 14.0, 16.0, 0.05, 0.4)
    for bar in range(4, 12):
        pat = MAQSUM_KA if bar % 2 else MAQSUM
        if bar == 11:
            pat = with_fill(MAQSUM, FILL2)
        drums(tr, bar, pat, darb, "darb", vel=0.9, pan=-0.05)
        drums(tr, bar, RIQ_MAQSUM, riq, "riq", vel=0.8, pan=0.35)
    for bar in range(12, 20):
        pat = with_fill(MAQSUM_KA, FILL2) if bar == 19 else MAQSUM_KA
        drums(tr, bar, pat, darb, "darb", vel=0.95, pan=-0.05)
        drums(tr, bar, RIQ_16, riq, "riq", vel=0.85, pan=0.35)
        if bar < 19:
            claps(tr, bar * 4 + 1.5, 0.5)
            claps(tr, bar * 4 + 3.0, 0.6)
    for bar in range(20, 28):
        if bar in answer_bars:
            pat, rp = SPARSE, RIQ_LIGHT
        else:
            pat, rp = MAQSUM, RIQ_MAQSUM
        if bar == 27:
            pat = with_fill(SPARSE, FILL2)
        drums(tr, bar, pat, darb, "darb", vel=0.9, pan=-0.05)
        drums(tr, bar, rp, riq, "riq", vel=0.8, pan=0.35)
    riq_roll(tr, 27 * 4 + 2, 28 * 4, 0.1, 0.45)
    for bar in range(28, 32):
        if bar < 31:
            drums(tr, bar, MAQSUM_KA, darb, "darb", vel=1.0, pan=-0.05)
            drums(tr, bar, RIQ_16, riq, "riq", vel=0.85, pan=0.35)
            claps(tr, bar * 4 + 1.5, 0.55)
            claps(tr, bar * 4 + 3.0, 0.65)
        else:
            drums(tr, bar, [(0, "D", 1.0), (2, "T", .8), (6, "T", .7), (8, "D", .85)],
                  darb, "darb", pan=-0.05)
            drums(tr, bar, [(0, "d", .8), (2, "t", .7), (6, "t", .6)], riq, "riq", pan=0.35)
    riq_roll(tr, 31 * 4 + 2, 32 * 4, 0.3, 0.16)

    info = dict(maqam="Rast on C (E and B half-flat; B-flat when descending)",
                rhythm="maqsum",
                form="Intro: ney (4 bars) | A: qanun Q/A/Q'/A (8) | A': qanun + ney (8) | "
                     "B: qanun calls, oud answers (8) | A'' (4)")
    return tr, info


# -----------------------------------------------------------------------------
# Music_Day - Bayati on D, sparse maqsum, ~90 BPM, 20 bars
# -----------------------------------------------------------------------------
def compose_day():
    sr = 32000
    tr = Track("Music_Day", sr, 90.0, bars=20, seed=2202)
    S = MAQAM["bayati"]
    D2, D3, D4 = midi_hz(38), midi_hz(50), midi_hz(62)
    A2, G2, C3 = midi_hz(45), midi_hz(43), midi_hz(48)

    OUD_M = [(0, .5), (2, .5), (3, .5), (4, 1), (None, .5), (3, .5), (2, .5),
             (1, 1), (0, .5), (1, .5), (2, 1), (None, 1)]
    OUD_ANS = [(3, .5), (4, .5), (5, .5), (4, .5), (3, 1), (2, .5), (1, .5),
               (0, 2), (None, 2)]
    NEY_S2 = [(4, 2), (5, 1), (4, 1),
              (3, 1.5), (2, .5), (3, 1), (None, 1),
              (2, 1), (3, .5), (4, .5), (5, 1), (6, 1),
              (4, 3), (None, 1),
              (7, 1.5), (6, .5), (5, 1), (4, 1),
              (3, 1), (4, .5), (3, .5), (2, 1), (1, 1),
              (2, .5), (3, .5), (2, .5), (1, .5), (0, 1), (1, 1),
              (0, 3), (None, 1)]
    OUD_M2 = [(3, .5), (5, .5), (6, .5), (7, 1), (None, .5), (6, .5), (5, .5),
              (4, 1), (3, .5), (4, .5), (5, 1), (None, 1),
              (6, .5), (5, .5), (4, .5), (3, .5), (2, 1), (1, .5), (2, .5),
              (3, 2), (None, 2)]
    NEY_S3 = [(None, 4), (None, 3), (5, .5), (4, .5), (None, 4), (None, 2), (4, 1.5), (None, .5)]
    CLOSE = [(4, 1), (3, .5), (2, .5), (3, 1), (4, 1), (2, 1), (1, 1), (0, 2)]
    TAIL = [(0, .5), (1, .5), (2, .5), (1, .5), (0, 2)]
    check_bars("day", OUD_M, OUD_ANS, NEY_S2, OUD_M2, NEY_S3, CLOSE, TAIL)

    H = ["D", "D", "G", "D"] + ["D", "G", "G", "D", "G", "C", "G", "D"] + \
        ["G", "G", "C", "G"] + ["D", "D", "D", "D"]
    assert len(H) == 20
    LOW = {"D": -7, "G": -4, "C": -1}

    play_oud(tr, seq(OUD_M + OUD_ANS, 0), D3, S, vel=0.7)             # S1 bars 0-3
    for bar in range(4, 12):                                          # S2 bars 4-11
        play_oud(tr, [(bar * 4, 2.0, LOW[H[bar]])], D3, S, vel=0.42, ring=0.6)
    play_oud(tr, seq([(2, .25), (3, .25), (4, .5)], 5 * 4 + 3), D3, S, vel=0.55)
    play_oud(tr, seq([(5, .5), (6, .5)], 7 * 4 + 3), D3, S, vel=0.55)
    play_oud(tr, seq([(1, .5), (2, .5)], 11 * 4 + 3), D3, S, vel=0.55)
    play_ney(tr, seq(NEY_S2, 16), D4, S, vel=0.75)
    play_oud(tr, seq(OUD_M2, 48), D3, S, vel=0.7)                     # S3 bars 12-15
    play_ney(tr, seq(NEY_S3, 48), D4, S, vel=0.55)
    play_ney(tr, seq(CLOSE, 64), D4, S, vel=0.65)                     # S4 bars 16-19
    play_oud(tr, seq(CLOSE, 64), D3, S, vel=0.5)
    play_oud(tr, seq(TAIL, 72), D3, S, vel=0.55)
    play_oud(tr, [(76, 2.0, -7)], D3, S, vel=0.45, ring=0.6)
    # pickup A-Bb-C leading back into the opening D (rings across the loop seam)
    play_oud(tr, seq([(-3, .5), (-2, .5), (-1, .5)], 78.5), D3, S, vel=0.55, ring=0.5)

    VOICE = {"D": [D3, midi_hz(57)], "G": [G2, D3], "C": [C3, midi_hz(55)]}
    play_pad(tr, harmony_chords(H, VOICE), vel=0.3, attack=1.2, release=1.6)
    add_loop_drone(tr, "drone", [(D2, 1.0), (A2, 0.45), (D3, 0.25)],
                   [0.9] * 4 + [0.75] * 8 + [0.8] * 4 + [0.9] * 4)

    darb, riq = bank(sr, "darbuka"), bank(sr, "riq")
    for bar in range(20):
        if bar < 4:
            pat = SPARSE + ([(14, "K", .3), (15, "K", .35)] if bar == 3 else [])
            rp, rv = RIQ_LIGHT, 0.6
        elif bar < 12:
            pat = with_fill(MAQSUM, FILL1) if bar == 11 else MAQSUM
            rp, rv = RIQ_LIGHT + [(0, "d", .3)], 0.7
        elif bar < 16:
            pat = MAQSUM_KA
            rp, rv = RIQ_LIGHT + [(0, "d", .3)], 0.7
        elif bar < 18:
            pat, rp, rv = SPARSE, RIQ_LIGHT, 0.5
        elif bar == 18:
            pat, rp, rv = [(0, "D", .7), (8, "D", .45)], RIQ_LIGHT, 0.5
        else:
            pat = [(0, "D", .6), (12, "K", .3), (13, "K", .25), (14, "T", .4), (15, "K", .3)]
            rp, rv = RIQ_LIGHT, 0.5
        drums(tr, bar, pat, darb, "darb", vel=0.55, pan=-0.05)
        drums(tr, bar, rp, riq, "riq", vel=rv, pan=0.35)

    info = dict(maqam="Bayati on D (E half-flat)", rhythm="maqsum (sparse, soft)",
                form="S1: oud motif + answer (4 bars) | S2: ney melody, oud punctuation (8) | "
                     "S3: oud motif up a fourth, ney echoes (4) | S4: ney+oud close, oud tail (4)")
    return tr, info


# -----------------------------------------------------------------------------
# Music_Night - Ajam on F, baladi, ~104 BPM, 24 bars
# -----------------------------------------------------------------------------
def compose_night():
    sr = 32000
    tr = Track("Music_Night", sr, 104.0, bars=24, seed=3303)
    S = MAQAM["ajam"]
    F2, F3, F4, F5 = midi_hz(41), midi_hz(53), midi_hz(65), midi_hz(77)
    Bb1, C2 = midi_hz(34), midi_hz(36)

    NQ1 = [(4, .5), (7, .5), (6, .5), (7, .5), (8, 1), (7, .5), (6, .5),
           (5, 1), (4, .5), (5, .5), (4, 2)]
    NA1 = [(3, .5), (4, .5), (5, .5), (4, .5), (3, 1), (2, 1),
           (1, .5), (2, .5), (1, .5), (0, .5), (1, 2)]
    NQ2 = [(4, .5), (7, .5), (6, .5), (7, .5), (8, 1), (7, .5), (6, .5),
           (5, 1), (6, .5), (7, .5), (8, 2)]
    NA2 = [(7, .5), (6, .5), (5, .5), (4, .5), (3, .5), (2, .5), (1, 1),
           (2, .5), (1, .5), (0, 3)]
    NB = [(2, .5), (3, .5), (4, 1), (4, .5), (5, .5), (4, 1),
          (3, .5), (2, .5), (3, .5), (4, .5), (2, 2),
          (3, .5), (4, .5), (5, 1), (5, .5), (6, .5), (5, 1),
          (4, .5), (3, .5), (4, .5), (5, .5), (4, 2),
          (7, 1), (6, .5), (5, .5), (6, 1), (5, .5), (4, .5),
          (5, 1), (4, .5), (3, .5), (2, 2),
          (1, .5), (2, .5), (3, .5), (4, .5), (5, .5), (6, .5), (7, 1),
          (8, 1), (7, 1), (4, 2)]
    OUD_RIFF1 = [(0, .5), (0, .5), (None, .5), (2, .5), (0, .5), (None, .5), (4, .5), (3, .5)]
    OUD_RIFF2 = [(0, .5), (0, .5), (None, .5), (2, .5), (1, .5), (2, .5), (3, .5), (4, .5)]
    BELL1 = [(0, .5), (2, .5), (4, .5), (2, .5), (7, 1), (None, 1)]
    BELL2 = [(4, .5), (5, .5), (4, .5), (2, .5), (0, 1), (None, 1)]
    BELL_ANS = [(4, .5), (7, .5), (9, .5), (None, .5)]
    BELL_ANS2 = [(9, .5), (7, .5), (4, .5), (None, .5)]
    check_bars("night", NQ1, NA1, NQ2, NA2, NB, OUD_RIFF1, OUD_RIFF2, BELL1, BELL2)

    H = ["F", "F", "F", "C"] + ["F", "C", "Bb", "C", "F", "C", "Bb", "F"] + \
        ["F", "F", "Bb", "C", "F", "Bb", "C", "C"] + ["F", "C", "Bb", "F"]
    assert len(H) == 24
    SHIFT = {"F": 0, "Bb": -4, "C": -3}
    VOICE = {"F": [F3, midi_hz(57), midi_hz(60)], "Bb": [midi_hz(46), midi_hz(50), F3],
             "C": [midi_hz(48), midi_hz(52), midi_hz(55)]}
    ROOT = {"F": F2, "Bb": Bb1, "C": C2}

    # ---- melody / bells -------------------------------------------------------
    play_qanun(tr, seq([(0, .25), (1, .25), (2, .25), (3, .25)], 15), F4, S, vel=0.6)
    play_qanun(tr, seq(NQ1 + NA1 + NQ2 + NA2, 16), F4, S, vel=0.82)      # A  bars 4-11
    play_qanun(tr, seq(NB, 48), F4, S, vel=0.8)                          # B  bars 12-19
    play_qanun(tr, seq(NQ2 + NA2, 80), F4, S, vel=0.86)                  # A' bars 20-23
    play_bells(tr, seq(BELL1, 0), F5, S, vel=0.55)
    play_bells(tr, seq(BELL2, 8), F5, S, vel=0.5)
    play_bells(tr, seq(BELL_ANS, 54), F5, S, vel=0.5)
    play_bells(tr, seq(BELL_ANS, 62), F5, S, vel=0.5)
    play_bells(tr, seq(BELL_ANS2, 70), F5, S, vel=0.5)
    play_bells(tr, seq([(4, .5), (7, .5), (9, 1)], 93), F5, S, vel=0.45)

    # ---- oud groove, pad, bass --------------------------------------------------
    for bar in range(24):
        sh = SHIFT[H[bar]]
        if 12 <= bar < 20:
            play_oud(tr, [(bar * 4, .5, sh), (bar * 4 + .5, 1.5, sh), (bar * 4 + 2, 2, sh + 4)],
                     F3, S, vel=0.4, pan=-0.35)
        else:
            riff = OUD_RIFF1 if bar % 2 == 0 else OUD_RIFF2
            riff = [(None if d is None else d + sh, du) for d, du in riff]
            play_oud(tr, seq(riff, bar * 4), F3, S, vel=0.6 if bar < 4 else 0.42,
                     pan=-0.35, ring=0.15)
        r = ROOT[H[bar]]
        bass(tr, bar * 4, r, .45, .85)
        bass(tr, bar * 4 + .5, r, 1.3, .7)
        bass(tr, bar * 4 + 2, r * cents(700), 1.5, .7)
    play_pad(tr, harmony_chords(H, VOICE), vel=0.35, attack=0.6, release=1.2)

    # ---- percussion + claps -------------------------------------------------------
    darb, riq = bank(sr, "darbuka"), bank(sr, "riq")
    for bar in range(24):
        if bar < 4:
            pat, rp = BALADI, RIQ_BALADI
        elif 12 <= bar < 20:
            pat, rp = BALADI, RIQ_BALADI + RIQ_ODD16
        else:
            pat, rp = BALADI_KA, RIQ_BALADI + RIQ_ODD16
        if bar in (3, 23):
            pat = with_fill(pat, FILL1)
        if bar in (11, 19):
            pat = with_fill(pat, FILL2)
        drums(tr, bar, pat, darb, "darb", vel=0.95, pan=-0.05)
        drums(tr, bar, rp, riq, "riq", vel=0.85, pan=0.35)
        if 12 <= bar < 19:
            claps(tr, bar * 4 + 1.0, 0.55)
            claps(tr, bar * 4 + 3.0, 0.6)
        elif bar == 11:
            claps(tr, bar * 4 + 1.5, 0.55)
        elif bar != 19:
            claps(tr, bar * 4 + 1.5, 0.55)
            claps(tr, bar * 4 + 3.0, 0.62)
    riq_roll(tr, 11 * 4 + 2, 12 * 4, 0.1, 0.5)
    riq_roll(tr, 19 * 4 + 2, 20 * 4, 0.1, 0.5)

    info = dict(maqam="Ajam on F", rhythm="baladi",
                form="Intro: groove + lantern bells (4 bars) | A: qanun Q/A/Q'/A, tremolo (8) | "
                     "B: rising qanun sequence, bell answers, claps on 2 & 4 (8) | A' (4)")
    return tr, info


# -----------------------------------------------------------------------------
# Music_Rush - Hijaz on D, fast maqsum then ayoub, ~128 BPM, 20 bars
# -----------------------------------------------------------------------------
def compose_rush():
    sr = 32000
    tr = Track("Music_Rush", sr, 128.0, bars=20, seed=4404)
    S = MAQAM["hijaz"]
    D2, D3, D4, A2 = midi_hz(38), midi_hz(50), midi_hz(62), midi_hz(45)

    OST1 = [(0, .5), (0, .25), (0, .25), (4, .5), (0, .5), (2, .25), (3, .25), (4, .5),
            (3, .25), (2, .25), (1, .5)]
    OST2 = [(0, .5), (0, .25), (0, .25), (4, .5), (0, .5), (3, .25), (4, .25), (5, .5),
            (4, .25), (3, .25), (2, .5)]
    RUSH_A = [(4, .5), (7, .5), (7, .5), (6, .5), (7, 1), (4, 1),
              (5, .5), (4, .5), (3, .5), (2, .5), (3, 1), (4, 1),
              (4, .5), (7, .5), (8, .5), (9, .5), (8, .5), (7, .5), (6, 1),
              (7, 2), (None, 1), (4, .5), (6, .5),
              (7, .5), (9, .5), (10, 1), (9, .5), (8, .5), (7, 1),
              (6, .5), (5, .5), (4, .5), (5, .5), (6, 1), (4, 1),
              (3, .5), (4, .5), (5, .5), (4, .5), (3, .5), (2, .5), (1, .5), (2, .5),
              (0, 2), (None, 2)]
    RUSH_B = [(3, .5), (4, .5), (5, .5), (6, .5), (7, 1), (6, .5), (5, .5),
              (4, 1), (3, .5), (4, .5), (5, 2),
              (6, .5), (5, .5), (4, .5), (3, .5), (2, 1), (3, 1),
              (4, 2), (None, 2),
              (7, .5), (6, .5), (5, .5), (4, .5), (5, .5), (6, .5), (7, 1),
              (8, 1), (7, .5), (6, .5), (7, 2),
              (4, .5), (5, .5), (4, .5), (3, .5), (2, .5), (3, .5), (2, .5), (1, .5),
              (0, 1), (None, 3)]
    check_bars("rush", OST1, OST2, RUSH_A, RUSH_B)

    H = ["D"] * 4 + ["D", "G", "D", "D", "G", "C", "G", "D"] + \
        ["G", "Eb", "C", "D", "G", "Eb", "D", "D"]
    assert len(H) == 20
    SHIFT = {"D": 0, "G": 3, "C": -1, "Eb": 1}
    VOICE = {"D": [D3, midi_hz(54), midi_hz(57), D4], "G": [midi_hz(43), D3, midi_hz(55)],
             "C": [midi_hz(48), midi_hz(55), midi_hz(60)],
             "Eb": [midi_hz(51), midi_hz(58), midi_hz(63)]}
    ROOT = {"D": D2, "G": midi_hz(43), "C": midi_hz(36), "Eb": midi_hz(39)}
    STAB_A = [(2, .55), (6, .5), (10, .55), (14, .65)]
    STAB_B = [(0, .6), (3, .5), (6, .55), (10, .5), (12, .55), (14, .65)]

    # ---- driving oud ostinato + staccato strings + bass -----------------------------
    for bar in range(20):
        sh = SHIFT[H[bar]]
        ost = OST1 if bar % 2 == 0 else OST2
        notes = seq([(d + sh, du) for d, du in ost], bar * 4)
        play_oud(tr, notes[:1], D3, S, vel=0.95, ring=0.12, pan=-0.3)
        play_oud(tr, notes[1:], D3, S, vel=0.68, ring=0.1, pan=-0.3)
        if H[bar] == "D":
            play_oud(tr, [(bar * 4, .5, -7)], D3, S, vel=0.6, ring=0.1, pan=-0.3)
        for slot, v in (STAB_A if bar < 12 else STAB_B):
            t = tr.hum_t(tr.s(bar * 4 + slot * 0.25), 0.003, 0.006)
            for f in VOICE[H[bar]]:
                tr.add("stac", pad_note(sr, f, 0.085, v, tr.rng, attack=0.006, release=0.07,
                                        detune=(-6.0, 0.0, 6.0), pans=(-0.5, 0.0, 0.5)), t)
        r = ROOT[H[bar]]
        bass(tr, bar * 4, r, .9, .9)
        bass(tr, bar * 4 + 2, r, .9, .75)
        bass(tr, bar * 4 + 3.5, r, .4, .55)
    add_loop_drone(tr, "drone", [(D2, 1.0), (A2, 0.4)], [1.0] * 20)

    # ---- qanun melody ---------------------------------------------------------------
    play_qanun(tr, seq([(0, .25), (1, .25), (2, .25), (3, .25)], 15), D4, S, vel=0.65)
    play_qanun(tr, seq(RUSH_A, 16), D4, S, vel=0.85, trem_beats=2.0)    # A bars 4-11
    play_qanun(tr, seq(RUSH_B, 48), D4, S, vel=0.85, trem_beats=2.0)    # B bars 12-19

    # ---- percussion -------------------------------------------------------------------
    darb, riq = bank(sr, "darbuka"), bank(sr, "riq")
    for bar in range(20):
        pat = MAQSUM_DRIVE if bar < 12 else AYOUB_DRIVE
        if bar in (3, 11, 15):
            pat = with_fill(pat, FILL2)
        elif bar == 7:
            pat = with_fill(pat, FILL1)
        elif bar == 19:
            pat = BIGFILL
        drums(tr, bar, pat, darb, "darb", vel=1.0, pan=-0.05)
        drums(tr, bar, RIQ_16, riq, "riq", vel=0.8, pan=0.35)
    riq_roll(tr, 11 * 4 + 2, 12 * 4, 0.1, 0.5)
    riq_roll(tr, 19 * 4 + 2, 20 * 4, 0.1, 0.55)

    info = dict(maqam="Hijaz on D (Eb, F#)", rhythm="fast maqsum (A), ayoub (B)",
                form="Intro: oud ostinato + strings (4 bars) | A: qanun theme (8) | "
                     "B: ayoub, upper-jins theme (8), big darbuka fill into the loop")
    return tr, info


# -----------------------------------------------------------------------------
# Stings (44.1 kHz, tempo 60 so 1 beat = 1 second)
# -----------------------------------------------------------------------------
def compose_mission_complete():
    sr = 44100
    tr = Track("MissionComplete", sr, 60.0, length_s=3.0, loop=False, seed=5505)
    S = MAQAM["ajam"]
    C2, C3, C4, C5 = midi_hz(36), midi_hz(48), midi_hz(60), midi_hz(72)
    K = 15                                            # rising run C4 -> C6
    times = [0.80 * (k / (K - 1)) ** 0.85 for k in range(K)]
    for k in range(K):
        dur = max(0.06, times[k + 1] - times[k]) if k < K - 1 else 0.12
        play_qanun(tr, [(times[k], dur, k)], C4, S, vel=0.55 + 0.35 * k / (K - 1),
                   trem_beats=99, octave=0.25)
    for d in (7, 9, 11, 14):                          # final bright chord, tremolo
        play_qanun(tr, [(0.95, 1.1, d)], C4, S, vel=0.62, trem_beats=0.5, octave=0.12)
    darb, riq = bank(sr, "darbuka"), bank(sr, "riq")
    riq_roll(tr, 0.05, 0.92, 0.08, 0.7)
    hit(tr, 0.95, riq, "t", 1.0, "riq", 0.35)
    for t, typ, v in ((0.70, "T", .5), (0.78, "K", .5), (0.86, "T", .7), (0.95, "D", 1.0)):
        hit(tr, t, darb, typ, v, "darb", -0.05)
    for f in (C3, midi_hz(55), C4, midi_hz(64), midi_hz(67)):
        tr.add("pad", pad_note(sr, f, 1.2, 0.5, tr.rng, attack=0.04, release=1.0), 0.93)
    bass(tr, 0.95, C2, 1.2, 0.8)
    play_bells(tr, [(1.0, .5, 7), (1.12, .5, 11), (1.24, .8, 14)], C5, S, vel=0.5)
    info = dict(maqam="Ajam on C (major)", rhythm="free (riq roll)",
                form="rising 2-octave qanun run + riq roll -> doum + bright tremolo chord")
    return tr, info


def compose_chapter_card():
    sr = 44100
    tr = Track("ChapterCard", sr, 60.0, length_s=2.5, loop=False, seed=6606)
    S = MAQAM["bayati"]
    D2, A2, D3, D4 = midi_hz(38), midi_hz(45), midi_hz(50), midi_hz(62)
    darb = bank(sr, "darbuka")
    hit(tr, 0.02, darb, "DD", 1.0, "darb", 0.0)
    hit(tr, 1.30, darb, "DD", 0.55, "darb", 0.0)
    riq_roll(tr, 0.0, 1.0, 0.05, 0.3)
    riq_roll(tr, 1.0, 2.1, 0.3, 0.02)
    play_ney(tr, [(0.10, 1.25, 4), (1.35, 0.30, 5), (1.65, 0.65, 4)], D4, S, vel=0.9,
             attack_first=0.6)
    add_drone(tr, "drone", [(D2, 1.0), (A2, 0.5)], 0.0, 1.9, 0.8, 0.6)
    for f in (D3, midi_hz(57)):
        tr.add("pad", pad_note(sr, f, 1.6, 0.4, tr.rng, attack=0.7, release=0.8), 0.0)
    info = dict(maqam="Bayati on D", rhythm="free",
                form="deep doum + riq shimmer swell under a ney swell (A, Bb, A)")
    return tr, info


def compose_mission_failed():
    sr = 44100
    tr = Track("MissionFailed", sr, 60.0, length_s=2.0, loop=False, seed=7707)
    S = MAQAM["nahawand"]
    D2, D3, D4 = midi_hz(38), midi_hz(50), midi_hz(62)
    phrase = [(0.00, 0.22, 4), (0.24, 0.22, 3), (0.48, 0.22, 2), (0.72, 0.24, 1), (0.98, 0.9, 0)]
    for i, n in enumerate(phrase):
        play_oud(tr, [n], D3, S, vel=0.72 - 0.05 * i, ring=0.35 if i < 4 else 0.5, pan=-0.15)
    play_ney(tr, [(0.70, 0.28, 1), (0.98, 0.85, 0)], D4, S, vel=0.45, attack_first=0.15)
    for f in (D3, midi_hz(53), midi_hz(57)):
        tr.add("pad", pad_note(sr, f, 1.3, 0.35, tr.rng, attack=0.25, release=0.7), 0.0)
    bass(tr, 0.98, D2, 0.8, 0.5)
    hit(tr, 0.98, bank(sr, "darbuka"), "D", 0.35, "darb", 0.0)
    info = dict(maqam="Nahawand on D", rhythm="free",
                form="gentle descending oud phrase A-G-F-E-D, soft ney and D-minor pad")
    return tr, info


# =============================================================================
# Mixing and mastering
# =============================================================================
def bus_chain(name, sr):
    chains = {
        # oud body resonances around 100-300 Hz, soft top
        "oud": [sos_peak(110, 4.0, 1.4, sr), sos_peak(205, 3.0, 1.8, sr),
                sos_peak(290, 2.5, 2.0, sr), sos_peak(2600, -2.5, 1.0, sr), sos_lp(6000, sr)],
        "qanun": [sos_hp(90, sr), sos_peak(320, 1.5, 1.2, sr), sos_shelf_hi(5000, -3.0, sr),
                  sos_lp(9500, sr)],
        "ney": [sos_hp(140, sr), sos_lp(7000, sr)],
        "darb": [sos_hp(40, sr), sos_lp(10000, sr)],
        "riq": [sos_hp(160, sr), sos_shelf_hi(7000, -3.0, sr), sos_lp(10500, sr)],
        "pad": [sos_hp(60, sr), sos_lp(1900, sr, 4)],
        "stac": [sos_hp(110, sr), sos_lp(3400, sr)],
        "drone": [sos_lp(1200, sr)],
        "bass": [sos_hp(35, sr), sos_lp(700, sr)],
        "bells": [sos_hp(400, sr), sos_lp(9000, sr)],
        "claps": [sos_hp(300, sr), sos_lp(7000, sr)],
    }
    c = chains.get(name)
    return None if c is None else np.vstack(c)


def active_rms(x, sr):
    """RMS over the 100 ms windows where the bus is actually playing."""
    p = np.mean(np.square(x, dtype=np.float64), axis=1)
    w = int(0.1 * sr)
    nw = len(p) // w
    pw = p[:nw * w].reshape(nw, w).mean(axis=1)
    if pw.max() <= 0:
        return 0.0
    act = pw[pw > pw.max() * 10 ** (-45 / 10)]
    return float(np.sqrt(act.mean()))


def make_ir(sr, t60, seed, predelay=0.016):
    """Stereo reverb IR: early reflections + exponentially decaying noise with
    frequency-dependent decay (highs die faster).  Unit energy per channel."""
    length = min(2.8, t60 * 1.3)
    n = int(length * sr)
    t = np.arange(n) / sr
    rng = np.random.default_rng(seed)
    pd = int(predelay * sr)
    ir = np.zeros((pd + n, 2))
    lo, mid, hi = sos_lp(450, sr), sos_bp(450, 3500, sr), sos_hp(3500, sr)
    for ch in range(2):
        w = rng.standard_normal(n)
        b = (filt(lo, w) * np.exp(-6.91 * t / (t60 * 1.2))
             + filt(mid, w) * np.exp(-6.91 * t / t60)
             + 0.6 * filt(hi, w) * np.exp(-6.91 * t / (t60 * 0.45)))
        b *= 1.0 - np.exp(-t / 0.012)
        for _ in range(7):
            tk = rng.uniform(0.004, 0.05)
            b[int(tk * sr)] += rng.choice((-1.0, 1.0)) * rng.uniform(2.0, 5.0) * math.exp(-tk / 0.08)
        ir[pd:, ch] = b
    return ir / np.sqrt(np.sum(ir ** 2, axis=0))


def fold(x, pre, L):
    """Wrap-around: sample i of x (time i - pre) is added at (i - pre) mod L."""
    n, ch = x.shape
    lead = (L - pre % L) % L
    rows = -(-(lead + n) // L)
    buf = np.zeros((rows * L, ch))
    buf[lead:lead + n] = x
    return buf.reshape(rows, L, ch).sum(axis=0)


def limiter(x, thr, sr, circular, hold_ms=10.0):
    """Look-ahead peak limiter with zero-latency gain: min-filter (hold) then a
    box smoother no wider than the hold, so the gain never exceeds the needed
    gain at a peak.  mode='wrap' makes it seamless for loops."""
    w = max(2, int(hold_ms * 1e-3 * sr))
    a = np.max(np.abs(x), axis=1)
    g = np.minimum(1.0, thr / np.maximum(a, 1e-12))
    mode = "wrap" if circular else "nearest"
    g = minimum_filter1d(g, size=2 * w + 1, mode=mode)
    g = uniform_filter1d(g, size=w, mode=mode)
    return x * g[:, None], float(g.min())


def finalize(x, target_db, sr, circular, ceiling_db=-1.0):
    thr = undb(ceiling_db - 0.35)
    gmin = 1.0
    for _ in range(10):
        x = x * (undb(target_db) / rms(x))
        x, gmin = limiter(x, thr, sr, circular)
        if abs(db(rms(x)) - target_db) < 0.05:
            break
    pk = float(np.max(np.abs(x)))
    if pk > undb(ceiling_db):           # safety only; the limiter should handle it
        x *= undb(ceiling_db) / pk * 0.999
    return x, gmin


def render(tr, mix):
    sr, N = tr.sr, tr.N
    dry = np.zeros((N, 2))
    send = np.zeros((N, 2))
    for name in sorted(tr.buses):
        x = tr.buses[name].astype(np.float64)
        chain = bus_chain(name, sr)
        if chain is not None:
            x = signal.sosfilt(chain, x, axis=0)
        lvl, snd = mix["bus"].get(name, (-24.0, 0.15))
        ar = active_rms(x, sr)
        if ar <= 0:
            continue
        x *= undb(lvl) / ar             # balance by active loudness
        dry += x
        send += snd * x
    tr.buses.clear()
    ir = make_ir(sr, mix["t60"], seed=tr.seed + 17)
    wet = np.empty_like(send)
    for c in range(2):
        wet[:, c] = signal.fftconvolve(send[:, c], ir[:, c])[:N]
    out = dry + mix.get("wet", 1.0) * wet
    del dry, send, wet
    # master EQ: rumble filter + gentle low-pass at 12 kHz (sits under SFX/dialogue)
    out = signal.sosfilt(np.vstack([sos_hp(32, sr), sos_lp(12000, sr)]), out, axis=0)
    if tr.loop:
        out = fold(out, tr.pre, tr.L)
    else:
        out = out[tr.pre:tr.pre + tr.L].copy()
        fade_in(out, int(0.002 * sr))
        fade_out_from(out, tr.L - int(mix.get("fade", 0.4) * sr))
    return finalize(out, mix["rms"], sr, circular=tr.loop)


def write_wav(path, sr, x):
    y = np.clip(np.round(x * 32767.0), -32768, 32767).astype(np.int16)
    wavfile.write(path, sr, y)


# Per-bus (active RMS level in dB before master gain, reverb send)
MIX = {
    "MenuTheme": dict(t60=1.9, rms=-18.0, bus={
        "qanun": (-16, .22), "ney": (-17, .32), "oud": (-18.5, .16), "darb": (-20, .08),
        "riq": (-27, .12), "pad": (-27, .25), "drone": (-30, .15), "bass": (-25, 0.0),
        "claps": (-27, .25)}),
    "Music_Day": dict(t60=1.5, rms=-18.0, bus={
        "oud": (-16, .16), "ney": (-16.5, .30), "darb": (-24, .08), "riq": (-30, .10),
        "pad": (-28, .25), "drone": (-29, .12)}),
    "Music_Night": dict(t60=1.8, rms=-18.0, bus={
        "qanun": (-16, .22), "oud": (-21, .12), "darb": (-19.5, .08), "riq": (-24.5, .12),
        "claps": (-23.5, .25), "bells": (-24, .40), "pad": (-26, .25), "bass": (-23, 0.0)}),
    "Music_Rush": dict(t60=1.1, rms=-18.0, bus={
        "qanun": (-16, .18), "oud": (-17, .10), "stac": (-21, .15), "darb": (-18.5, .06),
        "riq": (-25, .08), "bass": (-22, 0.0), "drone": (-31, .10)}),
    "MissionComplete": dict(t60=1.6, rms=-15.0, fade=0.5, bus={
        "qanun": (-15, .25), "riq": (-22, .15), "darb": (-19, .10), "pad": (-22, .25),
        "bass": (-22, 0.0), "bells": (-24, .40)}),
    "ChapterCard": dict(t60=2.0, rms=-16.0, fade=0.4, bus={
        "ney": (-15, .35), "darb": (-17, .15), "riq": (-26, .20), "drone": (-24, .20),
        "pad": (-27, .25)}),
    "MissionFailed": dict(t60=1.6, rms=-17.0, fade=0.35, bus={
        "oud": (-15, .18), "ney": (-19, .30), "pad": (-21, .25), "bass": (-22, 0.0),
        "darb": (-25, .10)}),
}

PIECES = [
    ("MenuTheme", compose_menu, True),
    ("Music_Day", compose_day, True),
    ("Music_Night", compose_night, True),
    ("Music_Rush", compose_rush, True),
    ("MissionComplete", compose_mission_complete, False),
    ("ChapterCard", compose_chapter_card, False),
    ("MissionFailed", compose_mission_failed, False),
]


# =============================================================================
# Verification (reads the written WAV files back)
# =============================================================================
def analyze(path, loop, bars=None):
    sr, d = wavfile.read(path)
    x = d.astype(np.float64) / 32768.0
    st = dict(sr=sr, dur=len(x) / sr, ch=x.shape[1], dtype=str(d.dtype))
    st["peak_db"] = db(np.max(np.abs(x)))
    st["rms_db"] = db(rms(x))
    st["dc"] = float(np.max(np.abs(x.mean(axis=0))))
    st["clipped"] = int(np.sum(np.abs(d.astype(np.int32)) >= 32767))
    w = int(0.1 * sr)
    nw = len(x) // w
    wr = np.sqrt(np.mean(x[:nw * w].reshape(nw, w, 2) ** 2, axis=(1, 2)))
    st["silent_windows"] = int(np.sum(wr < undb(-60)))
    st["loudest_100ms_db"] = db(wr.max())
    if loop:
        L = len(x)
        n50 = int(0.05 * sr)
        st["seam_rms_end_db"] = db(rms(x[-n50:]))
        st["seam_rms_start_db"] = db(rms(x[:n50]))
        dif = np.max(np.abs(np.diff(x, axis=0)), axis=1)
        st["seam_jump"] = float(np.max(np.abs(x[0] - x[-1])))
        st["diff_median"] = float(np.median(dif))
        st["diff_p999"] = float(np.percentile(dif, 99.9))
        # The seam is a barline (downbeat), so compare it with every other
        # barline: RMS(50 ms after) - RMS(50 ms before).
        if bars:
            jumps = []
            for k in range(1, bars):
                i = int(round(k * L / bars))
                jumps.append(db(rms(x[i:i + n50])) - db(rms(x[i - n50:i])))
            jumps = np.array(jumps)
            st["bar_jump_median"] = float(np.median(jumps))
            st["bar_jump_min"] = float(jumps.min())
            st["bar_jump_max"] = float(jumps.max())
        # Click detector: 2nd-difference residual across the seam vs. the
        # largest residuals in the surrounding +-20 ms of the loop played twice.
        n20 = int(0.02 * sr)
        ctx = np.concatenate([x[-n20:], x[:n20]])
        r = np.max(np.abs(ctx[2:] - 2 * ctx[1:-1] + ctx[:-2]), axis=1)   # r[j] ~ sample j+1
        seam_r = r[n20 - 2:n20].max()             # residuals at x[-1] and x[0]
        local = np.delete(r, [n20 - 2, n20 - 1])
        st["click_ratio"] = float(seam_r / (np.percentile(local, 99) + 1e-12))
    return st, x


def _cmap(v):
    stops = np.array([[0.0, 0, 0, 0], [0.25, 30, 10, 80], [0.5, 140, 30, 110],
                      [0.75, 240, 120, 40], [1.0, 255, 250, 200]])
    return np.stack([np.interp(v, stops[:, 0], stops[:, k]) for k in (1, 2, 3)],
                    axis=-1).astype(np.uint8)


def spectrogram_png(path, x, sr, title, lines, loop):
    from PIL import Image, ImageDraw
    W, HS, HW = 960, 260, 80
    HSEAM = 90 if loop else 0
    HT = 16 * (len(lines) + 1) + 6
    mono = x.mean(axis=1)
    nfft = 2048 if sr > 40000 else 1024
    hop = max(1, (len(mono) - nfft) // (W - 1))
    padded = np.concatenate([mono, np.zeros(nfft)])
    frames = np.lib.stride_tricks.sliding_window_view(padded, nfft)[::hop][:W]
    win = np.hanning(nfft)
    mag = np.abs(np.fft.rfft(frames * win, axis=1)) * (2.0 / win.sum())
    dbm = 20 * np.log10(mag + 1e-9)
    freqs = np.fft.rfftfreq(nfft, 1.0 / sr)
    fy = np.geomspace(40, sr / 2, HS)[::-1]
    bins = np.clip(np.searchsorted(freqs, fy), 0, len(freqs) - 1)
    spec = _cmap(np.clip((dbm[:, bins].T + 100.0) / 90.0, 0, 1))
    if spec.shape[1] < W:
        spec = np.pad(spec, ((0, 0), (0, W - spec.shape[1]), (0, 0)))
    img = Image.new("RGB", (W, HT + HS + HW + HSEAM), (16, 16, 20))
    img.paste(Image.fromarray(spec, "RGB"), (0, HT))
    dr = ImageDraw.Draw(img)
    dr.text((6, 3), title, fill=(255, 255, 255))
    for i, ln in enumerate(lines):
        dr.text((6, 3 + 16 * (i + 1)), ln, fill=(200, 200, 200))
    for fmark in (100, 1000, 10000):
        if fmark < sr / 2:
            yy = HT + int(np.argmin(np.abs(fy - fmark)))
            dr.line([(0, yy), (W, yy)], fill=(90, 90, 90))
            dr.text((W - 50, yy - 12), f"{fmark} Hz", fill=(170, 170, 170))
    # waveform (min/max per column), red where >= -1 dBFS
    y0 = HT + HS
    mid = y0 + HW // 2
    col = max(1, len(x) // W)
    for i in range(W):
        seg = x[i * col:(i + 1) * col]
        if len(seg) == 0:
            break
        lo, hi = float(seg.min()), float(seg.max())
        c = (230, 60, 60) if max(abs(lo), abs(hi)) >= 0.891 else (110, 200, 140)
        dr.line([(i, mid - int(hi * HW / 2)), (i, mid - int(lo * HW / 2))], fill=c)
    if loop:   # last 1.5 s + first 1.5 s around the loop seam
        n = int(1.5 * sr)
        sx = np.concatenate([x[-n:], x[:n]]).mean(axis=1)
        y1 = HT + HS + HW
        m1 = y1 + HSEAM // 2
        cs = max(1, len(sx) // W)
        for i in range(W):
            seg = sx[i * cs:(i + 1) * cs]
            if len(seg) == 0:
                break
            dr.line([(i, m1 - int(seg.max() * HSEAM / 2)), (i, m1 - int(seg.min() * HSEAM / 2))],
                    fill=(120, 170, 230))
        dr.line([(W // 2, y1), (W // 2, y1 + HSEAM)], fill=(255, 220, 0))
        dr.text((6, y1 + 2), "seam view: end | start", fill=(255, 220, 0))
    img.save(path)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--out", default=OUT_DIR)
    ap.add_argument("--check-dir", default=CHECK_DIR)
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--no-png", action="store_true")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    t_all = time.time()
    results = []
    for name, fn, loop in PIECES:
        if args.only and name not in args.only:
            continue
        t0 = time.time()
        _KS.clear()
        tr, info = fn()
        meta = dict(name=name, loop=loop, bpm=tr.bpm, bars=tr.bars, **info)
        audio, gmin = render(tr, MIX[name])
        path = os.path.join(args.out, name + ".wav")
        write_wav(path, tr.sr, audio)
        meta["limiter_gr_db"] = -db(gmin)
        print(f"[render] {name:16s} {time.time() - t0:6.1f} s  (max limiter GR {meta['limiter_gr_db']:.1f} dB)")
        results.append((path, meta))
        del tr, audio
    print(f"[render] total {time.time() - t_all:.1f} s\n")

    if not args.no_png:
        os.makedirs(args.check_dir, exist_ok=True)
    print("=== verification (read back from disk) ===")
    for path, meta in results:
        st, x = analyze(path, meta["loop"], meta["bars"])
        name = meta["name"]
        tempo = f"{meta['bpm']:.3f} BPM, {meta['bars']} bars" if meta["loop"] else "free tempo"
        print(f"{name}.wav  {st['dur']:.3f} s  {st['sr']} Hz  {st['ch']} ch {st['dtype']}  "
              f"peak {st['peak_db']:.2f} dBFS  RMS {st['rms_db']:.2f} dBFS  ({tempo})")
        print(f"    clipped samples {st['clipped']}, silent 100 ms windows {st['silent_windows']}, "
              f"DC {st['dc']:.5f}, loudest 100 ms {st['loudest_100ms_db']:.1f} dBFS")
        lines = [f"{st['dur']:.2f} s  {st['sr']} Hz  peak {st['peak_db']:.2f} dBFS  "
                 f"RMS {st['rms_db']:.2f} dBFS  {tempo}  {meta['maqam']}"]
        if meta["loop"]:
            sj = st["seam_rms_start_db"] - st["seam_rms_end_db"]
            print(f"    seam: RMS last 50 ms {st['seam_rms_end_db']:.2f} dB, first 50 ms "
                  f"{st['seam_rms_start_db']:.2f} dB (step {sj:+.2f} dB; other barlines: median "
                  f"{st['bar_jump_median']:+.2f}, range {st['bar_jump_min']:+.2f}..{st['bar_jump_max']:+.2f} dB)")
            print(f"          sample jump |x[0]-x[-1]| {st['seam_jump']:.5f} (median step {st['diff_median']:.5f}, "
                  f"p99.9 {st['diff_p999']:.5f}); click ratio {st['click_ratio']:.2f} "
                  f"(seam 2nd-difference / p99 of the surrounding 40 ms; <= ~1 means no click)")
            lines.append(f"seam: end {st['seam_rms_end_db']:.1f} dB / start {st['seam_rms_start_db']:.1f} dB "
                         f"(step {sj:+.1f}; barlines {st['bar_jump_min']:+.1f}..{st['bar_jump_max']:+.1f}), "
                         f"jump {st['seam_jump']:.4f}, click ratio {st['click_ratio']:.2f}")
        if not args.no_png:
            png = os.path.join(args.check_dir, name + ".png")
            spectrogram_png(png, x, st["sr"], f"{name}.wav  -  {meta['form']}", lines, meta["loop"])
    if not args.no_png:
        print(f"\nspectrograms: {args.check_dir}")


if __name__ == "__main__":
    main()
