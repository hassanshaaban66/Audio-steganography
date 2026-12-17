"""TOOL ONLY - not part of the solution.
Generates the clean demo WAV (synthetic piano-like melody + bass, 20 s, stereo).
It is allowed to use numpy here because it only makes the test input file."""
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


def main(path):
    out = np.zeros(int(DUR * FS))
    melody = [0, 4, 7, 12, 7, 4, 2, 5, 9, 12, 9, 5, -1, 2, 7, 11, 7, 2, 0, 4, 7, 12]
    base = 261.63                                      # C4
    t = 0.0
    while t < DUR - 1:
        for i, semi in enumerate(melody):
            if t >= DUR - 1:
                break
            note(base * 2 ** (semi / 12), t, 0.9, 0.25, out)
            if i % 4 == 0:
                note(base / 4 * 2 ** (semi / 12), t, 1.8, 0.35, out)
            t += 0.3
    out *= 0.8 / np.max(np.abs(out))
    stereo = np.stack([out, np.roll(out, 300) * 0.9], axis=1)
    write_wav(path, [list(stereo[:, 0]), list(stereo[:, 1])], FS)
    print("wrote", path)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "samples/clean_music.wav")
