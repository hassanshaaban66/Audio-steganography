"""
Error correction  (written from scratch)

* Hamming(7,4): every 4 data bits get 3 parity bits. Any single wrong bit
  in a 7-bit codeword can be found and fixed.
* Block interleaver: the 7 bits of a codeword are sent far apart, so a short
  noisy part of the song damages at most one bit per codeword.
* Repetition x3 with majority vote: used for the small header (length field).
"""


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
