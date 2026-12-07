#!/usr/bin/env python3

# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

# Reference NetCDF regression tests

import os
from typing import NamedTuple

import pytest
import xarray as xr

import earthkit.data as ekd
from earthkit.data.utils.testing import earthkit_test_data_file

REF_DIR = earthkit_test_data_file("xr_engine", "hybrid_era5_ref")


class Case(NamedTuple):
    name: str
    count: int
    levels: tuple

    def read(self):
        if self.name == CASE_SP_132_137.name:
            """Return the fields of ``t-q-sp-132-137ml-era5.grib``.

            The file has t and q on the levels 132 to 137 (GRIB2) and sp (GRIB1, on the surface). The grid sections
            of GRIB1 and GRIB2 messages have different ids, so the fields would not be on the same grid for earthkit:
            sp is converted to GRIB2.
            """
            fl = ekd.from_source("file", earthkit_test_data_file(CASE_SP_132_137.name)).to_fieldlist()
            assert len(fl) == 13
            fields = [f.set({"metadata.edition": 2}) if f.get("metadata.edition") == 1 else f for f in fl]
            return ekd.FieldList.from_fields(fields)

        return ekd.from_source("file", earthkit_test_data_file(self.name)).to_fieldlist()


CASE_LNSP_137 = Case("t-q-lnsp-137ml-era5.grib", 275, tuple(range(1, 138)))
CASE_LNSP_132_137 = Case("t-q-lnsp-132-137ml-era5.grib", 13, tuple(range(132, 138)))
CASE_SP_132_137 = Case("t-q-sp-132-137ml-era5.grib", 13, tuple(range(132, 138)))


class RefCase(NamedTuple):
    id: str
    source: str  # "137", "6" or "sp"
    kwargs: dict
    ref: str  # reference file; cases with the same output share one
    warns: bool = False  # a "No surface pressure variable found" UserWarning is expected


def read_source(source):
    return {
        "137": CASE_LNSP_137.read,
        "6": CASE_LNSP_132_137.read,
        # TODO: activate once GRIB1/GRIB2 grids are harmonised
        # "sp": CASE_SP_132_137.read,
    }[source]()


REF_CASES = [
    # lnsp, 137 levels
    RefCase("137-squeeze", "137", dict(squeeze=True), "137_squeeze"),
    RefCase("137-nosqueeze", "137", dict(squeeze=False), "137_nosqueeze"),
    # lnsp, levels 132-137
    RefCase("6-squeeze", "6", dict(squeeze=True), "6_squeeze"),
    RefCase("6-nosqueeze", "6", dict(squeeze=False), "6_nosqueeze"),
    RefCase("6-nosqueeze-eager", "6", dict(squeeze=False, lazy_load=False), "6_nosqueeze"),  # shares the ref
    RefCase(
        "6-nosqueeze-lnsp-by-name",
        "6",
        dict(squeeze=False, surface_pressure={"lnsp": {"parameter.variable": "lnsp"}}),
        "6_nosqueeze",
    ),
    RefCase("6-nosqueeze-no-ps", "6", dict(squeeze=False, surface_pressure=False), "6_nosqueeze_no_ps"),
    RefCase(
        "6-nosqueeze-only-sp-key",
        "6",
        dict(squeeze=False, surface_pressure={"sp": {"metadata.paramId": 134}}),
        "6_nosqueeze_no_ps",
        warns=True,
    ),
    RefCase("6-valid-time", "6", dict(squeeze=False, time_dims=["valid_time"]), "6_valid_time"),
    RefCase("6-level-per-type", "6", dict(squeeze=False, level_dim_mode="level_per_type"), "6_level_per_type"),
    # TODO: activate once GRIB1/GRIB2 grids are harmonised
    # RefCase("sp-squeeze", "sp", dict(squeeze=True), "sp_squeeze"),
    # RefCase("sp-squeeze-explicit", "sp",
    #         dict(squeeze=True, surface_pressure={"sp": {"metadata.paramId": 134}}), "sp_squeeze"),
    # RefCase("sp-ensure-time-dims", "sp",
    #         dict(squeeze=True, ensure_dims=["forecast_reference_time", "step"]), "sp_ensure_time_dims"),
    # RefCase("sp-no-ps", "sp", dict(squeeze=True, surface_pressure=False), "sp_no_ps"),
    # RefCase("sp-only-lnsp-key", "sp",
    #         dict(squeeze=True, surface_pressure={"lnsp": {"metadata.paramId": 152}}), "sp_no_ps", warns=True),
]


@pytest.mark.parametrize("c", [pytest.param(c, id=c.id) for c in REF_CASES])
def test_xr_engine_hybrid_era5_reference(c):
    fl = read_source(c.source)
    if c.warns:
        with pytest.warns(UserWarning, match="No surface pressure variable found"):
            ds = fl.to_xarray(add_earthkit_attrs=False, **c.kwargs)
    else:
        ds = fl.to_xarray(add_earthkit_attrs=False, **c.kwargs)

    path = os.path.join(REF_DIR, c.ref + ".nc")
    with xr.open_dataset(path) as ref:
        xr.testing.assert_identical(ds, ref)
