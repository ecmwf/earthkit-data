#!/usr/bin/env python3

# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import pytest
import xarray as xr
from click.testing import CliRunner
from earthkit.cli.main import earthkit

from earthkit.cli.data import convert
from earthkit.data import from_source
from earthkit.data.utils.testing import earthkit_examples_file

GRIB = earthkit_examples_file("tuv_pl.grib")


@pytest.fixture
def profile_file(tmp_path):
    path = tmp_path / "rename.yaml"
    path.write_text("rename_variables:\n  t: temperature\n")
    return str(path)


def test_cli_convert_registered():
    assert earthkit.commands["convert"] is convert


def test_cli_convert_usage():
    result = CliRunner().invoke(earthkit, ["convert", "--help"])
    assert result.exit_code == 0
    assert "Usage: earthkit convert [OPTIONS] SOURCE TARGET" in result.output
    assert "-p, --profile" in result.output
    assert "TARGET: The earthkit-data target to write to" in result.output


def test_cli_convert_default_profile(tmp_path):
    target = tmp_path / "out.nc"
    result = CliRunner().invoke(convert, [GRIB, str(target)])
    assert result.exit_code == 0, result.output

    expected = from_source("file", GRIB).to_xarray()
    with xr.open_dataset(target) as ds:
        assert sorted(ds.data_vars) == sorted(expected.data_vars)
        assert dict(ds.sizes) == dict(expected.sizes)


@pytest.mark.parametrize("flag", ["-p", "--profile"])
def test_cli_convert_profile(tmp_path, flag):
    target = tmp_path / "out.nc"
    result = CliRunner().invoke(convert, [GRIB, str(target), flag, "mars"])
    assert result.exit_code == 0, result.output

    expected = from_source("file", GRIB).to_xarray(profile="mars")
    with xr.open_dataset(target) as ds:
        assert sorted(ds.data_vars) == sorted(expected.data_vars)


def test_cli_convert_profiles_layered(tmp_path, profile_file):
    target = tmp_path / "out.nc"
    result = CliRunner().invoke(convert, [GRIB, str(target), "-p", "earthkit", "-p", profile_file])
    assert result.exit_code == 0, result.output
    with xr.open_dataset(target) as ds:
        assert sorted(ds.data_vars) == ["temperature", "u", "v"]


def test_cli_convert_options_anywhere(tmp_path, profile_file):
    target = tmp_path / "out.nc"
    result = CliRunner().invoke(convert, ["--profile", profile_file, GRIB, str(target)])
    assert result.exit_code == 0, result.output
    with xr.open_dataset(target) as ds:
        assert "temperature" in ds.data_vars


def test_cli_convert_stdin(tmp_path):
    with open(GRIB, "rb") as f:
        data = f.read()
    target = tmp_path / "out.nc"
    result = CliRunner().invoke(convert, ["-", str(target)], input=data)
    assert result.exit_code == 0, result.output
    with xr.open_dataset(target) as ds:
        assert sorted(ds.data_vars) == ["t", "u", "v"]


def _has_netcdf_stream_backend():
    # Xarray needs h5netcdf or scipy to write NetCDF to a file object
    import importlib.util

    return any(importlib.util.find_spec(name) for name in ("h5netcdf", "scipy"))


@pytest.mark.skipif(not _has_netcdf_stream_backend(), reason="h5netcdf or scipy is needed to write NetCDF to stdout")
def test_cli_convert_stdout():
    result = CliRunner().invoke(convert, [GRIB, "-"])
    assert result.exit_code == 0, result.output
    # NetCDF4 (HDF5) or NetCDF3 classic signature
    assert result.stdout_bytes[:4] in (b"\x89HDF", b"CDF\x01", b"CDF\x02")


def test_cli_convert_netcdf_source(tmp_path):
    target = tmp_path / "out.nc"
    result = CliRunner().invoke(convert, [earthkit_examples_file("tuv_pl.nc"), str(target)])
    assert result.exit_code == 0, result.output
    with xr.open_dataset(target) as ds:
        assert {"t", "u", "v"} <= set(ds.data_vars)


def test_cli_convert_netcdf_source_with_profile(tmp_path):
    result = CliRunner().invoke(
        convert, [earthkit_examples_file("tuv_pl.nc"), str(tmp_path / "out.nc"), "-p", "earthkit"]
    )
    assert result.exit_code == 2
    assert "--profile only applies to GRIB data" in result.output


@pytest.mark.parametrize("profile", ["no-such-profile", "missing.yaml"])
def test_cli_convert_bad_profile(tmp_path, profile):
    result = CliRunner().invoke(convert, [GRIB, str(tmp_path / "out.nc"), "-p", profile])
    assert result.exit_code == 1
    assert "Error: Could not convert to Xarray" in result.output
    assert "Traceback" not in result.output


def test_cli_convert_same_file(tmp_path):
    path = tmp_path / "data.nc"
    from_source("file", GRIB).to_xarray().to_netcdf(path)
    result = CliRunner().invoke(convert, [str(path), str(path)])
    assert result.exit_code == 1
    assert "Source and target files must be different" in result.output


def test_cli_convert_missing_source(tmp_path):
    result = CliRunner().invoke(convert, [str(tmp_path / "missing.grib"), str(tmp_path / "out.nc")])
    assert result.exit_code == 2
    assert "does not exist" in result.output
