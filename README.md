# DSSS Audio Steganography (Milestone 1)

This project hides a short text message in a clean WAV file using direct-sequence spread spectrum (DSSS). It then recovers the message from the stego file with zero bit errors, as long as you use the correct secret key.

## From-scratch rule

**The solution (`app.py` and everything in `stego/`) does not use any library function.** All of it is plain Python written by the team. It does not import numpy, scipy, math, wave, struct, random or hashlib. The only modules it imports are `argparse`, `os` and `sys` (command line and paths) and `tkinter` (the GUI window).

| What | Written from scratch in |
|---|---|
| **Core block 1:** PN generator seeded by the key (FNV-1a hash → xorshift32 → ±1 chips) | `stego/prng.py` |
| **Core block 2:** cross-correlation `r[l] = Σ x[l+n]·ref[n]` and one-lag correlation | `stego/dsp.py` |
| Whitening filter `y[n] = x[n] − x[n−1]`, RMS, peak finding | `stego/dsp.py` |
| sqrt (Newton's method), log10 (series), round, clip, abs | `stego/mathx.py` |
| WAV read/write (manual RIFF parsing, no `wave` module) | `stego/wavio.py` |
| UTF-8 encode/decode, CRC-16, framing, embed, extract | `stego/core.py` |

**Library functions used for verification only (allowed by the rule):**
- `verify.py` compares our cross-correlation with `numpy.correlate`, our sqrt/log10 with `math`, our UTF-8 with Python's encoder, and our WAV reader with the `wave` module.
- It also checks PN balance, PN autocorrelation, the CRC check value and end-to-end BER. All checks pass.
- `tools/make_sample.py` only generates the synthetic test WAV.

## Run it

| What | How |
|---|---|
| GUI | Double-click `DSSS_Stego.exe` (or `python app.py`) |
| Full demo, one command | `DSSS_Stego.exe demo` (or `python app.py demo`) |
| Hide a message | `DSSS_Stego.exe embed samples\clean_music.wav out.wav --key mykey --message "Hello"` |
| Recover it | `DSSS_Stego.exe extract out.wav --key mykey` |
| Verification | `python verify.py --plot` (needs numpy and matplotlib) |

Running the solution needs no packages at all, only Python. Keep the `samples` folder next to the `.exe`.

The demo runs five steps:
1. It hides a message and writes `samples/stego_output.wav`.
2. It reads that file back and recovers the message: BER = 0, exact match.
3. It tries a wrong key, which recovers nothing.
4. It delays the file by 3000 samples, and the cross-correlation sync still finds the message.
5. It tries the clean file, which has no message to find.

## How it works

**Embed**
- Text goes through UTF-8 to bytes. The bytes become a frame `[16-bit length | payload | CRC-16]`, and each bit is mapped to ±1.
- Each bit is spread over 2048 samples with the key's PN code: `s[n] = x[n] + α_k · b_k · c[n]`.
- `α_k = strength × RMS(music block)`, so the hidden signal follows the loudness of the music. It sits about 27 dB below the music.
- A 4096-sample sync preamble goes first. It is a second PN code made from the same key.

**Extract**
- Average the channels, then whiten with `y[n] = x[n] − x[n−1]`.
- Cross-correlate with the whitened sync code over lags 0 to 4410. The peak marks the start of the message.
- For each bit, correlate with its PN chips. The bit is the sign of the result.
- Check the CRC. With a wrong key the bits come out random and the CRC fails.

## Parameters
- `--chip-len` (default 2048): a larger value is more robust but holds fewer bits per second. The receiver must use the same value as the sender.
- `--strength` (default 0.08): a larger value is more robust but more audible.

## Build the Windows .exe
On Windows with Python installed, run `build_exe.bat`. It creates `dist\DSSS_Stego.exe` and copies `samples\` next to it. Test the exe on a clean PC before you submit.

---

# Final Project: Robust Version

The final requirements are SNR > 35 dB, BER < 1 % after **MP3 128 kbps** and after a **15 kHz low-pass**, a payload of up to **128 bytes**, blind extraction, and a quality and robustness report. They are met by the files below. These files build on the Milestone 1 blocks: they reuse the PN generator, correlation, CRC and UTF-8 and add to them.

## Results (`samples/song_100s.wav`, 128-byte message)

| Requirement | Target | Result |
|---|---|---|
| SNR (original vs stego) | > 35 dB | **41.2 dB** |
| BER after low-pass 15 kHz | < 1 % | **0 %**, message recovered |
| BER after MP3 128 kbps | < 1 % | **0 %**, message recovered |
| Blind extraction | stego + key only | yes |

## Run

| What | How |
|---|---|
| GUI | Double-click `DSSS_Stego_Final.exe` (or run `python final_app.py`) |
| Full demo | `DSSS_Stego_Final.exe demo` |
| Quality + robustness report | `DSSS_Stego_Final.exe report song.wav --key mykey --message "Hello"` |
| Embed / extract | `final_app.py embed ...` and `final_app.py extract ...` (same options as Milestone 1) |
| Verification | `python verify.py --plot` checks Milestone 1 **and** the final blocks (needs numpy, scipy and matplotlib) |

The MP3 test uses the external **ffmpeg** program to compress and decompress the file. Put `ffmpeg.exe` next to the program, or give its path with `--ffmpeg` or in the GUI.

## What was added for the final requirements

1. **Improved Spread Spectrum (ISS)**, in `stego/robust.py`. The encoder also removes the part of the song that correlates with the code: `stego = music + (α·b − p)·u`. The decoder then sees almost no interference from the music, so the hidden signal can stay more than 35 dB below it.
2. **Chip shaping**: every chip lasts 3 samples, and the decoder pre-filter is `y[n] = x[n] − x[n−2]`. Both keep the hidden energy away from the band that MP3 and the low-pass filter remove.
3. **Error correction** (in `stego/robust.py`):
   - the body uses Hamming(7,4) plus an interleaver
   - the length header uses Hamming(7,4) and is repeated 3 times
4. **Robust sync**: a stronger preamble. The top cross-correlation peaks are each checked with the CRC.
5. **Attacks and report**: a Butterworth low-pass filter written from scratch (in `stego/dsp.py`, using sin/cos/π from `stego/mathx.py`) and MP3 via ffmpeg (in `final_app.py`).

## Files for the final project (all pure Python, no library functions)

| File | Content |
|---|---|
| `stego/robust.py` | **new**: the final algorithm. ISS embedding, blind extraction, SNR, and error correction (Hamming(7,4), interleaver, 3× repetition) |
| `stego/dsp.py` | **extended**: added the pre-filter `x[n] − x[n−2]`, peak search, Butterworth low-pass (bilinear transform) and IIR biquads |
| `stego/mathx.py` | **extended**: added π (Machin's formula), sin/cos (Taylor series) and tan |
| `final_app.py` | **new**: final GUI and command line (embed, extract, report, demo), with the robustness attacks: 15 kHz low-pass and MP3 128 kbps via ffmpeg |
| `verify.py` | **extended**: final project checks added against `scipy`, `numpy` and `math` (verification only) |
| `tools/make_sample.py` | **extended**: `--final` generates `samples/song_100s.wav` (100 s, with drums) |
| `build_exe.bat` | **extended**: builds both `dist\DSSS_Stego` (Milestone 1) and `dist\DSSS_Stego_Final` (copies `ffmpeg.exe` if present) |
