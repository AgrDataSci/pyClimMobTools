"""Tricot rankings: ports of ``getTraitList()`` and ``rankTricot()``."""
from __future__ import annotations

import re
import warnings

import numpy as np
import pandas as pd

from ._r import RFrame, as_character_value, format_value, is_na

__all__ = ["getTraitList", "rankTricot"]


def _row_strings(data, cols):
    """Rows of ``data[cols]`` as text, as ``apply()`` sees them after
    ``as.matrix()``."""
    rf = RFrame.from_pandas(data[cols]) if isinstance(data, pd.DataFrame) else data.select(cols)
    allchar = all(rf[c].type == "character" for c in cols)
    out = []
    for i in range(rf.nrow):
        row = []
        for c in cols:
            col = rf[c]
            v = col.values[i]
            row.append(v if allchar or col.type == "character" else format_value(v, col.type))
        out.append(row)
    return out


def _abc_keep(rows):
    keep = []
    for y in rows:
        abc = all(v in ("A", "B", "C") for v in y)
        nona = all(v is not None for v in y)
        nodup = len(y) == len(set(y))
        keep.append(abc and nona and nodup)
    return np.array(keep, dtype=bool)


def getTraitList(data, pattern, trait_labels=None, **kwargs):
    """Traits assessed in a tricot project, with the rows that hold a
    valid ranking (``getTraitList()`` in R).

    Parameters
    ----------
    data : DataFrame
        The ClimMob data, as :func:`getDataCM` returns it.
    pattern : list of str
        Suffixes of the best and worst answers, for example
        ``["_pos", "_neg"]``. They are regular expressions, as in R.
    trait_labels : list of str, optional
        Clean labels for the traits.

    Returns
    -------
    list of dict
        One dict per trait with ``keep`` (rows whose answers are all A, B
        or C, with no missing value and no repeat), ``string`` (the
        columns), ``trait`` and ``trait_label``.
    """
    names = [str(c) for c in data.columns]
    rx = re.compile(pattern[0] + "$")
    traits = [n for n in names if rx.search(n)]
    traits = [re.sub(pattern[0], "", t) for t in traits]
    if trait_labels is None:
        trait_labels = traits
    out = []
    for i, t in enumerate(traits):
        cols = [t + p for p in pattern]
        missing = [c for c in cols if c not in names]
        if missing:
            raise KeyError("undefined columns selected")
        keep = _abc_keep(_row_strings(data, cols))
        out.append({"keep": keep, "string": cols, "trait": t,
                    "trait_label": trait_labels[i] if i < len(trait_labels) else None})
    return out


def _setorder(x):
    """``.setorder()``: 1 for the best item, 3 for the worst, 2 for the
    rest. Only one of the letters A, B or C counts, as in R."""
    s = [2, 2, 2]
    L = ["A", "B", "C"]
    worst = x[1] if len(x) > 1 else None
    best = x[0] if len(x) > 0 else None
    for k, letter in enumerate(L):
        if isinstance(worst, str) and worst == letter:
            s[k] = 3
    for k, letter in enumerate(L):
        if isinstance(best, str) and best == letter:
            s[k] = 1
    return s


def _cols(data, sel):
    if isinstance(sel, (str, int, np.integer)):
        sel = [sel]
    out = []
    for s in sel:
        out.append(s if isinstance(s, str) else data.columns[int(s) - 1])
    return out


def _additional_rankings(items, R, add):
    from pyplackettluce import as_rankings, rbind

    add = pd.DataFrame(add)
    codes = []
    for c in add.columns:
        col = RFrame.from_pandas(add[[c]])[str(c)]
        vals = [as_character_value(v, col.type) for v in col.values]
        codes.append([1 if v in ("Better", "1") else 2 if v in ("Worse", "2") else None
                      for v in vals])
    codes = list(zip(*codes))
    itemnames = list(dict.fromkeys(["Local"] + list(R.items)))
    paired = []
    for p in range(items.shape[1]):
        worse = [row[p] for row in codes]
        if any(w is None for w in worse):
            raise ValueError("NAs are not allowed in subscripted assignments")
        orders = []
        for k in range(len(items)):
            if worse[k] == 2:
                orders.append(["Local", items[k, p]])
            else:
                orders.append([items[k, p], "Local"])
        paired.append(as_rankings(orders, input="orderings", items=itemnames, verbose=False))
    return rbind(R, *paired)


def rankTricot(data, items, input, group=False, validate_rankings=False,
               additional_rank=None, full_output=False, **kwargs):
    """Plackett-Luce rankings from tricot data (``rankTricot()`` in R).

    Needs pyPlackettLuce. ``gosset::rank_tricot()``, ported in pygosset,
    is the maintained version of this function; this one is kept, as in
    ClimMobTools, for compatibility.

    Parameters
    ----------
    data : DataFrame
    items : list
        Columns (names or 1-based positions) with the items of each
        package, in the order of the codes A, B and C.
    input : list
        Columns with the best and the worst item, coded "A", "B" or "C".
    group : bool
        Return grouped rankings, one group per row of ``data``.
    validate_rankings : bool
        Set rankings with ties, missing values or codes other than A, B
        and C to zero, keeping their place.
    additional_rank : DataFrame, optional
        Comparisons of each item with the local item, "Better" or "Worse"
        (or 1 and 2), one column per item.
    full_output : bool
        Return a dict with the rankings, the grouped rankings and the
        orderings.

    Returns
    -------
    pyplackettluce.Rankings or pyplackettluce.GroupedRankings
    """
    try:
        from pyplackettluce import Rankings, as_rankings
        from pyplackettluce import group as pl_group
    except ImportError as e:  # pragma: no cover
        raise ImportError("rankTricot() needs the package 'pyplackettluce'; please install "
                          "it with pip install 'pyclimmobtools[rankings]'") from e

    data = data.reset_index(drop=True)
    icols = _cols(data, items)
    xcols = _cols(data, input)
    itm = data[icols].copy()
    n = len(data)
    mi = itm.isna().sum(axis=1).to_numpy()
    if np.any(mi > 1):
        raise ValueError("Cannot handle more than 2 NAs per row in 'items', \n"
                         "           more than 2 NAs where found in rows "
                         + ", ".join(str(k + 1) for k in np.flatnonzero(mi > 1)) + "\n")
    rows_items = _row_strings(itm, icols)
    if np.any(mi == 1):
        rows_items = [["pseudoitem" if v is None else v for v in r] for r in rows_items]
    rows_input = _row_strings(data, xcols)
    xtypes = [c.type for c in RFrame.from_pandas(data[xcols]).cols.values()]
    if n and "character" not in xtypes:
        # strsplit() in .setorder() needs text
        raise TypeError("non-character argument")
    keep = _abc_keep(rows_input)
    out = np.flatnonzero(~keep)
    im = np.array(rows_items, dtype=object)
    itemnames = list(dict.fromkeys(im.T.ravel().tolist()))
    pos = {it: k for k, it in enumerate(itemnames)}
    r = np.zeros((n, len(itemnames)))
    for j in range(n):
        s = _setorder(rows_input[j])
        for k in range(im.shape[1]):
            r[j, pos[im[j, k]]] = s[k % 3]
    R = as_rankings(r, items=itemnames, verbose=True)
    if validate_rankings:
        mat = R.matrix.copy()
        mat[~keep] = 0
        R = Rankings(mat, R.items)
    if len(out):
        msg = ("Ties, NA's or letters different than A, B, C, were identified in rows "
               + ", ".join(str(k + 1) for k in out) + "\n")
        if not validate_rankings:
            msg = msg + " Use validate.rankings = TRUE to ignore these entries\n"
        warnings.warn(msg)
    myrank = None
    if full_output:
        myrank = []
        for j in range(n):
            vals = [(itemnames[k], r[j, k]) for k in range(len(itemnames)) if r[j, k] > 0]
            vals.sort(key=lambda kv: kv[1])
            twos = [k for k, v in vals if v == 2]
            names = [", ".join(twos) if (v == 2 and len(twos) > 1) else k for k, v in vals]
            myrank.append(names[:3])
        myrank = pd.DataFrame(myrank, columns=["best", "middle", "worst"])
    if any("pseudoitem" in it for it in itemnames):
        R = R[:, [k for k, it in enumerate(R.items) if "pseudoitem" not in it]]
    if additional_rank is not None:
        R = _additional_rankings(im, R, additional_rank)
    gi = np.tile(np.arange(1, n + 1), len(R) // n)
    G = pl_group(R, gi)
    if full_output:
        R = {"PLranking": R, "PLgrouped": G, "myrank": myrank}
    if group:
        return G
    return R
