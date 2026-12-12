"""Mirrors tests/testthat/test-getProjectsCM.R."""
import json
import os

import pandas as pd
import pytest

import pyclimmobtools as cm
from pyclimmobtools import _api


@pytest.mark.skipif(not os.environ.get("CLIMMOB_KEY"), reason="CLIMMOB_KEY is not set")
def test_projects_are_listed_with_a_valid_key():
    assert cm.getProjectsCM(os.environ["CLIMMOB_KEY"]) is not None


def test_projects_carry_their_registration_and_assessment_status(monkeypatch):
    def stub(url, query):
        p = [{"project_id": pid, "project_cod": cod, "project_name": name,
              "project_pi": "PI", "project_piemail": "pi@example.org", "project_tags": "",
              "project_numobs": nobs, "project_cnty": "TZ",
              "project_creationdate": "2026-01-01 00:00:00",
              "project_regstatus": reg, "project_assstatus": ass,
              "owner": {"user_name": "me"}}
             for pid, cod, name, nobs, reg, ass in (("a1", "empty", "Empty", 30, 0, 0),
                                                    ("b2", "started", "Started", 50, 2, 1))]
        return {"status": 200, "txt": json.dumps(p)}

    monkeypatch.setattr(_api, "_cm_get", stub)
    p = cm.getProjectsCM("key")
    assert p["registration_status"].tolist() == [0, 2]
    assert p["assessment_status"].tolist() == [0, 1]
    assert list(p.columns) == ["project_id", "project_code", "project_name", "coordinator",
                               "user_owner", "email", "keywords", "npackages", "country",
                               "creation_date", "registration_status", "assessment_status",
                               "server"]
    assert p["creation_date"].iloc[0] == pd.Timestamp("2026-01-01")
    assert p["server"].tolist() == ["climmob3", "climmob3"]


def test_a_key_without_projects_gives_a_message_and_returns_none(monkeypatch, capsys):
    monkeypatch.setattr(_api, "_cm_get", lambda url, query: {"status": 200, "txt": "[]"})
    p = cm.getProjectsCM("key")
    assert "No project" in capsys.readouterr().err
    assert p is None
