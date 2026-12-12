"""Requests to the ClimMob API (internal functions of ClimMobTools)."""
from __future__ import annotations

import json
import random
import re
import time
from urllib.parse import urlsplit, urlunsplit

from ._r import message

__all__ = ["options", "TryError", "ClimMobError"]

_USER_AGENT = "pyClimMobTools (+https://github.com/AgrDataSci/pyClimMobTools)"

# options(ClimMobTools.tries, ClimMobTools.wait, ClimMobTools.cache,
# ClimMobTools.on_timeout) in R
_OPTIONS = {"tries": 10, "wait": 30, "cache": 600, "on_timeout": "error"}


def options(**kwargs):
    """Get or set the options of the package, as ``options()`` in R.

    ``tries`` and ``wait`` (``ClimMobTools.tries`` and
    ``ClimMobTools.wait``) set how many times and how many seconds apart
    the functions ask ClimMob again while it builds a data export.
    ``cache`` (``ClimMobTools.cache``) keeps the project list for that many
    seconds. ``on_timeout`` (``ClimMobTools.on_timeout``) is ``"error"`` to
    stop when the export is still not ready, or ``"try-error"`` to return
    a :class:`TryError` so that a loop over many projects keeps going.

    Called without arguments it returns the current options. Called with
    arguments it sets them and returns the previous values, so that
    ``old = options(wait=0); ...; options(**old)`` restores them.
    """
    unknown = set(kwargs) - set(_OPTIONS)
    if unknown:
        raise ValueError("unknown options: " + ", ".join(sorted(unknown)))
    old = {k: _OPTIONS[k] for k in kwargs}
    _OPTIONS.update(kwargs)
    return old if kwargs else dict(_OPTIONS)


class ClimMobError(RuntimeError):
    """An error from the ClimMob API or from the export not being ready."""


class TryError(str):
    """What ``try(..., silent = TRUE)`` returns in R for an error.

    It is the text ``"Error : <message>\\n"``, with the error itself in
    ``condition``. Test for it with ``isinstance(x, TryError)``, as
    ``inherits(x, "try-error")`` in R.
    """

    def __new__(cls, msg):
        obj = super().__new__(cls, "Error : " + msg + "\n")
        obj.condition = ClimMobError(msg)
        return obj


# ---------------------------------------------------------------------------
_PREDEFINED = {
    "climmob3": "https://climmob.net/climmob3",
    "testing": "https://testing.climmob.net/climmob3",
    "1000farms": "https://1000farms.climmob.net",
    "avisa": "https://avisa.climmob.net",
    "rtb": "https://rtb.climmob.net",
}


def _set_url(server="climmob3", extension=None):
    """Base URL of the ClimMob API for a server name or a URL."""
    key = str(server).lower()
    base = _PREDEFINED.get(key, server)
    return f"{base}/api/{'' if extension is None else extension}"


def _request_body(project, userowner):
    """JSON body of project requests, safe with quotes in the names."""
    return json.dumps({"project_cod": project, "user_owner": userowner},
                      ensure_ascii=False, separators=(",", ":"))


def _validate(txt):
    """``jsonlite::validate()``."""
    if txt is None:
        return False
    try:
        json.loads(txt)
    except (ValueError, TypeError):
        return False
    return True


def _check_status(status):
    if status in (401, 403):
        raise ClimMobError(f"ClimMob refused the request (HTTP {status}). "
                           "Check the API key and that you have access to this project.")
    if status == 404:
        raise ClimMobError("ClimMob could not find the project or user (HTTP 404). "
                           "Check the project code and the user owner.")
    if status >= 400:
        raise ClimMobError(f"ClimMob returned HTTP {status}. Try again later or check "
                           "the server name.")
    return True


def _split_url(url):
    """The URL without its query: the query is sent as parameters, as
    ``httr`` replaces the placeholders ``?Body={}&Apikey={}``."""
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def _cm_get(url, query, times=3, pause_base=1, pause_cap=60, pause_min=1,
            terminate_on=(401, 403, 404)):
    """One GET request with retries, as ``httr::RETRY()``.

    Returns a dict with the HTTP status and the body as text.
    """
    import requests

    base = _split_url(url)
    headers = {"Accept": "application/json", "User-Agent": _USER_AGENT}
    last_exc = None
    for i in range(1, times + 1):
        try:
            r = requests.get(base, params=query, headers=headers, timeout=120)
            r.encoding = "utf-8"
            if r.status_code < 400 or r.status_code in terminate_on or i == times:
                return {"status": r.status_code, "txt": r.text}
        except requests.RequestException as e:
            last_exc = e
            if i == times:
                raise
        length = max(pause_min, min(pause_cap, pause_base * 2 ** i))
        time.sleep(random.uniform(pause_min, length))
    raise last_exc  # pragma: no cover


def _cm_request(url, query):
    r = _cm_get(url, query)
    _check_status(r["status"])
    return r["txt"]


def _is_generating(txt):
    """Is the answer the notice that the export is being built?"""
    return re.search("generat", txt or "", re.I) is not None


def _check_on_timeout(x):
    if not isinstance(x, str) or x not in ("error", "try-error"):
        raise ClimMobError('options(on_timeout) must be "error" or "try-error".')
    return x


def _get_cm_json(url, query, tries=None, wait=None, has_data=None, on_timeout=None):
    """Request JSON from ClimMob and wait while the export is being built.

    ClimMob builds a project's data export the first time it is requested,
    or after new data arrive, and answers with a notice in the meantime.
    Returns the JSON as text, ``None`` when ``has_data()`` says the project
    has nothing to export, or a :class:`TryError` after all tries when
    ``on_timeout`` is ``"try-error"``.
    """
    tries = _OPTIONS["tries"] if tries is None else tries
    wait = _OPTIONS["wait"] if wait is None else wait
    on_timeout = _check_on_timeout(_OPTIONS["on_timeout"] if on_timeout is None else on_timeout)
    for attempt in range(1, int(tries) + 1):
        txt = _cm_request(url, query)
        if _validate(txt):
            return txt
        if not _is_generating(txt):
            raise ClimMobError("ClimMob returned an unexpected response: "
                               + (txt or "").strip()[:200])
        # a project without registered participants has nothing to export
        if attempt == 1 and callable(has_data) and has_data() is False:
            return None
        if attempt < tries:
            message(f"ClimMob is still preparing the data. Trying again in {wait} "
                    f"seconds (attempt {attempt} of {tries})")
            time.sleep(wait)
    msg = (f"ClimMob is still preparing the data after {tries} attempts. Try again in a "
           "few minutes, or raise options(tries) or options(wait).")
    if on_timeout == "try-error":
        message(msg + " Returning a try-error and moving on.")
        return TryError(msg)
    raise ClimMobError(msg)


# session cache for the project list
_CM_CACHE = {}


def _registration_status(key, server):
    """Registration status of all projects a key can access, kept for
    ``options()["cache"]`` seconds. ``None`` when the server does not
    report it."""
    cid = f"{key} {str(server).lower()}"
    hit = _CM_CACHE.get(cid)
    if hit is not None and time.time() - hit["time"] < _OPTIONS["cache"]:
        return hit["status"]
    url = _set_url(server, "readProjects?Apikey=")
    dat = json.loads(_get_cm_json(url, {"Apikey": key}, on_timeout="error"))
    status = None
    if isinstance(dat, list) and dat and any("project_regstatus" in d for d in dat):
        status = [{"project_code": d.get("project_cod"),
                   "user_owner": (d.get("owner") or {}).get("user_name"),
                   "registration_status": None if d.get("project_regstatus") is None
                   else int(d["project_regstatus"])} for d in dat]
    _CM_CACHE[cid] = {"time": time.time(), "status": status}
    return status


def _registry_count(key, project, userowner, server):
    """Number of registered participants: 0 when registration has not
    started, ``None`` when this cannot be told."""
    url = _set_url(server, "readRegistryData?Body={}&Apikey={}")
    r = _cm_get(url, {"Body": _request_body(project, userowner), "Apikey": key})
    if r["status"] == 401 and re.search("not started", r["txt"] or "", re.I):
        return 0
    if r["status"] != 200 or not _validate(r["txt"]):
        return None
    x = json.loads(r["txt"])
    if not isinstance(x, dict) or "data" not in x:
        return None
    return len(x["data"])


def _project_has_data(key, project, userowner, server):
    """``False`` when the project has no registered participants, ``True``
    when it has, ``None`` when this cannot be told."""
    try:
        status = _registration_status(key, server)
    except Exception:
        status = None
    if status is not None:
        for s in status:
            if s["project_code"] == project and s["user_owner"] == userowner:
                if s["registration_status"] == 0:
                    return False
                break
    try:
        n = _registry_count(key, project, userowner, server)
    except Exception:
        n = None
    if n is None:
        return None
    return n > 0
