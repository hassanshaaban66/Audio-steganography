"""
VERIFICATION ONLY - compares our from-scratch functions with library functions.
The PDF allows library functions to verify results, never inside the solution.
Nothing in stego/ imports numpy, math, wave, struct, random or hashlib.

    python verify.py            -> numeric checks
    python verify.py --plot     -> also saves verify_plots.png (needs matplotlib)
"""
import sys
import math
import wave
import numpy as np

from stego.prng import pn_sequence
from stego.dsp import cross_correlation
from stego.mathx import my_sqrt, my_log10
from stego.core import embed, extract, bit_error_rate, crc16_ccitt, utf8_encode, utf8_decode
from stego.wavio import read_wav

ok = True


def check(name, passed, detail):
    global ok
    ok = ok and passed
    print(f"[{'PASS' if passed else 'FAIL'}] {name:28s} {detail}")


# 1) cross-correlation vs numpy.correlate
rng = np.random.default_rng(0)
x = rng.standard_normal(3000); ref = rng.standard_normal(400)
ours = np.array(cross_correlation(list(x), list(ref), 200))
lib = np.correlate(x, ref, mode="valid")[:201]
err = float(np.max(np.abs(ours - lib)))
check("cross-correlation", err < 1e-9, f"max |ours - numpy.correlate| = {err:.1e}")

# 2) PN sequence properties
a = np.array(pn_sequence("key1", 65536)); b = np.array(pn_sequence("key1", 65536))
c = np.array(pn_sequence("key2", 65536))
check("PN same key -> same seq", bool(np.array_equal(a, b)), "")
check("PN balance", abs(a.mean()) < 0.02, f"mean = {a.mean():+.4f} (ideal 0)")
ac = [float(np.sum(a[:-k] * a[k:]) / (len(a) - k)) for k in (1, 2, 3)]
check("PN autocorrelation", max(abs(v) for v in ac) < 0.02, f"lags 1..3 = {np.round(ac, 4)}")
cc = float(np.sum(a * c) / len(a))
check("PN key1 vs key2", abs(cc) < 0.02, f"cross-corr = {cc:+.4f} (ideal 0)")

# 3) our math vs math module
e1 = max(abs(my_sqrt(v) - math.sqrt(v)) / math.sqrt(v) for v in (1e-6, 0.3, 2, 12345.6))
e2 = max(abs(my_log10(v) - math.log10(v)) for v in (1e-6, 0.3, 2, 12345.6))
check("sqrt / log10", e1 < 1e-12 and e2 < 1e-12, f"rel err {e1:.1e}, {e2:.1e}")

# 4) CRC standard check value, UTF-8 vs Python's encoder
check("CRC-16 check value", crc16_ccitt(b"123456789") == 0x29B1, "0x29B1 expected")
t = "Hello مرحبا 123 😀"
check("UTF-8 encode/decode", utf8_encode(t) == list(t.encode("utf-8")) and utf8_decode(utf8_encode(t)) == t, "")

# 5) our WAV reader vs the wave module
ch, fs = read_wav("samples/clean_music.wav")
with wave.open("samples/clean_music.wav", "rb") as w:
    ref_w = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").reshape(-1, w.getnchannels()) / 32768.0
err = float(np.max(np.abs(np.array(ch).T - ref_w)))
check("WAV reader", err == 0.0, f"max diff vs wave module = {err}")

# 6) end-to-end
msg = "Verification message 123"
stego, info = embed(ch, msg, "k")
r = extract(stego, "k")
ber = bit_error_rate(info["frame_bits"], r["bits"])
check("end-to-end", r["message"] == msg and ber == 0, f"recovered {r['message']!r}, BER = {ber}")

print("\nALL CHECKS PASSED" if ok else "\nSOME CHECKS FAILED")

if "--plot" in sys.argv:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(3, 1, figsize=(10, 9))
    ax[0].plot(r["sync_curve"]); ax[0].set_title("Sync cross-correlation (peak = start of message)")
    ax[0].set_xlabel("lag (samples)")
    corr = np.array(r["correlations"])
    ax[1].stem(corr[:80]); ax[1].axhline(0, color="k")
    ax[1].set_title("Per-bit correlation (above 0 = bit 1, below 0 = bit 0), first 80 bits")
    n = 4096
    clean0 = np.array(ch[0][:n]); st0 = np.array(stego[0][:n])
    ax[2].plot(clean0, label="clean"); ax[2].plot(st0 - clean0, label="hidden signal")
    ax[2].legend(); ax[2].set_title("Clean audio vs added hidden signal (first 4096 samples)")
    plt.tight_layout(); plt.savefig("verify_plots.png", dpi=110)
    print("saved verify_plots.png")

sys.exit(0 if ok else 1)
