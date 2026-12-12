"""ClimMob project data and its conversion to a data frame.

Ports of the class ``CM_list``, its methods ``as.data.frame()`` and
``print()``, and the internal functions they use in ClimMobTools.
"""
from __future__ import annotations

import re

import pandas as pd

from ._r import (LETTERS, RCol, RFrame, as_character_value, as_integer_value,
                 as_numeric_value, format_value, gsub, gsub1, grepl, is_na, message,
                 simplify, strsplit, title_case)

__all__ = ["CM_list", "as_data_frame"]


class CM_list(dict):
    """The data of a ClimMob project, as ``getDataCM(as_data_frame=False)``
    returns it (class ``CM_list`` in R).

    It is the parsed JSON of the API, a dict with the elements
    ``project``, ``registry``, ``assessments``, ``packages``,
    ``combination``, ``specialfields`` and ``data``. Convert it with
    :meth:`as_data_frame` or pass it to the export functions.
    """

    def as_data_frame(self, tidynames=True, pivot_wider=True):
        """Data frame of the project; see :func:`as_data_frame`."""
        return as_data_frame(self, tidynames=tidynames, pivot_wider=pivot_wider)

    def __repr__(self):
        return _print_cm_list(self)

    __str__ = __repr__


def _safe_extract(x, path, default=None):
    """``.safe_extract()``: a nested element, or ``default`` when any step
    is missing. Numbers in ``path`` are 1-based positions, as in R."""
    for p in path:
        if x is None:
            return default
        if isinstance(p, int):
            if isinstance(x, list) and 1 <= p <= len(x):
                x = x[p - 1]
            elif isinstance(x, dict) and 1 <= p <= len(x):
                x = list(x.values())[p - 1]
            else:
                return default
        else:
            if isinstance(x, dict) and p in x:
                x = x[p]
            elif isinstance(x, list) and x and all(isinstance(e, dict) for e in x):
                # a column of a data frame that jsonlite built from records
                x = [e.get(p) for e in x]
            else:
                return default
    return default if x is None else x


def _date_part(s):
    if s is None:
        return None
    m = re.match(r"\s*(\d{1,4})[-/](\d{1,2})[-/](\d{1,2})", str(s))
    if not m:
        return None
    try:
        return pd.Timestamp(int(m.group(1)), int(m.group(2)), int(m.group(3))).strftime("%Y-%m-%d")
    except ValueError:
        return None


def _print_cm_list(x):
    data = x.get("data")
    rows = [
        ("Principal Investigator", _safe_extract(x, ["project", "project_pi"])),
        ("Country", _safe_extract(x, ["project", "project_cnty"])),
        ("Creation Date", _date_part(_safe_extract(x, ["project", "project_creationdate"]))),
        ("Technology Name", _safe_extract(x, ["combination", "elements", 1, "technology_name", 1])),
        ("Packages Generated", _safe_extract(x, ["project", "project_numobs"])),
        ("Packages Distributed", len(data) if data is not None else 0),
    ]
    name = _safe_extract(x, ["project", "project_name"])
    out = ["", f"ClimMob project: {'' if name is None else name} ",
           "====================================================="]
    for k, v in rows:
        out.append(f"{k:<25s}: {'NA' if v is None else v}")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# internal steps of as.data.frame.CM_list
# ---------------------------------------------------------------------------
def _records(x):
    """A list of records from a JSON array, or an empty list."""
    if isinstance(x, list):
        return [e for e in x if isinstance(e, dict)]
    return []


def _decode_lkptable(tables):
    """``.decode_lkptable()``: lookup tables as id and label lists."""
    result = {}
    for t in _records(tables):
        name = (t.get("name") or "").replace("lkp", "")
        values = _records(t.get("values"))
        cols = []
        for v in values:
            for k in v:
                if k not in cols:
                    cols.append(k)
        if len(cols) < 2:
            ids, labels = [], []
        else:
            idcol = simplify([v.get(cols[0]) for v in values])
            labcol = simplify([v.get(cols[1]) for v in values])
            ids = [as_character_value(v, idcol.type) for v in idcol.values]
            labels = [title_case(as_character_value(v, labcol.type)) for v in labcol.values]
        if name not in result:
            result[name] = {"id": ids, "label": labels}
    return result


def _replace_multichoice_codes(trial, x):
    """``.replace_multichoice_codes()``: codes of select questions into
    their labels."""
    registry = x.get("registry") or {}
    lkp = dict(_decode_lkptable(registry.get("lkptables")))
    for a in _records(x.get("assessments")):
        for k, v in _decode_lkptable(a.get("lkptables")).items():
            lkp.setdefault(k, v)

    rtable = []
    for a in _records(x.get("assessments")):
        for f in _records(a.get("fields")):
            if f.get("rtable") is not None:
                rtable.append((f.get("name"), f.get("rtable")))
    for f in _records(registry.get("fields")):
        if f.get("rtable") is not None:
            rtable.append((f.get("name"), f.get("rtable")))

    rows = []
    for name, rt in rtable:
        rt = rt.replace("_lkp", "_")
        if name is not None and re.search("char_|qst163", name):
            continue
        assess = strsplit(rt, "_")[0]
        rows.append((f"{assess}_{name}", rt))

    for var_i, string_i in rows:
        if var_i not in trial:
            continue
        lk = lkp.get(string_i)
        if lk is None:
            continue
        vals = trial[var_i].as_character().values
        vals = gsub(" ", "; ", vals)
        for i, lab in zip(lk["id"], lk["label"]):
            if i is None:
                continue
            rx = re.compile(i)
            vals = [None if v is None else (None if lab is None and rx.search(v) else
                                            rx.sub(lambda m: lab, v)) for v in vals]
        trial[var_i] = RCol("character", vals)
    return trial


_GEO = ("geotrial", "farmgoelocation", "geopoint", "gps", "pointofdelivery")


def _handle_geolocation_columns(trial, pattern=_GEO):
    """``.handle_geolocation_columns()``: points as longitude, latitude,
    elevation and precision columns."""
    rx = "|".join(pattern)
    is_geo = grepl(rx, trial.names)
    if not any(is_geo):
        return trial
    geo_names = [n for n, g in zip(trial.names, is_geo) if g]
    out = RFrame({n: c for n, c, g in zip(trial.names, trial.cols.values(), is_geo) if not g})
    geo_names = [n for n in geo_names if not trial[n].all_na()]
    if not geo_names:
        return out
    for name in geo_names:
        newname = name.replace("farmgoelocation", "_farm_geo").replace("__", "_")
        col = trial[name]
        parsed = []
        for v in col.as_character().values:
            if v is None or v == "None" or v == "":
                v = "NA NA NA NA"
            parts = strsplit(v, " ")[:4]
            parts += [None] * (4 - len(parts))
            parts = [None if p == "NA" else p for p in parts]
            parsed.append([parts[1], parts[0], parts[2], parts[3]])
        for k, suffix in enumerate(("_longitude", "_latitude", "_elevation", "_gps_precision")):
            out[newname + suffix] = RCol("numeric", [as_numeric_value(p[k]) for p in parsed])
    drop = [n for n in out.names
            if re.search("_longitude|_latitude|_elevation|_precision", n) and out[n].all_na()]
    if drop:
        out = out.drop(drop)
    return out


def _ifelse_code(col, code, label):
    """One step of the ``ifelse()`` chain of ``.replace_rankings()``."""
    if col.type == "character":
        test = [None if v is None else v == str(code) for v in col.values]
    elif col.type == "logical":
        test = [None if v is None else int(v) == code for v in col.values]
    else:
        test = [None if v is None else v == code for v in col.values]
    if any(t is True for t in test):
        vals = []
        for t, v in zip(test, col.values):
            if t is None:
                vals.append(None)
            elif t:
                vals.append(label)
            else:
                vals.append(as_character_value(v, col.type))
        return RCol("character", vals)
    if any(t is False for t in test):
        return RCol(col.type, [None if t is None else v for t, v in zip(test, col.values)])
    return RCol("logical", [None] * len(col))


def _replace_rankings(trial, ncomp, specialfields):
    """``.replace_rankings()``: tricot answers coded 1, 2, 3, 98 and 99
    into A, B, C, Tie and Not observed; comparisons with the local item
    into Better and Worse."""
    sf = _records(specialfields)
    perf = [bool(re.search("Performance", s.get("type") or "")) for s in sf]
    rank_q = [s.get("name") for s, p in zip(sf, perf) if not p]
    tvl = [s.get("name") for s, p in zip(sf, perf) if p]
    if ncomp == 3 and rank_q:
        missing = [n for n in rank_q if n not in trial]
        if missing:
            raise KeyError("undefined columns selected")
        for n in rank_q:
            y = RCol("integer", [as_integer_value(v) for v in trial[n].values])
            if y.all_na():
                y = RCol("logical", [None] * len(y))
            for code, label in ((99, "Not observed"), (98, "Tie"), (1, "A"), (2, "B"), (3, "C")):
                y = _ifelse_code(y, code, label)
            trial[n] = y
    if len(tvl) > 1:
        missing = [n for n in tvl if n not in trial]
        if missing:
            raise KeyError("undefined columns selected")
        allv = set()
        for n in tvl:
            col = trial[n]
            allv.update(as_character_value(v, col.type) for v in col.values if not is_na(v))
        if {"1", "2"} <= allv:
            for n in tvl:
                col = trial[n]
                lab = {"1": "Better", "2": "Worse"}
                trial[n] = RCol("character", [lab.get(as_character_value(v, col.type))
                                              for v in col.values])
    return trial


def _merge_package_info(trial, x):
    """``.merge_package_info()``: add the project and the items of each
    package, keeping every package."""
    packages = _records(x.get("packages"))
    comps = []
    for p in packages:
        alias = []
        for c in _records(p.get("comps")):
            techs = _records(c.get("technologies"))
            alias.append(techs[0].get("alias_name") if techs else None)
        comps.append(alias)
    ncomp = max((len(a) for a in comps), default=0)
    n = len(packages)

    def scalar(v):
        return simplify([v] * n) if v is not None else RCol("logical", [None] * n)

    pack = RFrame()
    pack["REG_qst162"] = simplify([p.get("package_id") for p in packages])
    pack["project_id"] = scalar(_safe_extract(x, ["project", "project_id"]))
    pack["project_code"] = scalar(_safe_extract(x, ["project", "project_cod"]))
    pack["project_technology"] = scalar(_safe_extract(
        x, ["combination", "elements", 1, "technology_name", 1]))
    pack["project_coordinator"] = scalar(_safe_extract(x, ["project", "project_pi"]))
    pack["project_country"] = scalar(_safe_extract(x, ["project", "project_cnty"]))
    for k in range(ncomp):
        # rbind() of named vectors recycles shorter ones
        vals = [a[k % len(a)] if a else None for a in comps]
        pack[f"package_item_{LETTERS[k]}"] = simplify(vals)

    # merge(pack, trial, by = "REG_qst162", all.x = TRUE)
    key_x = [as_character_value(v, pack["REG_qst162"].type) for v in pack["REG_qst162"].values]
    if "REG_qst162" in trial:
        ky = trial["REG_qst162"]
        key_y = [as_character_value(v, ky.type) for v in ky.values]
    else:
        raise KeyError("'by' must specify a uniquely valid column")
    pos = {}
    for j, k in enumerate(key_y):
        pos.setdefault(k, []).append(j)
    xi, yi = [], []
    for i, k in enumerate(key_x):
        js = pos.get(k) if k is not None else None
        if js:
            for j in js:
                xi.append(i)
                yi.append(j)
        else:
            xi.append(i)
            yi.append(None)
    # sort by the key of x, keeping ties in place
    kcol = pack["REG_qst162"]
    order = sorted(range(len(xi)), key=lambda r: _sort_key(kcol.values[xi[r]], kcol.type))
    xi = [xi[r] for r in order]
    yi = [yi[r] for r in order]
    out = pack.take_rows(xi)
    for name in trial.names:
        if name == "REG_qst162":
            continue
        out[name] = trial[name].take(yi)
    return out


def _sort_key(v, rtype):
    if is_na(v):
        return (1, 0)
    return (0, v)


def _clean_column_names(trial):
    names = trial.names
    new = []
    for nm in names:
        if re.search("perf_overallchar|perf_overallper", nm):
            p = strsplit(nm, "_")
            idx = as_integer_value(p[3]) if len(p) > 3 else None
            letter = LETTERS[idx - 1] if idx is not None and 1 <= idx <= 26 else "NA"
            nm = f"{p[0]}_item_{letter}_vs_local"
        new.append(nm)
    for pat, rep in (("REG_qst162", "package_id"), ("REG_farmername", "REG_participant_name"),
                     ("REG_", "registration_"), ("char_", "_"), ("stmt_", "pos"),
                     ("clm_", "survey_"), ("^_+", ""), ("__+", "_"), ("__", "_"),
                     ("_qst_", "_")):
        new = gsub(pat, rep, new)
    return trial.rename(new)


def _assessment_names(x):
    out = []
    for a in _records(x.get("assessments")):
        d = re.sub(" |-", "", str(a.get("desc"))).lower()
        out.append(re.sub("[^a-z0-9]", "", d))
    return out


def _decode_assessments(trial, x):
    codes = ["ASS" + str(a.get("code")) for a in _records(x.get("assessments"))]
    names = trial.names
    for code, nm in zip(codes, _assessment_names(x)):
        names = [gsub1(code, nm, n) if re.search(code, n) else n for n in names]
    names = gsub("__", "_", names)
    names = gsub("REG_", "registration_", names)
    return trial.rename(names)


def _reorder_columns(trial, x):
    prefixes = [p + "_" for p in ["project", "package", "registration"] + _assessment_names(x)]
    ord_ = []
    for p in prefixes:
        rx = re.compile(p)
        for k, n in enumerate(trial.names):
            if rx.search(n) and k not in ord_:
                ord_.append(k)
    names = trial.names
    return RFrame({names[k]: trial.cols[names[k]] for k in ord_})


_ODK = ("originid", "rowuuid", "qst163", "clc_after", "clc_before", "instancename",
        "id_string", "surveyid", "deviceimei", "_active")


def _drop_odk_system_fields(trial, pattern=_ODK):
    drop = [n for n, g in zip(trial.names, grepl("|".join(pattern), trial.names)) if g]
    return trial.drop(drop)


def _set_long(trial, id):
    """``.set_long()``: one row per package and variable, values as text."""
    key = trial[id]
    groups = {}
    for i, v in enumerate(key.values):
        if is_na(v):
            continue
        groups.setdefault(v, []).append(i)
    rows = []
    for k in sorted(groups, key=lambda v: _sort_key(v, key.type)):
        for i in groups[k]:
            idv = format_value(key.values[i], key.type)
            for name in trial.names:
                if name == id:
                    continue
                col = trial[name]
                rows.append((idv, name, format_value(col.values[i], col.type)))
    rows.sort(key=lambda r: (as_integer_value(r[0]) is None, as_integer_value(r[0]) or 0))
    return rows


def _trial_frame(x):
    return RFrame.from_records(_records(x.get("data")))


def _as_rframe(x, tidynames=True, pivot_wider=True):
    """The steps of ``as.data.frame.CM_list()`` on an :class:`RFrame`.
    Returns the frame, a list of long rows, or ``None`` when the project
    has no data."""
    data = _records(x.get("data"))
    if len(data) <= 1:
        message(f"Project {_safe_extract(x, ['project', 'project_cod'])} has no associated data. \n")
        return None
    trial = RFrame.from_records(data)
    trial = _replace_multichoice_codes(trial, x)
    trial = _handle_geolocation_columns(trial)
    trial = _replace_rankings(trial, _safe_extract(x, ["project", "project_numcom"]),
                              x.get("specialfields"))
    trial = _merge_package_info(trial, x)
    if tidynames:
        trial = _clean_column_names(trial)
        trial = _decode_assessments(trial, x)
        trial = _reorder_columns(trial, x)
    trial = _drop_odk_system_fields(trial)
    if not pivot_wider and tidynames:
        rows = _set_long(trial, "package_id")
        out = []
        for idv, var, val in rows:
            tags = strsplit(var, "_")
            out.append((idv, tags[0], "_".join(tags[1:]), val))
        return out
    return trial


def as_data_frame(x, tidynames=True, pivot_wider=True):
    """Data frame of a ClimMob project (``as.data.frame()`` of a
    ``CM_list`` in R).

    Codes of select questions become their labels, geographic points
    become longitude, latitude, elevation and precision columns, tricot
    answers become A, B, C, Tie or Not observed, and each package gets
    the project and the names of its items.

    Parameters
    ----------
    x : CM_list or dict
        The project data, from ``getDataCM(as_data_frame=False)``.
    tidynames : bool
        Clean column names, with the data collection moment as prefix.
    pivot_wider : bool
        One row per package (``True``) or one row per package and
        variable, with the columns id, moment, variable and value.

    Returns
    -------
    pandas.DataFrame
        Empty, with a message, when the project has one row of data or
        none.
    """
    out = _as_rframe(x, tidynames=tidynames, pivot_wider=pivot_wider)
    if out is None:
        return pd.DataFrame()
    if isinstance(out, list):
        return pd.DataFrame({
            "id": pd.Series([r[0] for r in out], dtype=object),
            "moment": pd.Series([r[1] for r in out], dtype=object),
            "variable": pd.Series([r[2] for r in out], dtype=object),
            "value": pd.Series([r[3] for r in out], dtype=object),
        })
    return out.to_pandas()
