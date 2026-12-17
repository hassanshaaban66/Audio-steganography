"""
DSSS Audio Steganography - entry point.

  Double-click (no arguments)  -> opens the GUI
  Command line:
    app.py embed   <clean.wav> <stego.wav> --key KEY --message "text"
    app.py extract <stego.wav> --key KEY
    app.py demo                (runs the full demo on samples/clean_music.wav)
"""
import argparse
import os
import sys

from stego.wavio import read_wav, write_wav
from stego.core import (embed, extract, bit_error_rate, capacity_bytes,
                        DEFAULT_CHIP_LEN, DEFAULT_STRENGTH)


def base_dir():
    # folder of the .exe when frozen by PyInstaller, else folder of this file
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


# ---------------------------------------------------------------- CLI
def cmd_embed(a):
    x, fs = read_wav(a.input)
    stego, info = embed(x, a.message, a.key, a.chip_len, a.strength)
    write_wav(a.output, stego, fs)
    print(f"Hidden {len(a.message.encode('utf-8'))} bytes ({info['bits']} bits) in {a.output}")
    print(f"  chip length = {info['chip_len']}  strength = {info['strength']}")
    print(f"  host-to-hidden-signal ratio = {info['embed_snr_db']:.1f} dB")
    print(f"  capacity of this file = {info['capacity_bytes']} bytes")


def cmd_extract(a):
    x, fs = read_wav(a.input)
    r = extract(x, a.key, a.chip_len)
    print(f"Sync found at sample {r['offset']} (confidence {r['sync_score']:.1f})")
    if r["ok"]:
        print("Recovered message:")
        print(r["message"])
    else:
        print("FAILED:", r["error"])
        sys.exit(1)


def cmd_demo(a):
    d = base_dir()
    clean = a.input or os.path.join(d, "samples", "clean_music.wav")
    stego_path = os.path.join(d, "samples", "stego_output.wav")
    msg, key = a.message, a.key
    print("=" * 60)
    print(" DSSS audio steganography demo")
    print("=" * 60)
    x, fs = read_wav(clean)
    n = len(x[0])
    print(f"Clean file : {clean}  ({n / fs:.1f} s, {fs} Hz, {len(x)} ch)")
    print(f"Capacity   : {capacity_bytes(n)} bytes")
    print(f"Message    : {msg!r}")
    print(f"Key        : {key!r}")
    stego, info = embed(x, msg, key)
    write_wav(stego_path, stego, fs)
    print(f"\n[1] Embedded -> {stego_path}")
    print(f"    host/hidden ratio = {info['embed_snr_db']:.1f} dB")

    y, _ = read_wav(stego_path)               # read back from disk (16-bit)
    r = extract(y, key)
    ber = bit_error_rate(info["frame_bits"], r["bits"])
    print(f"\n[2] Extract with correct key")
    print(f"    sync offset = {r['offset']}, BER = {ber:.4f} ({round(ber * info['bits'])} bit errors)")
    print(f"    message = {r['message']!r}  ->  {'OK, exact match' if r['message'] == msg else 'MISMATCH'}")

    r2 = extract(y, key + "x")
    print(f"\n[3] Extract with WRONG key -> {'recovered?!' if r2['ok'] else r2['error']}")

    shift = 3000
    shifted = [[0.0] * shift + ch for ch in y]
    r3 = extract(shifted, key)
    print(f"\n[4] Stego file delayed by {shift} samples")
    print(f"    cross-correlation sync found offset = {r3['offset']}  message = {r3['message']!r}")

    r0 = extract(x, key)
    print(f"\n[5] Extract from the CLEAN file -> {r0['error']}")
    print("\nDone.")


def run_cli(argv):
    p = argparse.ArgumentParser(description="Spread-spectrum audio steganography")
    sub = p.add_subparsers(dest="cmd", required=True)

    e = sub.add_parser("embed", help="hide a message in a WAV file")
    e.add_argument("input"); e.add_argument("output")
    e.add_argument("--key", required=True)
    e.add_argument("--message", required=True)
    e.add_argument("--chip-len", type=int, default=DEFAULT_CHIP_LEN)
    e.add_argument("--strength", type=float, default=DEFAULT_STRENGTH)
    e.set_defaults(func=cmd_embed)

    x = sub.add_parser("extract", help="recover a message from a stego WAV")
    x.add_argument("input")
    x.add_argument("--key", required=True)
    x.add_argument("--chip-len", type=int, default=DEFAULT_CHIP_LEN)
    x.set_defaults(func=cmd_extract)

    dm = sub.add_parser("demo", help="run the full demo")
    dm.add_argument("--input", default=None)
    dm.add_argument("--message", default="Hello DSP! Meet at gate 3, 5 pm.")
    dm.add_argument("--key", default="team-secret-2026")
    dm.set_defaults(func=cmd_demo)

    args = p.parse_args(argv)
    try:
        args.func(args)
    except (ValueError, FileNotFoundError, OSError) as err:
        print("Error:", err)
        sys.exit(1)


# ---------------------------------------------------------------- GUI
def run_gui():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    root = tk.Tk()
    root.title("DSSS Audio Steganography")
    root.geometry("620x520")
    pad = {"padx": 8, "pady": 4}

    in_path = tk.StringVar(value=os.path.join(base_dir(), "samples", "clean_music.wav"))
    key_var = tk.StringVar(value="team-secret-2026")
    chip_var = tk.IntVar(value=DEFAULT_CHIP_LEN)
    str_var = tk.DoubleVar(value=DEFAULT_STRENGTH)

    frm = ttk.Frame(root); frm.pack(fill="both", expand=True)

    ttk.Label(frm, text="WAV file:").grid(row=0, column=0, sticky="w", **pad)
    ttk.Entry(frm, textvariable=in_path, width=55).grid(row=0, column=1, **pad)
    ttk.Button(frm, text="Browse...",
               command=lambda: in_path.set(filedialog.askopenfilename(
                   filetypes=[("WAV files", "*.wav")]) or in_path.get())
               ).grid(row=0, column=2, **pad)

    ttk.Label(frm, text="Secret key:").grid(row=1, column=0, sticky="w", **pad)
    ttk.Entry(frm, textvariable=key_var, width=55, show="*").grid(row=1, column=1, **pad)

    ttk.Label(frm, text="Chip length:").grid(row=2, column=0, sticky="w", **pad)
    ttk.Entry(frm, textvariable=chip_var, width=10).grid(row=2, column=1, sticky="w", **pad)
    ttk.Label(frm, text="Strength:").grid(row=3, column=0, sticky="w", **pad)
    ttk.Entry(frm, textvariable=str_var, width=10).grid(row=3, column=1, sticky="w", **pad)

    ttk.Label(frm, text="Message to hide:").grid(row=4, column=0, sticky="nw", **pad)
    msg_box = tk.Text(frm, width=55, height=4)
    msg_box.grid(row=4, column=1, columnspan=2, sticky="w", **pad)
    msg_box.insert("1.0", "Hello DSP! Meet at gate 3, 5 pm.")

    log = tk.Text(frm, width=74, height=12, state="disabled", bg="#f4f4f4")
    log.grid(row=6, column=0, columnspan=3, **pad)

    def say(text):
        log.configure(state="normal"); log.insert("end", text + "\n")
        log.see("end"); log.configure(state="disabled"); root.update()

    def do_embed():
        try:
            x, fs = read_wav(in_path.get())
            msg = msg_box.get("1.0", "end").rstrip("\n")
            stego, info = embed(x, msg, key_var.get(), chip_var.get(), str_var.get())
            out = filedialog.asksaveasfilename(defaultextension=".wav",
                                               initialfile="stego_output.wav",
                                               filetypes=[("WAV files", "*.wav")])
            if not out:
                return
            write_wav(out, stego, fs)
            say(f"Embedded {info['bits']} bits -> {out}")
            say(f"  host/hidden ratio = {info['embed_snr_db']:.1f} dB, "
                f"capacity = {info['capacity_bytes']} bytes")
            in_path.set(out)
        except Exception as err:
            messagebox.showerror("Embed failed", str(err))

    def do_extract():
        try:
            x, fs = read_wav(in_path.get())
            say("Extracting (searching for sync)...")
            r = extract(x, key_var.get(), chip_var.get())
            say(f"  sync offset = {r['offset']}, confidence = {r['sync_score']:.1f}")
            if r["ok"]:
                say("  RECOVERED: " + r["message"])
            else:
                say("  FAILED: " + r["error"])
        except Exception as err:
            messagebox.showerror("Extract failed", str(err))

    bar = ttk.Frame(frm); bar.grid(row=5, column=0, columnspan=3, **pad)
    ttk.Button(bar, text="Hide message (Embed)", command=do_embed).pack(side="left", padx=6)
    ttk.Button(bar, text="Recover message (Extract)", command=do_extract).pack(side="left", padx=6)

    say("1) Pick a clean WAV, type key + message, press Embed.")
    say("2) The stego file becomes the selected file; press Extract to recover.")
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
