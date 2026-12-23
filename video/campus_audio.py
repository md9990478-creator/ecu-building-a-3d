"""Original soundtrack of the campus film, synthesised from scratch with numpy (no samples, no downloads).

    python video/campus_audio.py            -> video/out/campus_audio.wav (48 kHz, 24 bit, stereo)

D minor at 100 beats a minute, resolving to D major. Every cut of campus_story.py lies on a bar line,
so hits, risers and whooshes are placed from the same timeline as the pictures.
"""
import os
import sys
import wave

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import campus_story as ST  # noqa: E402

SR = 48000
BAR, BEAT, T = ST.BAR, ST.BEAT, ST.T
N = int(ST.END_T * SR)
rng = np.random.default_rng(7)
TAU = 2 * np.pi


def hz(n):
    return 440.0 * 2 ** ((n - 69) / 12)


def bus():
    return np.zeros((N, 2))


def add(b, x, t, gain=1.0, pan=0.0):
    """mix the mono or stereo sound x into bus b at time t (equal-power pan)"""
    i = int(round(t * SR))
    if i < 0:
        x, i = x[-i:], 0
    n = min(len(x), N - i)
    if n <= 0:
        return
    if x.ndim == 1:
        a = (pan + 1) * np.pi / 4
        x = np.stack([x * np.cos(a), x * np.sin(a)], 1) * 1.2
    b[i:i + n] += x[:n] * gain


def env(n, a, r, curve=1.0):
    e = np.ones(n)
    a, r = min(n, int(a * SR)), min(n, int(r * SR))
    if a:
        e[:a] *= np.sin(np.linspace(0, np.pi / 2, a)) ** 2
    if r:
        e[-r:] *= np.cos(np.linspace(0, np.pi / 2, r)) ** (2 * curve)
    return e


def fft_filter(x, lo=None, hi=None, order=2):
    """zero-phase Butterworth-shaped filter of a whole signal"""
    f = np.fft.rfftfreq(len(x), 1 / SR)
    g = np.ones(len(f))
    if hi:
        g /= np.sqrt(1 + (f / hi) ** (2 * order))
    if lo:
        g /= np.sqrt(1 + (lo / np.maximum(f, 1e-3)) ** (2 * order))
    X = np.fft.rfft(x, axis=0)
    return np.fft.irfft(X * (g[:, None] if x.ndim > 1 else g), len(x), axis=0)


def sweep_filter(x, cut, lowpass=True, block=1024):
    """time-varying filter: overlap-add blocks, cut = cutoff (Hz) for every sample"""
    pad = np.concatenate([x, np.zeros(block)])
    w = np.hanning(block + 1)[:-1]
    out = np.zeros(len(pad) + block)
    f = np.fft.rfftfreq(block * 2, 1 / SR)
    for i in range(0, len(pad) - block, block // 2):
        c = cut[min(i + block // 2, len(cut) - 1)]
        g = 1 / np.sqrt(1 + (f / c) ** 4)
        if not lowpass:
            g = g * 1 / np.sqrt(1 + (c * 0.35 / np.maximum(f, 1)) ** 4)
        y = np.fft.irfft(np.fft.rfft(pad[i:i + block] * w, block * 2) * g, block * 2)
        out[i:i + block * 2] += y
    return out[:len(x)]


def saw(f, n, detune=0.0, bright=14):
    """band-limited saw from its partials"""
    t = np.arange(n) / SR
    f = f * 2 ** (detune / 1200)
    x = np.zeros(n)
    ph = rng.random() * TAU
    for k in range(1, bright + 1):
        if f * k > 15000:
            break
        x += np.sin(TAU * f * k * t + ph * k) / k
    return x * 0.6


# instruments ---------------------------------------------------------------------------------
def pad(notes, dur, bright=8, attack=0.9, release=1.6):
    n = int((dur + release) * SR)
    out = np.zeros((n, 2))
    for m in notes:
        for d, p in ((-7, -0.7), (0, 0.0), (6, 0.7)):
            x = saw(hz(m), n, d + rng.uniform(-1.5, 1.5), bright)
            x *= 1 + 0.12 * np.sin(TAU * rng.uniform(0.12, 0.3) * np.arange(n) / SR + rng.random() * 6)
            out += np.stack([x * (1 - p) / 2, x * (1 + p) / 2], 1)
    return out * env(n, attack, release)[:, None] / (3 * len(notes)) ** 0.6


def strings(notes, dur, attack=0.25, release=0.9):
    n = int((dur + release) * SR)
    out = np.zeros((n, 2))
    t = np.arange(n) / SR
    for m in notes:
        for d, p in ((-9, -0.8), (-3, -0.2), (4, 0.3), (10, 0.8)):
            f = hz(m) * 2 ** (d / 1200) * (1 + 0.0028 * np.sin(TAU * rng.uniform(4.8, 5.6) * t + rng.random() * 6) * np.minimum(1, t / 0.6))
            ph = np.cumsum(f) / SR * TAU
            x = sum(np.sin(ph * k) / k ** 1.25 for k in range(1, 11) if hz(m) * k < 14000)
            out += np.stack([x * (1 - p) / 2, x * (1 + p) / 2], 1)
    return out * env(n, attack, release)[:, None] / (4 * len(notes)) ** 0.6 * 0.6


def pluck(m, dur=0.42, bright=9):
    """the pulse: short, wooden, a little metallic"""
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = hz(m)
    x = sum(np.sin(TAU * f * k * t) / k ** 1.1 * np.exp(-t * (7 + 5.5 * k)) for k in range(1, bright + 1))
    x += 0.35 * np.sin(TAU * f * 2.756 * t) * np.exp(-t * 38)
    return x * env(n, 0.002, 0.05) * 0.5


def bell(m, dur=3.2):
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = hz(m)
    return sum(a * np.sin(TAU * f * r * t + p) * np.exp(-t * d) for r, a, d, p in
               ((1, 1, 1.5, 0), (2.0, 0.55, 2.2, 1), (3.01, 0.3, 3.4, 2), (4.17, 0.18, 5.5, 3), (5.43, 0.1, 8, 4))) * env(n, 0.003, 0.4) * 0.45


def bass(m, dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = hz(m)
    x = np.sin(TAU * f * t) + 0.45 * np.sin(TAU * 2 * f * t) + 0.2 * np.sin(TAU * 3 * f * t) + 0.08 * np.sin(TAU * 5 * f * t)
    return np.tanh(x * 1.2) * env(n, 0.012, 0.09) * 0.55


def kick(level=1.0):
    n = int(0.42 * SR)
    t = np.arange(n) / SR
    ph = TAU * np.cumsum(46 + 95 * np.exp(-t * 32)) / SR
    return (np.sin(ph) * np.exp(-t * 8.5) + 0.25 * rng.standard_normal(n) * np.exp(-t * 260)) * level


def noise(dur):
    return rng.standard_normal(int(dur * SR))


def hat(dur=0.05, level=1.0):
    x = fft_filter(noise(0.14), lo=7500)
    t = np.arange(len(x)) / SR
    return x * np.exp(-t / dur) * level * 0.5


def snare():
    n = int(0.32 * SR)
    t = np.arange(n) / SR
    x = fft_filter(noise(0.32), lo=900, hi=9000) * np.exp(-t * 15) * 0.8
    return x + np.sin(TAU * (178 + 40 * np.exp(-t * 40)) * t) * np.exp(-t * 20) * 0.6


def boom(size=1.0, dur=3.2):
    """a deep cinematic hit: falling sine, body, air"""
    n = int(dur * SR)
    t = np.arange(n) / SR
    ph = TAU * np.cumsum(33 + 60 * np.exp(-t * 6)) / SR
    x = np.tanh(np.sin(ph) * np.exp(-t * 1.9) * 1.8)
    x += 0.35 * np.sin(ph * 2.02) * np.exp(-t * 5)
    x += 0.5 * fft_filter(noise(dur), lo=60, hi=900) * np.exp(-t * 7)
    x += 0.12 * fft_filter(noise(dur), lo=2500) * np.exp(-t * 4)
    return x * env(n, 0.002, 0.5) * size


def whoosh(dur=1.6, peak=0.7, lo=300, hi=5200, level=1.0):
    """air that rushes past; the peak lies at `peak` of the duration"""
    n = int(dur * SR)
    u = np.arange(n) / n
    up = np.where(u < peak, (u / peak) ** 2.6, np.exp(-(u - peak) / (1 - peak) * 4.2))
    x = sweep_filter(noise(dur), lo + (hi - lo) * up, lowpass=False) * up
    p = np.clip((u - peak) * 1.8, -0.8, 0.8)
    return np.stack([x * (1 - p) / 2, x * (1 + p) / 2], 1) * level * 1.5 * env(n, 0.02, 0.1)[:, None]


def riser(dur, m0=50, m1=74, level=1.0):
    n = int(dur * SR)
    u = np.arange(n) / n
    f = hz(m0) * (hz(m1) / hz(m0)) ** (u ** 1.6)
    ph = TAU * np.cumsum(f) / SR
    x = sum(np.sin(ph * k * (1 + d)) / k for k in range(1, 7) for d in (-0.004, 0.004)) * 0.16
    x += sweep_filter(noise(dur), 200 + 7000 * u ** 2, lowpass=False) * 0.5
    return x * u ** 2.2 * level * env(n, 0.05, 0.03)


def tick(m=96, dur=0.09):
    n = int(dur * SR)
    t = np.arange(n) / SR
    return (np.sin(TAU * hz(m) * t) + 0.4 * np.sin(TAU * hz(m) * 2.7 * t)) * np.exp(-t * 55) * 0.35


def reverse_swell(notes, dur):
    x = sum(bell(m, dur) for m in notes)
    return x[::-1] * env(len(x), 0.3, 0.01) / len(notes)


# harmony: one chord per bar (bass note, chord) ------------------------------------------------------
Dm, Bb, F, C, Gm, A, D = ((38, (50, 57, 62, 65)), (34, (50, 58, 62, 65)), (41, (53, 57, 60, 65)), (36, (52, 55, 60, 67)),
                          (31, (50, 55, 58, 62)), (33, (52, 57, 61, 64)), (38, (50, 57, 62, 66)))
CH = [Dm, Dm, Bb, F, Gm,                 # plaques, data, dock
      Dm, Bb, F, C,                      # build
      Bb, C, Dm,                         # connection
      Dm, Bb, F, Gm if False else C,     # network, route (first two), route, evacuation starts below
      Dm, Gm, Bb, A,                     # evacuation, blocked
      F, C, Dm, Bb,                      # walk, rotunda
      Gm, Bb, C, D, (31, (50, 55, 59, 62)), D]
assert len(CH) == 30, len(CH)


def bar(t):
    return int(round(t / BAR))


B = {k: bar(v) for k, v in T.items()}

pads, strs, puls, drums, low, fx, bells = (bus() for _ in range(7))

# pad: everywhere, opening up with the picture
for i, (b, c) in enumerate(CH):
    quiet = i < B["data"] or B["blocked"] <= i < B["walk"]
    add(pads, pad(c if i < 27 else tuple(c) + (74,), BAR, bright=4 if quiet else 7 if i < B["build"] else 10), i * BAR - 0.25, 0.30 if quiet else 0.34)
# strings carry the build, the connection, the walk and the finale
for i in list(range(B["build"], B["network"])) + list(range(B["walk"], 30)):
    b, c = CH[i]
    top = [x + 12 for x in c[1:]]
    g = 0.20 if i < B["build"] + 2 else 0.30
    if B["walk"] <= i < B["enter"]:
        g = 0.18
    if i >= B["hero"]:
        g = 0.38
    add(strs, strings(top, BAR), i * BAR - 0.08, g)
# melody (bar, beat, midi, beats): enters with the connection, answers in the walk, resolves at the end
MEL = [(9, 0, 74, 3), (9, 3, 77, 1), (10, 0, 76, 3), (10, 3, 72, 1), (11, 0, 74, 4),
       (19, 0, 69, 2), (19, 2, 72, 2), (20, 0, 67, 3), (20, 3, 72, 1), (21, 0, 74, 2), (21, 2, 77, 2), (22, 0, 74, 4),
       (23, 0, 70, 2), (23, 2, 74, 2), (24, 0, 79, 3), (24, 3, 77, 1), (25, 0, 74, 2), (25, 2, 77, 2), (26, 0, 79, 2), (26, 2, 81, 2),
       (27, 0, 78, 4), (28, 0, 79, 2), (28, 2, 76, 2), (29, 0, 74, 4)]
for b, q, m, d in MEL:
    g = 0.26 if b < 19 else 0.20 if b < 23 else 0.30
    add(strs, strings([m] if b < 23 else [m, m - 12], d * BEAT, 0.12, 0.6), b * BAR + q * BEAT, g * 1.5)

# the pulse: eighths and sixteenths that build
for i, (b, c) in enumerate(CH):
    if i < B["data"] or i >= B["end"] + 1:
        continue
    div = 4 if B["build"] + 1 <= i < B["walk"] or i >= B["hero"] else 2
    pat = [c[0], c[2], c[1], c[3], c[2], c[1], c[3], c[2]]
    level = np.interp(i, [2, 5, 9, 12, 15, 18, 19, 22, 24, 27, 28], [0.10, 0.17, 0.24, 0.24, 0.28, 0.22, 0.15, 0.17, 0.26, 0.20, 0.0])
    if level <= 0:
        continue
    for k in range(4 * div):
        acc = 1.0 if k % div == 0 else 0.62 if k % 2 == 0 else 0.45
        m = pat[k % 8] + (12 if div == 4 and k % 4 == 3 else 0)
        add(puls, pluck(m), i * BAR + k * BEAT / div, level * acc, 0.45 * np.sin(k * 1.9))

# bass and drums
for i, (b, c) in enumerate(CH):
    if B["build"] <= i < B["walk"]:
        for k in range(8):
            add(low, bass(b + (12 if k in (3, 6) else 0), BEAT * 0.46), i * BAR + k * BEAT / 2, 0.42 if i < B["blocked"] else 0.30)
    elif B["hero"] <= i < B["end"]:
        for k in range(8):
            add(low, bass(b, BEAT * 0.46), i * BAR + k * BEAT / 2, 0.44)
    elif i >= 2:
        add(low, bass(b, BAR * 0.98), i * BAR, 0.26)
for i in range(30):
    t = i * BAR
    if B["build"] + 1 <= i < B["blocked"] or B["hero"] + 1 <= i < B["end"]:                 # full beat
        full = i >= B["connect"]
        for k in range(4):
            add(drums, kick(), t + k * BEAT, 0.62 if full else 0.48)
        for k in range(8):
            add(drums, hat(0.03 if k % 2 == 0 else 0.055), t + (k + 0.5) * BEAT / 2, 0.09, 0.3 * (-1) ** k)
        if full:
            add(drums, snare(), t + BEAT, 0.24); add(drums, snare(), t + 3 * BEAT, 0.26)
    elif B["blocked"] <= i < B["walk"]:                                                        # tension: heartbeat
        for q in (0, 0.5, 2, 2.5):
            add(drums, kick(), t + q * BEAT, 0.6 if q % 1 == 0 else 0.4)
        for k in range(16):
            add(drums, tick(81 if k % 4 else 88), t + k * BEAT / 4, 0.16, 0.5 * (-1) ** k)
    elif B["walk"] <= i < B["hero"]:                                                           # footsteps of the beat
        add(drums, kick(), t, 0.38); add(drums, kick(), t + 2 * BEAT, 0.30)
        for k in range(8):
            add(drums, hat(0.025), t + k * BEAT / 2, 0.05, 0.25 * (-1) ** k)
    elif i == B["build"]:
        add(drums, kick(), t, 0.5); add(drums, kick(), t + 2 * BEAT, 0.5)

# drum fills into the big moments
for t in (T["connect"], T["network"], T["evac"], T["end"]):
    for k in range(6):
        add(drums, snare(), t - (6 - k) * BEAT / 4, 0.10 + 0.05 * k)

# effects, synced to the pictures ------------------------------------------------------------------
add(fx, whoosh(2.8, 0.6, 200, 3000), 0.1, 0.30)                                              # the light wipes over the plaques
add(fx, boom(0.7), 0.35, 0.50)
for b, t0 in (("A", T["data"] + 0.1), ("B", T["data"] + 0.6)):                              # one bell per layer
    for i, m in enumerate((62, 65, 69, 74, 77, 81)):
        add(bells, bell(m + 12, 1.8), t0 + i * 0.2 + 0.5, 0.10, -0.5 if b == "A" else 0.5)
    for i in range(26):
        add(bells, tick(86 + int(rng.integers(0, 5)) * 2), t0 + 2.5 + i * 0.032, 0.12, rng.uniform(-0.8, 0.8))
add(fx, whoosh(2.0, 0.72, 250, 4200), T["dock"] + 0.25, 0.42)                               # map B flies to its place
add(fx, boom(0.8, 2.4), T["build"] - 0.36, 0.55)                                             # ... and locks in
add(fx, riser(BAR * 0.8, 50, 69), T["build"] - BAR * 0.8 + 0.1, 0.13)
add(fx, boom(1.0), ST.T_BUILD_A + 0.5, 0.45)
add(fx, whoosh(3.2, 0.55, 150, 2200), ST.T_BUILD_A, 0.36)
add(fx, boom(0.9), ST.T_BUILD_B + 0.5, 0.45)
add(fx, whoosh(3.2, 0.55, 150, 2600), ST.T_BUILD_B, 0.38)
add(fx, riser(BAR, 50, 74), T["connect"] - BAR, 0.20)
add(fx, boom(1.2, 4.0), T["connect"], 0.85)                                                  # the campus lifts
add(fx, whoosh(2.4, 0.4, 120, 1800), T["connect"], 0.40)
for t, g in ((ST.T_ROTUNDA + 1.2, 0.45), (ST.T_BRIDGES + 1.35, 0.6), (ST.T_WEST + 1.25, 0.5), (ST.T_EAST + 1.15, 0.5)):
    add(fx, whoosh(1.3, 0.85, 300, 4500), t - 1.1, 0.30)
    add(fx, boom(0.8, 1.8), t, g)
    add(bells, bell(74, 2.6), t, 0.16, 0.2)
add(fx, boom(0.9), T["network"], 0.6)
for i in range(40):                                                                          # the network lights up
    add(bells, tick(74 + int(rng.choice([0, 3, 7, 10, 12, 15]))), T["network"] + 0.1 + i * 0.045, 0.13, rng.uniform(-0.9, 0.9))
add(fx, whoosh(1.2, 0.6, 400, 6000), T["route"] + 0.0, 0.34)
for i, m in enumerate((62, 65, 69, 74, 77, 81, 86, 89)):                                      # the route climbs to its goal
    add(bells, bell(m, 1.6), T["route"] + 0.4 + i * 0.45, 0.15, -0.6 + i * 0.17)
add(bells, bell(74, 3.5), T["route"] + 4.0, 0.30); add(bells, bell(81, 3.5), T["route"] + 4.0, 0.22)
add(fx, boom(1.0), T["evac"], 0.7)
add(fx, whoosh(2.0, 0.3, 300, 5000), T["evac"], 0.34)
# blocked: a low two-note alarm (soft, not a siren) and a hit
add(fx, riser(1.2, 57, 69), ST.T_BLOCK - 1.2, 0.20)
add(fx, boom(1.3, 3.5), ST.T_BLOCK, 0.95)
for k in range(4):
    x = strings([57, 58] if k % 2 == 0 else [56, 57], BEAT * 0.8, 0.02, 0.2)
    add(fx, x, ST.T_BLOCK + 0.1 + k * BEAT, 0.34)
add(fx, whoosh(1.6, 0.6, 300, 5200), ST.T_BLOCK + 0.5, 0.34)
add(bells, bell(81, 2.5), ST.T_BLOCK + 2.2, 0.18)
# into the walk
add(fx, reverse_swell((74, 77, 81), 1.8), T["walk"] - 1.8, 0.30)
add(fx, boom(0.7), T["walk"], 0.40)
add(fx, whoosh(1.4, 0.75, 300, 4000), T["rotunda"] - 1.05, 0.24)
add(fx, whoosh(1.4, 0.75, 300, 4000), T["enter"] - 1.05, 0.24)
step = 1.10 / 2 / 1.28                                                                       # footsteps of the student: half a stride at his speed
for a, b in ((T["walk"], T["hero"] + 0.6),):
    for i in range(int((b - a) / step)):
        x = fft_filter(noise(0.12), lo=180, hi=2600) * np.exp(-np.arange(int(0.12 * SR)) / SR * 60)
        add(fx, x, a + i * step, 0.10 * rng.uniform(0.8, 1.1), 0.12 * (-1) ** i)
# climb out and the finale
add(fx, riser(BAR * 1.5, 50, 74), T["hero"] + BAR - BAR * 1.5, 0.20)
add(fx, whoosh(3.4, 0.5, 150, 3600), T["hero"] - 0.2, 0.40)
add(fx, boom(1.1, 3.5), T["hero"] + BAR, 0.75)
for i in range(14):                                                                          # the lights of the rooms come on
    add(bells, tick(81 + int(rng.choice([0, 4, 7, 12]))), T["hero"] + 3.0 + i * 0.19, 0.16, rng.uniform(-0.8, 0.8))
add(fx, riser(BAR, 50, 74), T["end"] - BAR, 0.18)
add(fx, boom(1.35, 5.0), T["end"], 1.0)
for i, m in enumerate((62, 66, 69, 74, 78, 81, 86)):
    add(bells, bell(m, 5.0), T["end"] + 0.02 + i * 0.09, 0.20, -0.6 + 0.2 * i)
for m in (62, 69, 74, 78, 86):
    add(bells, bell(m, 4.0), 29 * BAR, 0.16)

# mix -----------------------------------------------------------------------------------------------
def reverb(x, seconds=2.6, pre=0.02, damp=4200):
    n = int(seconds * SR)
    t = np.arange(n) / SR
    ir = rng.standard_normal((n, 2)) * np.exp(-t * 6.9 / seconds)[:, None]
    ir = fft_filter(ir, lo=180, hi=damp)
    ir = np.vstack([np.zeros((int(pre * SR), 2)), ir])
    ir /= np.sqrt((ir ** 2).sum(0))
    m = len(x) + len(ir)
    return np.fft.irfft(np.fft.rfft(x, m, axis=0) * np.fft.rfft(ir, m, axis=0), m, axis=0)[:len(x)]


t_all = np.arange(N) / SR
# cutoff of the pad opens and closes with the story
cut = np.interp(t_all, [0, T["data"], T["build"], T["connect"], T["blocked"], T["walk"], T["hero"], T["end"], ST.END_T],
                [700, 1100, 1800, 5200, 1300, 3200, 5000, 6500, 2500])
pads = np.stack([sweep_filter(pads[:, c], cut, block=4096) for c in (0, 1)], 1)
# side-chain: pad, strings and bass breathe with the kick where the beat plays
duck = np.ones(N)
for i in range(30):
    if B["build"] + 1 <= i < B["blocked"] or B["hero"] + 1 <= i < B["end"]:
        for k in range(4):
            j = int((i * BAR + k * BEAT) * SR)
            n = int(0.34 * SR)
            duck[j:j + n] = np.minimum(duck[j:j + n], 1 - 0.38 * np.exp(-np.arange(n) / SR * 9)[:len(duck[j:j + n])])
duck = duck[:, None]
wet = reverb(pads * 0.35 + strs * 0.5 + puls * 0.5 + bells * 0.9 + fx * 0.22 + drums * 0.06)
mix = pads * duck + strs * 0.9 * duck + puls * 0.95 + bells + low * duck * 0.9 + drums + fx + wet * 0.55
mix = fft_filter(mix, lo=26)
side = (mix[:, 0] - mix[:, 1]) / 2                                                         # mono below 140 Hz
mid = (mix[:, 0] + mix[:, 1]) / 2
side = fft_filter(side, lo=140)
mix = np.stack([mid + side, mid - side], 1)
fade = np.ones(N)
k = int(2.6 * SR)
fade[-k:] = np.cos(np.linspace(0, np.pi / 2, k)) ** 1.5
fade[:int(0.05 * SR)] *= np.linspace(0, 1, int(0.05 * SR))
mix *= fade[:, None]


def loudness(x):
    """integrated loudness, ITU-R BS.1770 (K-weighting in the frequency domain, gated)"""
    f = np.fft.rfftfreq(len(x), 1 / SR)
    w = 2j * np.pi * np.maximum(f, 1e-3)
    s = w / (2 * np.pi * 1681.97)
    vh, vb, q = 10 ** (4.0 / 20), (10 ** (4.0 / 20)) ** 0.4996667741545416, 0.7071752
    shelf = (vh * s ** 2 + vb / q * s + 1) / (s ** 2 + s / q + 1)
    s = w / (2 * np.pi * 38.135)
    hp = s ** 2 / (s ** 2 + s / 0.5003270 + 1)
    y = np.fft.irfft(np.fft.rfft(x, axis=0) * (shelf * hp)[:, None], len(x), axis=0)
    n, h = int(0.4 * SR), int(0.1 * SR)
    p = np.array([(y[i:i + n] ** 2).mean(0).sum() for i in range(0, len(y) - n, h)])
    lk = -0.691 + 10 * np.log10(np.maximum(p, 1e-12))
    g = p[lk > -70]
    rel = -0.691 + 10 * np.log10(g.mean()) - 10
    g = p[(lk > -70) & (lk > rel)]
    return -0.691 + 10 * np.log10(g.mean())


def true_peak(x):
    """peak of the signal at 4x oversampling (dBFS)"""
    out = 0
    for a in range(0, len(x), SR * 4):
        s = x[max(0, a - 512):a + SR * 4 + 512]
        X = np.fft.rfft(s, axis=0)
        Y = np.zeros((len(s) * 2 + 1, 2), dtype=complex)
        Y[:len(X)] = X
        out = max(out, np.abs(np.fft.irfft(Y, len(s) * 4, axis=0) * 4)[2048:-2048].max())
    return 20 * np.log10(out)


def limiter(x, ceiling=0.80, look=0.004, rel=0.12):
    """look-ahead limiter: the gain is down before the peak arrives"""
    need = np.minimum(1.0, ceiling / np.maximum(np.abs(x).max(1), 1e-9))
    n = int(look * SR)
    h = 64                                                             # work on blocks of 64 samples
    m = len(need) // h + 1
    g = np.array([need[i * h:(i + 1) * h].min(initial=1.0) for i in range(m)])
    w = n // h + 1
    g = np.array([g[i:i + w + 1].min() for i in range(m)])
    r = np.exp(-h / SR / rel)
    for i in range(1, m):
        g[i] = min(g[i], 1 - (1 - g[i - 1]) * r)
    return x * np.interp(np.arange(len(x)), np.arange(m) * h, g)[:, None]


TARGET = -15.0
for _ in range(3):
    mix *= 10 ** ((TARGET - loudness(mix)) / 20)
    mix = limiter(mix)
peak = 20 * np.log10(np.abs(mix).max())
tp = true_peak(mix)
assert tp < -0.8, f"true peak {tp:.2f} dB is too high"
out = os.path.join(HERE, "out", "campus_audio.wav")
os.makedirs(os.path.dirname(out), exist_ok=True)
pcm = np.round(np.clip(mix, -1, 1) * (2 ** 23 - 1)).astype("<i4")
raw = pcm.reshape(-1, 1).view(np.uint8).reshape(-1, 4)[:, :3].tobytes()
with wave.open(out, "wb") as w:
    w.setnchannels(2); w.setsampwidth(3); w.setframerate(SR)
    w.writeframes(raw)
rms = lambda a, b: 20 * np.log10(np.sqrt((mix[int(a * SR):int(b * SR)] ** 2).mean()) + 1e-9)              # noqa: E731
print(f"WROTE {out}  {len(mix) / SR:.2f} s  sample peak {peak:.2f} dBFS  true peak {tp:.2f} dBTP  loudness {loudness(mix):.1f} LUFS  "
      f"clipped samples {int((np.abs(mix) >= 0.999).sum())}  DC {mix.mean():.5f}")
names = sorted(T, key=T.get)
for a, b in zip(names, names[1:] + [None]):
    print(f"  {a:9s} {rms(T[a], T[b] if b else ST.END_T):6.1f} dB RMS")
