#!/usr/bin/env python3

# (C) Copyright 2026 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import numpy as np
import pytest

import earthkit.data.field.cf  # noqa: F401
from earthkit.data import from_source
from earthkit.data.field.cf import (
    AtmosphereHybridSigmaPressureCoordinate,
    ParametricVerticalCoordinate,
    get_parametric_vertical_class,
)
from earthkit.data.utils.testing import earthkit_test_data_file

HYBRID = "atmosphere_hybrid_sigma_pressure_coordinate"
CLS = AtmosphereHybridSigmaPressureCoordinate

# synthetic 3 level model (4 half levels)
A3 = np.array([0.0, 2000.0, 1000.0, 0.0])
B3 = np.array([0.0, 0.0, 0.5, 1.0])


@pytest.fixture(scope="module")
def ml_fieldlist():
    return from_source("file", earthkit_test_data_file("ml_data.grib")).to_fieldlist()


@pytest.fixture(scope="module")
def l137(ml_fieldlist):
    A, B = ml_fieldlist[0].vertical.coefficients()
    return np.asarray(A), np.asarray(B)


# ---------------------------------------------------------------------------
# registration and constructor
# ---------------------------------------------------------------------------


def test_cf_hybrid_registered():
    assert get_parametric_vertical_class(HYBRID) is CLS
    assert issubclass(CLS, ParametricVerticalCoordinate)
    assert CLS.STANDARD_NAME == HYBRID
    assert CLS.COMPUTED_STANDARD_NAME == "air_pressure"
    assert CLS.TERMS == ("a", "b", "ps", "p0", "ap")


def test_cf_hybrid_constructor():
    ap = [1.0, 2.0, 3.0]
    b = [0.1, 0.2, 0.3]
    c = CLS(ap, b, levels=[3, 1, 2], p0=1000.0, ps_name="sp")
    assert len(c) == 3
    assert c.ap.dtype == np.float64
    assert c.b.dtype == np.float64
    assert c.levels.dtype.kind == "i"
    np.testing.assert_array_equal(c.ap, ap)
    np.testing.assert_array_equal(c.b, b)
    np.testing.assert_array_equal(c.levels, [3, 1, 2])
    assert c.ap_bnds is None
    assert c.b_bnds is None
    assert c.p0 == 1000.0
    assert c.ps_name == "sp"

    c = CLS(ap, b)
    assert c.levels is None
    assert c.p0 == 100000.0
    assert c.ps_name == "ps"

    # inputs are copied and the stored arrays are read-only
    ap_in = np.array(ap)
    c = CLS(ap_in, b)
    ap_in[0] = 99.0
    assert c.ap[0] == 1.0
    with pytest.raises(ValueError):
        c.ap[0] = 5.0

    with pytest.raises(AttributeError):
        c.ap = [1.0, 2.0, 3.0]


def test_cf_hybrid_positive():
    assert CLS([1.0], [0.5]).positive == "down"
    assert CLS([1.0], [0.5], positive="up").positive == "up"
    # case-insensitive, stored lower-case
    assert CLS([1.0], [0.5], positive="UP").positive == "up"
    assert CLS([1.0], [0.5], positive="Down").positive == "down"
    assert "positive='up'" in repr(CLS([1.0], [0.5], positive="up"))

    with pytest.raises(AttributeError):
        CLS([1.0], [0.5]).positive = "up"

    for bad in ("sideways", "", None, 1):
        with pytest.raises(ValueError, match="positive"):
            CLS([1.0], [0.5], positive=bad)
        with pytest.raises(ValueError, match="positive"):
            CLS.from_half_levels(A3, B3, positive=bad)


def test_cf_hybrid_positive_from_half_levels():
    assert CLS.from_half_levels(A3, B3).positive == "down"
    c = CLS.from_half_levels(A3, B3, positive="Up")
    assert c.positive == "up"
    # the half levels are in level order: level 1 is between half levels 0 and 1
    np.testing.assert_array_equal(c.ap_bnds, [[0.0, 2000.0], [2000.0, 1000.0], [1000.0, 0.0]])


@pytest.mark.parametrize(
    "kwargs,match",
    [
        ({"ap": [[1.0, 2.0]], "b": [[0.1, 0.2]]}, "1D"),
        ({"ap": [1.0, 2.0], "b": [0.1]}, "shape"),
        ({"ap": [], "b": []}, "At least one"),
        ({"ap": [1.0, 2.0], "b": [0.1, 0.2], "ap_bnds": [[0.0, 1.0], [1.0, 2.0]]}, "together"),
        ({"ap": [1.0, 2.0], "b": [0.1, 0.2], "b_bnds": [[0.0, 1.0], [1.0, 2.0]]}, "together"),
        (
            {"ap": [1.0, 2.0], "b": [0.1, 0.2], "ap_bnds": [0.0, 1.0], "b_bnds": [0.0, 1.0]},
            "2D",
        ),
        (
            {"ap": [1.0, 2.0], "b": [0.1, 0.2], "ap_bnds": [[0.0, 1.0]] * 3, "b_bnds": [[0.0, 1.0]] * 3},
            "shape",
        ),
        ({"ap": [1.0, 2.0], "b": [0.1, 0.2], "levels": [1, 2, 3]}, "shape"),
        ({"ap": [1.0, 2.0], "b": [0.1, 0.2], "levels": [1, 1]}, "duplicates"),
        ({"ap": [1.0, 2.0], "b": [0.1, 0.2], "levels": [1.5, 2.0]}, "integers"),
        ({"ap": [1.0, 2.0], "b": [0.1, 0.2], "levels": [[1, 2]]}, "1D"),
        ({"ap": ["a", "b"], "b": [0.1, 0.2]}, "numeric"),
    ],
)
def test_cf_hybrid_constructor_errors(kwargs, match):
    with pytest.raises(ValueError, match=match):
        CLS(**kwargs)


# ---------------------------------------------------------------------------
# from_half_levels
# ---------------------------------------------------------------------------


def test_cf_hybrid_from_half_levels():
    c = CLS.from_half_levels(A3, B3)
    assert len(c) == 3
    np.testing.assert_array_equal(c.levels, [1, 2, 3])
    np.testing.assert_allclose(c.ap, [1000.0, 1500.0, 500.0])
    np.testing.assert_allclose(c.b, [0.0, 0.25, 0.75])
    np.testing.assert_array_equal(c.ap_bnds, [[0.0, 2000.0], [2000.0, 1000.0], [1000.0, 0.0]])
    np.testing.assert_array_equal(c.b_bnds, [[0.0, 0.0], [0.0, 0.5], [0.5, 1.0]])
    # the earthkit output default, unlike the constructor default
    assert c.p0 == 101325.0
    assert CLS([1000.0], [0.5]).p0 == 100000.0


def test_cf_hybrid_from_half_levels_kwargs():
    c = CLS.from_half_levels(A3, B3, p0=1.0e5, ps_name="sp")
    assert c.p0 == 1.0e5
    assert c.ps_name == "sp"


def test_cf_hybrid_from_half_levels_subset():
    c = CLS.from_half_levels(A3, B3, levels=[3, 1])
    np.testing.assert_array_equal(c.levels, [3, 1])
    np.testing.assert_allclose(c.ap, [500.0, 1000.0])
    np.testing.assert_allclose(c.b, [0.75, 0.0])
    np.testing.assert_array_equal(c.ap_bnds, [[1000.0, 0.0], [0.0, 2000.0]])
    np.testing.assert_array_equal(c.b_bnds, [[0.5, 1.0], [0.0, 0.0]])


@pytest.mark.parametrize("levels", [[0, 1], [1, 4], [1, 1], [-1], [], [1.5]])
def test_cf_hybrid_from_half_levels_bad_levels(levels):
    with pytest.raises(ValueError):
        CLS.from_half_levels(A3, B3, levels=levels)


def test_cf_hybrid_from_half_levels_bad_coeffs():
    with pytest.raises(ValueError):
        CLS.from_half_levels(A3, B3[:-1])
    with pytest.raises(ValueError):
        CLS.from_half_levels([0.0], [0.0])
    with pytest.raises(ValueError):
        CLS.from_half_levels([[0.0, 1.0]], [[0.0, 1.0]])


def test_cf_hybrid_l137_roundtrip(ml_fieldlist, l137):
    A, B = l137
    assert len(A) == 138

    # the coefficients of the GRIB fields
    params = ml_fieldlist[0].vertical._coefficients
    c = CLS.from_half_levels(*params.coefficients())
    assert len(c) == 137
    np.testing.assert_array_equal(c.levels, np.arange(1, 138))

    A1, B1 = c.half_level_coefficients()
    np.testing.assert_array_equal(A1, A)
    np.testing.assert_array_equal(B1, B)

    # level 137 is bounded by the last two half levels and the surface has b=1
    np.testing.assert_array_equal(c.b_bnds[-1], B[-2:])
    assert c.b_bnds[-1, 1] == 1.0


# ---------------------------------------------------------------------------
# half_level_coefficients
# ---------------------------------------------------------------------------


def test_cf_hybrid_half_level_coefficients():
    c = CLS.from_half_levels(A3, B3)
    A, B = c.half_level_coefficients()
    np.testing.assert_array_equal(A, A3)
    np.testing.assert_array_equal(B, B3)


def test_cf_hybrid_half_level_coefficients_unsorted_levels():
    c = CLS.from_half_levels(A3, B3, levels=[2, 3, 1])
    A, B = c.half_level_coefficients()
    np.testing.assert_array_equal(A, A3)
    np.testing.assert_array_equal(B, B3)


def test_cf_hybrid_levels_none_contiguous_chain():
    ap_bnds = np.stack([A3[:-1], A3[1:]], axis=1)
    b_bnds = np.stack([B3[:-1], B3[1:]], axis=1)
    c = CLS(ap_bnds.mean(axis=1), b_bnds.mean(axis=1), ap_bnds=ap_bnds, b_bnds=b_bnds)
    assert c.levels is None
    A, B = c.half_level_coefficients()
    np.testing.assert_array_equal(A, A3)
    np.testing.assert_array_equal(B, B3)

    # the provisional numbering is the level numbering of the whole model
    np.testing.assert_array_equal(c.level_numbers(), [1, 2, 3])


def test_cf_hybrid_levels_none_not_contiguous():
    ap_bnds = np.array([[0.0, 2000.0], [1000.0, 500.0]])
    b_bnds = np.array([[0.0, 0.0], [0.0, 1.0]])
    c = CLS([1000.0, 750.0], [0.0, 0.5], ap_bnds=ap_bnds, b_bnds=b_bnds)
    with pytest.raises(ValueError, match="not contiguous"):
        c.half_level_coefficients()

    # contiguous in ap but not in b
    ap_bnds = np.array([[0.0, 2000.0], [2000.0, 500.0]])
    c = CLS([1000.0, 750.0], [0.0, 0.5], ap_bnds=ap_bnds, b_bnds=b_bnds + [[0.0, 0.1], [0.0, 0.0]])
    with pytest.raises(ValueError, match="b bounds are not contiguous"):
        c.half_level_coefficients()


def test_cf_hybrid_cannot_rebuild_without_bounds():
    c = CLS([1000.0, 1500.0], [0.0, 0.25], levels=[1, 2])
    with pytest.raises(ValueError, match="no bounds"):
        c.half_level_coefficients()


def test_cf_hybrid_subset_cannot_rebuild(l137):
    A, B = l137
    c = CLS.from_half_levels(A, B, levels=[1, 50, 137])
    assert len(c) == 3
    with pytest.raises(ValueError, match="levels must be exactly"):
        c.half_level_coefficients()

    # the full level pressure of the subset increases with the level number
    p = c.ap + c.b * 101325.0
    assert p.shape == (3,)
    assert np.all(np.diff(p) > 0)


# ---------------------------------------------------------------------------
# completeness rule and level_numbers
# ---------------------------------------------------------------------------


def _unknown_levels(model):
    """Same levels and bounds with unknown level numbers (provisional numbering by array order)."""
    return CLS(model.ap, model.b, ap_bnds=model.ap_bnds, b_bnds=model.b_bnds, positive=model.positive, p0=model.p0)


def test_cf_hybrid_complete_known_and_unknown_levels(l137):
    A, B = l137
    for c in (CLS.from_half_levels(A, B), _unknown_levels(CLS.from_half_levels(A, B))):
        A1, B1 = c.half_level_coefficients()
        np.testing.assert_array_equal(A1, A)
        np.testing.assert_array_equal(B1, B)
        np.testing.assert_array_equal(c.level_numbers(), np.arange(1, 138))
        assert c.level_numbers().dtype.kind == "i"

    # the provisional numbering is not a known level numbering
    assert _unknown_levels(CLS.from_half_levels(A, B)).levels is None


@pytest.mark.parametrize(
    "levels,known_match,unknown_match",
    [
        # prefix: contiguous from the top, but the last half level is not the surface
        ([1, 2], "surface", "surface"),
        (list(range(1, 51)), "surface", "surface"),
        # suffix: ends at the surface, but it is not the whole model (the half level at its top has b > 0)
        ([136, 137], "levels must be exactly", "not a model top"),
        (list(range(100, 138)), "levels must be exactly", "not a model top"),
        # interior
        ([50, 51], "levels must be exactly", "surface"),
        (list(range(50, 100)), "levels must be exactly", "surface"),
    ],
)
def test_cf_hybrid_contiguous_subset_cannot_rebuild(l137, levels, known_match, unknown_match):
    A, B = l137
    known = CLS.from_half_levels(A, B, levels=levels)

    # known levels
    with pytest.raises(ValueError, match=known_match):
        known.half_level_coefficients()
    # the known levels are always returned
    np.testing.assert_array_equal(known.level_numbers(), levels)

    # unknown levels: the numbering is not supported by the evidence
    unknown = _unknown_levels(known)
    assert unknown.levels is None
    with pytest.raises(ValueError, match=unknown_match):
        unknown.half_level_coefficients()
    assert unknown.level_numbers() is None


def test_cf_hybrid_prefix_known_levels_1_2_message(l137):
    # levels [1, 2] are "exactly 1..N" for N=2, the surface check is what rejects them
    c = CLS.from_half_levels(*l137, levels=[1, 2])
    with pytest.raises(ValueError, match="not the surface"):
        c.half_level_coefficients()


def test_cf_hybrid_non_contiguous_subset_cannot_rebuild(l137):
    A, B = l137
    known = CLS.from_half_levels(A, B, levels=[1, 50, 137])
    with pytest.raises(ValueError, match="levels must be exactly"):
        known.half_level_coefficients()

    unknown = _unknown_levels(known)
    with pytest.raises(ValueError, match="not contiguous"):
        unknown.half_level_coefficients()
    assert unknown.level_numbers() is None

    # even with known levels 1..N, the bounds must be contiguous
    ap_bnds = np.array([[0.0, 2000.0], [1000.0, 0.0]])
    b_bnds = np.array([[0.0, 0.0], [0.5, 1.0]])
    c = CLS([1000.0, 500.0], [0.0, 0.75], ap_bnds=ap_bnds, b_bnds=b_bnds, levels=[1, 2])
    with pytest.raises(ValueError, match="not contiguous"):
        c.half_level_coefficients()


@pytest.mark.parametrize("top", [50.0, 2000.0, 1.0e-7, 1.0e-3])
def test_cf_hybrid_non_zero_top(top):
    # a model whose top is not at zero pressure (b=0, ap>0, e.g. 50 Pa in the CMIP model CanESM5)
    A = np.array([top, 2000.0, 1000.0, 0.0])
    known = CLS.from_half_levels(A, B3)
    unknown = _unknown_levels(known)
    assert unknown.levels is None

    for c in (known, unknown):
        A1, B1 = c.half_level_coefficients()
        assert len(A1) == len(c) + 1
        np.testing.assert_array_equal(A1, A)
        np.testing.assert_array_equal(B1, B3)
        np.testing.assert_array_equal(c.level_numbers(), [1, 2, 3])
        assert c.level_numbers().dtype.kind == "i"


def test_cf_hybrid_non_zero_top_b_tolerance():
    A = np.array([50.0, 2000.0, 1000.0, 0.0])

    # b at the top is zero within 1e-9
    B = np.array([1.0e-10, 0.0, 0.5, 1.0])
    unknown = _unknown_levels(CLS.from_half_levels(A, B))
    np.testing.assert_array_equal(unknown.level_numbers(), [1, 2, 3])
    np.testing.assert_array_equal(unknown.half_level_coefficients()[1], B)

    B = np.array([1.0e-8, 0.0, 0.5, 1.0])
    unknown = _unknown_levels(CLS.from_half_levels(A, B))
    assert unknown.level_numbers() is None
    with pytest.raises(ValueError, match="not a model top"):
        unknown.half_level_coefficients()


@pytest.mark.parametrize(
    "A_top,B_top",
    [
        (0.0, 0.1),  # a zero pressure top, but b is not zero
        (50.0, 0.1),
        (50.0, 0.5),
        (50.0, -0.1),
        (-1.0, 0.0),  # b is zero, but the pressure is negative
    ],
)
def test_cf_hybrid_top_not_a_model_top(A_top, B_top):
    A = np.array([A_top, 2000.0, 1000.0, 0.0])
    B = np.array([B_top, 0.1, 0.5, 1.0])

    # unknown levels: the half level at the top end must be a model top
    unknown = _unknown_levels(CLS.from_half_levels(A, B))
    assert unknown.level_numbers() is None
    with pytest.raises(ValueError, match="not a model top"):
        unknown.half_level_coefficients()

    # known levels 1..N are accepted, the top is not checked
    known = CLS.from_half_levels(A, B)
    A1, B1 = known.half_level_coefficients()
    np.testing.assert_array_equal(A1, A)
    np.testing.assert_array_equal(B1, B)
    np.testing.assert_array_equal(known.level_numbers(), [1, 2, 3])


def test_cf_hybrid_non_zero_top_still_needs_the_surface():
    # a model top with b=0 is not enough, the other end must be the surface
    A = np.array([50.0, 2000.0, 1000.0, 10.0])
    unknown = _unknown_levels(CLS.from_half_levels(A, B3))
    assert unknown.level_numbers() is None
    with pytest.raises(ValueError, match="not the surface"):
        unknown.half_level_coefficients()

    # a prefix of a model whose top is not at zero pressure
    B = np.array([0.0, 0.0, 0.5, 0.8])
    unknown = _unknown_levels(CLS.from_half_levels(np.array([50.0, 2000.0, 1000.0, 500.0]), B))
    assert unknown.level_numbers() is None
    with pytest.raises(ValueError, match="not the surface"):
        unknown.half_level_coefficients()

    # not contiguous
    ap_bnds = np.array([[50.0, 2000.0], [1000.0, 0.0]])
    b_bnds = np.array([[0.0, 0.0], [0.5, 1.0]])
    unknown = CLS([1025.0, 500.0], [0.0, 0.75], ap_bnds=ap_bnds, b_bnds=b_bnds)
    assert unknown.level_numbers() is None
    with pytest.raises(ValueError, match="not contiguous"):
        unknown.half_level_coefficients()


def test_cf_hybrid_non_zero_top_positive_up():
    # positive up: level 1 is at the surface, the half levels are ordered from the surface
    A = np.array([50.0, 2000.0, 1000.0, 0.0])
    known = CLS.from_half_levels(A[::-1], B3[::-1], positive="up")
    unknown = _unknown_levels(known)
    assert unknown.levels is None

    # the half levels are not rebuilt for positive up, but the complete model has level numbers
    for c in (known, unknown):
        with pytest.raises(ValueError, match="positive"):
            c.half_level_coefficients()
        np.testing.assert_array_equal(c.level_numbers(), [1, 2, 3])

    # the model top is at the other end for "up" and must have b=0
    B_top = np.array([0.1, 0.1, 0.5, 1.0])
    unknown = _unknown_levels(CLS.from_half_levels(A[::-1], B_top[::-1], positive="up"))
    assert unknown.level_numbers() is None

    # the surface must be at the first half level for "up"
    unknown = _unknown_levels(CLS.from_half_levels(A, B3, positive="up"))
    assert unknown.level_numbers() is None


def test_cf_hybrid_unknown_levels_suffix_taken_for_the_whole_model(l137):
    # Accepted risk: without level numbers a suffix of a model whose upper half levels have b=0 cannot be
    # told apart from the whole model. In L137 b is 0 on the half levels 0..53.
    A, B = l137
    assert np.all(B[:54] == 0.0)
    assert B[54] > 0.0

    known = CLS.from_half_levels(A, B, levels=list(range(30, 138)))
    with pytest.raises(ValueError, match="levels must be exactly"):
        known.half_level_coefficients()
    np.testing.assert_array_equal(known.level_numbers(), np.arange(30, 138))

    unknown = _unknown_levels(known)
    assert unknown.levels is None
    np.testing.assert_array_equal(unknown.level_numbers(), np.arange(1, 109))
    A1, B1 = unknown.half_level_coefficients()
    np.testing.assert_array_equal(A1, A[29:])
    np.testing.assert_array_equal(B1, B[29:])

    # the last suffix that is affected starts at level 54 (its upper half level 53 has b=0)
    unknown = _unknown_levels(CLS.from_half_levels(A, B, levels=list(range(54, 138))))
    np.testing.assert_array_equal(unknown.level_numbers(), np.arange(1, 85))
    unknown = _unknown_levels(CLS.from_half_levels(A, B, levels=list(range(55, 138))))
    assert unknown.level_numbers() is None
    with pytest.raises(ValueError, match="not a model top"):
        unknown.half_level_coefficients()


def test_cf_hybrid_provisional_top(l137):
    A, B = l137

    # the whole model
    assert _unknown_levels(CLS.from_half_levels(A, B)).provisional_top() == (0.0, 0.0)

    # a model whose top is not at zero pressure
    A_top = np.array([50.0, 2000.0, 1000.0, 0.0])
    assert _unknown_levels(CLS.from_half_levels(A_top, B3)).provisional_top() == (50.0, 0.0)

    # the lowest levels of a model whose upper half levels have b=0 are taken for the whole model: the top is
    # then the half level above the first level
    for first in (30, 54):
        unknown = _unknown_levels(CLS.from_half_levels(A, B, levels=list(range(first, 138))))
        assert unknown.provisional_top() == (A[first - 1], 0.0)
    assert A[29] > 1000.0


def test_cf_hybrid_provisional_top_from_xarray(l137):
    # the levels are numbered by ascending coordinate value whatever the order of the dataset: the top is the
    # half level of the first level, not the first one of the dataset
    A, B = l137
    ds = CLS.from_half_levels(A, B, levels=list(range(30, 138))).encode().drop_vars("level")
    assert "level" not in ds.coords

    for d in (ds, ds.isel(level=slice(None, None, -1))):
        c = CLS.from_xarray(d, "eta")
        assert c.levels is None
        np.testing.assert_array_equal(c.level_numbers(), np.arange(1, 109) if d is ds else np.arange(108, 0, -1))
        assert c.provisional_top() == (A[29], 0.0)


def test_cf_hybrid_provisional_top_none(l137):
    A, B = l137

    # known levels, even those that are the whole model
    assert CLS.from_half_levels(A, B).provisional_top() is None
    assert CLS.from_half_levels(A, B, levels=list(range(30, 138))).provisional_top() is None

    # the evidence for the provisional numbering does not hold: there is no numbering
    for levels in ([136, 137], list(range(55, 138)), list(range(1, 51)), list(range(50, 100)), [1, 50, 137]):
        unknown = _unknown_levels(CLS.from_half_levels(A, B, levels=levels))
        assert unknown.level_numbers() is None
        assert unknown.provisional_top() is None

    # no bounds
    assert CLS([1.0, 2.0], [0.0, 0.5]).provisional_top() is None


def test_cf_hybrid_provisional_top_positive_up():
    # positive up: level 1 is at the surface and the half levels are ordered from the surface to the model top
    A = np.array([50.0, 2000.0, 1000.0, 0.0])
    unknown = _unknown_levels(CLS.from_half_levels(A[::-1], B3[::-1], positive="up"))
    np.testing.assert_array_equal(unknown.level_numbers(), [1, 2, 3])
    assert unknown.provisional_top() == (50.0, 0.0)

    # the model top must have b=0, at the other end than for "down"
    unknown = _unknown_levels(CLS.from_half_levels(A, B3, positive="up"))
    assert unknown.level_numbers() is None
    assert unknown.provisional_top() is None


@pytest.mark.parametrize(
    "A,B",
    [
        (np.array([0.0, 2000.0, 1000.0, 1.0]), B3),  # ap not 0 at the surface
        (np.array([0.0, 2000.0, 1000.0, 0.0]), np.array([0.0, 0.0, 0.5, 0.9])),  # b not 1 at the surface
    ],
)
def test_cf_hybrid_surface_required(A, B):
    known = CLS.from_half_levels(A, B)
    with pytest.raises(ValueError, match="not the surface"):
        known.half_level_coefficients()
    assert _unknown_levels(known).level_numbers() is None


def test_cf_hybrid_surface_tolerance():
    A = np.array([0.0, 2000.0, 1000.0, 1.0e-7])
    B = np.array([0.0, 0.0, 0.5, 1.0 - 1.0e-10])
    A1, B1 = CLS.from_half_levels(A, B).half_level_coefficients()
    np.testing.assert_array_equal(A1, A)
    np.testing.assert_array_equal(B1, B)

    with pytest.raises(ValueError, match="not the surface"):
        CLS.from_half_levels(A + [0, 0, 0, 1.0e-5], B).half_level_coefficients()
    with pytest.raises(ValueError, match="not the surface"):
        CLS.from_half_levels(A, B - [0, 0, 0, 1.0e-8]).half_level_coefficients()


def test_cf_hybrid_positive_up_cannot_rebuild():
    # level 1 at the surface
    A = np.array([0.0, 0.0, 0.0])
    B = np.array([1.0, 0.5, 0.0])
    known = CLS.from_half_levels(A, B, positive="up")
    unknown = _unknown_levels(known)

    for c in (known, unknown):
        with pytest.raises(ValueError, match="positive"):
            c.half_level_coefficients()

    # the complete model still has level numbers
    np.testing.assert_array_equal(known.level_numbers(), [1, 2])
    np.testing.assert_array_equal(unknown.level_numbers(), [1, 2])
    assert unknown.levels is None

    # the surface must be at the other end for "up"
    wrong = _unknown_levels(CLS.from_half_levels(A3, B3, positive="up"))
    assert wrong.level_numbers() is None


def test_cf_hybrid_level_numbers_known_levels():
    c = CLS.from_half_levels(A3, B3, levels=[3, 1])
    np.testing.assert_array_equal(c.level_numbers(), [3, 1])
    c = CLS.from_half_levels(A3, B3, levels=[3, 1], positive="up")
    np.testing.assert_array_equal(c.level_numbers(), [3, 1])
    # no bounds are needed for known levels
    c = CLS([1.0, 2.0], [0.1, 0.2], levels=[2, 1])
    np.testing.assert_array_equal(c.level_numbers(), [2, 1])
    # unknown levels without bounds
    assert CLS([1.0, 2.0], [0.1, 0.2]).level_numbers() is None


def test_cf_hybrid_l137_full_and_half_level_values(l137):
    # the full level values are the means of the half level values (IFS convention)
    A, B = l137
    c = CLS.from_half_levels(A, B)
    ps = 101325.0

    p = c.ap + c.b * ps
    assert p.shape == (137,)
    assert p[-1] < ps
    assert p[-1] == pytest.approx(ps, rel=1e-2)
    assert np.all(np.diff(p) > 0)

    ph = c.ap_bnds + c.b_bnds * ps
    assert ph.shape == (137, 2)
    assert ph[0, 0] == 0.0
    assert ph[-1, 1] == pytest.approx(ps)
    assert np.all(np.diff(ph[:, 1]) > 0)
    np.testing.assert_allclose(p, ph.mean(axis=1))
