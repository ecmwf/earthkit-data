#!/usr/bin/env python3

# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import json

import pytest

from earthkit.data import from_source
from earthkit.data.utils.testing import earthkit_examples_file
from earthkit.data.xr_engine.profile import Profile


@pytest.fixture
def profile_files(tmp_path):
    yaml_file = tmp_path / "rename.yaml"
    yaml_file.write_text("rename_variables:\n  t: temperature\n")
    json_file = tmp_path / "rename.json"
    json_file.write_text(json.dumps({"rename_variables": {"t": "air_temperature"}}))
    return str(yaml_file), str(json_file)


def test_xr_engine_profile_make_defaults():
    assert Profile.make("defaults")._kwargs == Profile.make(None)._kwargs
    assert Profile.make([])._kwargs == Profile.make(None)._kwargs


def test_xr_engine_profile_make_list_layers_in_order():
    # mars sets variable_key, layering "defaults" after it must not reset it
    assert Profile.make(["mars", "defaults"])._kwargs["variable_key"] == "metadata.param"
    profile = Profile.make(["mars", {"variable_key": "parameter.variable"}])
    assert profile._kwargs["variable_key"] == "parameter.variable"


def test_xr_engine_profile_make_list_name():
    assert Profile.make(["earthkit", "mars"]).name == "earthkit+mars"
    assert Profile.make(["earthkit", {"variable_key": "metadata.param"}]).name == "earthkit"


def test_xr_engine_profile_make_kwargs_override_list():
    profile = Profile.make(["mars"], variable_key="parameter.variable")
    assert profile._kwargs["variable_key"] == "parameter.variable"


def test_xr_engine_profile_make_does_not_mutate_predefined():
    before = Profile.make("earthkit")._kwargs
    Profile.make(["earthkit", {"rename_variables": {"t": "temperature"}}])
    assert Profile.make("earthkit")._kwargs == before


def test_xr_engine_profile_files(profile_files):
    yaml_file, json_file = profile_files
    fl = from_source("file", earthkit_examples_file("tuv_pl.grib"))

    assert sorted(fl.to_xarray(profile=yaml_file).data_vars) == ["temperature", "u", "v"]
    assert sorted(fl.to_xarray(profile=["earthkit", yaml_file]).data_vars) == ["temperature", "u", "v"]
    # the last profile wins
    assert sorted(fl.to_xarray(profile=["earthkit", yaml_file, json_file]).data_vars) == ["air_temperature", "u", "v"]


def test_xr_engine_profile_file_errors(tmp_path):
    with pytest.raises(ValueError, match="Profile file not found"):
        Profile.make(str(tmp_path / "missing.yaml"))

    not_a_mapping = tmp_path / "list.yaml"
    not_a_mapping.write_text("- a\n- b\n")
    with pytest.raises(ValueError, match="must contain a mapping"):
        Profile.make(str(not_a_mapping))

    empty = tmp_path / "empty.yaml"
    empty.write_text("")
    assert Profile.make(str(empty))._kwargs == Profile.make(None)._kwargs


def test_xr_engine_profile_unsupported_spec():
    with pytest.raises(ValueError, match="Unsupported profile specification"):
        Profile.make([1])
