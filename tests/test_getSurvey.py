"""Mirrors tests/testthat/test-getSurvey.R."""
import json

import pytest

import pyclimmobtools as cm
from pyclimmobtools import _api


def test_the_request_goes_to_the_chosen_server_with_the_project_in_the_body(monkeypatch):
    seen = {}

    def spy(url, query):
        seen.update(url=url, query=query)
        return {"status": 200,
                "txt": '[{"question_name":"overallperf","question_desc":"Overall"}]'}

    monkeypatch.setattr(_api, "_cm_get", spy)
    x = cm.getSurvey("key", project="breadwheat", userowner="gosset", language="en",
                     server="1000farms")
    assert x["question_name"].tolist() == ["overallperf"]
    assert seen["url"].startswith("https://1000farms.climmob.net/api/getListOfQuestionsByProject")
    body = json.loads(seen["query"]["Body"])
    assert body == {"user_owner": "gosset", "project_cod": "breadwheat", "lang_code": "en"}


def test_the_default_server_is_climmob3(monkeypatch):
    seen = {}

    def spy(url, query):
        seen["url"] = url
        return {"status": 200, "txt": '[{"question_name":"q1"}]'}

    monkeypatch.setattr(_api, "_cm_get", spy)
    cm.getSurvey("key", "p", "u", "en")
    assert seen["url"].startswith("https://climmob.net/climmob3/api/")


def test_nested_fields_are_flattened(monkeypatch):
    monkeypatch.setattr(_api, "_cm_get", lambda url, query: {
        "status": 200, "txt": '[{"question_name":"q1","options":{"code":1,"label":"Yes"}}]'})
    x = cm.getSurvey("key", "p", "u", "en")
    assert list(x.columns) == ["question_name", "options.code", "options.label"]


def test_a_server_error_returns_none_with_a_message(monkeypatch, capsys):
    monkeypatch.setattr(_api, "_cm_get", lambda url, query: {
        "status": 401, "txt": "This Apikey does not exist"})
    assert cm.getSurvey("key", "p", "u", "en") is None
    assert "HTTP 401" in capsys.readouterr().err


def test_a_response_that_is_not_json_returns_none_with_a_message(monkeypatch, capsys):
    monkeypatch.setattr(_api, "_cm_get", lambda url, query: {"status": 200,
                                                              "txt": "Internal error"})
    assert cm.getSurvey("key", "p", "u", "en") is None
    assert "unexpected response" in capsys.readouterr().err


def test_a_connection_failure_returns_none_with_a_message(monkeypatch, capsys):
    def fail(url, query):
        raise OSError("Timeout was reached")

    monkeypatch.setattr(_api, "_cm_get", fail)
    assert cm.getSurvey("key", "p", "u", "en") is None
    assert "Could not reach" in capsys.readouterr().err
