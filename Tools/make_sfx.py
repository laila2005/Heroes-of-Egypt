"""
Sound effects and ambience for Heroes of Egypt, synthesised from scratch (no recordings, no downloads):
footsteps on tiles / asphalt / sand / grass, car, bus, tuk-tuk, boat and helicopter engines, a jet, the ambulance
siren, horns (car, bus, tuk-tuk), doors, the bus air brake, and looping ambience beds for Cairo by day, a Ramadan
night, the desert road, a khamaseen sandstorm, rain and water lapping at a boat.

Writes 16-bit WAV files to Assets/_Project/Audio/Resources/HoE_Audio/ (the game loads them by name through
Resources, see Scripts/Audio/SoundBank.cs). Deterministic: the same files every run.

Run:  python Tools/make_sfx.py
"""
import os, math, zlib
import numpy as np
from scipy import signal
from scipy.io import wavfile

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "HeroesOfEgypt", "Assets", "_Project", "Audio",
                   "Resources", "HoE_Audio")
OUT = os.path.normpath(OUT)
SR = 44100          # effects
SRA = 32000         # stereo ambience beds (smaller files, plenty for distant sound)
R = np.random.default_rng(1405)       # 1405: Ramadan 1405 AH, any fixed seed works


# ---------------------------------------------------------------- building blocks
def secs(d, sr=SR):
    return int(round(d * sr))


def tt(n, sr=SR):
    return np.arange(n) / sr


def white(n, rng=None):
    return (rng or R).standard_normal(n)


def pink(n, rng=None):
    b = [0.049922035, -0.095993537, 0.050612699, -0.004408786]
    a = [1, -2.494956002, 2.017265875, -0.522189400]
    x = signal.lfilter(b, a, white(n + 2000, rng))[2000:]
    return x / (np.std(x) + 1e-9)


def brown(n, rng=None):
    x = signal.lfilter([1.0], [1.0, -0.997], white(n + 4000, rng))[4000:]
    x -= np.mean(x)
    return x / (np.std(x) + 1e-9)


def filt(x, kind, f, order=2, sr=SR):
    ny = sr / 2.0
    if kind == "band":
        lo, hi = max(10.0, f[0]), min(ny * 0.98, f[1])
        sos = signal.butter(order, [lo / ny, hi / ny], "bandpass", output="sos")
    elif kind == "low":
        sos = signal.butter(order, min(ny * 0.98, f) / ny, "lowpass", output="sos")
    else:
        sos = signal.butter(order, max(10.0, f) / ny, "highpass", output="sos")
    return signal.sosfilt(sos, x, axis=0)


def peak(x, f, q, sr=SR):
    b, a = signal.iirpeak(f, q, fs=sr)
    return signal.lfilter(b, a, x, axis=0)


def expenv(n, tau, attack=0.0, sr=SR):
    t = tt(n, sr)
    e = np.exp(-t / max(tau, 1e-4))
    if attack > 0:
        e *= np.clip(t / attack, 0, 1)
    return e


def add(buf, x, start):
    start = int(start)
    if start >= len(buf):
        return
    if start < 0:
        x = x[-start:]
        start = 0
    m = min(len(x), len(buf) - start)
    buf[start:start + m] += x[:m]


def smooth_random(n, step, rng=None, lo=0.0, hi=1.0, sr=SR):
    """A slow random curve: random values every `step` seconds, smoothly interpolated (cosine)."""
    rng = rng or R
    k = int(n / (step * sr)) + 3
    pts = rng.uniform(lo, hi, k)
    x = np.arange(n) / (step * sr)
    i = np.floor(x).astype(int)
    f = x - i
    f = 0.5 - 0.5 * np.cos(np.pi * f)
    return pts[i] * (1 - f) + pts[i + 1] * f


def reverb(x, rt60=1.2, wet=0.3, sr=SR, rng=None, lowpass=5000.0):
    """Convolution with decaying noise (a soft room / street echo). Works on mono or (n, 2) stereo."""
    rng = rng or np.random.default_rng(99)
    n = secs(rt60 * 1.1, sr)
    stereo = x.ndim == 2
    chans = 2 if stereo else 1
    out = np.zeros_like(x)
    for c in range(chans):
        ir = rng.standard_normal(n) * np.exp(-tt(n, sr) * 6.9 / rt60)
        ir = filt(ir, "low", lowpass, 1, sr)
        ir[: secs(0.012, sr)] *= np.linspace(0, 1, secs(0.012, sr))
        ir /= np.sqrt(np.sum(ir ** 2)) + 1e-9
        src = x[:, c] if stereo else x
        w = signal.fftconvolve(src, ir)[: len(src)]
        if stereo:
            out[:, c] = src * (1 - wet) + w * wet
        else:
            out = src * (1 - wet) + w * wet
    return out


def loopify(x, n_loop, fade):
    """x is longer than n_loop + fade: fold the part after the loop point back over the start (equal power), so
    the end flows into the beginning without a click or a gap."""
    y = x[:n_loop].copy()
    w = np.linspace(0.0, 1.0, fade)
    fi, fo = np.sin(w * np.pi / 2), np.cos(w * np.pi / 2)
    if x.ndim == 2:
        fi, fo = fi[:, None], fo[:, None]
    y[:fade] = x[:fade] * fi + x[n_loop:n_loop + fade] * fo
    return y


def fade_edges(x, fin=0.002, fout=0.01, sr=SR):
    a, b = secs(fin, sr), secs(fout, sr)
    x = x.copy()
    if a > 0:
        x[:a] *= np.linspace(0, 1, a) if x.ndim == 1 else np.linspace(0, 1, a)[:, None]
    if b > 0:
        x[-b:] *= np.linspace(1, 0, b) if x.ndim == 1 else np.linspace(1, 0, b)[:, None]
    return x


def pan(x, p):
    """Mono -> stereo, p in -1 (left) .. 1 (right), equal power."""
    a = (p + 1) * np.pi / 4
    return np.stack([x * np.cos(a), x * np.sin(a)], axis=1)


def pan_moving(x, p0, p1):
    a = (np.linspace(p0, p1, len(x)) + 1) * np.pi / 4
    return np.stack([x * np.cos(a), x * np.sin(a)], axis=1)


written = []


def save(name, x, sr=SR, peak_db=-1.0, gain_db=0.0):
    """Normalise the peak to peak_db, then apply gain_db (negative = quieter than full scale), write 16-bit."""
    x = np.asarray(x, dtype=np.float64)
    p = np.max(np.abs(x)) + 1e-12
    x = x / p * (10 ** (peak_db / 20)) * (10 ** (gain_db / 20))
    os.makedirs(OUT, exist_ok=True)
    wavfile.write(os.path.join(OUT, name + ".wav"), sr, (np.clip(x, -1, 1) * 32767).astype(np.int16))
    rms = 20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-12)
    written.append((name, len(x) / sr, sr, 2 if x.ndim == 2 else 1, 20 * np.log10(np.max(np.abs(x)) + 1e-12), rms))


# ---------------------------------------------------------------- footsteps
def footstep(surface, seed):
    r = np.random.default_rng(seed)
    n = secs(0.34)
    y = np.zeros(n)

    def thump(start, amp, f, tau):
        m = secs(0.14)
        t = tt(m)
        ph = 2 * np.pi * np.cumsum(f * (1.0 - 0.35 * np.minimum(t / 0.05, 1.0))) / SR      # a little pitch drop
        add(y, np.sin(ph) * expenv(m, tau, 0.0015) * amp, start)

    def burst(start, amp, band, tau, dur, grain=0.0, attack=0.0012):
        m = secs(dur)
        nz = r.standard_normal(m)
        if grain > 0:      # gritty: sparse clicks (sand grains, asphalt grit) over a little noise
            nz = (r.random(m) < grain) * r.standard_normal(m) * 4.0 + nz * 0.18
        nz = filt(nz, "band", band, 2)
        add(y, nz * expenv(m, tau, attack) * amp, start)

    heel = secs(r.uniform(0.003, 0.008))
    toe = heel + secs(r.uniform(0.050, 0.080))
    if surface == "Tile":          # sneakers on stone tiles: a soft slap and a light click
        thump(heel, 0.75, r.uniform(85, 110), 0.022)
        burst(heel, 0.55, (700, 2600), 0.016, 0.08)
        burst(heel, 0.16, (3000, 7500), 0.005, 0.03)
        burst(toe, 0.32, (900, 3400), 0.018, 0.08)
        burst(toe, 0.08, (2500, 8000), 0.04, 0.12)
    elif surface == "Asphalt":     # grittier, drier
        thump(heel, 0.7, r.uniform(75, 95), 0.024)
        burst(heel, 0.5, (600, 5200), 0.025, 0.09, grain=0.06)
        burst(toe, 0.32, (700, 5600), 0.03, 0.10, grain=0.05)
        burst(toe + secs(0.02), 0.07, (2000, 8000), 0.05, 0.12)
    elif surface == "Sand":        # a soft crunch that lasts a little longer
        thump(heel, 0.45, r.uniform(65, 85), 0.035)
        burst(heel, 0.75, (1100, 7000), 0.07, 0.22, grain=0.02, attack=0.008)
        burst(toe, 0.5, (1300, 7500), 0.06, 0.2, grain=0.018, attack=0.006)
    else:                          # grass: a swish
        thump(heel, 0.35, r.uniform(70, 90), 0.03)
        burst(heel, 0.4, (1600, 8500), 0.08, 0.24, attack=0.01)
        burst(toe, 0.28, (2000, 9000), 0.07, 0.2, attack=0.01)
    return fade_edges(y, 0.0005, 0.02)


def make_footsteps():
    gains = {"Tile": 0.0, "Asphalt": -1.0, "Sand": -1.5, "Grass": -6.0}
    for s, g in gains.items():
        steps = [footstep(s, zlib.crc32(f'{s}{i}'.encode()) % 100000) for i in range(5)]
        top = max(np.max(np.abs(x)) for x in steps)
        for i, x in enumerate(steps):          # one normalisation per surface keeps the natural differences
            save(f"Foot_{s}_{i + 1}", x / top, peak_db=-1.0 + 20 * np.log10(np.max(np.abs(x)) / top), gain_db=g)
    # landing after a jump: heavier
    r = np.random.default_rng(5)
    n = secs(0.4)
    y = np.zeros(n)
    t = tt(secs(0.25))
    y[: len(t)] += np.sin(2 * np.pi * np.cumsum(70 * (1 - 0.4 * np.minimum(t / 0.08, 1))) / SR) * expenv(len(t), 0.05, 0.002)
    nz = filt(r.standard_normal(secs(0.2)), "band", (500, 3000), 2) * expenv(secs(0.2), 0.03, 0.001) * 0.7
    add(y, nz, 0)
    add(y, filt(r.standard_normal(secs(0.25)), "band", (1500, 7000), 2) * expenv(secs(0.25), 0.06, 0.004) * 0.2, secs(0.03))
    save("Foot_Land", fade_edges(y, 0.0005, 0.03), peak_db=-1.0)


# ---------------------------------------------------------------- engines (loops)
def engine_wave(f0_curve, n, width=0.12, rough=0.06, halforder=0.0, rng=None, skip=0.0):
    """Firing-pulse train: one decaying pulse per firing, amplitude varying a little per firing (combustion),
    an optional half-order component (one cylinder a bit different), optional misfires (2-strokes)."""
    rng = rng or R
    f0 = np.broadcast_to(np.asarray(f0_curve, dtype=float), (n,))
    phase = np.cumsum(f0) / SR
    k = np.floor(phase).astype(int)
    frac = phase - k
    amps = 1.0 + rough * rng.standard_normal(k[-1] + 2)
    if skip > 0:
        amps *= (rng.random(k[-1] + 2) > skip)
    pulse = np.exp(-frac / width) * amps[k]
    if halforder:
        pulse *= 1.0 + halforder * np.where(k % 2 == 0, 1.0, -1.0)
    pulse -= signal.lfilter([0.002], [1, -0.998], pulse)      # remove the DC drift
    return pulse, k, frac


def engine_loop(name, f0, dur, kind):
    n_loop = secs(dur)
    fade = secs(0.12)
    n = n_loop + fade
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    if kind == "car":            # 4-cylinder petrol: smooth, round, a touch of exhaust burble
        p, k, frac = engine_wave(f0, n, 0.16, 0.05, 0.10, rng)
        body = filt(p, "low", 900, 2)
        body = body + 0.6 * peak(p, 2.1 * f0, 3) + 0.35 * peak(p, 4.2 * f0, 4) + 0.25 * peak(p, 380, 2)
        hiss = filt(rng.standard_normal(n), "band", (400, 2500), 2) * (0.25 + 0.75 * np.exp(-frac / 0.2))
        x = body + 0.10 * hiss + 0.15 * filt(brown(n, rng), "low", 120, 2)
        x = np.tanh(1.4 * x / (np.std(x) * 3)) * 3
    elif kind == "bus":          # 6-cylinder diesel: deep rumble, the diesel clatter, a faint turbo whistle
        p, k, frac = engine_wave(f0, n, 0.10, 0.09, 0.15, rng)
        body = filt(p, "low", 420, 2) + 0.5 * peak(p, 3 * f0, 3) + 0.3 * peak(p, 210, 2)
        clat = filt(rng.standard_normal(n), "band", (1400, 4200), 2) * np.exp(-frac / 0.05) * (0.6 + 0.4 * rng.random(k[-1] + 2)[k])
        turbo = np.sin(2 * np.pi * 3150 * tt(n) + 0.8 * np.sin(2 * np.pi * 0.7 * tt(n))) * 0.02
        x = body / np.std(body) + 0.22 * clat / np.std(clat) + turbo / 0.05 * 0.03 + 0.4 * filt(brown(n, rng), "low", 90, 2)
        x = filt(np.tanh(x / 4) * 4, "low", 5000, 2)
    elif kind == "tuktuk":       # single-cylinder 2-stroke: buzzy, raspy, the odd missed beat
        p, k, frac = engine_wave(f0, n, 0.05, 0.12, 0.0, rng, skip=0.04)
        x = p + 0.8 * peak(p, 1250, 2.5) + 0.5 * peak(p, 2600, 3)
        x = np.tanh(2.5 * x / (np.std(x) * 3))
        x = filt(x, "low", 6000, 2) + 0.06 * filt(rng.standard_normal(n), "band", (2000, 7000), 2) * np.exp(-frac / 0.15)
    elif kind == "boat":         # outboard: a muffled 2-stroke twin
        p, k, frac = engine_wave(f0, n, 0.08, 0.10, 0.08, rng, skip=0.01)
        x = filt(p, "low", 1400, 2) + 0.4 * peak(p, 700, 2)
        x = np.tanh(1.6 * x / (np.std(x) * 3))
    else:
        raise ValueError(kind)
    x = loopify(x, n_loop, fade)
    save(name, x, peak_db=-1.0)


def make_heli():
    """Main rotor 'wop wop' (4 blades, 21 passes a second), the tail rotor buzz, the turbine whine and rotor wash."""
    bpf = 21.0
    n_pass = 63                                    # exactly 3 s of blade passes
    n_loop = secs(n_pass / bpf)
    fade = secs(0.1)
    n = n_loop + fade
    rng = np.random.default_rng(21)
    t = tt(n)
    phase = t * bpf
    k = np.floor(phase).astype(int)
    frac = phase - k
    kk = np.arange(k[-1] + 2)
    amps = 1.0 + 0.12 * rng.standard_normal(len(kk)) + 0.25 * (kk % 2 == 0)      # blades are never quite alike
    slapsrc = rng.standard_normal(n)
    slap = filt(slapsrc, "band", (90, 1400), 2) * np.exp(-frac / 0.18) * np.minimum(frac / 0.01, 1) * amps[k]
    thump = np.sin(2 * np.pi * 55 * frac / bpf) * np.exp(-frac / 0.25) * amps[k]
    tail_phase = t * bpf * 5.0
    tail = signal.sawtooth(2 * np.pi * tail_phase, 0.3) * 0.12
    tail = filt(tail, "band", (90, 1600), 2)
    whine = 0.035 * np.sin(2 * np.pi * 2210 * t + 0.4 * np.sin(2 * np.pi * 3 * t)) + 0.015 * np.sin(2 * np.pi * 4420 * t)
    wash = filt(pink(n, rng), "low", 1800, 2) * (0.7 + 0.3 * np.exp(-frac / 0.3))
    x = 1.0 * slap / np.std(slap) + 0.8 * thump / np.std(thump) + 0.35 * tail / np.std(tail) + whine * 6 + 0.45 * wash
    x = np.tanh(x / 3.5) * 3.5
    save("Rotor_Heli", loopify(x, n_loop, fade), peak_db=-1.0)


def make_jet():
    n_loop, fade = secs(4.0), secs(0.6)
    n = n_loop + fade
    rng = np.random.default_rng(37)
    roar = filt(pink(n, rng), "low", 2600, 2) * (0.85 + 0.15 * smooth_random(n, 0.4, rng))
    rumble = filt(brown(n, rng), "low", 160, 2)
    whine = filt(rng.standard_normal(n), "band", (2300, 2900), 4) * 0.6 + 0.05 * np.sin(2 * np.pi * 3120 * tt(n))
    x = roar + 0.8 * rumble + whine
    save("Jet_Plane", loopify(x, n_loop, fade), peak_db=-1.0)


def make_siren():
    """Ambulance 'wail': a rising and falling tone through a horn speaker. Two whole sweeps; the phase closes exactly."""
    period = 3.0
    n = secs(2 * period)
    t = tt(n)
    f = 620 + 760 * (0.5 - 0.5 * np.cos(2 * np.pi * t / period))
    ph = 2 * np.pi * np.cumsum(f) / SR
    x = signal.square(ph, 0.5) * 0.6 + np.sin(ph) * 0.4 + 0.2 * np.sin(2 * ph)
    x = filt(x, "band", (450, 4200), 2)
    x = np.tanh(2.0 * x)
    x = peak(x, 1500, 1.5) * 0.5 + x
    save("Siren_Ambulance", x, peak_db=-1.0)


# ---------------------------------------------------------------- horns and one-shots
def horn_tone(freqs, dur, duty=0.32, band=(320, 3600), bright=1.0, attack=0.008, release=0.04, brass=False, sr=SR):
    n = secs(dur, sr)
    t = tt(n, sr)
    x = np.zeros(n)
    for f in freqs:
        drop = 1.0 + 0.02 * np.exp(-t / 0.03)               # the diaphragm settles in the first few ms
        ph = 2 * np.pi * np.cumsum(f * drop) / sr
        x += signal.square(ph, duty) if not brass else signal.sawtooth(ph, 0.98)
    if brass:   # air horn: the brightness opens up after the attack, like a trumpet
        cut = 400 + 2600 * np.minimum(t / 0.07, 1.0)
        y = np.zeros(n)
        for i0 in range(0, n, 256):
            seg = x[max(0, i0 - 512): i0 + 256]
            sos = signal.butter(2, min(cut[i0], sr * 0.45) / (sr / 2), "lowpass", output="sos")
            y[i0: i0 + 256] = signal.sosfilt(sos, seg)[-min(256, n - i0):]
        x = y
    x = filt(x, "band", band, 2, sr)
    x = x + bright * 0.5 * peak(x, 2300, 3, sr) + bright * 0.3 * peak(x, 3100, 4, sr)
    x = np.tanh(1.8 * x / (np.max(np.abs(x)) + 1e-9))
    env = np.minimum(t / attack, 1.0) * np.clip((dur - t) / release, 0, 1)
    return x * env


def make_horns():
    gap = lambda s: np.zeros(secs(s))
    save("Horn_Car", fade_edges(horn_tone([415, 518], 0.42)), peak_db=-1.0)
    save("Horn_CarDouble", np.concatenate([horn_tone([415, 518], 0.13), gap(0.07), horn_tone([415, 518], 0.24)]), peak_db=-1.0)
    save("Horn_Bus", fade_edges(horn_tone([220, 277, 330], 0.8, brass=True, band=(160, 3200), bright=0.6, attack=0.02, release=0.08)), peak_db=-1.0)
    tk = lambda d: horn_tone([1040], d, duty=0.5, band=(700, 5000), bright=0.4, attack=0.004, release=0.02)
    save("Horn_Tuktuk", np.concatenate([tk(0.09), gap(0.06), tk(0.16)]), peak_db=-2.0)


def make_oneshots():
    rng = np.random.default_rng(77)
    # car door: latch click, the thunk, a short panel ring, a little rattle
    n = secs(0.45)
    y = np.zeros(n)
    add(y, filt(rng.standard_normal(secs(0.02)), "band", (2500, 7000), 2) * expenv(secs(0.02), 0.004, 0.0005) * 0.5, 0)
    m = secs(0.3)
    t = tt(m)
    th = np.sin(2 * np.pi * np.cumsum(88 * (1 - 0.3 * np.minimum(t / 0.06, 1))) / SR) * expenv(m, 0.06, 0.002)
    th += filt(rng.standard_normal(m), "low", 320, 2) * expenv(m, 0.05, 0.002) * 1.5
    add(y, th, secs(0.006))
    ring = peak(rng.standard_normal(m) * expenv(m, 0.01), 430, 25) + peak(rng.standard_normal(m) * expenv(m, 0.01), 880, 30)
    add(y, ring * expenv(m, 0.05) * 0.4, secs(0.006))
    add(y, filt((rng.random(secs(0.08)) < 0.03) * rng.standard_normal(secs(0.08)), "band", (900, 3500), 2) * 0.6, secs(0.05))
    save("Car_Door", fade_edges(y, 0.0005, 0.05), peak_db=-1.0)

    # engine start: the starter cranks, the engine catches, revs and settles to idle
    crank_d, run_d = 0.75, 1.25
    nc = secs(crank_d)
    t = tt(nc)
    crank = (np.sin(2 * np.pi * 360 * t) * 0.4 + filt(rng.standard_normal(nc), "band", (300, 2500), 2) * 0.5)
    crank *= 0.45 + 0.55 * (0.5 + 0.5 * np.sin(2 * np.pi * 10.5 * t)) ** 2
    crank *= np.minimum(t / 0.03, 1)
    nr = secs(run_d)
    tr = tt(nr)
    f0 = np.where(tr < 0.18, 22 + (78 - 22) * tr / 0.18, 30 + 48 * np.exp(-(tr - 0.18) / 0.22))
    p, k, frac = engine_wave(f0, nr, 0.16, 0.08, 0.1, rng)
    run = filt(p, "low", 1100, 2) + 0.5 * peak(p, 400, 2)
    run = np.tanh(1.5 * run / (np.std(run) * 3)) * np.minimum(tr / 0.02, 1)
    run *= np.clip((run_d - tr) / 0.25, 0, 1)
    y = np.zeros(nc + nr)
    y[:nc] += crank / np.max(np.abs(crank)) * 0.6
    y[nc - secs(0.03): nc - secs(0.03) + nr] += run / np.max(np.abs(run))
    save("Car_Start", fade_edges(y, 0.002, 0.05), peak_db=-1.0)

    # the bus air brake / door: "pssshh"
    n = secs(1.0)
    t = tt(n)
    hiss = filt(rng.standard_normal(n), "band", (2200, 9500), 2) * np.minimum(t / 0.012, 1) * np.exp(-t / 0.28)
    hiss += filt(rng.standard_normal(n), "band", (600, 2200), 2) * 0.25 * np.exp(-t / 0.12)
    add(hiss, filt(rng.standard_normal(secs(0.015)), "band", (1500, 6000), 2) * 1.5, 0)
    save("Bus_AirBrake", fade_edges(hiss, 0.0005, 0.08), peak_db=-1.0)

    # a splash (stepping onto a boat, something in the water)
    n = secs(0.8)
    t = tt(n)
    sp = filt(rng.standard_normal(n), "band", (300, 5000), 2) * np.minimum(t / 0.01, 1) * np.exp(-t / 0.12)
    for _ in range(14):
        d = secs(rng.uniform(0.04, 0.5))
        m = secs(0.06)
        f = rng.uniform(500, 1600)
        add(sp, np.sin(2 * np.pi * np.cumsum(np.linspace(f, f * 1.6, m)) / SR) * expenv(m, 0.015) * rng.uniform(0.1, 0.35), d)
    save("Splash", fade_edges(sp, 0.0005, 0.1), peak_db=-2.0)


# ---------------------------------------------------------------- ambience beds (stereo, looping)
def voice(n, f0base, rng, sr=SRA):
    """One far-away talker: a buzzy voice source through vowel formants that change every syllable, in bursts."""
    vowels = [(700, 1220), (310, 2250), (520, 1850), (380, 900), (620, 1050), (450, 1600)]
    t = tt(n, sr)
    f0 = f0base * (1 + 0.10 * (smooth_random(n, 0.35, rng, sr=sr) - 0.5) * 2) * (1 + 0.04 * np.sin(2 * np.pi * 0.3 * t))
    src = signal.sawtooth(2 * np.pi * np.cumsum(f0) / sr, 0.05)
    src = filt(src, "low", 3200, 2, sr) + 0.05 * rng.standard_normal(n)
    syl = rng.uniform(0.11, 0.24)
    k = int(n / (syl * sr)) + 2
    choice = rng.integers(0, len(vowels), k)
    out = np.zeros(n)
    x = np.arange(n) / (syl * sr)
    idx = np.floor(x).astype(int)
    frac = x - idx
    for v, (f1, f2) in enumerate(vowels):
        w = (choice[idx] == v).astype(float)
        w = signal.lfilter([0.004], [1, -0.996], w)          # glide between vowels
        if not w.any():
            continue
        y = peak(src, f1, 4, sr) + 0.7 * peak(src, f2, 6, sr)
        out += y * w
    env = np.sin(np.pi * frac) ** 0.6                         # syllables
    talk = smooth_random(n, 1.4, rng, -0.6, 1.0, sr=sr) > 0     # talking / pausing
    talk = signal.lfilter([0.002], [1, -0.998], talk.astype(float))
    return out * env * talk


def crowd(n, voices, rng, sr=SRA):
    mix = np.zeros((n, 2))
    for i in range(voices):
        f0 = rng.uniform(95, 135) if i % 2 == 0 else rng.uniform(180, 250)
        v = voice(n, f0, rng, sr) * rng.uniform(0.5, 1.0)
        mix += pan(v / (np.std(v) + 1e-9), rng.uniform(-0.8, 0.8))
    mix = filt(mix, "low", 2800, 2, sr)
    return reverb(mix, 1.3, 0.45, sr, rng, 3500)


def passby(n, rng, sr=SRA, loud=1.0, wide=True):
    """A car going past: rumble and tyre noise swelling and fading, moving across the stereo field."""
    m = secs(rng.uniform(3.5, 6.0), sr)
    t = np.linspace(-1, 1, m)
    env = np.exp(-(t / 0.38) ** 2)
    x = filt(pink(m, rng), "band", (70, 1300), 2, sr) + 0.35 * filt(rng.standard_normal(m), "band", (1200, 4200), 2, sr)
    x = x * env * loud
    p0 = rng.choice([-1, 1]) * 0.9
    return pan_moving(x, p0, -p0) if wide else pan(x, 0)


def distant_horn(rng, sr=SRA):
    choice = rng.integers(0, 4)
    if choice == 0:
        h = horn_tone([415, 518], rng.uniform(0.2, 0.5), sr=sr)
    elif choice == 1:
        h = np.concatenate([horn_tone([440, 554], 0.12, sr=sr), np.zeros(secs(0.06, sr)), horn_tone([440, 554], 0.18, sr=sr)])
    elif choice == 2:
        h = horn_tone([1040], 0.2, duty=0.5, band=(700, 5000), sr=sr)
    else:
        h = horn_tone([330, 415], rng.uniform(0.3, 0.7), sr=sr)
    return filt(h, "low", 1700, 2, sr)


def birds(n, rng, bursts, sr=SRA):
    out = np.zeros((n, 2))
    for _ in range(bursts):
        start = secs(rng.uniform(0, n / sr - 1.5), sr)
        p = rng.uniform(-0.9, 0.9)
        amp = rng.uniform(0.3, 1.0)
        for c in range(rng.integers(3, 9)):
            m = secs(rng.uniform(0.035, 0.08), sr)
            f0, f1 = rng.uniform(3200, 5200), rng.uniform(3000, 6200)
            f = np.linspace(f0, f1, m) * (1 + 0.15 * np.sin(np.linspace(0, np.pi * rng.uniform(1, 4), m)))
            ch = np.sin(2 * np.pi * np.cumsum(f) / sr) * np.sin(np.linspace(0, np.pi, m)) ** 2 * amp
            st = pan(ch, p)
            s0 = start + c * secs(rng.uniform(0.07, 0.14), sr)
            if s0 + m < n:
                out[s0: s0 + m] += st
    return out


def drum_far(n, bpm, rng, sr=SRA):
    """A far-off darbuka playing maqsum (dum tek - tek dum - tek -), for the Ramadan night street."""
    out = np.zeros(n)
    eighth = 60.0 / bpm / 2
    pattern = "DT-TD-T-"
    i = 0
    tpos = 0.0
    while tpos < n / sr - 0.5:
        ch = pattern[i % 8]
        s = secs(tpos + rng.normal(0, 0.006), sr)
        if ch == "D":
            m = secs(0.35, sr)
            t = tt(m, sr)
            hit = np.sin(2 * np.pi * np.cumsum(95 * (1 + 0.5 * np.exp(-t / 0.02))) / sr) * expenv(m, 0.12, 0.002, sr)
            add(out, hit * rng.uniform(0.8, 1.0), s)
        elif ch == "T":
            m = secs(0.12, sr)
            hit = peak(rng.standard_normal(m) * expenv(m, 0.006, 0, sr), 820, 6, sr) * 1.4 + filt(rng.standard_normal(m), "high", 3000, 2, sr) * expenv(m, 0.004, 0, sr) * 0.5
            add(out, hit * rng.uniform(0.5, 0.8), s)
        i += 1
        tpos += eighth
    return out


def bed(name, dur, layers, fade=1.5):
    n_loop = secs(dur, SRA)
    fd = secs(fade, SRA)
    n = n_loop + fd
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    x = layers(n, rng)
    save(name, loopify(x, n_loop, fd), sr=SRA, peak_db=-1.0)


def amb_city_day(n, rng):
    mix = np.zeros((n, 2))
    # a soft traffic hum, not a roar: banded so it doesn't read as rushing air (players heard "wind" everywhere)
    rumble = filt(np.stack([brown(n, rng), brown(n, rng)], 1), "band", (45, 260), 2, SRA) * (0.7 + 0.3 * smooth_random(n, 2.5, rng, sr=SRA))[:, None]
    mix += rumble * 0.14
    for _ in range(11):
        add2(mix, passby(n, rng, loud=rng.uniform(0.35, 0.9)), secs(rng.uniform(-2, n / SRA - 2), SRA))
    hn = np.zeros((n, 2))
    for _ in range(14):                         # Cairo traffic talks with its horns
        h = distant_horn(rng)
        add2(hn, pan(h * rng.uniform(0.08, 0.3), rng.uniform(-0.9, 0.9)), secs(rng.uniform(0, n / SRA - 1), SRA))
    mix += reverb(hn, 1.6, 0.55, SRA, rng, 3000)
    c = crowd(n, 12, rng)
    mix += c / np.std(c) * 0.32
    b = birds(n, rng, 6)
    mix += b * 0.06
    return mix


def amb_city_night(n, rng):
    mix = np.zeros((n, 2))
    rumble = filt(np.stack([brown(n, rng), brown(n, rng)], 1), "band", (45, 220), 2, SRA)
    mix += rumble * 0.07
    for _ in range(5):
        add2(mix, passby(n, rng, loud=rng.uniform(0.25, 0.6)), secs(rng.uniform(-2, n / SRA - 2), SRA))
    hn = np.zeros((n, 2))
    for _ in range(6):
        add2(hn, pan(distant_horn(rng) * rng.uniform(0.06, 0.2), rng.uniform(-0.9, 0.9)), secs(rng.uniform(0, n / SRA - 1), SRA))
    mix += reverb(hn, 1.8, 0.6, SRA, rng, 2800)
    c = crowd(n, 18, rng)                      # the Ramadan night: everyone is out after iftar
    mix += c / np.std(c) * 0.45
    d = drum_far(n, 104, rng)
    gate = smooth_random(n, 5.0, rng, -0.3, 1.0, sr=SRA).clip(0, 1)
    d = filt(d * gate, "low", 1500, 2, SRA)
    mix += reverb(pan(d, rng.uniform(-0.5, 0.5)), 1.4, 0.5, SRA, rng) * 0.10 / (np.std(d) + 1e-9)
    return mix


def wind(n, rng, strength=1.0, howl=0.0):
    gust = smooth_random(n, 3.0, rng, 0.35, 1.0, sr=SRA) * smooth_random(n, 0.9, rng, 0.8, 1.0, sr=SRA)
    L, Rr = pink(n, rng), pink(n, rng)
    w = filt(np.stack([L, Rr], 1), "band", (140, 1300), 2, SRA) * gust[:, None]
    if howl > 0:
        hw = np.zeros(n)
        src = pink(n, rng)
        for f in (280, 410, 560):
            hw += peak(src, f, 9, SRA)
        hw = hw / (np.std(hw) + 1e-9) * gust ** 2
        w += np.stack([hw, np.roll(hw, secs(0.02, SRA))], 1) * howl
    return w * strength


def amb_desert(n, rng):
    mix = wind(n, rng, 1.0)
    for _ in range(4):                        # the Cairo-Ismailia road nearby
        add2(mix, passby(n, rng, loud=rng.uniform(0.5, 1.0)) * 1.2, secs(rng.uniform(-2, n / SRA - 2), SRA))
    mix += birds(n, rng, 2) * 0.04
    return mix


def amb_storm(n, rng):
    w = wind(n, rng, 1.0, howl=0.6)
    gust = smooth_random(n, 2.0, rng, 0.2, 1.0, sr=SRA)
    sand = filt(np.stack([white(n, rng), white(n, rng)], 1), "band", (2500, 9000), 2, SRA) * (gust ** 2)[:, None]
    roar = filt(np.stack([brown(n, rng), brown(n, rng)], 1), "low", 200, 2, SRA) * gust[:, None]
    return w + 0.35 * sand + 0.5 * roar


def amb_rain(n, rng):
    hiss = filt(np.stack([pink(n, rng), pink(n, rng)], 1), "band", (900, 9000), 2, SRA)
    drops = np.zeros((n, 2))
    for c in range(2):
        imp = (rng.random(n) < 280 / SRA) * rng.uniform(0.2, 1.0, n)
        drops[:, c] = filt(imp, "band", (1500, 6000), 2, SRA) * 6
    patter = filt(np.stack([white(n, rng), white(n, rng)], 1), "low", 400, 2, SRA) * 0.3
    return hiss * 0.6 + drops + patter


def add2(buf, x, start):
    start = int(start)
    if start < 0:
        x = x[-start:]
        start = 0
    m = min(len(x), len(buf) - start)
    if m > 0:
        buf[start:start + m] += x[:m]


def make_water_lap():
    n_loop, fade = secs(6.0), secs(0.8)
    n = n_loop + fade
    rng = np.random.default_rng(11)
    x = filt(pink(n, rng), "band", (150, 900), 2) * 0.25 * smooth_random(n, 0.6, rng, 0.3, 1.0)
    for _ in range(40):
        m = secs(rng.uniform(0.15, 0.5))
        g = filt(rng.standard_normal(m), "band", (rng.uniform(150, 350), rng.uniform(500, 1100)), 2)
        g *= np.sin(np.linspace(0, np.pi, m)) ** 2 * rng.uniform(0.3, 1.0)
        add(x, g, secs(rng.uniform(0, n / SR)))
    for _ in range(25):        # little bubbles
        m = secs(0.03)
        f = rng.uniform(600, 1500)
        add(x, np.sin(2 * np.pi * np.cumsum(np.linspace(f, f * 1.5, m)) / SR) * expenv(m, 0.01) * 0.15, secs(rng.uniform(0, n / SR)))
    save("Water_Lap", loopify(x, n_loop, fade), peak_db=-1.0)


def make_crash():
    """Car damage: a bump (a light knock into a kerb or a bollard), a crash (a hard hit: thump, crunching metal,
    the panel ringing, a little broken glass) and the engine breaking down (a last splutter, then radiator steam)."""
    rng = np.random.default_rng(4411)

    def thump(n, f_hi, f_lo, tau, gain):
        t = tt(n)
        f = f_lo + (f_hi - f_lo) * np.exp(-t / 0.05)
        x = np.sin(2 * np.pi * np.cumsum(f) / SR) * expenv(n, tau, 0.001)
        x += filt(rng.standard_normal(n), "low", 260, 2) * expenv(n, tau * 0.6, 0.001) * 1.4
        return x * gain

    # bump: a dull knock and a short rattle of loose parts
    n = secs(0.6)
    y = np.zeros(n)
    add(y, thump(secs(0.35), 120, 55, 0.07, 1.0), 0)
    rattle = filt((rng.random(secs(0.18)) < 0.04) * rng.standard_normal(secs(0.18)), "band", (700, 3200), 2)
    add(y, rattle * 0.7, secs(0.02))
    ring = peak(rng.standard_normal(secs(0.3)) * expenv(secs(0.3), 0.01), 360, 22)
    add(y, ring * expenv(secs(0.3), 0.06) * 0.35, secs(0.005))
    save("Car_Bump", fade_edges(reverb(y, 0.5, 0.18), 0.0005, 0.05), peak_db=-2.0)

    # crash
    n = secs(1.5)
    y = np.zeros(n)
    add(y, thump(secs(0.6), 95, 38, 0.13, 1.6), 0)
    m = secs(0.45)
    t = tt(m)
    crackle = (0.35 + 0.65 * (rng.random(m) < 0.08)) * rng.standard_normal(m)
    crunch = filt(crackle, "band", (600, 5200), 2) * np.exp(-t / 0.14) * np.minimum(t / 0.004, 1)
    crunch *= 0.6 + 0.4 * smooth_random(m, 0.025, rng)
    add(y, crunch * 1.3, secs(0.004))
    for f, q, g, tau in ((310, 18, 0.5, 0.35), (545, 24, 0.4, 0.3), (1240, 30, 0.25, 0.22), (2210, 40, 0.15, 0.15)):
        r = peak(rng.standard_normal(secs(0.9)) * expenv(secs(0.9), 0.012), f, q)
        add(y, r * expenv(secs(0.9), tau) * g, secs(0.01))
    for _ in range(26):                                   # glass falling on the road
        d = secs(rng.uniform(0.08, 0.95))
        k = secs(0.05)
        f = rng.uniform(2800, 7500)
        ping = np.sin(2 * np.pi * f * tt(k)) * expenv(k, rng.uniform(0.006, 0.02), 0.0005)
        add(y, ping * rng.uniform(0.04, 0.16) * np.exp(-(d / SR) / 0.5), d)
    add(y, rattle * 0.5, secs(0.25))
    save("Car_Crash", fade_edges(reverb(y, 0.9, 0.22), 0.0005, 0.15), peak_db=-1.0)

    # breakdown: the engine coughs and dies, a clunk, then steam from the radiator
    run_d, total = 1.2, 2.8
    nr = secs(run_d)
    tr = tt(nr)
    f0 = 26 - 18 * (tr / run_d) ** 1.5
    pulse, k, frac = engine_wave(f0, nr, 0.16, 0.25, 0.15, rng, skip=0.3)
    run = filt(pulse, "low", 900, 2) + 0.4 * peak(pulse, 380, 2)
    run = np.tanh(1.4 * run / (np.std(run) * 3 + 1e-9)) * np.clip((run_d - tr) / 0.35, 0, 1)
    y = np.zeros(secs(total))
    add(y, run / (np.max(np.abs(run)) + 1e-9) * 0.8, 0)
    add(y, thump(secs(0.3), 90, 50, 0.06, 0.6), secs(run_d - 0.05))
    m = secs(total - run_d + 0.2)
    t = tt(m)
    steam = filt(rng.standard_normal(m), "band", (2000, 9000), 2) * np.minimum(t / 0.25, 1) * np.exp(-t / 0.9)
    steam += filt(rng.standard_normal(m), "band", (500, 1800), 2) * 0.2 * np.exp(-t / 0.5)
    add(y, steam * 0.35, secs(run_d - 0.2))
    save("Car_Breakdown", fade_edges(y, 0.002, 0.2), peak_db=-2.0)


if __name__ == "__main__":
    make_footsteps()
    engine_loop("Engine_Car", 50.0, 2.0, "car")          # 1500 rpm 4-cylinder; the game bends the pitch with speed
    engine_loop("Engine_Bus", 40.0, 2.5, "bus")          # 800 rpm 6-cylinder diesel
    engine_loop("Engine_Tuktuk", 55.0, 2.0, "tuktuk")    # 3300 rpm single
    engine_loop("Engine_Boat", 38.0, 2.0, "boat")
    make_heli()
    make_jet()
    make_siren()
    make_horns()
    make_oneshots()
    make_crash()
    make_water_lap()
    bed("Amb_CityDay", 32.0, amb_city_day)
    bed("Amb_CityNight", 32.0, amb_city_night)
    bed("Amb_Desert", 28.0, amb_desert)
    bed("Amb_Storm", 24.0, amb_storm)
    bed("Amb_Rain", 20.0, amb_rain)
    for name, d, sr, ch, pk, rms in written:
        print(f"{name:22s} {d:6.2f}s {sr}Hz {ch}ch  peak {pk:6.1f} dBFS  rms {rms:6.1f} dBFS")
    print("wrote", len(written), "files to", OUT)
