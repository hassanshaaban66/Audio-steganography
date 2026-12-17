"""
WAV read / write from scratch: we parse the RIFF bytes ourselves
(no wave, struct, numpy or scipy).

Audio is kept as a list of channels; each channel is a list of floats in [-1, 1].

WAV layout:
  "RIFF" <size> "WAVE"
  "fmt " <size> <format, channels, sample rate, byte rate, block align, bits>
  "data" <size> <samples, interleaved: L R L R ...>
All numbers are little-endian (lowest byte first).
"""
from .mathx import my_round, my_clip


def _u16(b, i):
    return b[i] | (b[i + 1] << 8)


def _u32(b, i):
    return b[i] | (b[i + 1] << 8) | (b[i + 2] << 16) | (b[i + 3] << 24)


def _put_u16(out, v):
    out.append(v & 0xFF)
    out.append((v >> 8) & 0xFF)


def _put_u32(out, v):
    for shift in (0, 8, 16, 24):
        out.append((v >> shift) & 0xFF)


def read_wav(path):
    """Returns (channels, sample_rate)."""
    with open(path, "rb") as f:
        b = f.read()
    if b[0:4] != b"RIFF" or b[8:12] != b"WAVE":
        raise ValueError("Not a WAV file")

    fmt_tag = n_ch = fs = bits = None
    data_start = data_size = None
    pos = 12
    while pos + 8 <= len(b):                 # walk through the chunks
        chunk_id = b[pos:pos + 4]
        size = _u32(b, pos + 4)
        body = pos + 8
        if chunk_id == b"fmt ":
            fmt_tag = _u16(b, body)
            n_ch = _u16(b, body + 2)
            fs = _u32(b, body + 4)
            bits = _u16(b, body + 14)
        elif chunk_id == b"data":
            data_start = body
            data_size = size if body + size <= len(b) else len(b) - body
        pos = body + size + (size & 1)       # chunks are padded to even size

    if fmt_tag is None or data_start is None:
        raise ValueError("WAV file has no fmt or data chunk")
    if fmt_tag not in (1, 0xFFFE):           # 1 = PCM, 0xFFFE = extensible
        raise ValueError("Only PCM WAV files are supported")
    width = bits // 8
    if width not in (1, 2, 3, 4):
        raise ValueError("Unsupported bits per sample: %d" % bits)

    n_frames = data_size // (width * n_ch)
    channels = [[0.0] * n_frames for _ in range(n_ch)]
    i = data_start
    for f in range(n_frames):
        for c in range(n_ch):
            if width == 2:                   # 16-bit signed
                v = b[i] | (b[i + 1] << 8)
                if v >= 32768:
                    v -= 65536
                s = v / 32768.0
            elif width == 1:                 # 8-bit unsigned
                s = (b[i] - 128) / 128.0
            elif width == 3:                 # 24-bit signed
                v = b[i] | (b[i + 1] << 8) | (b[i + 2] << 16)
                if v >= 1 << 23:
                    v -= 1 << 24
                s = v / float(1 << 23)
            else:                            # 32-bit signed
                v = _u32(b, i)
                if v >= 1 << 31:
                    v -= 1 << 32
                s = v / float(1 << 31)
            channels[c][f] = s
            i += width
    return channels, fs


def write_wav(path, channels, fs):
    """Write as 16-bit PCM. Values are clipped to [-1, 1]."""
    n_ch = len(channels)
    n_frames = len(channels[0])
    data_size = n_frames * n_ch * 2

    out = bytearray()
    out += b"RIFF"
    _put_u32(out, 36 + data_size)
    out += b"WAVE"
    out += b"fmt "
    _put_u32(out, 16)                 # fmt chunk size
    _put_u16(out, 1)                  # PCM
    _put_u16(out, n_ch)
    _put_u32(out, fs)
    _put_u32(out, fs * n_ch * 2)      # byte rate
    _put_u16(out, n_ch * 2)           # block align
    _put_u16(out, 16)                 # bits per sample
    out += b"data"
    _put_u32(out, data_size)

    for f in range(n_frames):
        for c in range(n_ch):
            v = my_round(channels[c][f] * 32767.0)
            v = my_clip(v, -32768, 32767)
            if v < 0:
                v += 65536                   # two's complement
            out.append(v & 0xFF)
            out.append((v >> 8) & 0xFF)

    with open(path, "wb") as f:
        f.write(out)
