#!/usr/bin/env python3

# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import os
import tempfile
import warnings
from typing import NamedTuple

import pytest
import xarray as xr

import earthkit.data as ekd
from earthkit.data.utils.testing import earthkit_remote_test_data_file


class Case(NamedTuple):
    name: str
    count: int
    levels: tuple

    def read(self):
        return ekd.from_source("url", earthkit_remote_test_data_file("xr_engine", self.name)).to_fieldlist()


CASE_LNSP_137 = Case("t-q-lnsp-137ml-era5.grib", 275, tuple(range(1, 138)))
CASE_LNSP_132_137 = Case("t-q-lnsp-132-137ml-era5.grib", 13, tuple(range(132, 138)))
CASE_SP_132_137 = Case("t-q-sp-132-137ml-era5.grib", 13, tuple(range(132, 138)))


class RefCase(NamedTuple):
    id: str
    source: str  # "137", "6" or "sp"
    kwargs: dict
    ref: str  # reference file
    warns: bool = False  # a "No surface pressure variable found" UserWarning is expected


def read_source(source):
    return {
        "137": CASE_LNSP_137.read,
        "6": CASE_LNSP_132_137.read,
        # TODO: activate once GRIB1/GRIB2 grids are harmonised
        # "sp": CASE_SP_132_137.read,
    }[source]()


# NOTE for developers: the reference files (<ref>.nc) are stored on the remote test-data server. To regenerate
# them or to create the file for a newly added RefCase, see `_make_reference_files()` below.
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


def _make_reference_files(target_dir=None):
    """Regenerate the netCDF reference files used by :func:`test_xr_engine_hybrid_era5_reference`.

    For each distinct reference name in ``REF_CASES`` the first ``RefCase`` using it is
    evaluated exactly as in the test (``read_source(source).to_xarray(add_earthkit_attrs=False,
    **kwargs)``) and the resulting dataset is written to ``<ref>.nc``. The other cases with the same
    ``ref`` give the same dataset, as the test checks each of them against the same file. New ``RefCase``
    objects are picked up automatically; cases whose source is not available in :func:`read_source`
    are skipped with a warning.

    The input GRIB files are read from the remote test-data server, so network access is required.

    The files are written with the **current** code, so they lock in the current ``to_xarray()``
    output (including all attributes, since the test uses ``assert_identical``). Regenerate them
    only when a change of the output is intended and has been reviewed.

    The test itself always reads the references from the remote server, not from ``target_dir``.
    The regenerated files must therefore be uploaded manually to the remote test-data server into
    the directory ``xr_engine/reference_datasets/``, i.e. to
    ``earthkit_remote_test_data_file("xr_engine", "reference_datasets", "<ref>.nc")``
    (``https://sites.ecmwf.int/repository/earthkit-data/test-data/xr_engine/reference_datasets/<ref>.nc``).

    Run it from the root of the repository with the command below (``python -c`` puts the current
    directory on ``sys.path``; from a script, set ``PYTHONPATH`` to the root of the repository)::

        python -c "from tests.xr_engine.test_xr_engine_hybrid_era5_cmp import _make_reference_files as f; print(f())"

    Parameters
    ----------
    target_dir : str or path-like, optional
        Directory to write the files to. It is created if it does not exist. When ``None``
        (default), a new temporary directory is created.

    Returns
    -------
    list of str
        Paths of the written files.
    """
    if target_dir is None:
        target_dir = tempfile.mkdtemp(prefix="earthkit-hybrid-era5-ref-")
    else:
        os.makedirs(target_dir, exist_ok=True)

    paths = []
    done = set()
    for c in REF_CASES:
        if c.ref in done:
            continue

        try:
            fl = read_source(c.source)
        except KeyError as e:
            if e.args != (c.source,):
                raise
            warnings.warn(f"Reference {c.ref!r} skipped: the source {c.source!r} is not available in read_source()")
            continue

        with warnings.catch_warnings():
            if c.warns:
                warnings.filterwarnings("ignore", message="No surface pressure variable found", category=UserWarning)
            ds = fl.to_xarray(add_earthkit_attrs=False, **c.kwargs)

        path = os.path.join(target_dir, c.ref + ".nc")
        ds.to_netcdf(path)
        ds.close()
        done.add(c.ref)
        paths.append(path)

    return paths


@pytest.mark.parametrize("c", [pytest.param(c, id=c.id) for c in REF_CASES])
def test_xr_engine_hybrid_era5_reference(c):
    # NOTE for developers: the reference files are stored on the remote test-data server and the comparison
    # below is exact (assert_identical). To regenerate them (after an intended change of the output of
    # to_xarray()) or to create the file for a new RefCase, use `_make_reference_files()` defined in this
    # module; its docstring explains how to run it and how to upload the files.
    fl = read_source(c.source)
    if c.warns:
        with pytest.warns(UserWarning, match="No surface pressure variable found"):
            ds = fl.to_xarray(add_earthkit_attrs=False, **c.kwargs)
    else:
        ds = fl.to_xarray(add_earthkit_attrs=False, **c.kwargs)

    ref = ekd.from_source(
        "url", earthkit_remote_test_data_file("xr_engine", "reference_datasets", c.ref + ".nc")
    ).to_xarray()

    if "lnsp" in ref and "ps" in ref:
        # The variable `ps` was calculated from `lnsp`
        xr.testing.assert_allclose(ds["ps"], ref["ps"], rtol=1e-5, atol=1e-5)
        ds["ps"][:] = ref["ps"]  # replace with reference values for identical comparison

    xr.testing.assert_identical(ds, ref)
