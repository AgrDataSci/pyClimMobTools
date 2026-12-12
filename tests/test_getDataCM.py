"""Mirrors tests/testthat/test-getDataCM.R. The API is replaced by a stub
that mimics ClimMob, so these tests run offline."""
import json
import os

import pytest

import pyclimmobtools as cm
from pyclimmobtools import _api


@pytest.fixture(autouse=True)
def _clean():
    old = cm.options()
    _api._CM_CACHE.clear()
    yield
    cm.options(**old)
    _api._CM_CACHE.clear()


def reply(txt, status=200):
    return {"status": status, "txt": txt}


def stub_climmob(url, query):
    """Projects of user 'me': 'empty' never started registration, 'open'
    has registration open and no participants, 'started' has participants.
    readDataOfProject always answers that the export is being built."""
    if "readProjects" in url:
        p = [{"project_cod": c, "project_regstatus": s, "owner": {"user_name": "me"}}
             for c, s in (("empty", 0), ("open", 1), ("started", 1))]
        return reply(json.dumps(p))
    if "readRegistryData" in url:
        project = json.loads(query["Body"])["project_cod"]
        if project == "empty":
            return reply("Registration has not started.", 401)
        if project == "open":
            return reply('{"structure":{},"data":[]}')
        if project == "started":
            return reply('{"structure":{},"data":[{"id":1},{"id":2}]}')
        return reply("There is no project with that code.", 401)
    return reply("ClimMob is starting to generate the data of this project")


@pytest.mark.skipif(not os.environ.get("CLIMMOB_KEY"), reason="CLIMMOB_KEY is not set")
def test_data_from_the_example_project_can_be_read():
    x = cm.getDataCM(os.environ["CLIMMOB_KEY"], "breadwheat", "gosset")
    assert len(x) > 0


def test_request_bodies_are_valid_json_even_with_quotes_in_names():
    b = _api._request_body('my "project"', "user")
    parsed = json.loads(b)
    assert parsed["project_cod"] == 'my "project"'
    assert parsed["user_owner"] == "user"


def test_the_export_notice_is_recognised_and_json_is_not():
    assert _api._is_generating("ClimMob is starting to generate the data of this project")
    assert not _api._is_generating("This Apikey does not exist")
    assert not _api._validate("ClimMob is starting to generate")


def test_a_project_where_registration_never_started_returns_empty(monkeypatch, capsys):
    monkeypatch.setattr(_api, "_cm_get", stub_climmob)
    cm.options(wait=0, tries=3)
    x = cm.getDataCM("key-empty", "empty", "me")
    assert "no associated data" in capsys.readouterr().err
    assert x == []
    cm.getProjectProgress("key-empty", "empty", "me")
    assert "no associated data" in capsys.readouterr().err


def test_a_project_with_registration_open_and_no_participants_returns_empty(monkeypatch, capsys):
    monkeypatch.setattr(_api, "_cm_get", stub_climmob)
    cm.options(wait=0, tries=3)
    x = cm.getDataCM("key-open", "open", "me")
    assert "no associated data" in capsys.readouterr().err
    assert x == []


def test_a_project_with_participants_keeps_waiting_for_the_export(monkeypatch):
    monkeypatch.setattr(_api, "_cm_get", stub_climmob)
    cm.options(wait=0, tries=2)
    with pytest.raises(cm.ClimMobError, match="still preparing"):
        cm.getDataCM("key-started", "started", "me")


def test_a_project_that_cannot_be_checked_keeps_waiting(monkeypatch):
    monkeypatch.setattr(_api, "_cm_get", stub_climmob)
    cm.options(wait=0, tries=2)
    with pytest.raises(cm.ClimMobError, match="still preparing"):
        cm.getDataCM("key-other", "other", "you")


def test_the_project_list_is_requested_once_per_key_in_a_loop(monkeypatch):
    n = {"k": 0}

    def counting(url, query):
        if "readProjects" in url:
            n["k"] += 1
        return stub_climmob(url, query)

    monkeypatch.setattr(_api, "_cm_get", counting)
    cm.options(wait=0, tries=3)
    for _ in range(3):
        cm.getDataCM("key-loop", "empty", "me")
    assert n["k"] == 1


def test_json_that_arrives_after_the_notice_is_returned(monkeypatch):
    n = {"k": 0}

    def later(url, query):
        n["k"] += 1
        return reply("ClimMob is starting to generate the data") if n["k"] == 1 else reply('{"a":1}')

    monkeypatch.setattr(_api, "_cm_get", later)
    assert _api._get_cm_json("u", {}, tries=3, wait=0) == '{"a":1}'


def test_a_refused_request_still_stops_with_a_clear_error(monkeypatch):
    monkeypatch.setattr(_api, "_cm_get", lambda url, query: reply("Forbidden", 403))
    with pytest.raises(cm.ClimMobError, match="refused"):
        _api._get_cm_json("u", {}, tries=1, wait=0)


def test_a_timeout_returns_a_try_error_when_the_option_asks_for_it(monkeypatch, capsys):
    monkeypatch.setattr(_api, "_cm_get", stub_climmob)
    cm.options(wait=0, tries=2, on_timeout="try-error")
    x = cm.getDataCM("key-tryerr", "started", "me")
    assert "Returning a try-error" in capsys.readouterr().err
    assert isinstance(x, cm.TryError)
    assert isinstance(x.condition, cm.ClimMobError)
    assert "still preparing" in str(x.condition)
    assert isinstance(cm.getProjectProgress("key-tryerr", "started", "me"), cm.TryError)


def test_projects_without_data_still_return_an_empty_list_with_the_option(monkeypatch):
    monkeypatch.setattr(_api, "_cm_get", stub_climmob)
    cm.options(wait=0, tries=2, on_timeout="try-error")
    assert cm.getDataCM("key-tryerr-empty", "open", "me") == []


def test_a_loop_keeps_going_past_a_timeout(monkeypatch):
    monkeypatch.setattr(_api, "_cm_get", stub_climmob)
    cm.options(wait=0, tries=2, on_timeout="try-error")
    codes = ["empty", "started", "open"]
    out = [cm.getDataCM("key-tryerr-loop", c, "me") for c in codes]
    assert len(out) == 3
    assert [c for c, o in zip(codes, out) if isinstance(o, cm.TryError)] == ["started"]


def test_an_unknown_on_timeout_value_gives_a_clear_error():
    cm.options(on_timeout="skip")
    with pytest.raises(cm.ClimMobError, match="must be"):
        _api._get_cm_json("u", {}, tries=1, wait=0)


def test_data_are_returned_as_a_data_frame_a_cm_list_or_text(monkeypatch, simulated):
    txt = json.dumps(dict(simulated))
    monkeypatch.setattr(_api, "_cm_get", lambda url, query: reply(txt))
    df = cm.getDataCM("key", "SIMMAIZE", "simuser")
    assert df.shape == (121, 158)
    x = cm.getDataCM("key", "SIMMAIZE", "simuser", as_data_frame=False)
    assert isinstance(x, cm.CM_list)
    assert "ClimMob project: Simulated maize trial" in repr(x)
    assert "Maize" in repr(x)
    assert cm.getDataCM("key", "SIMMAIZE", "simuser", as_text=True) == txt
    long = cm.getDataCM("key", "SIMMAIZE", "simuser", pivot_wider=False)
    assert list(long.columns) == ["id", "moment", "variable", "value"]


def test_the_request_goes_to_the_server_with_the_project_in_the_body(monkeypatch):
    seen = {}

    def spy(url, query):
        seen.update(url=url, query=query)
        return reply("[]")

    monkeypatch.setattr(_api, "_cm_get", spy)
    cm.getDataCM("k", "breadwheat", "gosset", server="AVISA")
    assert seen["url"].startswith("https://avisa.climmob.net/api/readDataOfProject")
    assert json.loads(seen["query"]["Body"]) == {"project_cod": "breadwheat",
                                                 "user_owner": "gosset"}
    assert seen["query"]["Apikey"] == "k"
