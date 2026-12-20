#!/usr/bin/env python3

# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

"""Tests for the ``surface_pressure`` option of the xr_engine profile.

The option is stored in the profile and the engine uses it to find the surface
pressure variable for the ``ps`` term of the hybrid vertical coordinate. The handling
of the option by the profile is tested here, and so is the way the option reaches the
engine on every route (through the surface pressure variable that is used by the hybrid
vertical coordinate). The search for the surface pressure variable is tested in more
detail in ``test_xr_engine_hybrid.py``.
"""

import copy
import warnings

import numpy as np
import pytest
import xarray as xr

import earthkit.data as ekd
from earthkit.data.field.cf import parse_formula_terms
from earthkit.data.xr_engine.profile import PROFILE_CONF, Profile, normalise_surface_pressure

# the default as it is in profiles/defaults.yaml
DEFAULT_CONF = {
    "lnsp": [
        {"metadata.paramId": 152},
        {"parameter.variable": "lnsp"},
    ],
    "sp": [
        {"parameter.standard_name": "surface_air_pressure"},
        {"metadata.paramId": 134},
        {"parameter.variable": "sp"},
    ],
}

# the normalised form of the default: ordered (kind, [conditions]) tuples
DEFAULT = [
    ("lnsp", [{"metadata.paramId": 152}, {"parameter.variable": "lnsp"}]),
    (
        "sp",
        [
            {"parameter.standard_name": "surface_air_pressure"},
            {"metadata.paramId": 134},
            {"parameter.variable": "sp"},
        ],
    ),
]

# user values and their normalised form
CUSTOM = [
    # a dict is a single condition
    ({"sp": {"parameter.variable": "my_sp"}}, [("sp", [{"parameter.variable": "my_sp"}])]),
    ({"lnsp": {"parameter.variable": "my_lnsp"}}, [("lnsp", [{"parameter.variable": "my_lnsp"}])]),
    # all the keys of a condition are in the same dict
    (
        {"sp": {"metadata.paramId": 134, "vertical.level_type": "surface"}},
        [("sp", [{"metadata.paramId": 134, "vertical.level_type": "surface"}])],
    ),
    # a list is a list of alternatives, the order is kept
    ({"sp": [{"b": 2}, {"a": 1}]}, [("sp", [{"b": 2}, {"a": 1}])]),
    # the order of the kinds is kept
    (
        {"lnsp": {"a": 1}, "sp": [{"b": 2}]},
        [("lnsp", [{"a": 1}]), ("sp", [{"b": 2}])],
    ),
    (
        {"sp": {"b": 2}, "lnsp": [{"a": 1}]},
        [("sp", [{"b": 2}]), ("lnsp", [{"a": 1}])],
    ),
]

# values that disable the search for the surface pressure
DISABLED = [False, {}, [], (), "", 0]

INVALID = [
    # not a dict
    True,
    1,
    "sp",
    ["sp"],
    [{"sp": {"a": 1}}],
    # unknown kind
    {"psurf": {"a": 1}},
    {"sp": {"a": 1}, "psurf": {"a": 1}},
    {"SP": {"a": 1}},
    {1: {"a": 1}},
    {None: {"a": 1}},
    # a condition is not a dict or a list of dicts
    {"sp": "parameter.variable"},
    {"sp": 1},
    {"sp": None},
    {"sp": True},
    {"sp": [1]},
    {"sp": ["parameter.variable"]},
    {"sp": [{"a": 1}, "b"]},
    {"sp": [[{"a": 1}]]},
    {"sp": [None]},
    # empty conditions
    {"sp": {}},
    {"sp": []},
    {"sp": [{}]},
    {"sp": [{"a": 1}, {}]},
    {"lnsp": {"a": 1}, "sp": {}},
    {"lnsp": [], "sp": {"a": 1}},
    # a key of a condition is not a str
    {"sp": {1: "a"}},
    {"sp": {"a": 1, 2: 3}},
    {"sp": [{"a": 1}, {None: 1}]},
]


def make_fieldlist(members=(0, 1)):
    """Return a fieldlist without hybrid levels."""
    fields = []
    for member in members:
        for variable in ("t", "q"):
            for level in (500, 850):
                fields.append(
                    ekd.Field.from_components(
                        values=np.array([level, level + 1, level + 2], dtype=np.float64),
                        parameter={"variable": variable, "units": "K"},
                        vertical={"level": level, "level_type": "pressure"},
                        ensemble={"member": member},
                    )
                )
    return ekd.FieldList.from_fields(fields)


# half level coefficients for the three hybrid levels of make_hybrid_fieldlist()
HYBRID_LEVELS = (1, 2, 3)
HYBRID_A = np.array([0.0, 100.0, 200.0, 300.0])
HYBRID_B = np.array([0.0, 0.1, 0.5, 1.0])

# start of the UserWarning emitted when no surface pressure variable is found
MISSING_PS = "No surface pressure variable found"

# the default value finds sp and lnsp (lnsp is preferred), the other variables can only be found with a user value
HYBRID_SURFACE_PRESSURE_VARIABLES = ("sp", "lnsp", "my_sp", "my_lnsp")


def make_hybrid_fieldlist(members=(0, 1)):
    """Return a fieldlist with hybrid levels and the surface pressure variables sp, lnsp, my_sp and my_lnsp."""
    fields = []
    for member in members:
        for level in HYBRID_LEVELS:
            fields.append(
                ekd.Field.from_components(
                    values=np.arange(3, dtype=np.float64) + level,
                    parameter={"variable": "t", "units": "K"},
                    vertical={"level": level, "level_type": "hybrid", "coefficients": (HYBRID_A, HYBRID_B)},
                    ensemble={"member": member},
                )
            )
        for variable in HYBRID_SURFACE_PRESSURE_VARIABLES:
            fields.append(
                ekd.Field.from_components(
                    values=np.arange(3, dtype=np.float64),
                    parameter={"variable": variable, "units": "K"},
                    vertical={"level": 0, "level_type": "surface"},
                    ensemble={"member": member},
                )
            )
    return ekd.FieldList.from_fields(fields)


def surface_pressure_variable(ds):
    """Return the name of the data variable the "ps" term of the hybrid coordinate is made from, or None."""
    ps = parse_formula_terms(ds["eta"].attrs["formula_terms"])["ps"]
    if ps not in ds.variables:
        return None
    if ps in ds.data_vars:
        return ps

    # ps is a coordinate computed as exp(lnsp)
    prefix = "computed as exp("
    comment = ds[ps].attrs["comment"]
    assert comment.startswith(prefix) and comment.endswith(")")
    return comment[len(prefix) : -1]


def build_hybrid(route, fl=None, **kwargs):
    """Build a dataset with a hybrid vertical coordinate and return it with the missing surface pressure warnings."""
    if fl is None:
        fl = make_hybrid_fieldlist()

    with warnings.catch_warnings(record=True) as records:
        warnings.simplefilter("always")
        ds = build(route, fl, **kwargs)

    missing = [r for r in records if issubclass(r.category, UserWarning) and str(r.message).startswith(MISSING_PS)]
    return ds, missing


def build(route, fl, **kwargs):
    if route == "to_xarray":
        return fl.to_xarray(**kwargs)
    elif route == "to_xarray_direct_backend":
        return fl.to_xarray(direct_backend=True, **kwargs)
    elif route == "open_dataset":
        return xr.open_dataset(fl, engine="earthkit", **kwargs)
    raise ValueError(route)


# direct_backend=True is not supported by xarray.open_dataset
ROUTES = ["to_xarray", "to_xarray_direct_backend", "open_dataset"]


# --- DONE WHEN 1: the default is in every profile ---


def test_xr_engine_profile_surface_pressure_defaults_yaml():
    default = PROFILE_CONF.defaults["surface_pressure"]
    assert default == DEFAULT_CONF
    # the order matters
    assert list(default) == ["lnsp", "sp"]
    assert default["lnsp"] == DEFAULT_CONF["lnsp"]
    assert default["sp"] == DEFAULT_CONF["sp"]


@pytest.mark.parametrize("profile", ["earthkit", "grib", "mars", None, {}])
def test_xr_engine_profile_surface_pressure_default_in_every_profile(profile):
    p = Profile.make(profile)
    assert p.surface_pressure == DEFAULT
    assert [kind for kind, _ in p.surface_pressure] == ["lnsp", "sp"]


@pytest.mark.parametrize("profile", ["earthkit", "grib", "mars", None, {}])
def test_xr_engine_profile_surface_pressure_default_is_the_normalised_yaml(profile):
    expected = normalise_surface_pressure(PROFILE_CONF.defaults["surface_pressure"])
    assert Profile.make(profile).surface_pressure == expected


# --- DONE WHEN 2: a user value replaces the default, falsy values disable it, None is the default ---


@pytest.mark.parametrize("value,expected", CUSTOM)
@pytest.mark.parametrize("profile", ["earthkit", "grib", "mars", None])
def test_xr_engine_profile_surface_pressure_replaces_default_kwarg(profile, value, expected):
    p = Profile.make(profile, surface_pressure=value)
    # no merge with the default: only what the user has specified is left
    assert p.surface_pressure == expected


@pytest.mark.parametrize("value,expected", CUSTOM)
def test_xr_engine_profile_surface_pressure_replaces_default_conf(value, expected):
    p = Profile.make({"surface_pressure": value})
    assert p.surface_pressure == expected


def test_xr_engine_profile_surface_pressure_not_merged_with_default():
    # sp is not taken from the default, lnsp is not either
    assert Profile.make(None, surface_pressure={"sp": {"parameter.variable": "my_sp"}}).surface_pressure == [
        ("sp", [{"parameter.variable": "my_sp"}])
    ]
    # the condition list of the default is not extended
    p = Profile.make(None, surface_pressure={"lnsp": {"parameter.variable": "my_lnsp"}, "sp": {"a": 1}})
    assert p.surface_pressure == [("lnsp", [{"parameter.variable": "my_lnsp"}]), ("sp", [{"a": 1}])]


def test_xr_engine_profile_surface_pressure_kwarg_replaces_conf():
    conf = {"surface_pressure": {"sp": {"a": 1}}}
    p = Profile.make(conf, surface_pressure={"lnsp": {"b": 2}})
    assert p.surface_pressure == [("lnsp", [{"b": 2}])]


@pytest.mark.parametrize("value", DISABLED)
@pytest.mark.parametrize("profile", ["earthkit", None])
def test_xr_engine_profile_surface_pressure_disabled_kwarg(profile, value):
    p = Profile.make(profile, surface_pressure=value)
    assert p.surface_pressure == []
    assert not p.surface_pressure


@pytest.mark.parametrize("value", DISABLED)
def test_xr_engine_profile_surface_pressure_disabled_conf(value):
    p = Profile.make({"surface_pressure": value})
    assert p.surface_pressure == []
    assert not p.surface_pressure


@pytest.mark.parametrize("value", DISABLED)
def test_xr_engine_profile_surface_pressure_disabled_kwarg_replaces_conf(value):
    p = Profile.make({"surface_pressure": {"sp": {"a": 1}}}, surface_pressure=value)
    assert p.surface_pressure == []


def test_xr_engine_profile_surface_pressure_kwarg_none_does_not_replace_conf():
    # None means "not given"
    conf = {"surface_pressure": {"sp": {"a": 1}}}
    assert Profile.make(conf, surface_pressure=None).surface_pressure == [("sp", [{"a": 1}])]

    conf = {"surface_pressure": False}
    assert Profile.make(conf, surface_pressure=None).surface_pressure == []


@pytest.mark.parametrize("profile", ["earthkit", "grib", "mars", None])
def test_xr_engine_profile_surface_pressure_none_is_default(profile):
    assert Profile.make(profile, surface_pressure=None).surface_pressure == DEFAULT
    assert Profile.make(profile).surface_pressure == DEFAULT


def test_xr_engine_profile_surface_pressure_conf_none_is_default():
    assert Profile.make({"surface_pressure": None}).surface_pressure == DEFAULT
    assert Profile.make({"surface_pressure": None}, surface_pressure=None).surface_pressure == DEFAULT


# --- DONE WHEN 3: invalid values ---


@pytest.mark.parametrize("value", INVALID, ids=repr)
def test_xr_engine_profile_surface_pressure_invalid_kwarg(value):
    with pytest.raises(ValueError, match="surface_pressure"):
        Profile.make(None, surface_pressure=value)

    with pytest.raises(ValueError, match="surface_pressure"):
        Profile.make("earthkit", surface_pressure=value)


@pytest.mark.parametrize("value", INVALID, ids=repr)
def test_xr_engine_profile_surface_pressure_invalid_conf(value):
    with pytest.raises(ValueError, match="surface_pressure"):
        Profile.make({"surface_pressure": value})


@pytest.mark.parametrize("value", INVALID, ids=repr)
def test_xr_engine_profile_surface_pressure_invalid_normalise(value):
    with pytest.raises(ValueError, match="surface_pressure"):
        normalise_surface_pressure(value)


def test_xr_engine_profile_surface_pressure_invalid_does_not_mutate():
    value = {"lnsp": {"a": 1}, "sp": [{"b": 2}, {}]}
    snapshot = copy.deepcopy(value)
    with pytest.raises(ValueError, match="surface_pressure"):
        Profile.make(None, surface_pressure=value)
    assert value == snapshot


# --- DONE WHEN 4: the value reaches the profile on every route ---


@pytest.mark.parametrize("route", ROUTES)
@pytest.mark.parametrize(
    "value,expected",
    [
        # the variable of the first kind of the value that has a match
        ({"sp": {"parameter.variable": "my_sp"}}, "my_sp"),
        ({"lnsp": {"parameter.variable": "my_lnsp"}}, "my_lnsp"),
        ({"sp": {"parameter.variable": "my_sp"}, "lnsp": {"parameter.variable": "my_lnsp"}}, "my_sp"),
        ({"lnsp": {"parameter.variable": "my_lnsp"}, "sp": {"parameter.variable": "my_sp"}}, "my_lnsp"),
        # the first alternative of a kind that has a match
        ({"sp": [{"parameter.variable": "other"}, {"parameter.variable": "my_sp"}]}, "my_sp"),
        # the default is not used as a fallback: the variable sp is in the fieldlist
        ({"lnsp": {"parameter.variable": "other"}}, None),
        # None is "not given": the default is used, lnsp is preferred
        (None, "lnsp"),
    ],
)
def test_xr_engine_profile_surface_pressure_route_value(route, value, expected):
    ds, missing = build_hybrid(route, surface_pressure=value)
    assert isinstance(ds, xr.Dataset)
    assert surface_pressure_variable(ds) == expected
    assert len(missing) == (1 if expected is None else 0)


@pytest.mark.parametrize("route", ROUTES)
@pytest.mark.parametrize("value", DISABLED)
def test_xr_engine_profile_surface_pressure_route_disabled(route, value):
    # the surface pressure variables are in the fieldlist but they are not looked for, and there is no warning
    ds, missing = build_hybrid(route, surface_pressure=value)
    assert isinstance(ds, xr.Dataset)
    assert sorted(ds.data_vars) == sorted(["t", *HYBRID_SURFACE_PRESSURE_VARIABLES])
    assert surface_pressure_variable(ds) is None
    assert not missing


@pytest.mark.parametrize("route", ROUTES)
def test_xr_engine_profile_surface_pressure_route_not_given_is_default(route):
    ds, missing = build_hybrid(route)
    assert surface_pressure_variable(ds) == "lnsp"
    assert not missing

    # the same as None
    ds2, _ = build_hybrid(route, surface_pressure=None)
    xr.testing.assert_identical(ds, ds2)


@pytest.mark.parametrize("route", ROUTES)
def test_xr_engine_profile_surface_pressure_route_profile_dict(route):
    fl = make_hybrid_fieldlist()
    conf = {"surface_pressure": {"sp": {"parameter.variable": "my_sp"}}}

    ds, _ = build_hybrid(route, fl, profile=conf)
    assert surface_pressure_variable(ds) == "my_sp"

    # the kwarg replaces the value of the profile
    ds, _ = build_hybrid(route, fl, profile=conf, surface_pressure={"lnsp": {"parameter.variable": "my_lnsp"}})
    assert surface_pressure_variable(ds) == "my_lnsp"

    ds, missing = build_hybrid(route, fl, profile=conf, surface_pressure=False)
    assert surface_pressure_variable(ds) is None
    assert not missing

    # None is "not given"
    ds, _ = build_hybrid(route, fl, profile=conf, surface_pressure=None)
    assert surface_pressure_variable(ds) == "my_sp"

    # the profile is not modified by the use
    assert conf == {"surface_pressure": {"sp": {"parameter.variable": "my_sp"}}}


@pytest.mark.parametrize("direct_backend", [False, True])
def test_xr_engine_profile_surface_pressure_route_xarray_open_dataset_kwargs(direct_backend):
    backend_kwargs = {"surface_pressure": {"sp": {"parameter.variable": "my_sp"}}, "direct_backend": direct_backend}

    ds = make_hybrid_fieldlist().to_xarray(xarray_open_dataset_kwargs={"backend_kwargs": backend_kwargs})
    assert surface_pressure_variable(ds) == "my_sp"


@pytest.mark.parametrize("route", ROUTES)
@pytest.mark.parametrize("value", [True, "sp", {"psurf": {"a": 1}}, {"sp": {}}, {"sp": [{"a": 1}, {}]}])
def test_xr_engine_profile_surface_pressure_route_invalid(route, value):
    with pytest.raises(ValueError, match="surface_pressure"):
        build(route, make_fieldlist(), surface_pressure=value)


@pytest.mark.parametrize("route", ROUTES)
def test_xr_engine_profile_surface_pressure_route_dataset_unchanged(route):
    """The value is only stored in the profile, so the dataset does not depend on it."""
    fl = make_fieldlist()
    ref = build(route, fl)
    for value in [None, False, {}, {"sp": {"parameter.variable": "my_sp"}}]:
        xr.testing.assert_identical(build(route, fl, surface_pressure=value), ref)


@pytest.mark.parametrize("direct_backend", [True, False])
@pytest.mark.parametrize("lazy_load", [True, False])
def test_xr_engine_profile_surface_pressure_route_split_dims(direct_backend, lazy_load):
    value = {"lnsp": [{"parameter.variable": "other"}, {"parameter.variable": "my_lnsp"}], "sp": {"c": 3}}
    snapshot = copy.deepcopy(value)

    datasets, split_coords = make_hybrid_fieldlist().to_xarray(
        split_dims="ensemble.member", surface_pressure=value, direct_backend=direct_backend, lazy_load=lazy_load
    )

    # each split dataset uses the same value, which is not modified
    assert len(datasets) == 2
    for ds in datasets:
        assert surface_pressure_variable(ds) == "my_lnsp"
    assert value == snapshot


@pytest.mark.parametrize("direct_backend", [True, False])
@pytest.mark.parametrize("value", [None, False])
def test_xr_engine_profile_surface_pressure_route_split_dims_default_and_disabled(direct_backend, value):
    datasets, _ = make_hybrid_fieldlist().to_xarray(
        split_dims="ensemble.member", surface_pressure=value, direct_backend=direct_backend
    )
    assert len(datasets) == 2
    for ds in datasets:
        assert surface_pressure_variable(ds) == ("lnsp" if value is None else None)


def test_xr_engine_profile_surface_pressure_documented():
    from earthkit.data.indexing.xarray import XarrayMixIn
    from earthkit.data.xr_engine.engine import EarthkitBackendEntrypoint

    assert "surface_pressure:" in EarthkitBackendEntrypoint.open_dataset.__doc__
    assert "surface_pressure:" in XarrayMixIn.to_xarray.__doc__
    assert "surface_pressure:" in type(make_fieldlist()).to_xarray.__doc__


# --- DONE WHEN 5: documentation of the profile ---


@pytest.mark.parametrize("name", ["earthkit", "grib", "mars", None])
def test_xr_engine_profile_surface_pressure_to_docs(name):
    d = Profile.to_docs(name)
    assert "surface_pressure" in d
    assert d["surface_pressure"] == DEFAULT_CONF
    assert list(d["surface_pressure"]) == ["lnsp", "sp"]


def test_xr_engine_profile_surface_pressure_to_docs_does_not_alias_defaults():
    d = Profile.to_docs("earthkit")
    d["surface_pressure"]["sp"][0]["x"] = 1
    d["surface_pressure"]["lnsp"] = {}
    assert PROFILE_CONF.defaults["surface_pressure"] == DEFAULT_CONF
    assert Profile.to_docs("earthkit")["surface_pressure"] == DEFAULT_CONF


@pytest.mark.parametrize("name", ["earthkit", "grib", "mars", "__py_None__"])
def test_xr_engine_profile_surface_pressure_sphinx_ext(capsys, name):
    from earthkit.data.sphinxext.xr_engine_profile_rst import execute

    execute(name)
    out = capsys.readouterr().out
    # table, dictionary and yaml
    assert out.count("surface_pressure") == 3
    assert "surface_air_pressure" in out


# --- DONE WHEN 6: the inputs and the defaults are not modified ---


def test_xr_engine_profile_surface_pressure_value_used_twice_not_mutated():
    value = {"lnsp": {"a": 1}, "sp": [{"b": 2}, {"c": 3}]}
    snapshot = copy.deepcopy(value)

    p1 = Profile.make(None, surface_pressure=value)
    assert value == snapshot
    p2 = Profile.make("earthkit", surface_pressure=value)
    assert value == snapshot

    expected = [("lnsp", [{"a": 1}]), ("sp", [{"b": 2}, {"c": 3}])]
    assert p1.surface_pressure == expected
    assert p2.surface_pressure == expected

    # the profiles do not share anything with each other or with the value
    assert p1.surface_pressure is not p2.surface_pressure
    assert p1.surface_pressure[1][1][0] is not p2.surface_pressure[1][1][0]
    assert p1.surface_pressure[0][1][0] is not value["lnsp"]
    assert p1.surface_pressure[1][1][0] is not value["sp"][0]

    p1.surface_pressure[0][1][0]["x"] = 1
    p1.surface_pressure[1][1].append({"y": 2})
    p1.surface_pressure.pop()
    assert p2.surface_pressure == expected
    assert value == snapshot

    p3 = Profile.make(None, surface_pressure=value)
    assert p3.surface_pressure == expected
    assert value == snapshot


def test_xr_engine_profile_surface_pressure_normalise_not_mutating_and_not_sharing():
    value = {"lnsp": {"a": 1}, "sp": [{"b": 2}, {"c": 3}]}
    snapshot = copy.deepcopy(value)

    r1 = normalise_surface_pressure(value)
    r2 = normalise_surface_pressure(value)
    assert value == snapshot
    assert r1 == r2
    assert r1 is not r2

    r1[0][1][0]["x"] = 1
    r1[1][1].append({"y": 2})
    assert value == snapshot
    assert r2 == [("lnsp", [{"a": 1}]), ("sp", [{"b": 2}, {"c": 3}])]

    # values that are not hashable/immutable are not shared either
    value = {"sp": {"a": [1, 2]}}
    r = normalise_surface_pressure(value)
    r[0][1][0]["a"].append(3)
    assert value == {"sp": {"a": [1, 2]}}


def test_xr_engine_profile_surface_pressure_default_not_mutated():
    p = Profile.make("earthkit")
    p.surface_pressure[0][1][0]["x"] = 1
    p.surface_pressure[1][1].append({"y": 2})
    p.surface_pressure.pop(0)

    assert PROFILE_CONF.defaults["surface_pressure"] == DEFAULT_CONF
    assert Profile.make("earthkit").surface_pressure == DEFAULT
    assert Profile.make(None).surface_pressure == DEFAULT
    # the changes are not in the copy either
    assert p.copy().surface_pressure == DEFAULT


@pytest.mark.parametrize(
    "value,expected",
    [(None, DEFAULT), (False, []), ({"sp": [{"a": 1}, {"b": 2}], "lnsp": {"c": 3}}, None)],
)
def test_xr_engine_profile_surface_pressure_copy(value, expected):
    if expected is None:
        expected = [("sp", [{"a": 1}, {"b": 2}]), ("lnsp", [{"c": 3}])]

    p = Profile.make("earthkit", surface_pressure=value)
    assert p.surface_pressure == expected

    c = p.copy()
    assert c is not p
    assert c.surface_pressure == expected
    assert c.surface_pressure is not p.surface_pressure
    for (_, cond_c), (_, cond_p) in zip(c.surface_pressure, p.surface_pressure):
        assert cond_c is not cond_p
        for dc, dp in zip(cond_c, cond_p):
            assert dc is not dp

    # changing the copy does not change the profile and vice versa
    if c.surface_pressure:
        c.surface_pressure[0][1][0]["x"] = 1
        c.surface_pressure[0][1].append({"y": 2})
        assert p.surface_pressure == expected

    if p.surface_pressure:
        p.surface_pressure[0][1][0]["z"] = 1
        assert p.copy().surface_pressure == expected

    # a copy of a copy
    assert p.copy().copy().surface_pressure == expected


def test_xr_engine_profile_surface_pressure_conf_not_aliased():
    # the conf is not copied by the profile creation, the option has to be
    conf = {"surface_pressure": {"lnsp": [{"a": 1}], "sp": {"b": 2}}}
    snapshot = copy.deepcopy(conf)

    p = Profile.make(conf)
    assert conf == snapshot

    conf["surface_pressure"]["lnsp"][0]["x"] = 1
    conf["surface_pressure"]["sp"]["y"] = 2
    conf["surface_pressure"]["lnsp"].append({"z": 3})

    expected = [("lnsp", [{"a": 1}]), ("sp", [{"b": 2}])]
    assert p.surface_pressure == expected
    assert p.copy().surface_pressure == expected
