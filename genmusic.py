"""Synthesize a gentle classical-style instrumental track (numpy only, no dependencies)."""
import wave

import numpy as np

SR = 44100


def midi_to_freq(n):
    return 440.0 * 2.0 ** ((n - 69) / 12.0)


def note_signal(freq, dur, harmonics, attack, decay, sr=SR):
    n = max(1, int(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    sig = np.zeros(n)
    for k, amp in enumerate(harmonics, start=1):
        sig += amp * np.sin(2.0 * np.pi * freq * k * t)
    env = np.exp(-decay * t)
    a = int(attack * sr)
    if a > 0:
        env[:a] *= np.linspace(0.0, 1.0, a)
    r = int(min(0.12, dur * 0.5) * sr)
    if r > 0:
        env[-r:] *= np.linspace(1.0, 0.0, r)
    return sig * env


def add(buf, sig, start):
    if start >= len(buf):
        return
    end = min(len(buf), start + len(sig))
    buf[start:end] += sig[: end - start]


def generate(out_path, duration=60.0, seed=7):
    rng = np.random.default_rng(seed)
    n = int(duration * SR)
    buf = np.zeros(n)

    # Classical-ish progression in A minor: Am - F - C - G
    chords = [
        ([57, 60, 64], 45),  # Am
        ([53, 57, 60], 41),  # F
        ([48, 52, 55], 48),  # C
        ([55, 59, 62], 43),  # G
    ]
    bpm = 66.0
    chord_dur = 4 * (60.0 / bpm)

    piano_h = (1.0, 0.42, 0.20, 0.10, 0.05)
    pad_h = (1.0, 0.55, 0.22)
    bass_h = (1.0, 0.35)

    t = 0.0
    ci = 0
    while t < duration:
        notes, root = chords[ci % len(chords)]
        start = int(t * SR)
        add(buf, 0.32 * note_signal(midi_to_freq(root - 12), chord_dur, bass_h, 0.03, 1.1), start)
        for nn in notes:
            add(buf, 0.085 * note_signal(midi_to_freq(nn), chord_dur * 1.02, pad_h, 0.30, 0.7), start)
        order = [0, 1, 2, 1, 2, 0, 2, 1]
        step = chord_dur / len(order)
        for j, idx in enumerate(order):
            nn = notes[idx] + 12
            vel = 0.14 * (1.0 - 0.15 * (j % 2)) * (1.0 + rng.uniform(-0.06, 0.06))
            add(buf, vel * note_signal(midi_to_freq(nn), step * 2.2, piano_h, 0.004, 3.2),
                int((t + j * step) * SR))
        t += chord_dur
        ci += 1

    buf = np.convolve(buf, np.ones(3) / 3, mode="same")
    peak = np.max(np.abs(buf)) or 1.0
    buf = buf / peak * 0.82
    f = int(1.5 * SR)
    if f * 2 < len(buf):
        buf[:f] *= np.linspace(0.0, 1.0, f)
        buf[-f:] *= np.linspace(1.0, 0.0, f)

    pcm = (np.clip(buf, -1.0, 1.0) * 32767).astype(np.int16)
    with wave.open(out_path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return out_path


if __name__ == "__main__":
    import sys

    out = sys.argv[1] if len(sys.argv) > 1 else "classical.wav"
    dur = float(sys.argv[2]) if len(sys.argv) > 2 else 60.0
    generate(out, dur)
    print("wrote", out, dur, "s")
