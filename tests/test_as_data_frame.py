"""as_data_frame() against as.data.frame() of a CM_list in R, on the
simulated project and on its copy with edge cases (packages that were never
registered, a (0, 0) point, missing points, ties, items not observed and
comparisons with the local variety)."""
import pandas as pd
import pytest

import pyclimmobtools as cm
from conftest import assert_frame_matches, load_project

CASES = [("simulated-maize", "simulated"), ("simulated-maize-edge", "edge")]


@pytest.mark.parametrize("name,key", CASES)
def test_wide_format_matches_r(ref, name, key):
    x = load_project(name)
    assert_frame_matches(cm.as_data_frame(x), ref[key]["wide"])


@pytest.mark.parametrize("name,key", CASES)
def test_long_format_matches_r(ref, name, key):
    x = load_project(name)
    assert_frame_matches(cm.as_data_frame(x, pivot_wider=False), ref[key]["long"])


@pytest.mark.parametrize("name,key", CASES)
def test_raw_names_match_r(ref, name, key):
    x = load_project(name)
    assert_frame_matches(cm.as_data_frame(x, tidynames=False), ref[key]["untidy"])


def test_the_method_and_the_function_agree(simulated):
    pd.testing.assert_frame_equal(simulated.as_data_frame(), cm.as_data_frame(simulated))


def test_a_project_with_one_row_has_no_data(simulated, capsys):
    x = cm.CM_list(dict(simulated))
    x["data"] = x["data"][:1]
    out = cm.as_data_frame(x)
    assert out.empty
    assert "has no associated data" in capsys.readouterr().err


def test_codes_become_labels_and_answers_become_letters(simulated):
    df = cm.as_data_frame(simulated)
    assert set(df["registration_gender1"].dropna()) <= {"Woman", "Man", "Prefer Not To Respond"}
    assert set(df["vegetative_germination_pos"].dropna()) <= {"A", "B", "C", "Tie",
                                                               "Not observed"}


def test_comparisons_with_the_local_item_become_better_or_worse(edge):
    df = cm.as_data_frame(edge)
    assert set(df["agronomicperformance_item_A_vs_local"].dropna()) == {"Better", "Worse"}


def test_packages_without_registration_are_kept(edge):
    df = cm.as_data_frame(edge)
    assert len(df) == 121
    assert df.loc[df["package_id"] == 121, "registration_submitted_by"].isna().all()
