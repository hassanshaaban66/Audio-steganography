"""
Spread-spectrum (DSSS) audio steganography - embed and extract.
Pure Python, every function written by the team.

EMBED
  1. text -> UTF-8 bytes -> frame [16-bit length | payload | CRC-16] -> bits
  2. each bit b (+1/-1) is spread over CHIP_LEN samples by the key's PN code:
         stego[n] = music[n] + alpha_k * b_k * c[n]
     alpha_k follows the loudness (RMS) of the music in that block
  3. a sync preamble (a second PN code from the same key) goes first

EXTRACT
  1. average the channels, whiten (y[n] = x[n] - x[n-1])
  2. cross-correlate with the whitened sync code -> start of the message
  3. per bit: correlation with its PN chips, bit = sign of the result
  4. read the length, then the payload, check the CRC
"""
from .prng import pn_sequence
from .dsp import rms, whiten, correlate_at, cross_correlation, find_peak
from .mathx import my_clip, my_log10

DEFAULT_CHIP_LEN = 2048     # samples per hidden bit
DEFAULT_STRENGTH = 0.08     # hidden level relative to the music's RMS
DEFAULT_SEARCH = 4410       # how many lags the sync search tries
SYNC_LEN = 4096             # length of the sync preamble (samples)
RMS_FLOOR = 0.002           # minimum hidden level in near-silent parts
LEN_BITS = 16
CRC_BITS = 16


# ------------------------------------------------------------ text <-> bytes
def utf8_encode(text):
    """Text -> list of byte values (UTF-8), written by hand."""
    out = []
    for ch in text:
        cp = ord(ch)                                   # Unicode number
        if cp < 0x80:                                  # 1 byte  (English)
            out.append(cp)
        elif cp < 0x800:                               # 2 bytes (Arabic)
            out.append(0xC0 | (cp >> 6))
            out.append(0x80 | (cp & 0x3F))
        elif cp < 0x10000:                             # 3 bytes
            out.append(0xE0 | (cp >> 12))
            out.append(0x80 | ((cp >> 6) & 0x3F))
            out.append(0x80 | (cp & 0x3F))
        else:                                          # 4 bytes (emoji)
            out.append(0xF0 | (cp >> 18))
            out.append(0x80 | ((cp >> 12) & 0x3F))
            out.append(0x80 | ((cp >> 6) & 0x3F))
            out.append(0x80 | (cp & 0x3F))
    return out


def utf8_decode(data):
    """List of byte values -> text. Raises ValueError if not valid UTF-8."""
    chars = []
    i = 0
    while i < len(data):
        b0 = data[i]
        if b0 < 0x80:
            n, cp = 0, b0
        elif (b0 & 0xE0) == 0xC0:
            n, cp = 1, b0 & 0x1F
        elif (b0 & 0xF0) == 0xE0:
            n, cp = 2, b0 & 0x0F
        elif (b0 & 0xF8) == 0xF0:
            n, cp = 3, b0 & 0x07
        else:
            raise ValueError("bad UTF-8")
        for k in range(1, n + 1):
            if i + k >= len(data) or (data[i + k] & 0xC0) != 0x80:
                raise ValueError("bad UTF-8")
            cp = (cp << 6) | (data[i + k] & 0x3F)
        chars.append(chr(cp))
        i += n + 1
    return "".join(chars)


# ------------------------------------------------------------ framing
def crc16_ccitt(data):
    """CRC-16/CCITT-FALSE, bit by bit."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return crc


def int_to_bits(value, n):
    """Integer -> n bits, most significant bit first."""
    return [(value >> (n - 1 - i)) & 1 for i in range(n)]


def bits_to_int(bits):
    v = 0
    for b in bits:
        v = (v << 1) | b
    return v


def build_frame(message):
    payload = utf8_encode(message)
    if len(payload) >= 1 << LEN_BITS:
        raise ValueError("Message too long")
    bits = int_to_bits(len(payload), LEN_BITS)
    for byte in payload:
        bits += int_to_bits(byte, 8)
    bits += int_to_bits(crc16_ccitt(payload), CRC_BITS)
    return bits


def capacity_bytes(n_samples, chip_len=DEFAULT_CHIP_LEN):
    n_bits = (n_samples - SYNC_LEN) // chip_len
    cap = (n_bits - LEN_BITS - CRC_BITS) // 8
    return cap if cap > 0 else 0


def to_mono(channels):
    """Average of all channels."""
    n_ch = len(channels)
    n = len(channels[0])
    mono = [0.0] * n
    for c in range(n_ch):
        ch = channels[c]
        for i in range(n):
            mono[i] += ch[i]
    for i in range(n):
        mono[i] /= n_ch
    return mono


# ------------------------------------------------------------ embed
def embed(channels, message, key, chip_len=DEFAULT_CHIP_LEN,
          strength=DEFAULT_STRENGTH):
    """Hide `message` in the audio. Returns (stego_channels, info)."""
    if not key:
        raise ValueError("The secret key must not be empty")
    n = len(channels[0])
    bits = build_frame(message)
    needed = SYNC_LEN + len(bits) * chip_len
    if needed > n:
        raise ValueError(
            "Audio too short: the message needs %d samples, the file has %d. "
            "Max message here = %d bytes." % (needed, n, capacity_bytes(n, chip_len)))

    host = to_mono(channels)
    sync_pn = pn_sequence(key, SYNC_LEN, salt="sync")
    data_pn = pn_sequence(key, len(bits) * chip_len, salt="data")

    hidden = [0.0] * n                         # the hidden signal

    # sync preamble: amplitude follows the music, block by block
    start = 0
    while start < SYNC_LEN:
        end = start + chip_len
        if end > SYNC_LEN:
            end = SYNC_LEN
        level = rms(host, start, end)
        if level < RMS_FLOOR:
            level = RMS_FLOOR
        alpha = strength * level
        for i in range(start, end):
            hidden[i] = alpha * sync_pn[i]
        start = end

    # data bits
    for k in range(len(bits)):
        s = SYNC_LEN + k * chip_len
        level = rms(host, s, s + chip_len)
        if level < RMS_FLOOR:
            level = RMS_FLOOR
        alpha = strength * level
        symbol = 1.0 if bits[k] == 1 else -1.0      # bit 1 -> +1, bit 0 -> -1
        for j in range(chip_len):
            hidden[s + j] = alpha * symbol * data_pn[k * chip_len + j]

    # add to every channel, keep inside [-1, 1]
    stego = []
    p_signal = 0.0
    p_noise = 0.0
    for ch in channels:
        out = [0.0] * n
        for i in range(n):
            v = my_clip(ch[i] + hidden[i], -1.0, 1.0)
            out[i] = v
            p_signal += ch[i] * ch[i]
            d = v - ch[i]
            p_noise += d * d
        stego.append(out)

    info = {
        "bits": len(bits),
        "samples_used": needed,
        "chip_len": chip_len,
        "strength": strength,
        "embed_snr_db": 10.0 * my_log10(p_signal / (p_noise + 1e-20) + 1e-20),
        "capacity_bytes": capacity_bytes(n, chip_len),
        "frame_bits": bits,
    }
    return stego, info


# ------------------------------------------------------------ extract
def _read_bits(y, pn_w, offset, first_bit, count, chip_len):
    bits = []
    corrs = []
    for k in range(first_bit, first_bit + count):
        lag = offset + SYNC_LEN + k * chip_len
        ref = pn_w[k * chip_len:(k + 1) * chip_len]
        c = correlate_at(y, ref, lag)
        corrs.append(c)
        bits.append(1 if c > 0 else 0)             # sign of correlation = bit
    return bits, corrs


def extract(channels, key, chip_len=DEFAULT_CHIP_LEN, max_search=DEFAULT_SEARCH):
    """Recover the hidden message. Returns a dict:
    ok, message, offset, sync_score, sync_curve, bits, correlations, error"""
    result = {"ok": False, "message": None, "offset": None, "sync_score": 0.0,
              "sync_curve": [], "bits": [], "correlations": [], "error": None}
    y = whiten(to_mono(channels))
    n = len(y)

    # 1) find the start: cross-correlation with the whitened sync code
    sync_w = whiten(pn_sequence(key, SYNC_LEN, salt="sync"))
    r = cross_correlation(y, sync_w, max_search)
    if len(r) == 0:
        result["error"] = "File too short."
        return result
    offset, score = find_peak(r)
    result["offset"] = offset
    result["sync_score"] = score
    result["sync_curve"] = r

    max_bits = (n - offset - SYNC_LEN) // chip_len
    if max_bits < LEN_BITS + CRC_BITS:
        result["error"] = "File too short for any message."
        return result

    # 2) the length field (first 16 bits)
    pn_w = whiten(pn_sequence(key, LEN_BITS * chip_len, salt="data"))
    len_bits, c1 = _read_bits(y, pn_w, offset, 0, LEN_BITS, chip_len)
    length = bits_to_int(len_bits)
    total = LEN_BITS + 8 * length + CRC_BITS
    if total > max_bits:
        result["bits"] = len_bits
        result["correlations"] = c1
        result["error"] = "No valid message found (wrong key or not a stego file)."
        return result

    # 3) payload + CRC (rebuild the PN for the whole frame)
    pn_w = whiten(pn_sequence(key, total * chip_len, salt="data"))
    rest, c2 = _read_bits(y, pn_w, offset, LEN_BITS, 8 * length + CRC_BITS, chip_len)
    bits = len_bits + rest
    result["bits"] = bits
    result["correlations"] = c1 + c2

    payload = []
    for i in range(length):
        payload.append(bits_to_int(rest[8 * i:8 * i + 8]))
    crc_received = bits_to_int(rest[8 * length:])
    if crc_received != crc16_ccitt(payload):
        result["error"] = "CRC check failed (wrong key, wrong chip length or damaged file)."
        return result
    try:
        result["message"] = utf8_decode(payload)
    except ValueError:
        result["error"] = "Decoded bytes are not valid text."
        return result
    result["ok"] = True
    return result


def bit_error_rate(sent, received):
    n = len(sent) if len(sent) < len(received) else len(received)
    longest = len(sent) if len(sent) > len(received) else len(received)
    if longest == 0:
        return 1.0
    errors = longest - n                     # missing bits count as errors
    for i in range(n):
        if sent[i] != received[i]:
            errors += 1
    return errors / longest
