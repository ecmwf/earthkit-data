#!/usr/bin/env python3

# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

"""Tests for the composition of the profile options (defaults -> profile -> user kwargs)
with the "__overwrite__" marker.
"""

import copy

import pytest

from earthkit.data.xr_engine.profile import PROFILE_CONF, Profile

# an option with a non-empty dict default, so that merge and overwrite give different results
OPTION = "coord_attrs"


def _conf():
    return {OPTION: {"__overwrite__": True, "member": {"long_name": "m"}}}


def _option(profile):
    # Profile._kwargs holds the fully composed options
    return profile._kwargs[OPTION]


def test_xr_engine_profile_overwrite_replaces_default():
    p = Profile.make(_conf())
    assert _option(p) == {"member": {"long_name": "m"}}


def test_xr_engine_profile_no_overwrite_merges_with_default():
    p = Profile.make({OPTION: {"member": {"long_name": "m"}}})
    expected = copy.deepcopy(PROFILE_CONF.defaults[OPTION])
    expected["member"] = {"long_name": "m"}
    assert _option(p) == expected


def test_xr_engine_profile_overwrite_in_kwargs_replaces_profile_and_default():
    p = Profile.make({OPTION: {"latitude": {"units": "deg"}}}, **{OPTION: {"__overwrite__": True, "x": {"a": 1}}})
    assert _option(p) == {"x": {"a": 1}}


def test_xr_engine_profile_overwrite_conf_is_not_modified():
    conf = _conf()
    original = copy.deepcopy(conf)
    Profile.make(conf)
    assert conf == original


def test_xr_engine_profile_overwrite_same_conf_used_twice():
    # the marker must still be there on the second use
    conf = _conf()
    first = _option(Profile.make(conf))
    second = _option(Profile.make(conf))
    assert first == second == {"member": {"long_name": "m"}}


def test_xr_engine_profile_overwrite_conf_is_not_modified_by_user_kwargs():
    conf = _conf()
    original = copy.deepcopy(conf)

    p = Profile.make(conf, **{OPTION: {"x": {"a": 1}}})

    # the user value is merged into the overwritten profile value ...
    assert _option(p) == {"member": {"long_name": "m"}, "x": {"a": 1}}
    # ... without changing the profile conf
    assert conf == original

    # and the next use is not affected
    assert _option(Profile.make(conf)) == {"member": {"long_name": "m"}}


def test_xr_engine_profile_overwrite_kwargs_are_not_modified():
    kwargs = {OPTION: {"__overwrite__": True, "x": {"a": 1}}}
    original = copy.deepcopy(kwargs)
    Profile.make(None, **kwargs)
    assert kwargs == original


def test_xr_engine_profile_overwrite_defaults_are_not_modified():
    original = copy.deepcopy(PROFILE_CONF.defaults)
    Profile.make(_conf(), **{OPTION: {"x": {"a": 1}}})
    assert PROFILE_CONF.defaults == original


def test_xr_engine_profile_overwrite_named_profile_is_not_modified(monkeypatch):
    # a named profile is cached in PROFILE_CONF, so a modification would leak into later calls
    cached = _conf()
    original = copy.deepcopy(cached)
    monkeypatch.setitem(PROFILE_CONF._conf, "test_overwrite", cached)

    assert _option(Profile.make("test_overwrite")) == {"member": {"long_name": "m"}}
    assert _option(Profile.make("test_overwrite", **{OPTION: {"x": {"a": 1}}})) == {
        "member": {"long_name": "m"},
        "x": {"a": 1},
    }
    assert _option(Profile.make("test_overwrite")) == {"member": {"long_name": "m"}}
    assert cached == original


def test_xr_engine_profile_to_docs_overwrite_conf_is_not_modified(monkeypatch):
    cached = _conf()
    original = copy.deepcopy(cached)
    monkeypatch.setitem(PROFILE_CONF._conf, "test_overwrite", cached)

    assert Profile.to_docs("test_overwrite")[OPTION] == {"member": {"long_name": "m"}}
    assert Profile.to_docs("test_overwrite")[OPTION] == {"member": {"long_name": "m"}}
    assert cached == original


@pytest.mark.parametrize("value", [False, True, 1, "x"])
def test_xr_engine_profile_overwrite_non_dict_value_is_rejected(value):
    with pytest.raises(ValueError, match="Expected dict"):
        Profile.make(None, **{OPTION: value})
