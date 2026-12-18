"""TOOL ONLY - not part of the solution.
Generates the clean demo WAVs (synthetic piano-like melody + bass, stereo).
It is allowed to use numpy here because it only makes the test input files.

    python tools/make_sample.py           -> samples/clean_music.wav (20 s, Milestone 1)
    python tools/make_sample.py --final   -> samples/song_100s.wav   (100 s + drums, final
                                             project: room for the 128-byte message)"""
import os
import sys
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from stego.wavio import write_wav

FS = 44100
DUR = 20.0


def note(freq, start, length, amp, out):
    n0, n1 = int(start * FS), int((start + length) * FS)
    n1 = min(n1, len(out))
    t = np.arange(n1 - n0) / FS
    env = np.exp(-3.0 * t) * (1 - np.exp(-200 * t))
    tone = sum((0.6 ** h) * np.sin(2 * np.pi * freq * (h + 1) * t) for h in range(5))
    out[n0:n1] += amp * env * tone


def main(path, dur=DUR, drums=False):
    out = np.zeros(int(dur * FS))
    melody = [0, 4, 7, 12, 7, 4, 2, 5, 9, 12, 9, 5, -1, 2, 7, 11, 7, 2, 0, 4, 7, 12]
    base = 261.63                                      # C4
    t = 0.0
    while t < dur - 1:
        for i, semi in enumerate(melody):
            if t >= dur - 1:
                break
            note(base * 2 ** (semi / 12), t, 0.9, 0.25, out)
            if i % 4 == 0:
                note(base / 4 * 2 ** (semi / 12), t, 1.8, 0.35, out)
            t += 0.3
    if drums:
        # drums + a little broadband noise, so the test is closer to a real song
        rng = np.random.default_rng(3)
        n = len(out)
        kick = np.zeros(n)
        for k in range(0, n - FS, int(0.6 * FS)):
            tt = np.arange(int(0.2 * FS)) / FS
            kick[k:k + len(tt)] += np.sin(2 * np.pi * (60 + 80 * np.exp(-tt * 30)) * tt) * np.exp(-tt * 12)
        hat = np.zeros(n)
        t2 = np.arange(int(0.05 * FS))
        for k in range(int(0.3 * FS), n - len(t2), int(0.6 * FS)):
            hat[k:k + len(t2)] += rng.standard_normal(len(t2)) * np.exp(-t2 / (0.01 * FS))
        noise = np.convolve(rng.standard_normal(n), np.ones(8) / 8, mode="same")
        out = out / np.max(np.abs(out)) + 0.5 * kick + 0.12 * hat + 0.05 * noise
    out *= 0.8 / np.max(np.abs(out))
    stereo = np.stack([out, np.roll(out, 300) * 0.9], axis=1)
    write_wav(path, [list(stereo[:, 0]), list(stereo[:, 1])], FS)
    print("wrote", path)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--final"]
    if "--final" in sys.argv:
        main(args[0] if args else "samples/song_100s.wav", dur=100.0, drums=True)
    else:
        main(args[0] if args else "samples/clean_music.wav")
