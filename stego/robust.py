"""
Final version: robust spread-spectrum embedding (Improved Spread Spectrum).
Builds on Milestone 1 (prng.py, dsp.py, core.py): it reuses the PN generator,
the correlation functions, UTF-8, CRC-16 and the bit helpers from there.
Pure Python: every function here is written by the team.

EMBED
  1. text -> UTF-8 bytes -> [payload | CRC-16]
     header  = 16-bit length -> Hamming(7,4) -> repeated 3 times
     body    = payload + CRC -> Hamming(7,4) -> interleaved
  2. each coded bit b (+1/-1) is spread over CHIP_LEN samples with the key's
     PN code u[n]. Every chip is held for CHIP_HOLD samples, which keeps most
     of the hidden energy below ~7 kHz (survives the 15 kHz low-pass and MP3).
  3. Improved Spread Spectrum (ISS): the encoder knows the song, so it also
     removes the part of the song that looks like u (its projection p, measured
     after the same pre-filter the decoder uses):
            stego[n] = music[n] + (alpha * b - p) * u[n]
     The decoder then sees almost no interference from the music, so alpha
     can be very small (SNR > 35 dB) and the bits still come out clean.
  4. a sync preamble (another PN code from the key) is placed first.

Error correction (Hamming(7,4), interleaver, repetition) is in this file too.

EXTRACT (blind: needs only the stego audio, the key and these parameters)
  1. average the channels and pre-filter: y[n] = x[n] - x[n-2]
  2. cross-correlate with the sync code -> best candidate start positions
  3. for each candidate: correlate every bit block with its PN chips,
     bit = sign; majority-vote the header, Hamming-decode, check the CRC.
     The first candidate whose CRC is correct gives the message.
"""
from .prng import pn_sequence
from .dsp import correlate_at, cross_correlation, prefilter, find_peaks
from .mathx import my_clip, my_log10, my_sqrt
from .core import (utf8_encode, utf8_decode, crc16_ccitt, int_to_bits,
                   bits_to_int, to_mono, bit_error_rate)

# ================================================================ error correction
# Hamming(7,4): every 4 data bits get 3 parity bits; one wrong bit per 7-bit
# codeword can be found and fixed.
# Interleaver: the 7 bits of a codeword are sent far apart, so a short noisy
# part of the song damages at most one bit per codeword.
# Repetition x3 + majority vote: used for the small header (length field).

def hamming74_encode(bits):
    """List of bits (length multiple of 4) -> codewords of 7 bits.
    Codeword layout: p1 p2 d1 p3 d2 d3 d4 (classic Hamming positions 1..7)."""
    out = []
    for i in range(0, len(bits), 4):
        d1, d2, d3, d4 = bits[i], bits[i + 1], bits[i + 2], bits[i + 3]
        p1 = d1 ^ d2 ^ d4          # checks positions 1,3,5,7
        p2 = d1 ^ d3 ^ d4          # checks positions 2,3,6,7
        p3 = d2 ^ d3 ^ d4          # checks positions 4,5,6,7
        out.extend([p1, p2, d1, p3, d2, d3, d4])
    return out


def hamming74_decode(code):
    """Codewords -> data bits, fixing one wrong bit per codeword.
    Returns (data_bits, number_of_corrected_bits)."""
    out = []
    fixed = 0
    for i in range(0, len(code) - 6, 7):
        c = code[i:i + 7]
        s1 = c[0] ^ c[2] ^ c[4] ^ c[6]
        s2 = c[1] ^ c[2] ^ c[5] ^ c[6]
        s3 = c[3] ^ c[4] ^ c[5] ^ c[6]
        position = s1 + 2 * s2 + 4 * s3     # 0 = no error, else 1..7
        if position != 0:
            c[position - 1] ^= 1            # flip the wrong bit
            fixed += 1
        out.extend([c[2], c[4], c[5], c[6]])
    return out, fixed


def interleave(code, width=7):
    """Send bit j of every codeword together: c0[0] c1[0] ... c0[1] c1[1] ..."""
    n_words = len(code) // width
    out = []
    for j in range(width):
        for w in range(n_words):
            out.append(code[w * width + j])
    return out


def deinterleave(bits, width=7):
    n_words = len(bits) // width
    out = [0] * (n_words * width)
    k = 0
    for j in range(width):
        for w in range(n_words):
            out[w * width + j] = bits[k]
            k += 1
    return out


def repeat3(bits):
    out = []
    for _ in range(3):
        out.extend(bits)
    return out


def majority3(bits):
    """Inverse of repeat3: majority vote of the 3 copies."""
    n = len(bits) // 3
    out = []
    for i in range(n):
        votes = bits[i] + bits[n + i] + bits[2 * n + i]
        out.append(1 if votes >= 2 else 0)
    return out


# ================================================================ parameters
CHIP_LEN = 2048         # samples per coded bit
CHIP_HOLD = 3           # every PN chip lasts 3 samples
SYNC_LEN = 16384        # samples used by the sync preamble
COARSE_LEN = 8192       # part of the sync code used for the fast search
SYNC_BOOST = 3.0        # sync preamble is 3x louder than data (only 0.37 s)
DEFAULT_SNR = 37.0      # target hidden-signal level, dB below the music
DEFAULT_SEARCH = 2400   # how many start positions the sync search tries
N_CANDIDATES = 6        # how many sync peaks are checked with the CRC
MIN_AMP = 1.5e-4        # smallest hidden amplitude (so silence still works)
MAX_BYTES = 128         # maximum payload (project requirement)
LEN_BITS = 16
HEADER_BITS = 3 * 7 * LEN_BITS // 4      # 16 bits -> 28 coded -> x3 = 84


def pn_chips(key, length, salt, hold):
    """PN code from prng.py where every chip is repeated `hold` times:
       +1 +1 +1 -1 -1 -1 +1 +1 +1 ...  (hold = 3)
    Holding the chips moves most of the code's energy to lower frequencies,
    so it survives low-pass filtering and MP3 compression better."""
    chips = pn_sequence(key, (length + hold - 1) // hold, salt)
    out = []
    for c in chips:
        for _ in range(hold):
            out.append(c)
    return out[:length]


def body_coded_len(n_bytes):
    """Coded bits for payload + CRC: (8n + 16) bits -> x 7/4."""
    return (8 * n_bytes + 16) // 4 * 7


def build_frame(message):
    """Returns (coded_bits_to_send, payload_bits)."""
    payload = utf8_encode(message)
    if len(payload) > MAX_BYTES:
        raise ValueError("Message is %d bytes; the maximum is %d bytes."
                         % (len(payload), MAX_BYTES))
    payload_bits = []
    for byte in payload:
        payload_bits += int_to_bits(byte, 8)
    body = payload_bits + int_to_bits(crc16_ccitt(payload), 16)
    header = repeat3(hamming74_encode(int_to_bits(len(payload), LEN_BITS)))
    coded = header + interleave(hamming74_encode(body))
    return coded, payload_bits


def samples_needed(n_bytes, chip_len=CHIP_LEN):
    return SYNC_LEN + (HEADER_BITS + body_coded_len(n_bytes)) * chip_len


def capacity_bytes(n_samples, chip_len=CHIP_LEN):
    """Largest message (bytes) that fits in n_samples."""
    n = 0
    while n < MAX_BYTES and samples_needed(n + 1, chip_len) <= n_samples:
        n += 1
    return n


def snr_db(original, modified):
    """SNR = 10 log10( sum original^2 / sum (modified - original)^2 ), all channels."""
    p_signal = 0.0
    p_noise = 0.0
    for c in range(len(original)):
        a = original[c]
        b = modified[c]
        for i in range(len(a)):
            p_signal += a[i] * a[i]
            d = b[i] - a[i]
            p_noise += d * d
    if p_noise == 0.0:
        return 999.0
    return 10.0 * my_log10(p_signal / p_noise)


# ------------------------------------------------------------ embed
def embed(channels, message, key, chip_len=CHIP_LEN, target_snr=DEFAULT_SNR):
    """Hide `message` in the audio. Returns (stego_channels, info)."""
    if not key:
        raise ValueError("The secret key must not be empty")
    n = len(channels[0])
    coded, payload_bits = build_frame(message)
    n_bytes = len(payload_bits) // 8
    needed = samples_needed(n_bytes, chip_len)
    if needed > n:
        raise ValueError(
            "Audio too short: this message needs %.1f s, the file has %.1f s. "
            "Max message for this file = %d bytes."
            % (needed / 44100.0, n / 44100.0, capacity_bytes(n, chip_len)))

    host = to_mono(channels)
    host_f = prefilter(host)
    sync_u = pn_chips(key, SYNC_LEN, "sync", CHIP_HOLD)
    data_u = pn_chips(key, len(coded) * chip_len, "data", CHIP_HOLD)
    sync_f = prefilter(sync_u)          # the codes as the decoder will see them
    data_f = prefilter(data_u)
    gain = 10.0 ** (-target_snr / 20.0)          # amplitude ratio for the SNR
    hidden = [0.0] * n

    def put_block(start, u, u_f, u_offset, length, symbol, boost=1.0):
        """ISS for one block: hidden = (alpha*b - p) * u"""
        # loudness of the music here -> alpha
        energy = 0.0
        for i in range(start, start + length):
            energy += host[i] * host[i]
        alpha = my_sqrt(energy / length) * gain
        if alpha < MIN_AMP:
            alpha = MIN_AMP
        alpha *= boost
        # projection p of the (pre-filtered) music on the (pre-filtered) code
        dot = 0.0
        norm = 0.0
        for j in range(length):
            f = u_f[u_offset + j]
            dot += host_f[start + j] * f
            norm += f * f
        p = dot / norm
        amp = alpha * symbol - p
        for j in range(length):
            hidden[start + j] = amp * u[u_offset + j]

    for s in range(0, SYNC_LEN, chip_len):            # sync preamble, b = +1
        put_block(s, sync_u, sync_f, s, chip_len, 1.0, SYNC_BOOST)
    for k in range(len(coded)):                       # coded data bits
        put_block(SYNC_LEN + k * chip_len, data_u, data_f, k * chip_len, chip_len,
                  1.0 if coded[k] == 1 else -1.0)

    stego = []
    for ch in channels:
        out = [0.0] * n
        for i in range(n):
            out[i] = my_clip(ch[i] + hidden[i], -1.0, 1.0)
        stego.append(out)

    info = {
        "payload_bytes": n_bytes,
        "payload_bits": payload_bits,
        "coded_bits": coded,
        "samples_used": needed,
        "chip_len": chip_len,
        "target_snr": target_snr,
        "snr_db": snr_db(channels, stego),
        "capacity_bytes": capacity_bytes(n, chip_len),
    }
    return stego, info


# ------------------------------------------------------------ extract
def _read_bits(y, u_w, offset, first, count, chip_len):
    bits = []
    for k in range(first, first + count):
        lag = offset + SYNC_LEN + k * chip_len
        c = correlate_at(y, u_w[k * chip_len:(k + 1) * chip_len], lag)
        bits.append(1 if c > 0 else 0)          # sign of correlation = bit
    return bits


def _try_offset(y, key, offset, chip_len, n):
    """Decode assuming the message starts at `offset`."""
    res = {"offset": offset, "ok": False, "message": None, "raw_bits": [],
           "payload_bits": [], "corrected": 0, "error": None}
    max_coded = (n - offset - SYNC_LEN) // chip_len
    if max_coded < HEADER_BITS:
        res["error"] = "File too short."
        return res
    u_w = prefilter(pn_chips(key, HEADER_BITS * chip_len, "data", CHIP_HOLD))
    head = _read_bits(y, u_w, offset, 0, HEADER_BITS, chip_len)
    length_bits, fixed_h = hamming74_decode(majority3(head))
    length = bits_to_int(length_bits)
    res["raw_bits"] = head
    if length > MAX_BYTES or HEADER_BITS + body_coded_len(length) > max_coded:
        res["error"] = "No valid message found (wrong key or not a stego file)."
        return res

    total = HEADER_BITS + body_coded_len(length)
    u_w = prefilter(pn_chips(key, total * chip_len, "data", CHIP_HOLD))
    body = _read_bits(y, u_w, offset, HEADER_BITS, total - HEADER_BITS, chip_len)
    res["raw_bits"] = head + body
    decoded, fixed_b = hamming74_decode(deinterleave(body))
    res["corrected"] = fixed_h + fixed_b
    payload_bits = decoded[:8 * length]
    res["payload_bits"] = payload_bits
    payload = [bits_to_int(payload_bits[8 * i:8 * i + 8]) for i in range(length)]
    if bits_to_int(decoded[8 * length:8 * length + 16]) != crc16_ccitt(payload):
        res["error"] = "CRC check failed (wrong key or too much damage)."
        return res
    try:
        res["message"] = utf8_decode(payload)
    except ValueError:
        res["error"] = "Decoded bytes are not valid text."
        return res
    res["ok"] = True
    return res


def extract(channels, key, chip_len=CHIP_LEN, max_search=DEFAULT_SEARCH):
    """Blind extraction. Returns a dict with ok, message, offset,
    sync_curve, raw_bits, payload_bits, corrected, error."""
    y = prefilter(to_mono(channels))
    n = len(y)
    sync_w = prefilter(pn_chips(key, SYNC_LEN, "sync", CHIP_HOLD))

    # 1) fast search with the first part of the sync code
    r = cross_correlation(y, sync_w[:COARSE_LEN], max_search)
    if len(r) == 0:
        return {"ok": False, "message": None, "offset": None, "sync_curve": [],
                "raw_bits": [], "payload_bits": [], "corrected": 0,
                "error": "File too short."}
    candidates = find_peaks(r, N_CANDIDATES)
    # 2) rank the candidates with the full sync code
    scored = []                      # (score, offset), kept largest first
    for c in candidates:
        item = (correlate_at(y, sync_w, c), c)
        scored.append(item)                  # insertion sort, by hand
        i = len(scored) - 1
        while i > 0 and scored[i - 1][0] < item[0]:
            scored[i] = scored[i - 1]
            i -= 1
        scored[i] = item

    # 3) decode each candidate until the CRC is correct
    first = None
    for _, offset in scored:
        res = _try_offset(y, key, offset, chip_len, n)
        if first is None:
            first = res
        if res["ok"]:
            res["sync_curve"] = r
            return res
    first["sync_curve"] = r
    return first
