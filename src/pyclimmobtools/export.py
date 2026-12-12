"""Tidy tables for analysis and data publication: ports of
``exportBlockData()``, ``exportMeasuredTraits()``, ``exportTricotRanks()``,
``exportTrialMetadata()`` and ``exportVariablesDescription()``."""
from __future__ import annotations

import datetime as _dt
import math
import re
import warnings

import numpy as np
import pandas as pd

from ._r import (LETTERS, RCol, RFrame, as_character_value, combine, format_real, gsub,
                 grepl, is_na, simplify, strsplit, strsplit_regex)
from .cmlist import (_as_rframe, _handle_geolocation_columns, _records, _safe_extract,
                     _trial_frame)
from .geo import rmGeoIdentity
from .rankings import getTraitList, rankTricot

__all__ = ["exportBlockData", "exportMeasuredTraits", "exportTricotRanks",
           "exportTrialMetadata", "exportVariablesDescription"]

NA_DEFAULT = "No information provided"


def _wide(x, **kwargs):
    out = _as_rframe(x, **kwargs)
    if out is None:
        return RFrame()
    return out


def _paste_ids(project_id, package_id):
    return [f"{'NA' if a is None else a}-{'NA' if b is None else b}"
            for a, b in zip(project_id.as_character().values, package_id.as_character().values)]


def _extract_question_description(x):
    """Question names, ODK types and descriptions from the registry and
    the assessments."""
    rows = list(_records((x.get("registry") or {}).get("fields")))
    for a in _records(x.get("assessments")):
        rows.extend(_records(a.get("fields")))
    return [{"name": r.get("name"), "odktype": r.get("odktype"), "desc": r.get("desc")}
            for r in rows]


# ---------------------------------------------------------------------------
def _get_dates_spam(x):
    trial = _trial_frame(x)
    cols = [n for n in trial.names if re.search("submitted_date|clm_start", n)]
    vals = combine([trial[c] for c in cols]).as_character().values if cols else []
    first = next((v for v in vals if v is not None), None)
    fmt = None
    if first is not None:
        for f in (r"^\s*(\d{1,4})-(\d{1,2})-(\d{1,2})", r"^\s*(\d{1,4})/(\d{1,2})/(\d{1,2})"):
            if _parse_date(first, f) is not None:
                fmt = f
                break
        if fmt is None:
            raise ValueError("character string is not in a standard unambiguous format")
    else:
        fmt = r"^\s*(\d{1,4})-(\d{1,2})-(\d{1,2})"
    dates = [d for d in (_parse_date(v, fmt) for v in vals) if d is not None]
    if not dates:
        raise ValueError("no non-missing dates")
    return {"start": min(dates).isoformat(), "end": max(dates).isoformat()}


def _parse_date(v, fmt):
    if v is None:
        return None
    m = re.match(fmt, v)
    if not m:
        return None
    try:
        return _dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def _r_round2(v):
    if v is None or (isinstance(v, float) and math.isinf(v)):
        return v
    return round(v, 2)


def _get_trial_coordinates(x, return_="bbox", **kwargs):
    """``.get_trial_coordinates()``: one point per row, the last one
    recorded, as coordinates displaced by :func:`rmGeoIdentity` or as a
    bounding box."""
    if isinstance(x, dict):
        coords = _handle_geolocation_columns(_trial_frame(x))
    elif isinstance(x, pd.DataFrame):
        coords = RFrame.from_pandas(x)
    else:
        coords = x
    index = [n for n in coords.names if re.search("longitude|latitude", n)]
    if len(index) < 2:
        warnings.warn("Not enough geolocation columns found.")
        return None
    lon_cols = [n for n in index if re.search("_longitude", n)]
    lat_cols = [n for n in index if re.search("_latitude", n)]
    n = coords.nrow

    def num(name):
        col = coords[name]
        return [None if is_na(v) else float(v) for v in col.values]

    if len(lon_cols) == 1 and len(lat_cols) == 1:
        lon = num(lon_cols[0])
        lat = num(lat_cols[0])
    else:
        lonv = {c: num(c) for c in lon_cols}
        lon, lat = [], []
        for i in range(n):
            pick = None
            for c in reversed(lon_cols):
                if lonv[c][i] is not None:
                    pick = c
                    break
            if pick is None:
                pick = lon_cols[0]
            latname = pick.replace("_longitude", "_latitude")
            if latname not in coords:
                raise IndexError("subscript out of bounds")
            lon.append(lonv[pick][i])
            lat.append(num(latname)[i])
    # (0, 0) is not a location. As in R, only the longitude is set to NA:
    # the second test then sees NA and leaves the latitude
    for i in range(n):
        if lon[i] == 0 and lat[i] == 0:
            lon[i] = None
    if return_ == "coordinates":
        xy = rmGeoIdentity(np.array([[np.nan if a is None else a for a in lon],
                                     [np.nan if b is None else b for b in lat]]).T, **kwargs)
        xy.columns = ["longitude", "latitude"]
        return xy

    def rmin(v):
        v = [a for a in v if a is not None]
        if not v:
            warnings.warn("no non-missing arguments to min; returning Inf")
            return math.inf
        return min(v)

    def rmax(v):
        v = [a for a in v if a is not None]
        if not v:
            warnings.warn("no non-missing arguments to max; returning -Inf")
            return -math.inf
        return max(v)

    return {"xmin": _r_round2(rmin(lon)), "xmax": _r_round2(rmax(lon)),
            "ymin": _r_round2(rmin(lat)), "ymax": _r_round2(rmax(lat))}


def _assign_column(frame, name, values):
    """``frame$name = values`` with R's checks on the length."""
    nrows, m = frame.nrow, len(values)
    if m > nrows:
        raise ValueError(f"replacement has {m} rows, data has {nrows}")
    if m < nrows:
        if m > 0 and nrows % m == 0:
            values = list(values) * (nrows // m)
        else:
            raise ValueError(f"replacement has {m} {'row' if m == 1 else 'rows'}, "
                             f"data has {nrows}")
    frame[name] = RCol("numeric", [None if is_na(v) else float(v) for v in values])


# ---------------------------------------------------------------------------
def exportBlockData(x, **kwargs):
    """Participant (block) data without rankings and without personal
    data (``exportBlockData()`` in R).

    Names, phone numbers, villages, districts, the people who submitted the
    forms, and all location columns are dropped. When the data hold
    coordinates, one point per block is added as ``longitude`` and
    ``latitude``, displaced by :func:`rmGeoIdentity`.

    Parameters
    ----------
    x : CM_list
        The project, from ``getDataCM(as_data_frame=False)``.
    **kwargs
        Passed to :func:`rmGeoIdentity`, such as ``dist``. Leave ``seed``
        unset for data that will be shared.
    """
    coords = _get_trial_coordinates(x, return_="coordinates", **kwargs)
    xdf = _wide(x)
    if xdf.names:
        xdf["package_id"] = RCol("character", _paste_ids(xdf["project_id"], xdf["package_id"]))
    names = gsub("_gender1", "_gender", xdf.names)
    names = gsub("package_id", "block_id", names)
    xdf = xdf.rename(names)
    patterns = ["_pos$", "_neg$", "project", "latitude", "longitude", "geotrial",
                "farmgoelocation", "geopoint", "gps", "pointofdelivery", "participant_name",
                "farmername", "submitted_by", "_village", "_district", "telephone",
                "_a$", "_b$", "_c$"]
    drop = grepl("|".join(patterns), xdf.names, ignore_case=True)
    xdf = RFrame({n: c for n, c, d in zip(xdf.names, xdf.cols.values(), drop) if not d})
    if coords is not None:
        _assign_column(xdf, "longitude", coords["longitude"].tolist())
        _assign_column(xdf, "latitude", coords["latitude"].tolist())
    return xdf.to_pandas()


def _empty_long():
    return pd.DataFrame({k: pd.Series([], dtype=object) for k in
                         ["block_id", "plot", "genotype_name", "collection_moment", "trait",
                          "value", "value_type"]})


def exportMeasuredTraits(x):
    """Measured (not ranked) traits of each plot, in long format
    (``exportMeasuredTraits()`` in R).

    Variables ending in ``_a``, ``_b`` and ``_c`` hold one value per plot.
    Each row gives the block, the plot, the item, the data collection
    moment, the trait, the value and its ODK type.
    """
    xdf = _wide(x)
    plot_vars = [v for v in xdf.names if re.search("_(a|b|c)$", v)]
    if not plot_vars:
        return _empty_long()
    traits = list(dict.fromkeys(re.sub("_(a|b|c)$", "", v) for v in plot_vars))
    desc = _extract_question_description(x)
    block_id = _paste_ids(xdf["project_id"], xdf["package_id"])
    n = xdf.nrow
    chunks = []
    for trait in traits:
        cols = [f"{trait}_{s}" for s in ("a", "b", "c")]
        if not all(c in xdf for c in cols):
            continue
        moment = re.sub("_.*", "", trait, count=1)
        trait_name = re.sub(".*_", "", trait, count=1)
        vt = next((d["odktype"] for d in desc if d["name"] == trait_name), None)
        geno = combine([xdf[f"package_item_{L}"] for L in "ABC"])
        value = combine([xdf[c] for c in cols])
        chunks.append({
            "block_id": RCol("character", block_id * 3),
            "plot": RCol("character", [L for L in "ABC" for _ in range(n)]),
            "genotype_name": geno,
            "collection_moment": RCol("character", [moment] * (3 * n)),
            "trait": RCol("character", [trait_name] * (3 * n)),
            "value": value,
            "value_type": RCol("character", [vt] * (3 * n)),
        })
    if not chunks:
        return _empty_long()
    out = RFrame({k: combine([c[k] for c in chunks]) for k in chunks[0]})
    return out.to_pandas()


def exportTricotRanks(x, pattern=("_pos", "_neg"),
                      items=("package_item_A", "package_item_B", "package_item_C"),
                      nmin=0.2, trait_labels=None, **kwargs):
    """tricot rankings in long format, one row per item, trait and block
    (``exportTricotRanks()`` in R).

    Traits with fewer valid answers than ``floor(nrow * nmin)`` are left
    out. The value is the rank of the item in the block, 1 for the best.
    Needs pyPlackettLuce.

    Parameters
    ----------
    x : CM_list
    pattern : list of str
        Suffixes of the best and worst answers.
    items : list of str
        The three columns with the items of each package.
    nmin : float
        Share of complete answers a trait needs.
    trait_labels : list of str, optional
        Passed to :func:`getTraitList`.
    **kwargs
        ``tidynames`` and ``pivot_wider``, passed to :func:`as_data_frame`.
    """
    items = list(items)
    pattern = list(pattern)
    if len(items) != 3:
        raise ValueError("Expecting three item columns, e.g., c('item_A', 'item_B', 'item_C')")
    akw = {k: v for k, v in kwargs.items() if k in ("tidynames", "pivot_wider")}
    rf = _wide(x, **akw)
    xdf = rf.to_pandas()
    n = len(xdf)
    trial_id = as_character_value(rf["project_id"].values[0], rf["project_id"].type) if n else None
    traits = getTraitList(xdf, pattern=pattern, trait_labels=trait_labels)
    keep = [int(t["keep"].sum()) >= math.floor(n * nmin) for t in traits]
    traits = [t for t, k in zip(traits, keep) if k]
    if not traits:
        warnings.warn(f"No traits passed the nmin filter ({nmin:.2f}, {math.floor(n * nmin)} "
                      f"of {n} responses). Returning empty data frame.")
        return _empty_long()
    labels = []
    for t in traits:
        p = strsplit(t["trait_label"], "_")
        rest = "_".join(p[1:]) if len(p) > 1 else "NA_" + p[0]
        labels.append((p[0], rest))
    pkg = rf["package_id"]
    pkg_txt = [as_character_value(v, pkg.type) for v in pkg.values]
    irows = [[as_character_value(rf[c].values[j], rf[c].type) for c in items] for j in range(n)]
    # rows of each package, as xdf[xdf$package_id == id, items] in R
    same_pkg = {}
    for j, v in enumerate(pkg.values):
        same_pkg.setdefault(v, []).append(j)
    rows = {k: [] for k in ["block_id", "plot", "genotype_name", "collection_moment",
                            "trait", "value", "value_type"]}
    for t, (moment, trait) in zip(traits, labels):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            R = rankTricot(xdf, items=items, input=t["string"], validate_rankings=False)
        r = R.matrix
        pos = {it: k for k, it in enumerate(R.items)}
        for j in range(n):
            plots = [v for jj in same_pkg[pkg.values[j]] for v in irows[jj]]
            block = f"{trial_id if trial_id is not None else 'NA'}-{pkg_txt[j] if pkg_txt[j] is not None else 'NA'}"
            for k, plot in enumerate(plots):
                rows["block_id"].append(block)
                rows["plot"].append(LETTERS[k % 3])
                rows["genotype_name"].append(plot)
                rows["collection_moment"].append(moment)
                rows["trait"].append(trait)
                rows["value"].append(None if plot is None or plot not in pos
                                     else int(r[j, pos[plot]]))
                rows["value_type"].append("rank")
    out = pd.DataFrame({k: pd.Series(v, dtype=object) for k, v in rows.items() if k != "value"})
    out.insert(5, "value", pd.array(rows["value"], dtype="Int64"))
    return out


def exportTrialMetadata(x):
    """Metadata of a trial for data publication (``exportTrialMetadata()``
    in R): identifiers, dates, bounding box, data producer, crop and the
    number of participants by gender."""
    from . import __version__

    trial = _trial_frame(x)
    gender = next((n for n in trial.names if re.search("_gender", n)), None)

    def try_na(fun):
        try:
            return fun()
        except Exception:
            return NA_DEFAULT

    def count(values):
        col = trial[gender]
        vals = [as_character_value(v, col.type) for v in col.values]
        return sum(v in values for v in vals)

    try:
        date = _get_dates_spam(x)
    except Exception as e:  # try() returns the error as text in R
        date = f"Error in .get_dates_spam(x) : {e}\n"

    def se(path):
        return _safe_extract(x, ["project", path], default=NA_DEFAULT)

    today = _dt.date.today()
    return {
        "changelog": {"version": f"v{today.isoformat()}",
                      "notes": "Initial release",
                      "software": {"package": "pyClimMobTools",
                                   "package_version": __version__}},
        "identifier": NA_DEFAULT,
        "license": "https://creativecommons.org/licenses/by-sa/4.0/",
        "publication_year": str(today.year),
        "study": {"id": se("project_id"), "country": se("project_cnty"),
                  "title": se("project_name"), "description": se("project_abstract"),
                  "type": se("trial_type"), "unit_of_analysis": se("unit_of_analysis"),
                  "objective": se("trial_objective"),
                  "experimental_site": se("experimental_site")},
        "date": date,
        "geoLocation": {"boundingBox": _get_trial_coordinates(x, return_="bbox")},
        "data_producer": {"name": se("project_affiliation"), "identifier": se("ror_id"),
                          "principal_investigator": se("project_pi"),
                          "email": se("project_piemail"), "program": se("project_program")},
        "crop": {"name": _safe_extract(x, ["combination", "elements", 1, "technology_name", 1]),
                 "taxon": se("taxon")},
        "participants": {"total": trial.nrow,
                         "men": try_na(lambda: count(("2", "Man"))),
                         "women": try_na(lambda: count(("1", "Woman")))},
    }


def _clean_question_names(names):
    out = []
    for s in names:
        if s is None:
            out.append(None)
            continue
        s = re.sub("_char|char_|_pos$|_neg$", "", s)
        s = re.sub("^_", "", s, count=1)
        s = s.replace("perf_overallper_1", "item_A_vs_local")
        s = s.replace("perf_overallper_2", "item_B_vs_local")
        s = s.replace("perf_overallper_3", "item_C_vs_local")
        s = re.sub("overallpos|overallneg", "overall", s)
        s = s.replace("clm_start", "survey_start").replace("clm_end", "survey_end")
        s = re.sub("gender1$", "gender", s)
        s = re.sub("_(a|b|c)$", "", s)
        out.append(s)
    return out


def exportVariablesDescription(x, tricot_ranks, measured_traits, block_data):
    """Description, value type and controlled vocabulary of each variable
    of the exported tables (``exportVariablesDescription()`` in R).

    Parameters
    ----------
    x : CM_list
    tricot_ranks : DataFrame
        From :func:`exportTricotRanks`.
    measured_traits : DataFrame
        From :func:`exportMeasuredTraits`.
    block_data : DataFrame
        From :func:`exportBlockData`.
    """
    q = _extract_question_description(x)
    for d in q:
        if d["name"] is not None and re.search("char_", d["name"]):
            d["odktype"] = "rank"
        if d["name"] is not None and re.search("clm_end|clm_start", d["name"]):
            d["odktype"] = "datetime"
    cleaned = _clean_question_names([d["name"] for d in q])
    for d, c in zip(q, cleaned):
        d["name"] = c
        if d["desc"] is not None:
            d["desc"] = d["desc"].replace("- Option A", "")
    seen, questions = set(), []
    for d in q:
        if d["name"] in seen:
            continue
        seen.add(d["name"])
        questions.append(d)

    b = block_data
    names_b = [str(c) for c in b.columns]
    vars_ = list(dict.fromkeys(names_b + [str(v) for v in tricot_ranks["trait"]]
                               + [str(v) for v in measured_traits["trait"]]))
    desc = [None] * len(vars_)
    vtype = [None] * len(vars_)
    vocab = [None] * len(vars_)
    for d in questions:
        if d["name"] is None:
            continue
        rx = re.compile(d["name"] + "$")
        for i, v in enumerate(vars_):
            if rx.search(v):
                desc[i] = d["desc"]
                vtype[i] = d["odktype"]
    fixed = {"block_id": ("The id of trial block, which is the trial id + tricot package", "text")}
    for L in "ABC":
        fixed[f"package_item_{L}"] = (f"The name of the variety in plot {L}", "text")
    for i, v in enumerate(vars_):
        if v in fixed:
            desc[i], vtype[i] = fixed[v]
    choices = [v for v, t in zip(vars_, vtype)
               if t is not None and re.search("select one|select all that apply", t)]
    choices = [c for c in choices if c in names_b]
    for ch in choices:
        rx = re.compile(ch + "$")
        col = RFrame.from_pandas(b[[ch]])[ch].as_character().values
        values = []
        for v in col:
            values.extend(strsplit_regex(v, r";\s*"))
        values = [None if v is None else v.strip() for v in values]
        values = list(dict.fromkeys(v for v in values if v is not None and v != ""))
        joined = "|".join(sorted(values))
        for i, v in enumerate(vars_):
            if rx.search(v):
                vocab[i] = joined
    vocab = ["1|2|3" if t == "rank" else (None if t is None else c)
             for t, c in zip(vtype, vocab)]
    out = pd.DataFrame({
        "variable_name": pd.Series(vars_, dtype=object),
        "description": pd.Series([NA_DEFAULT if v is None else v for v in desc], dtype=object),
        "ontology_id": pd.Series([NA_DEFAULT] * len(vars_), dtype=object),
        "value_type": pd.Series([NA_DEFAULT if v is None else v for v in vtype], dtype=object),
        "controlled_vocabulary": pd.Series([NA_DEFAULT if v is None else v for v in vocab],
                                           dtype=object),
    })
    return out
