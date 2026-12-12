"""Small pieces of R semantics that ClimMobTools relies on.

ClimMobTools works on the data frames that ``jsonlite::fromJSON()`` builds
from the ClimMob API, and several of its results depend on how R stores and
prints values: integer and double columns, missing values, ``format()`` in
``as.matrix()`` and ``as.character()`` in ``gsub()``. This module keeps a
light column store, :class:`RFrame`, with one R type per column, so the port
reproduces those results instead of approximating them with pandas
coercions. Results are turned into pandas data frames at the end.
"""
from __future__ import annotations

import math
import re
import sys
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

LETTERS = [chr(c) for c in range(ord("A"), ord("Z") + 1)]
_TYPES = ("logical", "integer", "numeric", "character")
_INT_MAX = 2147483647


def message(*text):
    """R's ``message()``: a note on stderr, not a warning."""
    print("".join(str(t) for t in text), file=sys.stderr)


def is_na(v):
    if v is None or v is pd.NA:
        return True
    if isinstance(v, float) and math.isnan(v):
        return True
    return False


# ---------------------------------------------------------------------------
# number to text, as R does
# ---------------------------------------------------------------------------
def _sci_parts(x, digits):
    """Significant digits needed and the decimal exponent of ``x``."""
    s = f"{abs(x):.{digits - 1}e}"
    mant, exp = s.split("e")
    kpower = int(exp)
    sig = mant.replace(".", "").rstrip("0")
    nsig = max(1, len(sig))
    return nsig, kpower


def format_real(x, digits=7):
    """``format()`` of one double, as R prints it with ``digits``.

    Chooses fixed or scientific notation by width, as R's ``formatReal()``
    does with ``scipen = 0``.
    """
    if is_na(x):
        return None
    if math.isinf(x):
        return "Inf" if x > 0 else "-Inf"
    if x == 0:
        return "0"
    nsig, kpower = _sci_parts(x, digits)
    neg = 1 if x < 0 else 0
    left = kpower + 1 if kpower >= 0 else 1
    rgt = max(0, nsig - kpower - 1)
    w_fixed = neg + left + (rgt + 1 if rgt > 0 else 0)
    w_sci = neg + 1 + (nsig if nsig > 1 else 0) + 4 + (1 if abs(kpower) >= 100 else 0)
    if w_fixed <= w_sci:
        return f"{x:.{rgt}f}"
    return f"{x:.{nsig - 1}e}"


def as_character_value(v, rtype):
    """``as.character()`` of one value of an R vector of type ``rtype``."""
    if is_na(v):
        return None
    if rtype == "character":
        return v
    if rtype == "logical":
        return "TRUE" if v else "FALSE"
    if rtype == "integer":
        return str(int(v))
    return format_real(float(v), 15)


def format_value(v, rtype):
    """``format()`` of one value, as ``as.matrix()`` applies it to the
    columns of a data frame that are not character."""
    if is_na(v):
        return None
    if rtype == "numeric":
        return format_real(float(v), 7)
    return as_character_value(v, rtype)


def as_numeric_value(v):
    """``as.numeric()`` of one value; text that is not a number gives NA."""
    if is_na(v):
        return None
    if isinstance(v, bool):
        return float(v)
    if isinstance(v, (int, float, np.integer, np.floating)):
        return float(v)
    s = str(v).strip()
    if s == "" or "_" in s:
        return None
    if s in ("NA",):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def as_integer_value(v):
    """``as.integer()`` of one value: truncates numbers, parses text."""
    if is_na(v):
        return None
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, (int, np.integer)):
        return int(v)
    f = as_numeric_value(v)
    if f is None or math.isinf(f) or math.isnan(f) or abs(f) > _INT_MAX:
        return None
    return int(math.trunc(f))


def strsplit(s, sep):
    """``strsplit(s, sep)[[1]]`` for a fixed separator; R drops one
    trailing empty string."""
    if s is None:
        return [None]
    parts = s.split(sep)
    if len(parts) > 1 and parts[-1] == "":
        parts.pop()
    return parts


def strsplit_regex(s, pattern):
    if s is None:
        return [None]
    if s == "":
        return [""]
    parts = re.split(pattern, s)
    if len(parts) > 1 and parts[-1] == "":
        parts.pop()
    return parts


def gsub(pattern, repl, x, ignore_case=False):
    """``gsub()`` on a list of strings, with a literal replacement."""
    flags = re.I if ignore_case else 0
    rx = re.compile(pattern, flags)
    return [None if v is None else rx.sub(lambda m: repl, v) for v in x]


def gsub1(pattern, repl, s):
    return re.sub(pattern, lambda m: repl, s)


def grepl(pattern, x, ignore_case=False):
    flags = re.I if ignore_case else 0
    rx = re.compile(pattern, flags)
    return [v is not None and rx.search(v) is not None for v in x]


_TITLE = re.compile(r"(^|[ \t\n\r\f\v])([A-Za-z])")


def title_case(x):
    """``.title_case()``: upper-case the first ASCII letter of each word,
    as R's perl regex does."""
    if x is None:
        return None
    return _TITLE.sub(lambda m: m.group(1) + m.group(2).upper(), x)


# ---------------------------------------------------------------------------
# a column store with R types
# ---------------------------------------------------------------------------
@dataclass
class RCol:
    type: str
    values: list

    def __post_init__(self):
        if self.type not in _TYPES:
            raise ValueError(f"unknown R type {self.type}")

    def __len__(self):
        return len(self.values)

    def all_na(self):
        return all(is_na(v) for v in self.values)

    def as_character(self):
        return RCol("character", [as_character_value(v, self.type) for v in self.values])

    def take(self, idx):
        return RCol(self.type, [None if i is None else self.values[i] for i in idx])

    def to_pandas(self, name=None):
        if self.type == "character":
            return pd.Series(list(self.values), dtype=object, name=name)
        if self.type == "integer":
            return pd.Series(pd.array([None if is_na(v) else int(v) for v in self.values],
                                      dtype="Int64"), name=name)
        if self.type == "numeric":
            return pd.Series([np.nan if is_na(v) else float(v) for v in self.values],
                             dtype="float64", name=name)
        return pd.Series(pd.array([None if is_na(v) else bool(v) for v in self.values],
                                  dtype="boolean"), name=name)


def simplify(values):
    """Type of a column as ``jsonlite::fromJSON()`` simplifies it.

    All missing gives logical; logicals stay logical; whole numbers within
    the integer range give integer; other numbers give double; anything
    with text gives character, with numbers written as ``as.character()``
    writes them.
    """
    present = [v for v in values if v is not None]
    if not present:
        return RCol("logical", [None] * len(values))
    if all(isinstance(v, bool) for v in present):
        return RCol("logical", list(values))
    if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in present):
        if all(isinstance(v, int) and abs(v) <= _INT_MAX for v in present):
            return RCol("integer", list(values))
        return RCol("numeric", [None if v is None else float(v) for v in values])
    if all(isinstance(v, (str, int, float, bool)) for v in present):
        out = []
        for v in values:
            if v is None:
                out.append(None)
            elif isinstance(v, str):
                out.append(v)
            elif isinstance(v, bool):
                out.append("TRUE" if v else "FALSE")
            elif isinstance(v, int):
                out.append(str(v))
            else:
                out.append(format_real(v, 15))
        return RCol("character", out)
    # nested values stay as they are
    return RCol("character", list(values))


def combine(cols):
    """``c()`` or ``unlist()`` of several vectors: the highest type wins,
    and lower types are converted as R converts them."""
    rank = {t: k for k, t in enumerate(_TYPES)}
    top = max((c.type for c in cols), key=lambda t: rank[t]) if cols else "logical"
    out = []
    for c in cols:
        if c.type == top:
            out.extend(c.values)
        elif top == "character":
            out.extend(as_character_value(v, c.type) for v in c.values)
        elif top == "numeric":
            out.extend(None if is_na(v) else float(v) for v in c.values)
        elif top == "integer":
            out.extend(None if is_na(v) else int(v) for v in c.values)
        else:
            out.extend(c.values)
    return RCol(top, out)


@dataclass
class RFrame:
    """An ordered set of named columns of the same length."""
    cols: dict = field(default_factory=dict)

    @classmethod
    def from_records(cls, records):
        """A data frame from JSON records, as ``jsonlite::fromJSON()``
        builds it: columns in order of first appearance."""
        names = {}
        for r in records:
            for k in r:
                if k not in names:
                    names[k] = None
        cols = {k: simplify([r.get(k) for r in records]) for k in names}
        return cls(cols)

    @property
    def names(self):
        return list(self.cols)

    @property
    def nrow(self):
        for c in self.cols.values():
            return len(c)
        return 0

    def __contains__(self, name):
        return name in self.cols

    def __getitem__(self, name):
        return self.cols[name]

    def __setitem__(self, name, col):
        self.cols[name] = col

    def select(self, names):
        missing = [n for n in names if n not in self.cols]
        if missing:
            raise KeyError("undefined columns selected")
        return RFrame({n: self.cols[n] for n in names})

    def drop(self, names):
        names = set(names)
        return RFrame({n: c for n, c in self.cols.items() if n not in names})

    def rename(self, new_names):
        return RFrame(dict(zip(new_names, self.cols.values())))

    def take_rows(self, idx):
        return RFrame({n: c.take(idx) for n, c in self.cols.items()})

    def to_pandas(self):
        if not self.cols:
            return pd.DataFrame()
        df = pd.concat([c.to_pandas(n) for n, c in self.cols.items()], axis=1)
        # R allows repeated column names; pandas keeps them too
        df.columns = list(self.cols)
        return df

    @classmethod
    def from_pandas(cls, df):
        """Columns of a pandas data frame with their closest R types."""
        cols = {}
        for name in df.columns:
            s = df[name]
            if pd.api.types.is_bool_dtype(s.dtype):
                cols[str(name)] = RCol("logical", [None if is_na(v) else bool(v) for v in s])
            elif pd.api.types.is_integer_dtype(s.dtype):
                cols[str(name)] = RCol("integer", [None if is_na(v) else int(v) for v in s])
            elif pd.api.types.is_float_dtype(s.dtype):
                cols[str(name)] = RCol("numeric", [None if is_na(v) else float(v) for v in s])
            else:
                vals = [None if is_na(v) else v for v in s]
                cols[str(name)] = simplify(vals) if any(
                    not isinstance(v, str) for v in vals if v is not None) else RCol("character", vals)
        return cls(cols)
