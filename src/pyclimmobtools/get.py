"""Functions that read from the ClimMob API: ports of ``getDataCM()``,
``getProjectsCM()``, ``getProjectProgress()`` and ``getSurvey()``."""
from __future__ import annotations

import json

import pandas as pd

from . import _api
from ._api import TryError
from ._r import RFrame, is_na, message
from .cmlist import CM_list, _records, as_data_frame

__all__ = ["getDataCM", "getProjectsCM", "getProjectProgress", "getSurvey"]


def _read_project(key, project, userowner, server):
    url = _api._set_url(server, "readDataOfProject?Body={}&Apikey={}")
    return _api._get_cm_json(
        url, {"Body": _api._request_body(project, userowner), "Apikey": key},
        has_data=lambda: _api._project_has_data(key, project, userowner, server))


def getDataCM(key, project, userowner, as_data_frame=True, as_text=False, server="climmob3",
              **kwargs):
    """Data of a ClimMob project (``getDataCM()`` in R).

    Parameters
    ----------
    key : str
        The API key of a ClimMob account. Keep it in an environment
        variable, for example ``os.environ["CLIMMOB_KEY"]``, never in a
        script.
    project : str
        The project code.
    userowner : str
        The user name of the account that owns the project.
    as_data_frame : bool
        Return a data frame; ``False`` returns the :class:`CM_list`.
    as_text : bool
        Return the JSON text as ClimMob sends it.
    server : str
        ``"climmob3"`` (the default, https://climmob.net/climmob3/),
        ``"1000farms"``, ``"avisa"``, ``"rtb"``, ``"testing"``, or the URL
        of another ClimMob server.
    **kwargs
        ``tidynames`` and ``pivot_wider``, passed to
        :func:`as_data_frame`.

    Returns
    -------
    DataFrame, CM_list, str, list or TryError
        An empty list, with a message, when the project has no data. When
        ClimMob is still building the export after all tries, the function
        raises an error, or returns a :class:`TryError` when
        ``options(on_timeout="try-error")``.

    Notes
    -----
    ClimMob builds a project's data export the first time it is requested,
    or after new data arrive. While it does so the function waits and asks
    again, up to ``options()["tries"]`` times, ``options()["wait"]``
    seconds apart. A project without registered participants returns an
    empty list without waiting.
    """
    cmdata = _read_project(key, project, userowner, server)
    if isinstance(cmdata, TryError):
        return cmdata
    if cmdata is None:
        message(f"Project '{project}' was found but has no associated data. \n")
        return []
    if as_text:
        return cmdata
    cmdata = json.loads(cmdata)
    if len(cmdata) < 7:
        message(f"Project '{project}' was found but has no associated data. \n")
        return []
    cmdata = CM_list(cmdata)
    if as_data_frame:
        return _as_df(cmdata, **kwargs)
    return cmdata


_as_df = as_data_frame


def getProjectsCM(key, server="climmob3", **kwargs):
    """Projects that an API key can access (``getProjectsCM()`` in R).

    Returns
    -------
    DataFrame or None
        One row per project with ``project_id``, ``project_code``,
        ``project_name``, ``coordinator``, ``user_owner``, ``email``,
        ``keywords``, ``npackages``, ``country``, ``creation_date``,
        ``registration_status`` and ``assessment_status`` (0 not started,
        1 open, 2 closed; projects with 0 have no data) when the server
        reports them, and ``server``. ``None``, with a message, when the
        key has no projects.
    """
    url = _api._set_url(server, "readProjects?Apikey=")
    dat = json.loads(_api._get_cm_json(url, {"Apikey": key}, on_timeout="error"))
    if len(dat) == 0:
        message("No project associated with this API key")
        return None
    recs = _records(dat)
    flat = []
    for r in recs:
        d = {k: v for k, v in r.items() if k != "owner"}
        for k, v in (r.get("owner") or {}).items():
            d["owner_" + k] = v
        flat.append(d)
    rf = RFrame.from_records(flat)
    status = {"project_regstatus": "registration_status",
              "project_assstatus": "assessment_status"}
    status = {k: v for k, v in status.items() if k in rf}
    src = ["project_id", "project_cod", "project_name", "project_pi", "owner_user_name",
           "project_piemail", "project_tags", "project_numobs", "project_cnty",
           "project_creationdate"] + list(status)
    new = ["project_id", "project_code", "project_name", "coordinator", "user_owner", "email",
           "keywords", "npackages", "country", "creation_date"] + list(status.values())
    out = rf.select(src).rename(new).to_pandas()
    for s in status.values():
        out[s] = pd.array([None if is_na(v) else int(v) for v in out[s]], dtype="Int64")
    out["creation_date"] = pd.to_datetime(
        out["creation_date"].astype("string").str.slice(0, 10), errors="coerce")
    out["server"] = server
    return out


def getProjectProgress(key, project, userowner, server="climmob3"):
    """Submissions per data collection moment and per enumerator
    (``getProjectProgress()`` in R).

    Returns
    -------
    dict, str or TryError
        ``{"submissions": DataFrame, "enumerators": DataFrame}``. The
        project code, with a message, when the project has no data. A
        :class:`TryError` when the export is still not ready and
        ``options(on_timeout="try-error")``.
    """
    dat = _read_project(key, project, userowner, server)
    if isinstance(dat, TryError):
        return dat
    if dat is None:
        message(f"Project '{project}' was found but has no associated data. \n")
        return project
    dat = json.loads(dat)
    if len(dat) < 7:
        message(f"Project '{project}' was found but has no associated data. \n")
        return project
    return _project_progress(dat)


def _table(values):
    """``table()``: counts of the values that are not missing, sorted."""
    counts = {}
    for v in values:
        if is_na(v):
            continue
        counts[v] = counts.get(v, 0) + 1
    return sorted(counts.items(), key=lambda kv: str(kv[0]))


def _project_progress(x):
    trial = RFrame.from_records(_records(x.get("data")))
    assess = _records(x.get("assessments"))
    reg = trial["REG__submitted_by"].values if "REG__submitted_by" in trial else []
    subs = [("Registration", 1, len(reg))]
    enum = [("Registration", str(k), n) for k, n in _table(reg)]
    for a in assess:
        col = f"ASS{a.get('code')}__submitted_by"
        if col not in trial:
            raise KeyError("undefined columns selected")
        v = trial[col].values
        nn = sum(not is_na(e) for e in v)
        subs.append((a.get("desc"), 0, nn))
        if nn > 0:
            enum.extend((a.get("desc"), str(k), c) for k, c in _table(v))
    subs = sorted(subs, key=lambda r: r[1])
    submissions = pd.DataFrame({
        "assessment": pd.Series([r[0] for r in subs], dtype=object),
        "interval_in_days": pd.array([r[1] for r in subs], dtype="Int64"),
        "n_entries": pd.array([r[2] for r in subs], dtype="Int64"),
    })
    enumerators = pd.DataFrame({
        "assessment": pd.Series([r[0] for r in enum], dtype=object),
        "enumerator": pd.Series([r[1] for r in enum], dtype=object),
        "n_entries": pd.array([r[2] for r in enum], dtype="Int64"),
    })
    return {"submissions": submissions, "enumerators": enumerators}


def getSurvey(key, project, userowner, language, server="climmob3"):
    """Survey questions of a ClimMob project in a language
    (``getSurvey()`` in R).

    Returns
    -------
    DataFrame or None
        The questions, with nested fields flattened. ``None``, with a
        message, when the request fails, for example for an invalid
        project, an unsupported language or a server error.
    """
    url = _api._set_url(server, "getListOfQuestionsByProject")
    body = json.dumps({"user_owner": userowner, "project_cod": project, "lang_code": language},
                      ensure_ascii=False, separators=(",", ":"))
    try:
        r = _api._cm_get(url, {"Apikey": key, "Body": body})
    except Exception as e:
        message("Could not reach ClimMob: ", e)
        return None
    if r["status"] >= 400:
        message(f"ClimMob returned HTTP {r['status']}: ", (r["txt"] or "").strip()[:200])
        return None
    if not r["txt"] or not _api._validate(r["txt"]):
        message("ClimMob returned an unexpected response: ", (r["txt"] or "").strip()[:200])
        return None
    data = json.loads(r["txt"])
    if not isinstance(data, (list, dict)):
        message("ClimMob returned an unexpected JSON format.")
        return None
    return pd.json_normalize(data)
