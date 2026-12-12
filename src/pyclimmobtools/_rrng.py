"""R's default random number generator, for draws that must match R.

R (since 3.6.0) uses the Mersenne Twister seeded by ``set.seed()``, with
inversion for normals and rejection sampling for ``sample()``. This module
reproduces ``set.seed()``, ``runif()`` and ``sample()`` exactly, so that
functions of gosset that fix a seed (such as ``pseudo_rank()``) or take one
(such as the folds of ``crossvalidation()``) draw the same values as in R.

The algorithms follow src/main/RNG.c and src/main/random.c of R.
"""
from __future__ import annotations

import math

import numpy as np

__all__ = ["RRNG"]

_N, _M = 624, 397
_MATRIX_A, _UPPER, _LOWER = 0x9908B0DF, 0x80000000, 0x7FFFFFFF
_I2_32M1 = 2.328306437080797e-10  # 1 / (2^32 - 1)


class RRNG:
    """Mersenne Twister as R seeds and uses it.

    >>> rng = RRNG(42)
    >>> rng.sample(10, 3)  # sample(10, 3) after set.seed(42) in R
    [1, 5, 10]
    """

    def __init__(self, seed):
        self.set_seed(seed)

    def set_seed(self, seed):
        """``set.seed(seed)`` with the default kinds."""
        s = int(seed) & 0xFFFFFFFF
        for _ in range(50):  # initial scrambling
            s = (69069 * s + 1) & 0xFFFFFFFF
        state = []
        for _ in range(_N + 1):
            s = (69069 * s + 1) & 0xFFFFFFFF
            state.append(s)
        # the first value is the position mti, reset to N by FixupSeeds
        self.mt = state[1:]
        self.mti = _N

    def _genrand(self):
        mt = self.mt
        if self.mti >= _N:
            for kk in range(_N):
                y = (mt[kk] & _UPPER) | (mt[(kk + 1) % _N] & _LOWER)
                mt[kk] = mt[(kk + _M) % _N] ^ (y >> 1) ^ (_MATRIX_A if y & 1 else 0)
            self.mti = 0
        y = mt[self.mti]
        self.mti += 1
        y ^= y >> 11
        y ^= (y << 7) & 0x9D2C5680
        y ^= (y << 15) & 0xEFC60000
        y ^= y >> 18
        return y * 2.3283064365386963e-10  # in [0, 1)

    def unif_rand(self):
        """One draw of ``runif(1)``, kept inside (0, 1) as R's fixup does."""
        v = self._genrand()
        if v <= 0.0:
            return 0.5 * _I2_32M1
        if 1.0 - v <= 0.0:
            return 1.0 - 0.5 * _I2_32M1
        return v

    def runif(self, n):
        return np.array([self.unif_rand() for _ in range(int(n))])

    def _rbits(self, bits):
        v = 0
        for _ in range(0, bits + 1, 16):
            v1 = int(math.floor(self.unif_rand() * 65536))
            v = 65536 * v + v1
        return v & ((1 << bits) - 1)

    def unif_index(self, dn):
        """``R_unif_index``: a uniform integer in 0, ..., dn - 1 by
        rejection sampling."""
        if dn <= 0:
            return 0
        bits = int(math.ceil(math.log2(dn)))
        while True:
            dv = self._rbits(bits)
            if dn > dv:
                return dv

    def sample_int(self, n, size=None, replace=False):
        """``sample.int(n, size, replace)``: 1-based integers."""
        n = int(n)
        size = n if size is None else int(size)
        if replace or size < 2:
            return [self.unif_index(n) + 1 for _ in range(size)]
        if size > n:
            raise ValueError("cannot take a sample larger than the population when "
                             "'replace = FALSE'")
        x = list(range(n))
        out = []
        for _ in range(size):
            j = self.unif_index(n)
            out.append(x[j] + 1)
            n -= 1
            x[j] = x[n]
        return out

    def sample(self, x, size=None, replace=False):
        """``sample(x, size, replace)``. An integer ``x`` samples from 1:x,
        as in R; otherwise the elements of ``x``."""
        if isinstance(x, (int, np.integer)) and x >= 1:
            return self.sample_int(x, size, replace)
        x = list(x)
        idx = self.sample_int(len(x), size, replace)
        return [x[i - 1] for i in idx]
