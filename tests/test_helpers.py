"""Internal helpers against R."""
import numpy as np

from pyclimmobtools import _api, _r
from pyclimmobtools.design import _smart_round


def test_title_case_matches_r(ref):
    x = ["prefer not to respond", "éclair à ñu b", "two  spaces", "x"]
    assert [_r.title_case(s) for s in x] == ref["helpers"]["title_case"]


def test_server_urls_match_r(ref):
    assert [_api._set_url("climmob3", "readProjects?Apikey="), _api._set_url("AVISA", "v1"),
            _api._set_url("1000farms", "v1"),
            _api._set_url("http://localhost:8000", "v1")] == ref["helpers"]["set_url"]


def test_numbers_are_written_as_r_writes_them(ref):
    f = [_r.format_real(v) for v in [0.6904, 35.5217, 1500, 24, 1e5, 123456, 0.0001, 1 / 3,
                                     -2.5]]
    f += [_r.format_value(100000, "integer"), _r.format_real(1e-20),
          _r.format_real(123456789.123)]
    assert f == ref["helpers"]["format"]
    ac = [_r.as_character_value(v, "numeric")
          for v in [0.6904, 1e5, 1 / 3, 24, 0.0001, 123456789.123, 1e15, -0.5]]
    assert ac == ref["helpers"]["as_character"]


def test_smart_round_matches_r(ref):
    for case in ref["smart_round"]:
        assert _smart_round(np.array(case["x"], dtype=float)).tolist() == case["y"]
