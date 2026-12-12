import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from pyclimmobtools import CM_list

FIXTURES = Path(__file__).parent / "fixtures"

# R class of a column -> pandas dtype kind
_KIND = {"character": "O", "integer": "Int64", "numeric": "f", "logical": "boolean"}


@pytest.fixture(scope="session")
def ref():
    with open(FIXTURES / "r_reference.json", encoding="utf-8") as f:
        return json.load(f)


def load_project(name):
    with open(FIXTURES / f"{name}.json", encoding="utf-8") as f:
        return CM_list(json.load(f))


@pytest.fixture(scope="session")
def simulated():
    return load_project("simulated-maize")


@pytest.fixture(scope="session")
def edge():
    return load_project("simulated-maize-edge")


def _same(a, b, tol):
    a_na = a is None or a is pd.NA or (isinstance(a, float) and math.isnan(a))
    b_na = b is None
    if a_na or b_na:
        return a_na and b_na
    if isinstance(b, bool) or isinstance(a, (bool, np.bool_)):
        return bool(a) == bool(b)
    if isinstance(b, (int, float)) and not isinstance(b, bool):
        return abs(float(a) - float(b)) <= tol * max(1.0, abs(float(b)))
    return str(a) == str(b)


def assert_frame_matches(df, r, tol=1e-12, check_types=True, skip=()):
    """Compare a pandas data frame with a data frame from make_fixtures.R."""
    assert list(df.columns) == r["names"]
    assert len(df) == r["nrow"]
    for name, col in zip(r["names"], r["columns"]):
        if name in skip:
            continue
        s = df[name]
        if check_types:
            kind = _KIND[col["class"]] if col["class"] in _KIND else None
            if kind == "O":
                assert s.dtype == object, (name, s.dtype)
            elif kind == "Int64":
                assert str(s.dtype) == "Int64", (name, s.dtype)
            elif kind == "f":
                assert s.dtype.kind == "f", (name, s.dtype)
            elif kind == "boolean":
                assert str(s.dtype) == "boolean", (name, s.dtype)
        vals = col["values"]
        if not isinstance(vals, list):
            vals = [vals]
        bad = [(i, a, b) for i, (a, b) in enumerate(zip(s.tolist(), vals))
               if not _same(a, b, tol)]
        assert not bad, (name, bad[:5])
