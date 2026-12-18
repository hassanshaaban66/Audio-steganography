"""
Robustness tests: the two "attacks" from the project requirements.

* lowpass_15k : 8th-order Butterworth low-pass at 15 kHz, written from scratch
                (stego/filters.py: butter_lowpass + iir_filter)
* mp3_128k    : MP3 compression and decompression at 128 kbps.
                We call the external ffmpeg program for this, the same way a
                user would compress the file. It only *attacks* the stego file
                to test robustness; it takes no part in embedding or extraction.
"""
import os
import shutil
import subprocess
import tempfile

from .filters import butter_lowpass, iir_filter
from .wavio import read_wav, write_wav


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
