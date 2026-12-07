#!/usr/bin/env python3

# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#


import math

import pytest

from earthkit.data.utils.bbox import BoundingBox, _normalise


def _normalise_loop(lon, minimum):
    """The loop of shifts which _normalise replaced, for values it terminates on."""
    while lon < minimum:
        lon += 360

    while lon >= minimum + 360:
        lon -= 360

    return lon


@pytest.mark.timeout(60)
def test_normalise_boundaries():
    # the result is in [minimum, minimum + 360): the minimum itself and a value
    # just below the upper bound come back unchanged, the upper bound is the
    # minimum again
    assert _normalise(-180.0, -180.0) == -180.0
    assert _normalise(179.99999999999997, -180.0) == 179.99999999999997
    assert _normalise(180.0, -180.0) == -180.0
    assert _normalise(540.0, -180.0) == -180.0
    assert _normalise(0.0, 0.0) == 0.0
    assert _normalise(360.0, 0.0) == 0.0
    assert _normalise(-360.0, 0.0) == 0.0
    assert _normalise(540.0, 0.0) == 180.0


@pytest.mark.timeout(60)
def test_normalise_matches_loop():
    # for every value the replaced loop terminates on, the result is identical
    for minimum in (-180.0, -90.0, 0.0, 30.0):
        for i in range(-1000, 1001):
            for lon in (i * 1.0, i + 0.1, i - 1e-9, minimum + 360.0 + i * 0.01):
                got = _normalise(lon, minimum)
                assert got == _normalise_loop(lon, minimum), (lon, minimum, got)
                assert minimum <= got < minimum + 360.0, (lon, minimum, got)


@pytest.mark.timeout(60)
def test_normalise_special_values():
    # huge finite longitudes, where a step of 360 does not change the value and
    # the replaced loop never ended (among them the netCDF fill value 9.97e36),
    # return in the range
    for lon in (1e18, -1e18, 1e308, 9.969209968386869e36, -9.969209968386869e36):
        got = _normalise(lon, -180.0)
        assert -180.0 <= got < 180.0, (lon, got)

    # a NaN stays NaN and the infinities, which have no normalised value,
    # return NaN
    assert math.isnan(_normalise(float("nan"), -180.0))
    assert math.isnan(_normalise(float("inf"), -180.0))
    assert math.isnan(_normalise(float("-inf"), -180.0))


@pytest.mark.timeout(60)
def test_bbox_huge_or_infinite_longitudes():
    # what used to hang in BoundingBox.__init__ now returns: an infinite
    # longitude has no normalised value, a huge finite one is taken modulo 360
    bbox = BoundingBox(north=40.0, south=30.0, west=0.0, east=float("inf"))
    assert bbox.west == 0.0
    assert math.isnan(bbox.east)

    bbox = BoundingBox(north=40.0, south=30.0, west=float("inf"), east=float("inf"))
    assert math.isnan(bbox.west) and math.isnan(bbox.east)

    fill = 9.969209968386869e36
    bbox = BoundingBox(north=40.0, south=30.0, west=fill, east=fill)
    assert -180.0 <= bbox.west < 180.0, bbox.west
    assert bbox.west <= bbox.east < bbox.west + 360.0, bbox


def test_globe():
    globe1 = BoundingBox(north=90, west=0, east=360, south=-90)
    assert globe1.width == 360
    assert globe1.west == 0

    globe2 = BoundingBox(north=90, west=-180, east=180, south=-90)
    assert globe2.width == 360
    assert globe2.west == -180

    assert BoundingBox.union([globe1, globe2]).width == 360, BoundingBox.union([globe1, globe2]).width
    assert BoundingBox.union([globe2, globe1]).width == 360, BoundingBox.union([globe2, globe1]).width

    b1 = BoundingBox(north=90, west=-180, east=0, south=-90)
    b2 = BoundingBox(north=90, west=0, east=180, south=-90)
    b0 = BoundingBox.union([b1, b2])
    assert b0.width == 360


def test_almost_globe():
    globe1 = BoundingBox(north=90, west=1, east=360, south=-90)
    globe2 = BoundingBox(north=90, west=-180, east=179, south=-90)

    assert BoundingBox.union([globe1, globe2]).width == 360, BoundingBox.union([globe1, globe2]).width
    assert BoundingBox.union([globe2, globe1]).width == 360, BoundingBox.union([globe2, globe1]).width


def test_bbox():
    for i in range(-365, 365):
        bbox = BoundingBox(north=90, west=i, south=30, east=10 + i)
        assert bbox.width == 10, bbox

    for i in range(-365, 365):
        bbox = BoundingBox(north=90, west=i, south=30, east=350 + i)
        assert bbox.width == 350, bbox

    for i in range(-365, 365):
        bbox = BoundingBox(north=90, west=i, south=30, east=(10 + i) % 360)
        assert bbox.width == 10, bbox

    for i in range(-365, 365):
        bbox = BoundingBox(north=90, west=i, south=30, east=(350 + i) % 360)
        assert bbox.width == 350, bbox

    for i in range(-365, 365):
        bbox = BoundingBox(north=90, west=i % 360, south=30, east=10 + i)
        assert bbox.width == 10, bbox

    for i in range(-365, 365):
        bbox = BoundingBox(north=90, west=i % 360, south=30, east=350 + i)
        assert bbox.width == 350, bbox

    for i in range(-365, 365):
        bbox = BoundingBox(north=90, west=i % 360, south=30, east=(10 + i) % 360)
        assert bbox.width == 10, bbox

    for i in range(-365, 365):
        bbox = BoundingBox(north=90, west=i % 360, south=30, east=(350 + i) % 360)
        assert bbox.width == 350, bbox

    for i in range(-365, 365):
        bbox1 = BoundingBox(north=90, west=150 + i, south=30, east=170 + i)
        bbox2 = BoundingBox(north=90, west=-170 + i, south=30, east=-150 + i)

        bbox = BoundingBox.union([bbox1, bbox2])
        assert bbox.width == 60, (bbox1, bbox2, bbox, bbox.width)

        bbox = BoundingBox.union([bbox2, bbox1])
        assert bbox.width == 60, (bbox1, bbox2, bbox, bbox.width)

        merge1 = BoundingBox.union([bbox1, bbox2])
        merge2 = BoundingBox.union([bbox2, bbox1])
        assert merge1 == merge2, (bbox1, bbox2, merge1, merge2)

    with pytest.raises(ValueError):
        BoundingBox(north=-10, west=0, south=30, east=1)

    b0 = BoundingBox(north=89.9746, west=-179.975, south=-89.9746, east=179.975)
    b1 = BoundingBox(north=89.9746, west=-179.975, south=-89.9746, east=179.975)
    b2 = BoundingBox(north=89.9746, west=-179.975, south=-89.9746, east=179.975)
    b3 = BoundingBox.union([b1, b2])

    assert b0 == b3


def test_overlapping_bbox_1():
    for offset in range(-500, 500, 10):
        one = BoundingBox(north=90, west=offset + 10, east=offset + 20, south=-90)
        two = BoundingBox(north=90, west=offset + 40, east=offset + 60, south=-90)
        three = BoundingBox(north=90, west=offset + 15, east=offset + 35, south=-90)

        sets = []
        sets.append([one, two, three])
        sets.append([two, one, three])
        sets.append([one, three, two])
        sets.append([one, three, two, one, three])
        sets.append([one, one, one, two, one, two, one, three])
        for i, s in enumerate(sets):
            merged = BoundingBox.union(s)
            expected = BoundingBox(east=offset + 60, west=offset + 10, north=90, south=-90)
            assert merged.east == expected.east, (
                i,
                merged.east,
                expected.east,
                merged,
                s,
            )
            assert merged.west == expected.west, (
                i,
                merged.west,
                expected.west,
                merged,
                s,
            )

        four = BoundingBox(north=90, west=offset - 200, east=offset + 10, south=-90)
        sets = []
        sets.append([one, two, three, four])
        sets.append([two, one, four, three])
        sets.append([one, three, four, two])
        sets.append([one, three, two, four, one, three])
        sets.append([one, one, one, two, four, one, two, one, three])
        for i, s in enumerate(sets):
            merged = BoundingBox.union(s)
            expected = BoundingBox(east=offset + 60, west=offset - 200, north=90, south=-90)
            assert merged.east % 360 == expected.east % 360, (
                i,
                offset,
                merged.east,
                expected.east,
                merged,
                s,
            )
            assert merged.west % 360 == expected.west % 360, (
                i,
                merged.west,
                expected.west,
                merged,
                s,
            )
            assert merged.west < merged.east


def xxxtest_overlaps():
    b1 = BoundingBox(north=90, west=-200, south=-90, east=-130)
    b2 = BoundingBox(north=90, west=-180, south=-90, east=-90)
    b0 = b1.overlaps(b2)
    assert b0


def test_overlapping_bbox_2():
    b1 = BoundingBox(north=90, west=-200, south=-90, east=-130)
    b2 = BoundingBox(north=90, west=-180, south=-90, east=-90)
    b0 = BoundingBox.union([b1, b2])

    assert b0.width == 110, b0.width

    b3 = BoundingBox(north=90, west=-210, south=-90, east=-160)
    b0 = BoundingBox.union([b0, b3])
    assert b0.width == 120, b0.width

    #      ----------------------
    #           ---------------------
    # ---------------------

    for i in range(-365, 365):
        b1 = BoundingBox(north=90, west=10 + i, south=-90, east=80 + i)
        b2 = BoundingBox(north=90, west=30 + i, south=-90, east=120 + i)
        b3 = BoundingBox(north=90, west=0 + i, south=-90, east=50 + i)
        b0 = BoundingBox.union([b1, b2, b3])
        assert b0.width == 120, (b0.width, b0)

    # --------------------------------
    #           ---------------------
    #     ---------------------

    for i in range(-365, 365):
        b1 = BoundingBox(north=90, west=-10 + i, south=-90, east=200 + i)
        b2 = BoundingBox(north=90, west=30 + i, south=-90, east=120 + i)
        b3 = BoundingBox(north=90, west=0 + i, south=-90, east=50 + i)

        b0 = BoundingBox.union([b1, b2, b3])
        assert b0.width == 210, (b0.width, b0)

    # --------------------------------
    #           --------------------------
    #     ---------------------

    for i in range(-365, 365):
        b1 = BoundingBox(north=90, west=-10 + i, south=-90, east=200 + i)
        b2 = BoundingBox(north=90, west=30 + i, south=-90, east=300 + i)
        b3 = BoundingBox(north=90, west=0 + i, south=-90, east=50 + i)

        b0 = BoundingBox.union([b1, b2, b3])

        assert b0.width == 310, (b0.width, b0)


def test_overlapping_bbox_3():
    for i in range(361):
        b1 = BoundingBox(north=90, west=-45 - i, south=-90, east=45 - i)
        b2 = BoundingBox(north=90, west=-45 + i, south=-90, east=45 + i)
        b0 = BoundingBox.union([b1, b2])

        if i <= 90:
            assert b0.width == 90 + 2 * i, (i, b0.width, b0)

        if i > 90 and i <= 180:
            assert b0.width == 3 * 90 - 2 * (i - 90), (i, b0.width, b0)

        if i > 180 and i <= 270:
            assert b0.width == 90 + 2 * (i - 180), (i, b0.width, b0)

        if i > 270:
            assert b0.width == 3 * 90 - 2 * (i - 270), (i, b0.width, b0)


def test_bbox_union_with():
    b1 = BoundingBox(north=50, west=-20, south=-30, east=40)
    b2 = BoundingBox(north=60, west=-10, south=-40, east=55)
    b = b1.union_with(b2)
    assert b == BoundingBox(north=60, west=-20, south=-40, east=55)


def test_bbox_make_invalid():
    import numpy as np

    b = BoundingBox.make_invalid()
    assert b.as_tuple() == (np.nan, np.nan, np.nan, np.nan)


if __name__ == "__main__":
    from earthkit.data.utils.testing import main

    main(__file__)
