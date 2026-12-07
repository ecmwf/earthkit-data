#!/usr/bin/env python3

# (C) Copyright 2026 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of their status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

"""Long test loading every netCDF file of the remote ``test-data/grids/xr``
folder into a FieldList and checking each field's geography.

The files are the xarray grid samples of earthkit-geo's test data (the same
copies live in ``earthkit-geo/tests/data/xr/``). Every expected value comes
from earthkit-geo's own tests of these files — the sources are named in the
comments of the table below — where earthkit-geo checks the grid it detects
against the file's own coordinates, against pyproj or against the eckit grid
of the same specification:

- ``tests/xarray_grid/test_cf_grid_mappings.py`` (PROJECTED_FILES, HEALPIX_FILES)
- ``tests/xarray_grid/test_xarray_grid.py`` (lat/lon, reduced Gaussian, efas,
  polar stereo, CORDEX)
- ``tests/xarray_grid/test_orca.py`` (sosaline_2d.nc)
- ``tests/xarray_grid/test_grib_keys.py`` (cerra_lambert_conformal_no_proj_info.nc)

Only the field count is not in earthkit-geo's tests: it is the number of data
variables of each file indexed by the grid dimensions times their non-grid
dimensions, computed with plain ``xarray`` and earthkit-geo's grid detection
(``earthkit.geo.grids.xarray.loader.variables``), never from earthkit-data.

The geography a field reports is what the earthkit-data xarray reader makes of
these grids (see ``src/earthkit/data/readers/xarray/grid_adapter.py``): the
latitudes, longitudes, shape and grid type are earthkit-geo's, while the
gridspec is earthkit-geo's only when it numbers the field's values in the order
of the data — for a grid with a ``repeated_lon_dim`` or a ``point_order``
(a wrapped regular lat/lon, a reduced Gaussian sub-area crossing the Greenwich
meridian) the spec, the eckit grid and the uid built from it are None.
"""

import numpy as np
import pytest

from earthkit.data import from_source
from earthkit.data.utils.testing import earthkit_remote_test_data_file

NAN = float("nan")

# the corner order used by the tables below: (0, 0), (0, -1), (-1, 0), (-1, -1)
CORNERS = [(0, 0), (0, -1), (-1, 0), (-1, -1)]

# keys a case of the table may hold, everything else is a typo
KNOWN_KEYS = {
    "name",
    "n_fields",
    "shape",
    "grid_type",
    "spec",
    "bbox",
    "corner_lat",
    "corner_lon",
    "first",
    "last",
    "centre",
    "first_row",
    "n_nan",
}


def _check_values(expected, got, what):
    """Compare a nested expectation against what a field answered.

    A dict expects a dict holding at least the expected keys (the gridspec of
    a field also holds what the test does not name, e.g. the full PROJ source);
    a list expects a list of the same length; a number is compared with a
    tolerance that suits both the float32 coordinates of a file (abs=1e-6) and
    the float64 lattices a gridspec states (rel=1e-9).
    """
    if isinstance(expected, dict):
        assert isinstance(got, dict), f"{what}: expected a dict, got {type(got)}"
        for key, value in expected.items():
            assert key in got, f"{what}: no {key!r} in {got}"
            _check_values(value, got[key], f"{what}[{key!r}]")
    elif isinstance(expected, (list, tuple)):
        assert isinstance(got, (list, tuple)), f"{what}: expected a sequence, got {type(got)}"
        assert len(got) == len(expected), f"{what}: {len(got)} values, expected {len(expected)}"
        for i, (e, g) in enumerate(zip(expected, got)):
            _check_values(e, g, f"{what}[{i}]")
    elif isinstance(expected, (int, float)):
        assert got == pytest.approx(expected, rel=1e-9, abs=1e-6), f"{what}: {got} != {expected}"
    else:
        assert got == expected, f"{what}: {got} != {expected}"


def _check_coord(got, expected, what):
    """Compare one coordinate the table states as a number: an expected NaN
    asks for a NaN — earthkit-geo's answer for an invalid point, and NaN equals
    nothing, not even itself, so no approx could check it.
    """
    if np.isnan(expected):
        assert np.isnan(got), f"{what}: expected NaN, got {got}"
    else:
        assert np.isfinite(got), f"{what}: expected {expected}, got {got}"
        assert got == pytest.approx(expected, abs=1e-6), f"{what}: {got} != {expected}"


# --------------------------------------------------------------------------------------
# the table: one case per netCDF file of test-data/grids/xr
#
#   name         the file on the server
#   n_fields     fields of the earthkit-data FieldList (counted with plain xarray,
#                and confirmed by the snapshots of both libraries below)
#   shape        geography shape of every field: 2D for a grid of two dimensions,
#                (npoints,) for a grid indexed by a point index
#   grid_type    the grid type every field reports: earthkit-geo's grid type, the
#                type of the lat/lon grid when the file holds a usable one, even
#                when the grid detected from the mapping is a regular_xy one; a
#                lat/lon grid of nothing but fill is not usable and the type of
#                the detected grid stands. A regular lat/lon grid of 1D axes is
#                "regular_ll", the name of the eckit-geo grid of its spec, and
#                None when its axes fit no spec at all; it is never the
#                "unstructured" of a grid held as a list of points. A 2D grid
#                of the file's own lat/lon reports the eckit-geo type of its
#                spec ("regular_xy", "regular_ll", "ORCA"), None when it has no
#                spec; "unstructured" is left to a 1D list of points without a
#                spec (the selective grids). The type is
#                earthkit-geo's own answer, so unlike the spec below it does not
#                depend on whether that spec numbers the field's values
#   spec         the field's gridspec, or None: None where earthkit-geo detects
#                none, and where its spec would not number the field's values in
#                the order of the data (repeated_lon_dim, point_order: see the
#                module docstring). A dict is checked key by key for the keys it
#                names, a PROJ projection by its type only: the source string is
#                the file's own, or what pyproj makes of it, which earthkit-geo
#                checks in the tests named per file
#   bbox         area(): (north, west, south, east), the extrema of the field's
#                valid points — those whose latitude is finite and within
#                [-90, 90] and whose longitude is finite, the rest (the NaN
#                earthkit-geo makes of a point past the limb of a geostationary
#                disk and of a coordinate held as the netCDF fill value) bounding
#                nothing — with the longitudes normalised modulo 360 by
#                earthkit-data's BoundingBox (src/earthkit/data/utils/bbox.py);
#                a field with no valid point has the invalid box, all its values
#                NaN, stated here as a tuple of NaN
#   corner_lat   latitudes of the four corners of a 2D grid: (0, 0), (0, -1),
#   corner_lon   (-1, 0), (-1, -1); an expected NaN asks for a NaN point
#   first/last   (lat, lon) of the first and last point of the field; likewise
#   first_row    n, lat, lon step: the first parallel of a reduced Gaussian grid,
#                a full row of n points at one latitude, n steps of 360/n degrees
#                from Greenwich
#   centre       (index, lat, lon) of a valid point in the middle of a disk whose
#                edges are beyond the limb
#   n_nan        the NaN points of the field's coordinates: what earthkit-geo
#                answers for a point it cannot place — off the disk of a
#                geostationary projection, or a coordinate held as the netCDF
#                fill value — where the file or pyproj held an infinity or the
#                fill itself; the longitudes are NaN at the same points as the
#                latitudes; a case naming no n_nan has none

GRID_XR_FILES = [
    #   earthkit-geo test_cf_grid_mappings.py:167-211,238-281 (XY): the grid is a regular_xy spec whose points are
    #   the file's own 2D lat/lon, checked against them point for point; the field
    #   reports the type of that lat/lon grid, regular_xy
    dict(
        name="cf_albers_conical_equal_area.nc",
        n_fields=1,
        shape=(20, 30),
        grid_type="regular_xy",
        spec={
            "type": "regular_xy",
            "x": [-1400000.0, 1600000.0, 103448.27586206897],
            "y": [-1000000.0, 1000000.0, 105263.15789473684],
            "projection": {"type": "proj"},
        },
        bbox=(46.4382079417448, -114.00072549092062, 27.323492613097148, -75.50201920408554),
        corner_lat=[27.611192785341533, 27.323492613097148, 45.242643381904486, 44.881247562452735],
        corner_lon=[-110.19591409499635, -79.81271737933366, -114.00072549092062, -75.50201920408554],
        first=(27.611192785341533, -110.19591409499635),
        last=(44.881247562452735, -75.50201920408554),
    ),
    #   earthkit-geo test_cf_grid_mappings.py:167-211,238-281 (XY): the grid is a regular_xy spec whose points are
    #   the file's own 2D lat/lon, checked against them point for point; the field
    #   reports the type of that lat/lon grid, regular_xy
    dict(
        name="cf_albers_conical_equal_area_km.nc",
        n_fields=1,
        shape=(20, 30),
        grid_type="regular_xy",
        spec={
            "type": "regular_xy",
            "x": [-1400000.0, 1600000.0, 103448.27586206897],
            "y": [-1000000.0, 1000000.0, 105263.15789473684],
            "projection": {"type": "proj"},
        },
        bbox=(46.4382079417448, -114.00072549092062, 27.323492613097148, -75.50201920408554),
        corner_lat=[27.611192785341533, 27.323492613097148, 45.242643381904486, 44.881247562452735],
        corner_lon=[-110.19591409499635, -79.81271737933366, -114.00072549092062, -75.50201920408554],
        first=(27.611192785341533, -110.19591409499635),
        last=(44.881247562452735, -75.50201920408554),
    ),
    #   earthkit-geo test_cf_grid_mappings.py:167-211,238-281 (XY): the grid is a regular_xy spec whose points are
    #   the file's own 2D lat/lon, checked against them point for point; the field
    #   reports the type of that lat/lon grid, regular_xy
    dict(
        name="cf_azimuthal_equidistant.nc",
        n_fields=1,
        shape=(20, 30),
        grid_type="regular_xy",
        spec={
            "type": "regular_xy",
            "x": [-1600000.0, 1400000.0, 103448.27586206897],
            "y": [-1200000.0, 800000.0, 105263.15789473684],
            "projection": {"type": "proj"},
        },
        bbox=(37.21156899042497, -37.8024445997541, 18.324067637928867, -4.387661031339093),
        corner_lat=[18.324067637928867, 18.52033978964406, 36.01491309325152, 36.29291101536379],
        corner_lon=[-35.061514786297835, -6.809152634652435, -37.8024445997541, -4.387661031339093],
        first=(18.324067637928867, -35.061514786297835),
        last=(36.29291101536379, -4.387661031339093),
    ),
    #   earthkit-geo test_cf_grid_mappings.py:167-211,238-281 (XY): the grid is a regular_xy spec whose points are
    #   the file's own 2D lat/lon, checked against them point for point; the field
    #   reports the type of that lat/lon grid, regular_xy
    dict(
        name="cf_azimuthal_equidistant_ydesc.nc",
        n_fields=1,
        shape=(20, 30),
        grid_type="regular_xy",
        spec={
            "type": "regular_xy",
            "x": [-1600000.0, 1400000.0, 103448.27586206897],
            "y": [800000.0, -1200000.0, -105263.15789473684],
            "projection": {"type": "proj"},
        },
        bbox=(37.21156899042497, -37.8024445997541, 18.324067637928867, -4.387661031339093),
        corner_lat=[36.01491309325152, 36.29291101536379, 18.324067637928867, 18.52033978964406],
        corner_lon=[-37.8024445997541, -4.387661031339093, -35.061514786297835, -6.809152634652435],
        first=(36.01491309325152, -37.8024445997541),
        last=(18.52033978964406, -6.809152634652435),
    ),
    #   earthkit-geo test_cf_grid_mappings.py:167-211,238-281 (XY): the grid is a regular_xy spec whose points are
    #   the file's own 2D lat/lon, checked against them point for point; the field
    #   reports the type of that lat/lon grid, regular_xy
    dict(
        name="cf_geostationary.nc",
        n_fields=1,
        shape=(20, 30),
        grid_type="regular_xy",
        spec={
            "type": "regular_xy",
            "x": [-2000000.0, 1999999.9999999995, 137931.0344827586],
            "y": [-1400000.0, 1400000.0, 147368.42105263157],
            "projection": {"type": "proj"},
        },
        bbox=(12.974070925251787, -19.06196940859445, -12.974070925251787, 19.06196940859445),
        corner_lat=[-12.974070925251787, -12.974070925251787, 12.974070925251787, 12.974070925251787],
        corner_lon=[-19.06196940859445, 19.06196940859445, -19.06196940859445, 19.06196940859445],
        first=(-12.974070925251787, -19.06196940859445),
        last=(12.974070925251787, 19.06196940859445),
    ),
    #   earthkit-geo test_cf_grid_mappings.py:167-211,238-281 (XY): the grid is a regular_xy spec whose points are
    #   the file's own 2D lat/lon, checked against them point for point; the field
    #   reports the type of that lat/lon grid, regular_xy
    dict(
        name="cf_geostationary_rad.nc",
        n_fields=1,
        shape=(20, 30),
        grid_type="regular_xy",
        spec={
            "type": "regular_xy",
            "x": [-4294322.758333334, 4294322.759365781, 296160.1902654867],
            "y": [-3220742.0708333333, 3220742.069707207, 339025.4810810811],
            "projection": {"type": "proj"},
        },
        bbox=(34.94517029189709, -143.62221034521903, -34.94517029189709, -6.3777896547809405),
        corner_lat=[-34.94517029189709, -34.94517029189709, 34.94517029189709, 34.94517029189709],
        corner_lon=[-143.62221034521903, -6.3777896547809405, -143.62221034521903, -6.3777896547809405],
        first=(-34.94517029189709, -143.62221034521903),
        last=(34.94517029189709, -6.3777896547809405),
    ),
    #   earthkit-geo test_cf_grid_mappings.py:167-211,238-281 (XY): the grid is a regular_xy spec whose points are
    #   the file's own 2D lat/lon, checked against them point for point; the field
    #   reports the type of that lat/lon grid, regular_xy
    dict(
        name="cf_lambert_azimuthal_equal_area.nc",
        n_fields=1,
        shape=(20, 30),
        grid_type="regular_xy",
        spec={
            "type": "regular_xy",
            "x": [-1500000.0, 1500000.0, 103448.27586206897],
            "y": [-1000000.0, 1000000.0, 105263.15789473684],
            "projection": {"type": "proj"},
        },
        bbox=(58.99924821026281, -15.078388021438855, 39.45736559938333, 35.078388021438855),
        corner_lat=[39.45736559938333, 39.45736559938333, 56.64213767393347, 56.64213767393347],
        corner_lon=[-7.569341792667672, 27.56934179266767, -15.078388021438855, 35.078388021438855],
        first=(39.45736559938333, -7.569341792667672),
        last=(56.64213767393347, 35.078388021438855),
    ),
    #   earthkit-geo test_cf_grid_mappings.py:167-211,238-281 (XY): the grid is a regular_xy spec whose points are
    #   the file's own 2D lat/lon, checked against them point for point; the field
    #   reports the type of that lat/lon grid, regular_xy
    dict(
        name="cf_lambert_azimuthal_equal_area_wkt.nc",
        n_fields=1,
        shape=(20, 30),
        grid_type="regular_xy",
        spec={
            "type": "regular_xy",
            "x": [-1500000.0, 1500000.0, 103448.27586206897],
            "y": [-1000000.0, 1000000.0, 105263.15789473684],
            "projection": {"type": "proj"},
        },
        bbox=(58.990772880118264, -14.990260258332626, 39.45965084930542, 34.990260258332626),
        corner_lat=[39.45965084930542, 39.45965084930542, 56.65167216375196, 56.65167216375196],
        corner_lon=[-7.529531108924431, 27.52953110892443, -14.990260258332626, 34.990260258332626],
        first=(39.45965084930542, -7.529531108924431),
        last=(56.65167216375196, 34.990260258332626),
    ),
    #   earthkit-geo test_cf_grid_mappings.py:167-211,238-281 (XY): the grid is a regular_xy spec whose points are
    #   the file's own 2D lat/lon, checked against them point for point; the field
    #   reports the type of that lat/lon grid, regular_xy
    dict(
        name="cf_lambert_conformal_conic_1sp.nc",
        n_fields=1,
        shape=(20, 30),
        grid_type="regular_xy",
        spec={
            "type": "regular_xy",
            "x": [-1400000.0, 1600000.0, 103448.27586206897],
            "y": [-800000.0, 1200000.0, 105263.15789473684],
            "projection": {"type": "proj"},
        },
        bbox=(50.72387728298065, -119.21677526208622, 31.47710576634669, -78.14030515528741),
        corner_lat=[31.79027461200001, 31.47710576634669, 49.385198361467594, 48.97992284860034],
        corner_lon=[-114.73292729860844, -83.20881969613905, -119.21677526208622, -78.14030515528741],
        first=(31.79027461200001, -114.73292729860844),
        last=(48.97992284860034, -78.14030515528741),
    ),
    #   earthkit-geo test_cf_grid_mappings.py:167-211,238-281 (XY): the grid is a regular_xy spec whose points are
    #   the file's own 2D lat/lon, checked against them point for point; the field
    #   reports the type of that lat/lon grid, regular_xy
    dict(
        name="cf_lambert_conformal_conic_2sp.nc",
        n_fields=1,
        shape=(20, 30),
        grid_type="regular_xy",
        spec={
            "type": "regular_xy",
            "x": [-1400000.0, 1600000.0, 103448.27586206897],
            "y": [-800000.0, 1200000.0, 105263.15789473684],
            "projection": {"type": "proj"},
        },
        bbox=(50.76382704720222, -119.27971927008703, 31.438404664725525, -78.06551284351323),
        corner_lat=[31.750089045121644, 31.438404664725525, 49.44385239385515, 49.043943302817425],
        corner_lon=[-114.83521460486905, -83.09110669025783, -119.27971927008703, -78.06551284351323],
        first=(31.750089045121644, -114.83521460486905),
        last=(49.043943302817425, -78.06551284351323),
    ),
    #   earthkit-geo test_cf_grid_mappings.py:167-211,238-281 (XY): the grid is a regular_xy spec whose points are
    #   the file's own 2D lat/lon, checked against them point for point; the field
    #   reports the type of that lat/lon grid, regular_xy
    dict(
        name="cf_lambert_cylindrical_equal_area.nc",
        n_fields=1,
        shape=(20, 30),
        grid_type="regular_xy",
        spec={
            "type": "regular_xy",
            "x": [-2500000.0, 2500000.0, 172413.7931034483],
            "y": [-2500000.0, 2499999.999999999, 263157.8947368421],
            "projection": {"type": "proj"},
        },
        bbox=(20.831765150196475, -24.80639840620961, -20.831765150196475, 24.80639840620961),
        corner_lat=[-20.831765150196475, -20.831765150196475, 20.831765150196475, 20.831765150196475],
        corner_lon=[-24.80639840620961, 24.80639840620961, -24.80639840620961, 24.80639840620961],
        first=(-20.831765150196475, -24.80639840620961),
        last=(20.831765150196475, 24.80639840620961),
    ),
    #   earthkit-geo test_cf_grid_mappings.py:167-211,238-281 (XY): the grid is a regular_xy spec whose points are
    #   the file's own 2D lat/lon, checked against them point for point; the field
    #   reports the type of that lat/lon grid, regular_xy
    dict(
        name="cf_mercator_1sp.nc",
        n_fields=1,
        shape=(20, 30),
        grid_type="regular_xy",
        spec={
            "type": "regular_xy",
            "x": [-2000000.0, 4000000.0, 206896.55172413794],
            "y": [-2000000.0, 2000000.0, 210526.31578947368],
            "projection": {"type": "proj"},
        },
        bbox=(17.790560385794684, -17.96630568239044, -17.790560385794684, 35.932611364780854),
        corner_lat=[-17.790560385794684, -17.790560385794684, 17.790560385794684, 17.790560385794684],
        corner_lon=[-17.96630568239044, 35.932611364780854, -17.96630568239044, 35.932611364780854],
        first=(-17.790560385794684, -17.96630568239044),
        last=(17.790560385794684, 35.932611364780854),
    ),
    #   earthkit-geo test_cf_grid_mappings.py:167-211,238-281 (XY): the grid is a regular_xy spec whose points are
    #   the file's own 2D lat/lon, checked against them point for point; the field
    #   reports the type of that lat/lon grid, regular_xy
    dict(
        name="cf_mercator_2sp.nc",
        n_fields=1,
        shape=(20, 30),
        grid_type="regular_xy",
        spec={
            "type": "regular_xy",
            "x": [-2000000.0, 4000000.0, 206896.55172413794],
            "y": [-2000000.0, 2000000.0, 210526.31578947368],
            "projection": {"type": "proj"},
        },
        bbox=(20.415904306217765, -20.728335622425618, -20.415904306217765, 41.456671244851236),
        corner_lat=[-20.415904306217765, -20.415904306217765, 20.415904306217765, 20.415904306217765],
        corner_lon=[-20.728335622425618, 41.456671244851236, -20.728335622425618, 41.456671244851236],
        first=(-20.415904306217765, -20.728335622425618),
        last=(20.415904306217765, 41.456671244851236),
    ),
    #   earthkit-geo test_cf_grid_mappings.py:167-211,238-281 (XY): the grid is a regular_xy spec whose points are
    #   the file's own 2D lat/lon, checked against them point for point; the field
    #   reports the type of that lat/lon grid, regular_xy
    dict(
        name="cf_oblique_mercator.nc",
        n_fields=1,
        shape=(20, 30),
        grid_type="regular_xy",
        spec={
            "type": "regular_xy",
            "x": [-400000.0, 400000.0, 27586.206896551725],
            "y": [-200000.0, 200000.00000000006, 21052.63157894737],
            "projection": {"type": "proj"},
        },
        bbox=(50.8109595539251, 3.131079026801217, 42.78512347057775, 12.908733238598728),
        corner_lat=[48.90592824529676, 42.78512347057775, 50.8109595539251, 44.48446686886992],
        corner_lon=[3.131079026801217, 8.548771746614278, 7.838321276737361, 12.908733238598728],
        first=(48.90592824529676, 3.131079026801217),
        last=(44.48446686886992, 12.908733238598728),
    ),
    #   earthkit-geo test_cf_grid_mappings.py:167-211,238-281 (XY): the grid is a regular_xy spec whose points are
    #   the file's own 2D lat/lon, checked against them point for point; the field
    #   reports the type of that lat/lon grid, regular_xy
    dict(
        name="cf_orthographic.nc",
        n_fields=1,
        shape=(20, 30),
        grid_type="regular_xy",
        spec={
            "type": "regular_xy",
            "x": [-2500000.0, 2500000.0, 172413.7931034483],
            "y": [-1800000.0, 1800000.0, 189473.68421052632],
            "projection": {"type": "proj"},
        },
        bbox=(46.406702500539396, -32.46311168447269, 11.127825612626774, 32.46311168447269),
        corner_lat=[11.127825612626774, 11.127825612626774, 43.02658294296936, 43.02658294296936],
        corner_lon=[-23.572403194770914, 23.572403194770914, -32.46311168447269, 32.46311168447269],
        first=(11.127825612626774, -23.572403194770914),
        last=(43.02658294296936, 32.46311168447269),
    ),
    #   earthkit-geo test_cf_grid_mappings.py:167-211,238-281 (XY): the grid is a regular_xy spec whose points are
    #   the file's own 2D lat/lon, checked against them point for point; the field
    #   reports the type of that lat/lon grid, regular_xy
    dict(
        name="cf_polar_stereographic_a.nc",
        n_fields=1,
        shape=(20, 30),
        grid_type="regular_xy",
        spec={
            "type": "regular_xy",
            "x": [-800000.0, 800000.0, 55172.41379310345],
            "y": [1000000.0, 2200000.0, 63157.89473684211],
            "projection": {"type": "proj"},
        },
        bbox=(80.95907385541969, 41.34019174590992, 69.03680420739988, 118.65980825409008),
        corner_lat=[78.44165196085872, 78.44165196085872, 69.03680420739988, 69.03680420739988],
        corner_lon=[118.65980825409008, 41.34019174590992, 99.98310652189997, 60.0168934781],
        first=(78.44165196085872, 118.65980825409008),
        last=(69.03680420739988, 60.0168934781),
    ),
    #   earthkit-geo test_cf_grid_mappings.py:167-211,238-281 (XY): the grid is a regular_xy spec whose points are
    #   the file's own 2D lat/lon, checked against them point for point; the field
    #   reports the type of that lat/lon grid, regular_xy
    dict(
        name="cf_polar_stereographic_b.nc",
        n_fields=1,
        shape=(20, 30),
        grid_type="regular_xy",
        spec={
            "type": "regular_xy",
            "x": [-800000.0, 800000.0, 55172.41379310345],
            "y": [1000000.0, 2200000.0, 63157.89473684211],
            "projection": {"type": "proj"},
        },
        bbox=(80.7843228915598, -179.28159527395115, 68.63129821064975, 179.28159527395115),
        corner_lat=[78.21820462082117, 78.21820462082117, 68.63129821064975, 68.63129821064975],
        corner_lon=[-141.34019174590992, 141.34019174590992, -160.0168934781, 160.01689347809997],
        first=(78.21820462082117, -141.34019174590992),
        last=(68.63129821064975, 160.01689347809997),
    ),
    #   earthkit-geo test_cf_grid_mappings.py:167-211,238-281 (XY): the grid is a regular_xy spec whose points are
    #   the file's own 2D lat/lon, checked against them point for point; the field
    #   reports the type of that lat/lon grid, regular_xy
    dict(
        name="cf_sinusoidal.nc",
        n_fields=1,
        shape=(20, 30),
        grid_type="regular_xy",
        spec={
            "type": "regular_xy",
            "x": [-2500000.0, 2500000.0, 172413.7931034483],
            "y": [-2000000.0, 2000000.0, 210526.31578947368],
            "projection": {"type": "proj"},
        },
        bbox=(17.9864118451956, -23.638219922947258, -17.9864118451956, 23.638219922947258),
        corner_lat=[-17.9864118451956, -17.9864118451956, 17.9864118451956, 17.9864118451956],
        corner_lon=[-23.638219922947258, 23.638219922947258, -23.638219922947258, 23.638219922947258],
        first=(-17.9864118451956, -23.638219922947258),
        last=(17.9864118451956, 23.638219922947258),
    ),
    #   earthkit-geo test_cf_grid_mappings.py:167-211,238-281 (XY): the grid is a regular_xy spec whose points are
    #   the file's own 2D lat/lon, checked against them point for point; the field
    #   reports the type of that lat/lon grid, regular_xy
    dict(
        name="cf_stereographic.nc",
        n_fields=1,
        shape=(20, 30),
        grid_type="regular_xy",
        spec={
            "type": "regular_xy",
            "x": [-1200000.0, 1200000.0, 82758.62068965517],
            "y": [-800000.0, 800000.0000000002, 84210.52631578948],
            "projection": {"type": "proj"},
        },
        bbox=(59.17567691751426, -15.242474683964332, 43.76786850751189, 25.242474683964332),
        corner_lat=[43.76786850751189, 43.76786850751189, 57.61242997603523, 57.61242997603523],
        corner_lon=[-9.894549856274182, 19.894549856274182, -15.242474683964332, 25.242474683964332],
        first=(43.76786850751189, -9.894549856274182),
        last=(57.61242997603523, 25.242474683964332),
    ),
    #   earthkit-geo test_cf_grid_mappings.py:167-211,238-281 (XY): the grid is a regular_xy spec whose points are
    #   the file's own 2D lat/lon, checked against them point for point; the field
    #   reports the type of that lat/lon grid, regular_xy
    dict(
        name="cf_transverse_mercator.nc",
        n_fields=1,
        shape=(20, 30),
        grid_type="regular_xy",
        spec={
            "type": "regular_xy",
            "x": [200000.0, 800000.0, 20689.655172413793],
            "y": [5300000.0, 5900000.0, 31578.947368421053],
            "projection": {"type": "proj"},
        },
        bbox=(53.24916609742959, 4.51137147886854, 47.783414278877466, 13.48862852113146),
        corner_lat=[47.783414278877466, 47.783414278877466, 53.164647729617975, 53.164647729617975],
        corner_lon=[4.994729765185127, 13.005270234814873, 4.51137147886854, 13.48862852113146],
        first=(47.783414278877466, 4.994729765185127),
        last=(53.164647729617975, 13.48862852113146),
    ),
    #   earthkit-geo test_cf_grid_mappings.py:167-211,238-281 (XY): the grid is a regular_xy spec whose points are
    #   the file's own 2D lat/lon, checked against them point for point; the field
    #   reports the type of that lat/lon grid, regular_xy
    dict(
        name="cf_vertical_perspective.nc",
        n_fields=1,
        shape=(20, 30),
        grid_type="regular_xy",
        spec={
            "type": "regular_xy",
            "x": [-1800000.0, 1800000.0, 124137.93103448275],
            "y": [-1200000.0, 1200000.0, 126315.78947368421],
            "projection": {"type": "proj"},
        },
        bbox=(30.87856547564348, -49.23189176605942, 8.197465725608158, -10.76810823394058),
        corner_lat=[8.197465725608158, 8.197465725608158, 29.99982303920083, 29.99982303920083],
        corner_lon=[-46.75066086459634, -13.249339135403659, -49.23189176605942, -10.76810823394058],
        first=(8.197465725608158, -46.75066086459634),
        last=(29.99982303920083, -10.76810823394058),
    ),
    #   earthkit-geo test_cf_grid_mappings.py:167-211,238-281 (XY, 432x432, lat/lon named lat/lon): the grid is a
    #   regular_xy spec whose points are
    #   the file's own 2D lat/lon, checked against them point for point; the field
    #   reports the type of that lat/lon grid, regular_xy
    dict(
        name="ice_lambert_azimuthal_nh.nc",
        n_fields=3,
        shape=(432, 432),
        grid_type="regular_xy",
        spec={
            "type": "regular_xy",
            "x": [-5387500.0, 5387500.0, 25000.0],
            "y": [5387500.0, -5387500.0, -25000.0],
            "projection": {"type": "proj"},
        },
        bbox=(89.84172821044922, -179.8670654296875, 16.623926162719727, 179.8670654296875),
        corner_lat=[16.623926162719727, 16.623926162719727, 16.623926162719727, 16.623926162719727],
        corner_lon=[-135.0, 135.0, -45.0, 45.0],
        first=(16.623926162719727, -135.0),
        last=(16.623926162719727, 45.0),
    ),
    #   earthkit-geo test_cf_grid_mappings.py:167-211,238-281 (XY, 432x432, lat/lon named lat/lon): the grid is a
    #   regular_xy spec whose points are
    #   the file's own 2D lat/lon, checked against them point for point; the field
    #   reports the type of that lat/lon grid, regular_xy
    dict(
        name="ice_lambert_azimuthal_sh.nc",
        n_fields=3,
        shape=(432, 432),
        grid_type="regular_xy",
        spec={
            "type": "regular_xy",
            "x": [-5387500.0, 5387500.0, 25000.0],
            "y": [5387500.0, -5387500.0, -25000.0],
            "projection": {"type": "proj"},
        },
        bbox=(-16.623926162719727, -179.8670654296875, -89.84172821044922, 179.8670654296875),
        corner_lat=[-16.623926162719727, -16.623926162719727, -16.623926162719727, -16.623926162719727],
        corner_lon=[-45.0, 45.0, -135.0, 135.0],
        first=(-16.623926162719727, -45.0),
        last=(-16.623926162719727, 135.0),
    ),
    #   earthkit-geo test_cf_grid_mappings.py:167-211,238-281 (SPEC): the grid is a regular_xy spec reproducing,
    #   point for point, what the projection computes from the file's 1D axes;
    #   the file holds no lat/lon, so the field reports regular_xy
    dict(
        name="cf_transverse_mercator_xy_only.nc",
        n_fields=1,
        shape=(20, 30),
        grid_type="regular_xy",
        spec={
            "type": "regular_xy",
            "x": [200000.0, 800000.0, 20689.655172413793],
            "y": [5300000.0, 5900000.0, 31578.947368421053],
            "projection": {"type": "proj"},
        },
        bbox=(53.24916609742959, 4.511371478868547, 47.783414278877466, 13.488628521131453),
        corner_lat=[47.783414278877466, 47.783414278877466, 53.164647729617975, 53.164647729617975],
        corner_lon=[4.994729765185118, 13.005270234814883, 4.511371478868547, 13.488628521131453],
        first=(47.783414278877466, 4.994729765185118),
        last=(53.164647729617975, 13.488628521131453),
    ),
    #   earthkit-geo test_cf_grid_mappings.py:167-211,238-281 (SPEC): the grid is a regular_xy spec reproducing,
    #   point for point, what the projection computes from the file's 1D axes;
    #   the file holds no lat/lon, so the field reports regular_xy
    dict(
        name="gdal_cf_aea2sp_invf.nc",
        n_fields=1,
        shape=(14, 11),
        grid_type="regular_xy",
        spec={
            "type": "regular_xy",
            "x": [-1894646.35, -1843852.7417525775, 5079.360824742268],
            "y": [2606111.15, 2672144.288888889, 5079.472222222223],
            "projection": {"type": "proj"},
        },
        bbox=(59.262202478678844, -126.83223484878319, 58.49303077481057, -125.7330182920721),
        corner_lat=[58.49303077481057, 58.64833915183628, 59.10413994129005, 59.262202478678844],
        corner_lon=[-126.49685582658522, -125.7330182920721, -126.83223484878319, -126.06117725964369],
        first=(58.49303077481057, -126.49685582658522),
        last=(59.262202478678844, -126.06117725964369),
    ),
    #   earthkit-geo test_cf_grid_mappings.py:167-211,238-281 (SPEC): the grid is a regular_xy spec reproducing,
    #   point for point, what the projection computes from the file's 1D axes;
    #   the file holds no lat/lon, so the field reports regular_xy
    dict(
        name="gdal_cf_lcc1sp.nc",
        n_fields=1,
        shape=(14, 11),
        grid_type="regular_xy",
        spec={
            "type": "regular_xy",
            "x": [-1894646.35, -1843852.7417525775, 5079.360824742268],
            "y": [2606111.15, 2672144.288888889, 5079.472222222223],
            "projection": {"type": "proj"},
        },
        bbox=(47.10151930989489, -118.09551488991579, 46.49005522849975, -117.35619634435352),
        corner_lat=[46.49005522849975, 46.56042278253541, 47.031045816098356, 47.10151930989489],
        corner_lon=[-117.96049811388251, -117.35619634435352, -118.09551488991579, -117.48779237264864],
        first=(46.49005522849975, -117.96049811388251),
        last=(47.10151930989489, -117.48779237264864),
    ),
    #   earthkit-geo test_cf_grid_mappings.py:167-211,238-281 (SPEC): the grid is a regular_xy spec reproducing,
    #   point for point, what the projection computes from the file's 1D axes;
    #   the file holds no lat/lon, so the field reports regular_xy
    dict(
        name="gdal_cf_lcc2sp.nc",
        n_fields=1,
        shape=(14, 11),
        grid_type="regular_xy",
        spec={
            "type": "regular_xy",
            "x": [-1894646.35, -1843852.7417525775, 5079.360824742268],
            "y": [2606111.15, 2672144.288888889, 5079.472222222223],
            "projection": {"type": "proj"},
        },
        bbox=(60.62695626870784, -129.63751064182992, 59.9643751332635, -128.45430637258298),
        corner_lat=[59.9643751332635, 60.11003771894698, 60.48026353944408, 60.62695626870784],
        corner_lon=[-129.25068190848262, -128.45430637258298, -129.63751064182992, -128.8332128012378],
        first=(59.9643751332635, -129.25068190848262),
        last=(60.62695626870784, -128.8332128012378),
    ),
    #   earthkit-geo test_cf_grid_mappings.py:167-211,238-281 (SPEC): the grid is a regular_xy spec reproducing,
    #   point for point, what the projection computes from the file's 1D axes;
    #   the file holds no lat/lon, so the field reports regular_xy
    dict(
        name="gdal_MODIS_ARRAY.nc",
        n_fields=1,
        shape=(4, 4),
        grid_type="regular_xy",
        spec={
            "type": "regular_xy",
            "x": [-7273893.820833334, -7273198.851670338, 231.656387665198],
            "y": [5049992.781662996, 5049297.8125, -231.656387665198],
            "projection": {"type": "proj"},
        },
        bbox=(45.41562499592131, -93.19011336887564, 45.40937499592188, -93.17089836833136),
        corner_lat=[45.41562499592131, 45.41562499592131, 45.40937499592188, 45.40937499592188],
        corner_lon=[-93.19011336887564, -93.18120971308156, -93.1798010388553, -93.17089836833136],
        first=(45.41562499592131, -93.19011336887564),
        last=(45.40937499592188, -93.17089836833136),
    ),
    #   earthkit-geo test_cf_grid_mappings.py:167-211,238-281 (SPEC): the grid is a regular_xy spec reproducing,
    #   point for point, what the projection computes from the file's 1D axes;
    #   the file holds no lat/lon, so the field reports regular_xy
    dict(
        name="gdal_polar_stero_variant_a.nc",
        n_fields=1,
        shape=(2, 2),
        grid_type="regular_xy",
        spec={
            "type": "regular_xy",
            "x": [0.0, 5000.0, 5000.0],
            "y": [8040000.0, 8045000.0, 5000.0],
            "projection": {"type": "proj"},
        },
        bbox=(43.96345140779081, 137.03316679733985, 43.90700607773442, 137.11154950897944),
        corner_lat=[43.92918053563673, 43.96345140779081, 43.90700607773442, 43.94125288822242],
        corner_lon=[137.11154950897944, 137.08075175352838, 137.0639874869103, 137.03316679733985],
        first=(43.92918053563673, 137.11154950897944),
        last=(43.94125288822242, 137.03316679733985),
    ),
    #   earthkit-geo test_cf_grid_mappings.py:167-211,238-281 (SPEC): the grid is a regular_xy spec reproducing,
    #   point for point, what the projection computes from the file's 1D axes;
    #   the file holds no lat/lon, so the field reports regular_xy
    dict(
        name="gdal_polar_stero_variant_b.nc",
        n_fields=1,
        shape=(2, 2),
        grid_type="regular_xy",
        spec={
            "type": "regular_xy",
            "x": [0.0, 5000.0, 5000.0],
            "y": [8040000.0, 8045000.0, 5000.0],
            "projection": {"type": "proj"},
        },
        bbox=(43.963451407790814, 137.03316679733985, 43.90700607773443, 137.11154950897944),
        corner_lat=[43.92918053563674, 43.963451407790814, 43.90700607773443, 43.94125288822243],
        corner_lon=[137.11154950897944, 137.08075175352838, 137.0639874869103, 137.03316679733985],
        first=(43.92918053563674, 137.11154950897944),
        last=(43.94125288822243, 137.03316679733985),
    ),
    #   earthkit-geo test_cf_grid_mappings.py:167-211,238-281 (LL): a regular lat/lon grid (geographic or rotated),
    #   its points the mesh of the file's own 2D lat/lon
    dict(
        name="cf_latitude_longitude.nc",
        n_fields=1,
        shape=(20, 30),
        grid_type="regular_ll",
        spec={
            "grid": [4.137931034483, 6.315789473684],
            "area": [60.0, 20.0, -60.0, 140.0],
            "order": "i+j+",
            "reference": [3.448275862069, 3.157894736842],
        },
        bbox=(60.0, 20.0, -60.0, 140.0),
        corner_lat=[-60.0, -60.0, 60.0, 60.0],
        corner_lon=[20.0, 140.0, 20.0, 140.0],
        first=(-60.0, 20.0),
        last=(60.0, 140.0),
    ),
    #   earthkit-geo test_cf_grid_mappings.py:167-211,238-281 (LL): a regular lat/lon grid (geographic or rotated),
    #   its points the mesh of the file's own 2D lat/lon
    dict(
        name="cf_rotated_latitude_longitude.nc",
        n_fields=1,
        shape=(20, 30),
        grid_type="regular_ll",
        spec={
            "grid": [2.413793103448, 2.631578947368],
            "area": [30.0, -30.0, -20.0, 40.0],
            "order": "i+j+",
            "reference": [1.379310344828, 1.052631578947],
            "projection": {"type": "rotation", "south_pole": [170.0, -40.0]},
        },
        bbox=(79.96438510578015, -179.87649553050025, 19.365186298773907, 179.81534678265785),
        corner_lat=[23.800850702609715, 19.365186298773907, 63.627767071865904, 56.057503314233784],
        corner_lon=[139.1014702421274, -150.1899029904835, 92.88684076912887, -104.4591967987756],
        first=(23.800850702609715, 139.1014702421274),
        last=(56.057503314233784, -104.4591967987756),
    ),
    #   earthkit-geo test_cf_grid_mappings.py:197-199,348-395 (SPEC): the file's lat/lon variables hold
    #   nothing but its 9.97e36 fill value: earthkit-geo turns that fill into NaN,
    #   finds no usable lat/lon grid in the file and keeps the regular_xy grid the
    #   expanded grid_mapping attribute describes, its points computed from the
    #   file's x and y: 12 real points one metre apart on an OSGB (transverse
    #   mercator) plane near (49.766 N, 7.556 W); the field reports that spec, its
    #   eckit grid and the uid built from it, and the box spans the same 12 points
    dict(
        name="gdal_expanded_form_of_grid_mapping.nc",
        n_fields=2,
        shape=(3, 4),
        grid_type="regular_xy",
        spec={
            "type": "regular_xy",
            "x": [0.0, 3.0, 1.0],
            "y": [0.0, 2.0, 1.0],
            "projection": {
                "type": "proj",
                "source": (
                    "+proj=tmerc +lat_0=49 +lon_0=-2 +k=0.9996012717 +x_0=400000 "
                    "+y_0=-100000 +ellps=airy +units=m +no_defs +type=crs"
                ),
            },
        },
        bbox=(49.766205711181016, -7.556450571739105, 49.766185810692114, -7.5564070520951425),
        corner_lat=[49.766185810692114, 49.766187805433816, 49.766203716438056, 49.766205711181016],
        corner_lon=[-7.556448518633385, -7.5564070520951425, -7.556450571739105, -7.556409105185734],
        first=(49.766185810692114, -7.556448518633385),
        last=(49.766205711181016, -7.556409105185734),
    ),
    #   earthkit-geo test_cf_grid_mappings.py:169-207,242-281 (FALLBACK): the projection computes points the spec
    #   of no grid can reproduce: no gridspec, so the 2D field has no grid type
    #   (None) and keeps the file's own coordinates
    #   test_cf_grid_mappings.py:297-343: 30 of the 121 points fall past the limb,
    #   where pyproj computed an infinity: earthkit-geo answers NaN, so three
    #   corners and the first point of the field are NaN; the box spans the 91
    #   valid points; the centre sample is a valid point
    dict(
        name="gdal_geos_microradian.nc",
        n_fields=1,
        shape=(11, 11),
        n_nan=30,
        grid_type=None,
        spec=None,
        bbox=(59.15691743203387, -169.58538620191896, -7.084404828091442, -76.9269385520112),
        corner_lat=[NAN, NAN, NAN, -6.5820596634798925],
        corner_lon=[NAN, NAN, NAN, -82.91727159168234],
        first=(NAN, NAN),
        last=(-6.5820596634798925, -82.91727159168234),
        centre=(60, 22.476970197181174, -113.82195154668392),
    ),
    #   earthkit-geo test_cf_grid_mappings.py:169-207,242-281 (FALLBACK): the projection computes points the spec
    #   of no grid can reproduce: no gridspec, so the 2D field has no grid type
    #   (None) and keeps the file's own coordinates
    #   test_cf_grid_mappings.py:297-343: 52 of the 121 points fall past the limb,
    #   where pyproj computed an infinity: earthkit-geo answers NaN, so all four
    #   corners and both ends of the field are NaN and bound nothing; the box
    #   spans the 69 valid points; the centre is the sub-satellite point, as
    #   earthkit-geo checks for the angles of the same disk
    dict(
        name="gdal_geos_rad.nc",
        n_fields=1,
        shape=(11, 11),
        n_nan=52,
        grid_type=None,
        spec=None,
        bbox=(47.956989296606935, -142.27649248073755, -47.956998151734666, -36.72349671763361),
        corner_lat=[NAN, NAN, NAN, NAN],
        corner_lon=[NAN, NAN, NAN, NAN],
        first=(NAN, NAN),
        last=(NAN, NAN),
        centre=(60, -4.822580190250265e-06, -89.499995209704),
    ),
    #   earthkit-geo test_cf_grid_mappings.py:208-211,579-611: the nested level-2
    #   sphere: 192 cells whose centres the file holds and the eckit grid of the
    #   same spec repeats, to 1e-6 degrees
    dict(
        name="cf_healpix_nested.nc",
        n_fields=1,
        shape=(192,),
        grid_type="HEALPix",
        spec={
            "grid": "H4",
            "order": "nested",
        },
        bbox=(78.28414760510762, 0.0, -78.28414760510762, 348.75),
        first=(9.59406822686046, 45.0),
        last=(-9.59406822686046, 315.0),
    ),
    #   earthkit-geo test_cf_grid_mappings.py:208-211,579-611: the same level-2
    #   sphere indexed in the ring scheme
    dict(
        name="cf_healpix_ring.nc",
        n_fields=1,
        shape=(192,),
        grid_type="HEALPix",
        spec={"grid": "H4"},
        bbox=(78.28414760510762, 0.0, -78.28414760510762, 348.75),
        first=(78.28414760510762, 45.0),
        last=(-78.28414760510762, 315.0),
    ),
    #   earthkit-geo test_cf_grid_mappings.py:613-645: cells 100 to 259 of the nested
    #   level-3 sphere: an eckit HEALPix grid knows no sub-area, so there is no
    #   gridspec and the points are the unstructured scatter of those cells' centres
    dict(
        name="cf_healpix_subset.nc",
        n_fields=1,
        shape=(160,),
        grid_type="unstructured",
        spec=None,
        bbox=(84.14973293629664, 0.0, -35.68533471265204, 354.375),
        first=(35.68533471265204, 123.75),
        last=(-24.624318352164074, 0.0),
    ),
    #   earthkit-geo test_xarray_grid.py:166-192: a 30 degree global regular lat/lon
    #   mesh, 7 latitudes by 12 longitudes
    dict(
        name="test_single.nc",
        n_fields=1,
        shape=(7, 12),
        grid_type="regular_ll",
        spec={
            "grid": [30.0, 30.0],
            "area": [90.0, 0.0, -90.0, 330.0],
        },
        bbox=(90.0, 0.0, -90.0, 330.0),
        corner_lat=[90.0, 90.0, -90.0, -90.0],
        corner_lon=[0.0, 330.0, 0.0, 330.0],
        first=(90.0, 0.0),
        last=(-90.0, 330.0),
    ),
    #   earthkit-geo test_xarray_grid.py:221-272: a 0.2 degree global ocean grid
    #   without the poles, latitudes ascending: the spec states the i+j+ order
    dict(
        name="latlon_02x02_ocean_nopole_jplus.nc",
        n_fields=2,
        shape=(899, 1800),
        grid_type="regular_ll",
        spec={
            "grid": [0.2, 0.2],
            "area": [89.8, -180.0, -89.8, 179.8],
            "order": "i+j+",
        },
        bbox=(89.80000305175781, -180.0, -89.80000305175781, 179.8000030517578),
        corner_lat=[-89.80000305175781, -89.80000305175781, 89.80000305175781, 89.80000305175781],
        corner_lon=[-180.0, 179.8000030517578, -180.0, 179.8000030517578],
        first=(-89.80000305175781, -180.0),
        last=(89.80000305175781, 179.8000030517578),
    ),
    #   earthkit-geo test_xarray_grid.py:221-272: the same grid, latitudes descending:
    #   the default north-to-south order, not repeated in the spec
    dict(
        name="latlon_02x02_ocean_nopole_jminus.nc",
        n_fields=1,
        shape=(899, 1800),
        grid_type="regular_ll",
        spec={
            "grid": [0.2, 0.2],
            "area": [89.8, -180.0, -89.8, 179.8],
        },
        bbox=(89.80000305175781, -180.0, -89.80000305175781, 179.8000030517578),
        corner_lat=[89.80000305175781, 89.80000305175781, -89.80000305175781, -89.80000305175781],
        corner_lon=[-180.0, 179.8000030517578, -180.0, 179.8000030517578],
        first=(89.80000305175781, -180.0),
        last=(-89.80000305175781, 179.8000030517578),
    ),
    #   earthkit-geo test_xarray_grid.py:274-319: a 1/12 degree float32 ocean grid,
    #   its increment snapped onto the 1/12 lattice, 90 to -80 degrees north
    dict(
        name="latlon_1_per_12_ocean_nopole_jplus.nc",
        n_fields=1,
        shape=(2041, 4320),
        grid_type="regular_ll",
        spec={
            "grid": [0.083333333333, 0.083333333333],
            "area": [90.0, -180.0, -80.0, 179.916666666667],
            "order": "i+j+",
        },
        bbox=(90.0, -180.0, -80.0, 179.91668701171875),
        corner_lat=[-80.0, -80.0, 90.0, 90.0],
        corner_lon=[-180.0, 179.91668701171875, -180.0, 179.91668701171875],
        first=(-80.0, -180.0),
        last=(90.0, 179.91668701171875),
    ),
    #   earthkit-geo test_xarray_grid.py:374-410: a 1/60 degree grid whose corners
    #   fall half an increment off the lattice: the offset is the reference
    dict(
        name="storm_track_id_latlon_1_per_60_jminus.nc",
        n_fields=1,
        shape=(2400, 3600),
        grid_type="regular_ll",
        spec={
            "grid": [0.016666666667, 0.016666666667],
            "area": [69.991666666667, -24.991666666667, 30.008333333333, 34.991666666667],
            "order": "i+j+",
            "reference": [0.008333333333, 0.008333333333],
        },
        bbox=(69.99166666666667, -24.991666666666674, 30.008333333333326, 34.991666666666674),
        corner_lat=[30.008333333333326, 30.008333333333326, 69.99166666666667, 69.99166666666667],
        corner_lon=[-24.991666666666674, 34.991666666666674, -24.991666666666674, 34.991666666666674],
        first=(30.008333333333326, -24.991666666666674),
        last=(69.99166666666667, 34.991666666666674),
    ),
    #   earthkit-geo test_xarray_grid.py:324-369: a wrapped 1/30 degree grid holding
    #   both edges of the globe (its spec: grid [1/30, 1/30], area [39.966666666667,
    #   -180.0, -40.0, 180.0]). earthkit-geo marks the repeated longitude column
    #   (repeated_lon_dim), which the eckit grid counts once; earthkit-data holds
    #   every column of the file, so the field reports no spec. The grid still is
    #   the regular lat/lon one earthkit-geo fitted a spec to, and keeps its type
    dict(
        name="lai_subarea_latlon_1_per_30_jminus.nc",
        n_fields=3,
        shape=(2400, 10801),
        grid_type="regular_ll",
        spec=None,
        bbox=(39.96666670670868, -180.0, -39.999999879973984, 179.96666630662196),
        corner_lat=[39.96666670670868, 39.96666670670868, -39.999999879973984, -39.999999879973984],
        corner_lon=[-180.0, -180.0, -180.0, -180.0],
        first=(39.96666670670868, -180.0),
        last=(-39.999999879973984, -180.0),
    ),
    #   earthkit-geo test_xarray_grid.py:624-671: a Lambert azimuthal equal-area plane
    #   in metres, three variables on it; the spec's projection is the file's own
    #   proj4_params, and the file's 2D lat/lon make the type regular_xy
    dict(
        name="efas.nc",
        n_fields=3,
        shape=(950, 1000),
        grid_type="regular_xy",
        spec={
            "type": "regular_xy",
            "x": [2502500.0, 7497500.0, 5000.0],
            "y": [5497500.0, 752500.0, -5000.0],
            "projection": {
                "type": "proj",
                "source": "+proj=laea +lat_0=52 +lon_0=10 +x_0=4321000 +y_0=3210000 +ellps=GRS80 +units=m +no_defs",
            },
        },
        bbox=(72.64162436391234, -35.034023999999995, 23.942342882929605, 73.93767587613708),
        corner_lat=[66.9821429989222, 58.24673887576243, 27.802844211251625, 23.942342882929605],
        corner_lon=[-35.034023999999995, 73.93767587613708, -8.229274420493763, 41.13970495087975],
        first=(66.9821429989222, -35.034023999999995),
        last=(23.942342882929605, 41.13970495087975),
    ),
    #   earthkit-geo test_xarray_grid.py:674-726: a polar stereographic plane held as
    #   its 1D axes only; the axes' ranges are the spec's, y running north with the
    #   file's rows; the projection is the one pyproj reads from the crs_wkt
    dict(
        name="polar_stereo_north_amsr2.nc",
        n_fields=1,
        shape=(1792, 1216),
        grid_type="regular_xy",
        spec={
            "type": "regular_xy",
            "x": [-3846875.0, 3746875.0, 6250.0],
            "y": [-5346875.0, 5846875.0, 6250.0],
            "projection": {"type": "proj"},
        },
        bbox=(89.95920311545493, -180.0, 31.010026816571774, 179.9534936956735),
        corner_lat=[33.9555563174833, 34.376025260359775, 31.010026816571774, 31.39475521463545],
        corner_lon=[-80.733592444807, -9.978773626906701, 168.34239461727978, 102.34687929056817],
        first=(33.9555563174833, -80.733592444807),
        last=(31.39475521463545, 102.34687929056817),
    ),
    #   earthkit-geo test_xarray_grid.py:2319-2360: a regular lat/lon grid in the
    #   rotated frame of its grid mapping, south pole at (18.0, -39.25), the antipode
    #   of the grid north pole (39.25, -162.0); the file's own lat/lon make the type
    #   regular_ll
    dict(
        name="cordex.nc",
        n_fields=2,
        shape=(19, 15),
        grid_type="regular_ll",
        spec={
            "grid": [0.10999999999999995, 0.11],
            "area": [-8.58, -5.77, -10.56, -4.23],
            "order": "i+j+",
            "reference": [0.059999999999997514, 0.0],
            "projection": {"type": "rotation", "south_pole": [18.0, -39.25]},
        },
        bbox=(42.009117126464844, 10.328210830688477, 39.9014778137207, 12.565728187561035),
        corner_lat=[39.9014778137207, 40.034793853759766, 41.87095260620117, 42.009117126464844],
        corner_lon=[10.598002433776855, 12.565728187561035, 10.328210830688477, 12.366972923278809],
        first=(39.9014778137207, 10.598002433776855),
        last=(42.009117126464844, 12.366972923278809),
    ),
    #   earthkit-geo test_orca.py:397-424: an ORAS5 field on the ORCA025 T points of
    #   the eckit atlas: the spec names that grid, and the atlas' points sit within
    #   1e-5 degrees of the file's nav_lat/nav_lon everywhere but the tripolar fold
    #   the bbox west is earthkit-geo's -180.00001525878906 normalised modulo 360 by
    #   earthkit-data's BoundingBox: the fold line of the atlas lies past 180 degrees
    dict(
        name="sosaline_2d.nc",
        n_fields=1,
        shape=(1021, 1442),
        grid_type="ORCA",
        spec={"grid": "ORCA025_T"},
        bbox=(89.94786834716797, 179.99998474121094, -77.0104751586914, 180.00001525878906),
        corner_lat=[-77.0104751586914, -77.0104751586914, 49.99549865722656, 49.99549865722656],
        corner_lon=[72.74999237060547, 73.0, 73.00000762939453, 73.0],
        first=(-77.0104751586914, 72.74999237060547),
        last=(49.99549865722656, 73.0),
    ),
    #   earthkit-geo test_grib_keys.py:607-640: no CF grid mapping: the projection
    #   comes from the GRIB keys of the message, a lambert grid on the default GRIB2
    #   sphere, spacing 5500 m; the file's own lat/lon make the type regular_xy
    dict(
        name="cerra_lambert_conformal_no_proj_info.nc",
        n_fields=1,
        shape=(1069, 1069),
        grid_type="regular_xy",
        spec={
            "type": "regular_xy",
            "x": [-2937000.045080067, 2936999.954919933, 5500.0],
            "y": [-2937000.0094558904, 2936999.9905441096, 5500.0],
            "projection": {"type": "proj"},
        },
        bbox=(75.34678492314951, 6.94708369753805e-05, 20.292280999999985, 359.9999590223182),
        corner_lat=[20.292280999999985, 20.292281240515106, 63.76951352986503, 63.76951413651087],
        corner_lon=[342.514057, 33.485942276800564, 301.89491723658386, 74.10508163756856],
        first=(20.292280999999985, 342.514057),
        last=(63.76951413651087, 74.10508163756856),
    ),
    #   earthkit-geo test_xarray_grid.py:768-807,975-999: the global octahedral O32
    #   grid: its 20 northernmost points share the first Gaussian parallel, 18
    #   degrees apart in longitude from Greenwich
    dict(
        name="t2m_O32.nc",
        n_fields=1,
        shape=(5248,),
        grid_type="reduced_gg",
        spec={"grid": "O32"},
        bbox=(87.86379883923259, 0.0, -87.86379883923259, 357.5),
        first=(87.86379883923259, 0.0),
        last=(-87.86379883923259, 342.0),
        first_row=(20, 87.86379883923259, 18.0),
    ),
    #   earthkit-geo test_xarray_grid.py:729-766,975-999: the real IFS sample on the
    #   octahedral O1280 grid: its first parallel of 20 points sits at 89.946 degrees,
    #   18 degrees apart in longitude
    dict(
        name="t2m_O1280.nc",
        n_fields=1,
        shape=(6599680,),
        grid_type="reduced_gg",
        spec={"grid": "O1280"},
        bbox=(89.94618771566277, 0.0, -89.94618771566277, 359.9299065420561),
        first=(89.94618771566277, 0.0),
        last=(-89.94618771566277, 342.0),
        first_row=(20, 89.946, 18.0),
    ),
    #   earthkit-geo test_xarray_grid.py:809-848,975-999: the global classical N16
    #   grid: its first parallel of 20 points spaced 360/20 degrees from Greenwich
    dict(
        name="t2m_N16.nc",
        n_fields=1,
        shape=(1688,),
        grid_type="reduced_gg",
        spec={"grid": "N16"},
        bbox=(85.76058712044379, 0.0, -85.76058712044379, 354.375),
        first=(85.76058712044379, 0.0),
        last=(-85.76058712044379, 342.0),
        first_row=(20, 85.76058712044379, 18.0),
    ),
    #   earthkit-geo test_xarray_grid.py:809-848,975-999: the global classical N80
    #   grid: its first parallel of 18 points spaced 360/18 degrees from Greenwich
    dict(
        name="t2m_N80.nc",
        n_fields=1,
        shape=(35718,),
        grid_type="reduced_gg",
        spec={"grid": "N80"},
        bbox=(89.14151942646126, 0.0, -89.14151942646126, 358.875),
        first=(89.14151942646126, 0.0),
        last=(-89.14151942646126, 340.0),
        first_row=(18, 89.14151942646126, 20.0),
    ),
    #   earthkit-geo test_xarray_grid.py:851-972 (T2M_SUBAREA_FILES): the file is
    #   that cut of its global grid: a cut east of Greenwich, in the order of the file. The points sit in the area
    #   [50.0, 10.0, 40.0, 20.0]
    #   it was cut with.
    dict(
        name="t2m_O1280_area_east.nc",
        n_fields=1,
        shape=(10184,),
        grid_type="reduced_gg",
        spec={
            "grid": "O1280",
            "area": [49.94727462322616, 10.0, 40.035148467107945, 20.0],
        },
        bbox=(49.94727462322616, 10.0, 40.035148467107945, 20.0),
        first=(49.94727462322616, 10.034843205574912),
        last=(40.035148467107945, 19.888111888111887),
    ),
    #   earthkit-geo test_xarray_grid.py:851-972 (T2M_SUBAREA_FILES): the file is
    #   that cut of its global grid: a cut crossing Greenwich: earthkit-geo reports a point_order the eckit grid
    #   of its spec would need, so the field reports no spec. The points sit in the area [55.0, -5.0, 45.0, 5.0]
    #   it was cut with.
    dict(
        name="t2m_O1280_area_cross0.nc",
        n_fields=1,
        shape=(9058,),
        grid_type="reduced_gg",
        spec=None,
        bbox=(54.93848701989583, -5.0, 45.026360945255334, 5.0),
        first=(54.93848701989583, -2.498001805406602e-16),
        last=(45.026360945255334, -0.1397515527950315),
    ),
    #   earthkit-geo test_xarray_grid.py:851-972 (T2M_SUBAREA_FILES): the file is
    #   that cut of its global grid: a band of full parallels: its spec spans 0 to 360 degrees. The points sit in
    #   the area [45.0, 0.0, 44.7, 360.0]
    #   it was cut with.
    dict(
        name="t2m_O1280_band.nc",
        n_fields=1,
        shape=(10344,),
        grid_type="reduced_gg",
        spec={
            "grid": "O1280",
            "area": [44.95606217816362, 0.0, 44.74516587684927, 360.0],
        },
        bbox=(44.95606217816362, 0.0, 44.74516587684927, 359.8611111111111),
        first=(44.95606217816362, 0.0),
        last=(44.74516587684927, 359.8611111111111),
    ),
    #   earthkit-geo test_xarray_grid.py:851-972 (T2M_SUBAREA_FILES): the file is
    #   that cut of its global grid: a subset no area of the grid describes: no spec, unstructured points.
    dict(
        name="t2m_O1280_selective.nc",
        n_fields=1,
        shape=(3101,),
        grid_type="unstructured",
        spec=None,
        bbox=(54.93848701989583, 0.0, 45.026360945255334, 359.860248447205),
        first=(54.93848701989583, 357.4950298210735),
        last=(45.026360945255334, 359.860248447205),
    ),
    #   earthkit-geo test_xarray_grid.py:851-972 (T2M_SUBAREA_FILES): the file is
    #   that cut of its global grid: a cut east of Greenwich, in the order of the file. The points sit in the area
    #   [60.0, 10.0, 30.0, 40.0]
    #   it was cut with.
    dict(
        name="t2m_O32_area_east.nc",
        n_fields=1,
        shape=(75,),
        grid_type="reduced_gg",
        spec={
            "grid": "O32",
            "area": [59.9970201084913, 10.0, 32.091943881744, 40.0],
        },
        bbox=(59.9970201084913, 10.0, 32.091943881744, 40.0),
        first=(59.9970201084913, 12.0),
        last=(32.091943881744, 39.6),
    ),
    #   earthkit-geo test_xarray_grid.py:851-972 (T2M_SUBAREA_FILES): the file is
    #   that cut of its global grid: a cut crossing Greenwich: a point_order, so the field reports no spec. The
    #   points sit in the area [60.0, -10.0, 30.0, 40.0]
    #   it was cut with.
    dict(
        name="t2m_O32_area_cross0.nc",
        n_fields=1,
        shape=(123,),
        grid_type="reduced_gg",
        spec=None,
        bbox=(59.9970201084913, -10.0, 32.091943881744, 40.0),
        first=(59.9970201084913, 0.0),
        last=(32.091943881744, -3.5999999999999996),
    ),
    #   earthkit-geo test_xarray_grid.py:851-972 (T2M_SUBAREA_FILES): the file is
    #   that cut of its global grid: a band of full parallels; NOT PUBLISHED on the server (404 on 2026-11-29). The
    #   points sit in the area [40.0, 0.0, 20.0, 360.0]
    #   it was cut with.
    dict(
        name="t2m_O32_band.nc",
        n_fields=1,
        shape=(728,),
        grid_type="reduced_gg",
        spec={
            "grid": "O32",
            "area": [37.67308962904533, 0.0, 20.929574254489516, 360.0],
        },
        bbox=(37.67308962904533, 0.0, 20.929574254489516, 356.8965517241379),
        first=(37.67308962904533, 0.0),
        last=(20.929574254489516, 356.8965517241379),
    ),
    #   earthkit-geo test_xarray_grid.py:851-972 (T2M_SUBAREA_FILES): the file is
    #   that cut of its global grid: a subset no area describes: no spec.
    dict(
        name="t2m_O32_selective.nc",
        n_fields=1,
        shape=(852,),
        grid_type="unstructured",
        spec=None,
        bbox=(20.929574254489516, 0.0, -43.25419466535094, 357.5),
        first=(20.929574254489516, 142.75862068965517),
        last=(-43.25419466535094, 291.42857142857144),
    ),
    #   earthkit-geo test_xarray_grid.py:851-972 (T2M_SUBAREA_FILES): the file is
    #   that cut of its global grid: a cut east of Greenwich, in the order of the file. The points sit in the area
    #   [60.0, 10.0, 30.0, 40.0]
    #   it was cut with.
    dict(
        name="t2m_N80_area_east.nc",
        n_fields=1,
        shape=(571,),
        grid_type="reduced_gg",
        spec={
            "grid": "N80",
            "area": [59.99951849704043, 10.0, 30.8409554950018, 40.0],
        },
        bbox=(59.99951849704043, 10.0, 30.8409554950018, 40.0),
        first=(59.99951849704043, 10.0),
        last=(30.8409554950018, 39.6),
    ),
    #   earthkit-geo test_xarray_grid.py:851-972 (T2M_SUBAREA_FILES): the file is
    #   that cut of its global grid: a cut crossing Greenwich: a point_order, so the field reports no spec. The
    #   points sit in the area [60.0, -10.0, 30.0, 40.0]
    #   it was cut with.
    dict(
        name="t2m_N80_area_cross0.nc",
        n_fields=1,
        shape=(947,),
        grid_type="reduced_gg",
        spec=None,
        bbox=(59.99951849704043, -10.0, 30.8409554950018, 40.0),
        first=(59.99951849704043, 0.0),
        last=(30.8409554950018, -1.1999999999999984),
    ),
    #   earthkit-geo test_xarray_grid.py:851-972 (T2M_SUBAREA_FILES): the file is
    #   that cut of its global grid: a band of full parallels: its spec spans 0 to 360 degrees. The points sit in
    #   the area [40.0, 0.0, 20.0, 360.0]
    #   it was cut with.
    dict(
        name="t2m_N80_band.nc",
        n_fields=1,
        shape=(5424,),
        grid_type="reduced_gg",
        spec={
            "grid": "N80",
            "area": [39.81285237377122, 0.0, 20.74755823361596, 360.0],
        },
        bbox=(39.81285237377122, 0.0, 20.74755823361596, 358.875),
        first=(39.81285237377122, 0.0),
        last=(20.74755823361596, 358.875),
    ),
    #   earthkit-geo test_xarray_grid.py:851-972 (T2M_SUBAREA_FILES): the file is
    #   that cut of its global grid: a subset no area describes: no spec.
    dict(
        name="t2m_N80_selective.nc",
        n_fields=1,
        shape=(5155,),
        grid_type="unstructured",
        spec=None,
        bbox=(25.23351383632434, 0.0, -45.42027862654826, 358.875),
        first=(25.23351383632434, 248.625),
        last=(-45.42027862654826, 289.6875),
    ),
]


@pytest.mark.long_test
@pytest.mark.download
@pytest.mark.cache
@pytest.mark.timeout(900)
@pytest.mark.parametrize("case", GRID_XR_FILES, ids=[case["name"] for case in GRID_XR_FILES])
def test_netcdf_grid_xr(case):
    unknown = set(case) - KNOWN_KEYS
    assert not unknown, f"{case['name']}: unknown keys {sorted(unknown)}"

    url = earthkit_remote_test_data_file("grids", "xr", case["name"])
    ds = from_source("url", url).to_fieldlist()

    shape = case["shape"]

    # every field of the file: as plain xarray counts them, and standing on the
    # grid the table describes; the snapshots the table was made from show that
    # all the fields of each of these files share one geography, so the details
    # of the points are checked for the first field and the identity of the grid
    # for all of them
    assert len(ds) == case["n_fields"], f"{case['name']}: {len(ds)} fields"

    for i, f in enumerate(ds):
        assert f.geography.shape() == shape, case["name"]
        assert f.shape == shape, case["name"]
        assert f.to_numpy(copy=False).size == int(np.prod(shape)), case["name"]
        assert f.geography.grid_type() == case["grid_type"], (case["name"], i)

    f = ds[0]
    geo = f.geography
    name = case["name"]

    # the points of the field: the latitudes and longitudes earthkit-geo computes
    # for the grid; never an infinity or a fill value — a point it cannot place,
    # off the disk of a geostationary projection or held as the netCDF fill, is
    # NaN in both coordinates, and n_nan counts those points
    lat, lon = (np.asarray(a, dtype=np.float64) for a in geo.latlons())
    assert lat.shape == shape and lon.shape == shape, name
    assert lat.size == f.to_numpy(copy=False).size == lon.size, name
    assert not np.isinf(lat).any() and not np.isinf(lon).any(), name
    nan = np.isnan(lat)
    assert np.array_equal(nan, np.isnan(lon)), f"{name}: the longitudes are NaN elsewhere than the latitudes"
    n_nan = int(nan.sum())
    assert n_nan == case.get("n_nan", 0), f"{name}: {n_nan} NaN points, expected {case.get('n_nan', 0)}"

    # the gridspec: earthkit-geo's when it numbers the values in the order of the
    # data, None when it does not (a wrapped longitude column, a point_order)
    spec = geo.grid_spec()
    _check_values(case["spec"], spec, f"{name}: spec")

    # and the eckit grid and the id built from that spec
    grid = geo.grid()
    uid = geo.unique_grid_id()
    if spec is None:
        assert grid is None, name
        assert uid == f"{shape}", name
    else:
        assert grid is not None, name
        assert uid == grid.uid, name

    for other in ds[1:]:
        assert other.geography.unique_grid_id() == uid, name
        assert other.geography.grid_spec() == spec, name

    # the corners of the grid
    if "corner_lat" in case:
        for k, (r, c) in enumerate(CORNERS):
            _check_coord(lat[r, c], case["corner_lat"][k], f"{name}: corner {k} lat")
            _check_coord(lon[r, c], case["corner_lon"][k], f"{name}: corner {k} lon")

    flat_lat, flat_lon = lat.reshape(-1), lon.reshape(-1)
    _check_coord(flat_lat[0], case["first"][0], f"{name}: first lat")
    _check_coord(flat_lon[0], case["first"][1], f"{name}: first lon")
    _check_coord(flat_lat[-1], case["last"][0], f"{name}: last lat")
    _check_coord(flat_lon[-1], case["last"][1], f"{name}: last lon")

    # the reduced Gaussian samples: the first parallel is a full row of points
    # all at one latitude, spaced all the way round the globe from Greenwich
    # (earthkit-geo test_xarray_grid.py:761-765,798-801,839-843)
    if "first_row" in case:
        n, lat0, step = case["first_row"]
        assert np.allclose(flat_lat[:n], lat0, rtol=0, atol=1e-3), name
        assert np.allclose(flat_lon[:n], step * np.arange(n), rtol=0, atol=1e-3), name

    # a valid point in the middle of a disk whose edges are beyond the limb
    if "centre" in case:
        k, clat, clon = case["centre"]
        _check_coord(flat_lat[k], clat, f"{name}: centre lat")
        _check_coord(flat_lon[k], clon, f"{name}: centre lon")

    # the bounding box: the extrema of the valid points, in earthkit-data's
    # (north, west, south, east) order, its longitudes normalised modulo 360;
    # bounding_box() and area() are asked for every file, also those whose
    # coordinates hold NaN past the geostationary limb or in a fill-valued
    # lat/lon grid, and must return promptly
    if case["bbox"] is not None:
        north, west, south, east = (float(v) for v in geo.area())
        assert geo.bounding_box().as_tuple() == (north, west, south, east), name
        en, ew, es, ee = case["bbox"]
        if np.isnan(en):
            # no valid point: the box is the invalid one, its every value NaN
            assert (en, ew, es, ee) == (NAN, NAN, NAN, NAN), name
            assert np.isnan(north) and np.isnan(west) and np.isnan(south) and np.isnan(east), (
                f"{name}: expected an invalid box, got {(north, west, south, east)}"
            )
        else:
            assert north == pytest.approx(en, abs=1e-6), f"{name}: north"
            assert south == pytest.approx(es, abs=1e-6), f"{name}: south"
            for got, want, w in ((west, ew, "west"), (east, ee, "east")):
                assert got == pytest.approx(want, abs=1e-6) or got - want == pytest.approx(360.0, abs=1e-6), (
                    f"{name}: {w} longitude: {got} vs {want}"
                )
