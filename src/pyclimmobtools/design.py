"""Port of ``randomize()`` and ``randomise()``."""
from __future__ import annotations

import math
import secrets
import warnings
from itertools import combinations, permutations

import numpy as np
import pandas as pd

from ._r import LETTERS
from ._rrng import RRNG

__all__ = ["randomize", "randomise"]


def _smart_round(x):
    """Round to integers keeping the sum (``.smart.round()``)."""
    x = np.where(np.isnan(x), 0.0, np.asarray(x, dtype=float))
    y = np.floor(x)
    extra = int(round(x.sum()) - y.sum())
    if extra > 0:
        idx = np.argsort(x - y, kind="stable")[-extra:]
        y[idx] += 1
    return y


def randomize(npackages, itemnames, ncomp=3, availability=None, props=None, ridge=1e-3,
              polish=False, schedule=True, seed=None, **kwargs):
    """A sequentially balanced incomplete block design for tricot trials
    (``randomize()`` in R, by Jacob van Etten).

    Every prefix of the design stays close to balanced, so the design is
    still good when only the first packages are distributed or returned.
    At each step the function keeps the blocks whose items all have quota
    left, prefers blocks with the most items behind their replication
    schedule, breaks ties by the exact A-optimality gain, and then at
    random. Item order within blocks is then balanced across positions.

    Parameters
    ----------
    npackages : int
        Number of packages (incomplete blocks).
    itemnames : list of str
        Unique names of the items.
    ncomp : int
        Items per package.
    availability : list of int, optional
        Maximum number of plots of each item.
    props : list of float, optional
        Desired proportion of each item.
    ridge : float
        Ridge added to the Laplacian while the design is disconnected.
    polish : bool
        Run a final local search on the position balance of the whole
        design. It can reduce the balance of prefixes.
    schedule : bool
        Use the replication schedule as the first key; ``False`` selects
        on A-optimality alone.
    seed : int, optional
        With a seed the draws are those of R after ``set.seed(seed)``, so
        the design equals the R design for the same seed.
    **kwargs
        Arguments of the earlier algorithm, such as ``comp``, are accepted
        and ignored with a warning.

    Returns
    -------
    DataFrame
        One row per package, with the columns item_A, item_B, ...
    """
    if kwargs:
        warnings.warn("arguments ignored by randomize(): " + ", ".join(kwargs))
    itemnames = list(itemnames)
    n = len(itemnames)
    k = int(ncomp)
    N = int(npackages)
    if len(set(itemnames)) != n:
        raise ValueError("itemnames must be unique")
    if k < 2:
        raise ValueError("ncomp must be at least 2")
    if n < k:
        raise ValueError("number of items must be at least ncomp")
    if N < 1:
        raise ValueError("npackages must be at least 1")
    props = np.ones(n) if props is None else np.asarray(props, dtype=float)
    if len(props) != n:
        raise ValueError("length of props must equal number of items")
    if np.any(props < 0) or props.sum() <= 0:
        raise ValueError("props must be non-negative with a positive sum")
    props = props / props.sum()
    availability = np.full(n, float(N)) if availability is None else np.asarray(
        availability, dtype=float)
    if len(availability) != n:
        raise ValueError("length of availability must equal number of items")
    availability = np.minimum(availability, N)
    if availability.sum() < N * k:
        raise ValueError("availability is smaller than npackages * ncomp")

    rng = RRNG(seed if seed is not None else secrets.randbits(31))

    # quotas: proportional targets capped by availability (water-filling)
    alloc = np.zeros(n)
    left = N * k
    while True:
        free = (alloc < availability) & (props > 0)
        if not free.any():
            free = alloc < availability
        w = props * free
        if w.sum() == 0:
            w = free.astype(float)
        tgt = _smart_round(left * w / w.sum())
        add = np.minimum(tgt, availability - alloc)
        if add.sum() == 0:
            cand = np.flatnonzero(free)
            add[cand[np.argmax((availability - alloc)[free])]] = 1
        alloc = alloc + add
        left = N * k - alloc.sum()
        if left <= 0:
            break

    # greedy block selection
    V = np.array(list(combinations(range(n), k)), dtype=int)
    S = k * np.eye(k) - 1.0
    used = np.zeros(n)
    L = np.zeros((n, n))
    blocks = np.zeros((N, k), dtype=int)
    relaxed = False
    Ik = np.eye(k)
    for i in range(1, N + 1):
        remaining = alloc - used
        has_quota = remaining[V] > 0
        ok = has_quota.sum(axis=1) == k
        forced = remaining >= N - i + 1
        if forced.any():
            ok = ok & (forced[V].sum(axis=1) == min(int(forced.sum()), k))
        if not ok.any():
            relaxed = True
            nq = has_quota.sum(axis=1)
            ok = nq == nq.max()
        if schedule:
            behind = used / np.maximum(alloc, 1) < (i - 1) / N
            s = behind[V].sum(axis=1).astype(float)
        else:
            s = np.zeros(len(V))
        s[~ok] = -np.inf
        cand = np.flatnonzero(s == s.max())
        if len(cand) > 1:
            A = L + 1.0 / n + ridge * np.eye(n)
            M = np.linalg.inv(A)
            M = (M + M.T) / 2.0
            M2 = M @ M
            gain = np.empty(len(cand))
            for t, cc in enumerate(cand):
                e = V[cc]
                gain[t] = np.trace(np.linalg.solve(Ik + S @ M[np.ix_(e, e)],
                                                   S @ M2[np.ix_(e, e)]))
            gmax = gain.max()
            cand = cand[gain >= gmax - 1e-9 * abs(gmax)]
        sel = cand[rng.unif_index(len(cand))]
        e = V[sel]
        blocks[i - 1] = e
        used[e] += 1
        L[np.ix_(e, e)] += S

    if relaxed:
        warnings.warn("availability could not be met exactly for all packages; "
                      "some items exceed their quota")

    # column (position) balance: sequential greedy, random ties
    perms = np.array(list(permutations(range(k))), dtype=int)
    pos = np.zeros((n, k))
    cols = np.arange(k)

    def f(x):
        return x * np.log(np.maximum(x, 1))

    for i in range(N):
        P = blocks[i][perms]
        cur = pos[P, cols]
        cost = (f(cur + 1) - f(cur)).sum(axis=1)
        w = np.flatnonzero(cost <= cost.min() + 1e-12)
        b = P[w[rng.unif_index(len(w))]]
        blocks[i] = b
        pos[b, cols] += 1

    if polish:
        r = pos.sum(axis=1)
        while True:
            changed = False
            for i in range(N):
                b = blocks[i].copy()
                pos[b, cols] -= 1
                P = b[perms]
                cur = pos[P, cols]
                tr = r[P] / k
                cost = ((cur + 1 - tr) ** 2 - (cur - tr) ** 2).sum(axis=1)
                curi = int(np.flatnonzero((P == b).all(axis=1))[0])
                if cost[curi] > cost.min() + 1e-12:
                    nb = P[int(np.argmin(cost))]
                else:
                    nb = b
                if not np.array_equal(nb, b):
                    changed = True
                blocks[i] = nb
                pos[nb, cols] += 1
            if not changed:
                break

    names = np.array(itemnames, dtype=object)
    out = pd.DataFrame({f"item_{LETTERS[c]}": pd.Series(names[blocks[:, c]], dtype=object)
                        for c in range(k)})
    out.index = pd.RangeIndex(1, N + 1)
    return out


def randomise(*args, **kwargs):
    """Alias of :func:`randomize`."""
    return randomize(*args, **kwargs)
