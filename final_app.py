"""
DSSS Audio Steganography - FINAL PROJECT entry point
(Milestone 1 entry point is app.py; this file adds the robust version:
 SNR > 35 dB, survives MP3 128 kbps and a 15 kHz low-pass, quality + robustness report).

  Double-click (no arguments)  -> opens the GUI
  Command line:
    final_app.py embed   <clean.wav> <stego.wav> --key KEY --message "text"
    final_app.py extract <stego.wav> --key KEY
    final_app.py report  <clean.wav> --key KEY --message "text"   (SNR + BER after LPF / MP3)
    final_app.py demo
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time

from stego.wavio import read_wav, write_wav
from stego.core import bit_error_rate
from stego.robust import embed, extract, capacity_bytes, DEFAULT_SNR, MAX_BYTES
from stego.dsp import butter_lowpass, iir_filter

# ---------------------------------------------------------------- attacks (robustness tests)
# lowpass_15k : 8th-order Butterworth low-pass at 15 kHz, written from scratch
#               (stego/dsp.py: butter_lowpass + iir_filter)
# mp3_128k    : MP3 compression and decompression at 128 kbps with the external
#               ffmpeg program. It only attacks the stego file to test robustness;
#               it takes no part in embedding or extraction.
def lowpass_15k(channels, fs, cutoff=15000.0):
    sections = butter_lowpass(cutoff, fs, 8)
    return [iir_filter(ch, sections) for ch in channels]


def find_ffmpeg(extra_dirs=()):
    """Look for ffmpeg next to the program first, then on the PATH."""
    names = ["ffmpeg.exe", "ffmpeg"]
    for d in extra_dirs:
        for name in names:
            p = os.path.join(d, name)
            if os.path.isfile(p):
                return p
    return shutil.which("ffmpeg")


def mp3_128k(channels, fs, ffmpeg_path, keep_mp3=None):
    """Compress to MP3 at 128 kbps and decode back to WAV. Returns channels."""
    if not ffmpeg_path:
        raise RuntimeError("ffmpeg was not found. Put ffmpeg.exe next to the "
                           "program or give its path.")
    tmp = tempfile.mkdtemp(prefix="dsss_")
    wav_in = os.path.join(tmp, "in.wav")
    mp3 = keep_mp3 or os.path.join(tmp, "stego.mp3")
    wav_out = os.path.join(tmp, "out.wav")
    write_wav(wav_in, channels, fs)
    flags = 0x08000000 if os.name == "nt" else 0      # no console window on Windows
    subprocess.run([ffmpeg_path, "-y", "-loglevel", "error", "-i", wav_in,
                    "-codec:a", "libmp3lame", "-b:a", "128k", mp3],
                   check=True, creationflags=flags)
    subprocess.run([ffmpeg_path, "-y", "-loglevel", "error", "-i", mp3,
                    "-acodec", "pcm_s16le", "-ar", str(fs), wav_out],
                   check=True, creationflags=flags)
    out, _ = read_wav(wav_out)
    shutil.rmtree(tmp, ignore_errors=True)
    return out


DEMO_KEY = "team-secret-2026"
DEMO_MESSAGE = ("DSP project: this secret message is hidden inside the song with "
                "spread spectrum. It is exactly 128 bytes long to test the max!!!")[:128]


def base_dir():
    # folder of the .exe when frozen by PyInstaller, else folder of this file
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def ffmpeg_default():
    return find_ffmpeg([base_dir(), os.path.join(base_dir(), "ffmpeg")])


# ---------------------------------------------------------------- report
def robustness_report(clean_path, key, message, ffmpeg_path=None, out_dir=None,
                      target_snr=DEFAULT_SNR, log=print):
    """Embed, then measure SNR and BER with no attack, after the 15 kHz
    low-pass and after MP3 128 kbps. Saves the stego and attacked files."""
    out_dir = out_dir or os.path.dirname(os.path.abspath(clean_path))
    x, fs = read_wav(clean_path)
    log(f"Input       : {clean_path} ({len(x[0]) / fs:.1f} s, {fs} Hz, {len(x)} ch)")
    log(f"Message     : {len(message.encode('utf-8'))} bytes (max {MAX_BYTES})")
    t = time.time()
    stego, info = embed(x, message, key, target_snr=target_snr)
    stego_path = os.path.join(out_dir, "stego_output.wav")
    write_wav(stego_path, stego, fs)
    stego, _ = read_wav(stego_path)            # use the real 16-bit file
    log(f"Stego file  : {stego_path}  (embed {time.time() - t:.1f} s)")

    log("")
    log("AUDIO QUALITY REPORT")
    ok_snr = info["snr_db"] > 35.0
    log(f"  SNR (original vs stego) = {info['snr_db']:.2f} dB   "
        f"[target > 35 dB]  {'PASS' if ok_snr else 'FAIL'}")

    tests = [("No attack", lambda a: a, None),
             ("Low-pass 15 kHz", lambda a: lowpass_15k(a, fs), "stego_lowpass15k.wav")]
    ff = ffmpeg_path or ffmpeg_default()
    if ff:
        tests.append(("MP3 128 kbps", lambda a: mp3_128k(a, fs, ff), "stego_after_mp3.wav"))
    else:
        log("  (ffmpeg not found: the MP3 test is skipped. Put ffmpeg.exe next to the program.)")

    log("")
    log("ROBUSTNESS REPORT  (BER = bit error rate)")
    log(f"  {'Condition':18s} {'BER before ECC':>15s} {'BER of message':>15s}   Recovered?")
    results = []
    for name, attack, fname in tests:
        t = time.time()
        attacked = attack(stego)
        if fname:
            write_wav(os.path.join(out_dir, fname), attacked, fs)
        r = extract(attacked, key)
        raw = bit_error_rate(info["coded_bits"], r["raw_bits"])
        msg = bit_error_rate(info["payload_bits"], r["payload_bits"])
        good = r["ok"] and r["message"] == message
        results.append((name, raw, msg, good))
        log(f"  {name:18s} {raw * 100:14.2f}% {msg * 100:14.2f}%   "
            f"{'YES' if good else 'NO'}  ({time.time() - t:.1f} s)")
    passed = ok_snr and all(m < 0.01 for _, _, m, _ in results)
    log("")
    log("Target: SNR > 35 dB and message BER < 1% after the attacks  ->  "
        + ("ALL PASSED" if passed else "NOT MET"))
    return info, results


# ---------------------------------------------------------------- CLI
def cmd_embed(a):
    x, fs = read_wav(a.input)
    stego, info = embed(x, a.message, a.key, target_snr=a.snr)
    write_wav(a.output, stego, fs)
    print(f"Hidden {info['payload_bytes']} bytes ({len(info['coded_bits'])} coded bits) in {a.output}")
    print(f"  SNR = {info['snr_db']:.2f} dB  (target > 35 dB)")
    print(f"  capacity of this file = {info['capacity_bytes']} bytes")


def cmd_extract(a):
    x, fs = read_wav(a.input)
    r = extract(x, a.key)
    print(f"Sync found at sample {r['offset']}, corrected bits = {r['corrected']}")
    if r["ok"]:
        print("Recovered message:")
        print(r["message"])
    else:
        print("FAILED:", r["error"])
        sys.exit(1)


def cmd_report(a):
    robustness_report(a.input, a.key, a.message, a.ffmpeg, target_snr=a.snr)


def cmd_demo(a):
    d = base_dir()
    clean = os.path.join(d, "samples", "song_100s.wav")
    print("=" * 66)
    print(" DSSS audio steganography - final project demo")
    print("=" * 66)
    x, fs = read_wav(clean)
    n = len(x[0])
    print(f"Clean file : {clean}  ({n / fs:.1f} s, {fs} Hz, {len(x)} ch)")
    print(f"Capacity   : {capacity_bytes(n)} bytes")
    print(f"Key        : {DEMO_KEY!r}")
    print(f"Message    : {DEMO_MESSAGE!r}")
    print()
    print("[1-3] Embed, measure SNR, then attack and extract:")
    robustness_report(clean, DEMO_KEY, DEMO_MESSAGE,
                      out_dir=os.path.join(d, "samples"), log=lambda s: print("   " + s))
    stego, _ = read_wav(os.path.join(d, "samples", "stego_output.wav"))

    r2 = extract(stego, DEMO_KEY + "x")
    print(f"\n[4] Extract with a WRONG key -> {'recovered?!' if r2['ok'] else r2['error']}")
    shift = 1500
    r3 = extract([[0.0] * shift + ch for ch in stego], DEMO_KEY)
    print(f"[5] Stego file delayed by {shift} samples -> sync found offset {r3['offset']}, "
          f"message {'recovered' if r3['ok'] else 'NOT recovered'}")
    r0 = extract(x, DEMO_KEY)
    print(f"[6] Extract from the CLEAN file -> {r0['error']}")
    print("\nBlind extraction: every extract above used only the stego audio and the key.")
    print("Done.")


def run_cli(argv):
    p = argparse.ArgumentParser(description="Spread-spectrum audio steganography")
    sub = p.add_subparsers(dest="cmd", required=True)

    e = sub.add_parser("embed", help="hide a message in a WAV file")
    e.add_argument("input"); e.add_argument("output")
    e.add_argument("--key", required=True)
    e.add_argument("--message", required=True)
    e.add_argument("--snr", type=float, default=DEFAULT_SNR, help="target SNR in dB")
    e.set_defaults(func=cmd_embed)

    x = sub.add_parser("extract", help="recover a message from a stego WAV")
    x.add_argument("input")
    x.add_argument("--key", required=True)
    x.set_defaults(func=cmd_extract)

    rp = sub.add_parser("report", help="SNR + BER after low-pass and MP3")
    rp.add_argument("input")
    rp.add_argument("--key", required=True)
    rp.add_argument("--message", required=True)
    rp.add_argument("--snr", type=float, default=DEFAULT_SNR)
    rp.add_argument("--ffmpeg", default=None, help="path to ffmpeg(.exe)")
    rp.set_defaults(func=cmd_report)

    dm = sub.add_parser("demo", help="run the full demo")
    dm.set_defaults(func=cmd_demo)

    args = p.parse_args(argv)
    try:
        args.func(args)
    except (ValueError, OSError, RuntimeError) as err:
        print("Error:", err)
        sys.exit(1)


# ---------------------------------------------------------------- GUI
def run_gui():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    root = tk.Tk()
    root.title("DSSS Audio Steganography - Final")
    root.geometry("760x620")
    pad = {"padx": 8, "pady": 4}

    in_path = tk.StringVar(value=os.path.join(base_dir(), "samples", "song_100s.wav"))
    key_var = tk.StringVar(value=DEMO_KEY)
    snr_var = tk.DoubleVar(value=DEFAULT_SNR)
    ff_var = tk.StringVar(value=ffmpeg_default() or "")

    frm = ttk.Frame(root); frm.pack(fill="both", expand=True)

    def browse(var, types):
        p = filedialog.askopenfilename(filetypes=types)
        if p:
            var.set(p)

    ttk.Label(frm, text="WAV file:").grid(row=0, column=0, sticky="w", **pad)
    ttk.Entry(frm, textvariable=in_path, width=70).grid(row=0, column=1, **pad)
    ttk.Button(frm, text="Browse...", command=lambda: browse(in_path, [("WAV files", "*.wav")])
               ).grid(row=0, column=2, **pad)

    ttk.Label(frm, text="Secret key:").grid(row=1, column=0, sticky="w", **pad)
    ttk.Entry(frm, textvariable=key_var, width=70, show="*").grid(row=1, column=1, **pad)

    ttk.Label(frm, text="Target SNR (dB):").grid(row=2, column=0, sticky="w", **pad)
    ttk.Entry(frm, textvariable=snr_var, width=10).grid(row=2, column=1, sticky="w", **pad)

    ttk.Label(frm, text="ffmpeg (for MP3 test):").grid(row=3, column=0, sticky="w", **pad)
    ttk.Entry(frm, textvariable=ff_var, width=70).grid(row=3, column=1, **pad)
    ttk.Button(frm, text="Browse...", command=lambda: browse(ff_var, [("ffmpeg", "ffmpeg*")])
               ).grid(row=3, column=2, **pad)

    ttk.Label(frm, text=f"Message (max {MAX_BYTES} bytes):").grid(row=4, column=0, sticky="nw", **pad)
    msg_box = tk.Text(frm, width=70, height=4)
    msg_box.grid(row=4, column=1, columnspan=2, sticky="w", **pad)
    msg_box.insert("1.0", "Hello DSP! Meet at gate 3, 5 pm.")

    log = tk.Text(frm, width=94, height=20, state="disabled", bg="#f4f4f4", font=("Consolas", 9))
    log.grid(row=6, column=0, columnspan=3, **pad)

    def say(text):
        log.configure(state="normal"); log.insert("end", text + "\n")
        log.see("end"); log.configure(state="disabled"); root.update()

    def message():
        return msg_box.get("1.0", "end").rstrip("\n")

    def do_embed():
        try:
            say("Embedding..."); root.update()
            x, fs = read_wav(in_path.get())
            stego, info = embed(x, message(), key_var.get(), target_snr=snr_var.get())
            out = filedialog.asksaveasfilename(defaultextension=".wav",
                                               initialfile="stego_output.wav",
                                               filetypes=[("WAV files", "*.wav")])
            if not out:
                return
            write_wav(out, stego, fs)
            say(f"Embedded {info['payload_bytes']} bytes -> {out}")
            say(f"  SNR = {info['snr_db']:.2f} dB (target > 35 dB), "
                f"capacity = {info['capacity_bytes']} bytes")
            in_path.set(out)
        except Exception as err:
            messagebox.showerror("Embed failed", str(err))

    def do_extract():
        try:
            say("Extracting (searching for sync)...")
            x, fs = read_wav(in_path.get())
            r = extract(x, key_var.get())
            say(f"  sync offset = {r['offset']}, corrected bits = {r['corrected']}")
            say("  RECOVERED: " + r["message"] if r["ok"] else "  FAILED: " + r["error"])
        except Exception as err:
            messagebox.showerror("Extract failed", str(err))

    def do_report():
        try:
            say("=" * 60)
            say("Robustness report (the selected file must be the CLEAN song)...")
            robustness_report(in_path.get(), key_var.get(), message(),
                              ff_var.get() or None, target_snr=snr_var.get(), log=say)
        except Exception as err:
            messagebox.showerror("Report failed", str(err))

    bar = ttk.Frame(frm); bar.grid(row=5, column=0, columnspan=3, **pad)
    ttk.Button(bar, text="Hide message (Embed)", command=do_embed).pack(side="left", padx=6)
    ttk.Button(bar, text="Recover message (Extract)", command=do_extract).pack(side="left", padx=6)
    ttk.Button(bar, text="Quality + Robustness report", command=do_report).pack(side="left", padx=6)

    say("1) Pick a clean WAV, type key + message, press Embed.")
    say("2) The stego file becomes the selected file; press Extract to recover.")
    say("3) Report: pick the CLEAN WAV, press the report button (SNR + BER after LPF / MP3).")
    root.mainloop()


if __name__ == "__main__":
    if len(sys.argv) > 1:
        run_cli(sys.argv[1:])
    else:
        try:
            run_gui()
        except ImportError:
            print("tkinter not available - use the command line:\n")
            run_cli(["--help"])
