"""
Pseudo-random sequence generator seeded by the secret key  (CORE BLOCK 1)

    secret key --FNV-1a hash--> seed --xorshift32--> bits --> chips +1 / -1

Pure Python: no random, numpy.random or hashlib.
The same key always gives the same sequence, so the receiver can rebuild
the exact spreading code that the sender used.
"""

MASK32 = 0xFFFFFFFF          # keeps numbers inside 32 bits


def key_to_seed(key, salt=""):
    """FNV-1a 32-bit hash of (salt | key). Different salts give different
    sequences from the same key (one for sync, one for data)."""
    text = salt + "|" + key
    h = 0x811C9DC5                          # FNV offset basis
    for ch in text:
        code = ord(ch)
        # hash every byte of the character (works for Arabic too)
        while True:
            h ^= code & 0xFF
            h = (h * 0x01000193) & MASK32   # FNV prime
            code >>= 8
            if code == 0:
                break
    if h == 0:                              # xorshift must not start at 0
        h = 0x9E3779B9
    return h


class XorShift32:
    """Marsaglia xorshift32 generator, period 2^32 - 1."""

    def __init__(self, seed):
        self.state = (seed & MASK32) or 0x9E3779B9

    def next_u32(self):
        x = self.state
        x ^= (x << 13) & MASK32
        x ^= x >> 17
        x ^= (x << 5) & MASK32
        self.state = x
        return x


def pn_sequence(key, length, salt="data"):
    """Return a list of `length` chips, each +1.0 or -1.0.
    Every 32-bit number from the generator gives 32 chips (one per bit)."""
    gen = XorShift32(key_to_seed(key, salt))
    chips = []
    word = 0
    bits_left = 0
    for _ in range(length):
        if bits_left == 0:              # need a new 32-bit number
            word = gen.next_u32()
            bits_left = 32
        bit = word & 1                  # take the lowest bit
        word >>= 1
        bits_left -= 1
        chips.append(1.0 if bit == 1 else -1.0)   # 1 -> +1, 0 -> -1
    return chips
