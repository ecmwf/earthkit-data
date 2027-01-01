#!/usr/bin/env python3

# (C) Copyright 2026 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

"""Grids where every second row is stored in the opposite direction (alternativeRowScanning=1),
as in the NDFD and National Blend of Models files of NOAA.
"""

import eccodes
import numpy as np
import pytest

from earthkit.data import create_encoder, from_source
from earthkit.data.readers.grib.handle import GribCodesHandle

NI, NJ = 4, 3

# the values in the order of the latitudes and longitudes, and as they are stored in the message
VALUES = np.arange(1.0, NI * NJ + 1).reshape(NJ, NI)
STORED = np.array([1.0, 2, 3, 4, 8, 7, 6, 5, 9, 10, 11, 12])

GRIDS = {
    "mercator": {
        "gridDefinitionTemplateNumber": 10,
        "Ni": NI,
        "Nj": NJ,
        "latitudeOfFirstGridPointInDegrees": 18,
        "longitudeOfFirstGridPointInDegrees": 199,
        "LaDInDegrees": 20,
        "latitudeOfLastGridPointInDegrees": 18.5,
        "longitudeOfLastGridPointInDegrees": 199.8,
        "DiInMetres": 25000,
        "DjInMetres": 25000,
    },
    "lambert": {
        "gridDefinitionTemplateNumber": 30,
        "Nx": NI,
        "Ny": NJ,
        "latitudeOfFirstGridPointInDegrees": 19.229,
        "longitudeOfFirstGridPointInDegrees": 233.7234,
        "LaDInDegrees": 25,
        "LoVInDegrees": 265,
        "DxInMetres": 25000,
        "DyInMetres": 25000,
        "Latin1InDegrees": 25,
        "Latin2InDegrees": 25,
    },
    "polar_stereographic": {
        "gridDefinitionTemplateNumber": 20,
        "Nx": NI,
        "Ny": NJ,
        "latitudeOfFirstGridPointInDegrees": 40.5301,
        "longitudeOfFirstGridPointInDegrees": 181.4287,
        "LaDInDegrees": 60,
        "orientationOfTheGridInDegrees": 210,
        "DxInMetres": 25000,
        "DyInMetres": 25000,
    },
}


def _message(grid, scanning_mode=0b01010000, missing=()):
    handle = eccodes.codes_grib_new_from_samples("GRIB2")
    try:
        eccodes.codes_set(handle, "shapeOfTheEarth", 6)
        for k, v in GRIDS[grid].items():
            eccodes.codes_set(handle, k, v)
        eccodes.codes_set(handle, "scanningMode", scanning_mode)
        eccodes.codes_set(handle, "bitsPerValue", 16)
        values = STORED if scanning_mode & 0b00010000 else VALUES.flatten()
        if missing:
            eccodes.codes_set(handle, "bitmapPresent", 1)
            values = np.where(np.isin(values, missing), eccodes.codes_get(handle, "missingValue"), values)
        eccodes.codes_set_values(handle, values)
        return eccodes.codes_get_message(handle)
    finally:
        eccodes.codes_release(handle)


def _stored_values(message):
    handle = eccodes.codes_new_from_message(message)
    try:
        return eccodes.codes_get_values(handle)
    finally:
        eccodes.codes_release(handle)


@pytest.mark.parametrize("grid", GRIDS)
@pytest.mark.parametrize("scanning_mode", [0b01000000, 0b01010000])
def test_grib_alternating_rows_read(grid, scanning_mode):
    message = _message(grid, scanning_mode)
    f = from_source("memory", message).to_fieldlist()[0]

    assert f.metadata("alternativeRowScanning") == (scanning_mode >> 4) & 1
    assert f.shape == (NJ, NI)
    np.testing.assert_allclose(f.to_numpy(), VALUES)
    np.testing.assert_allclose(f.values, VALUES.flatten())
    np.testing.assert_allclose(f.to_numpy(dtype=np.float32), VALUES)

    # codes_grib_get_data() returns each value with its own latitude and longitude
    handle = eccodes.codes_new_from_message(message)
    ref = eccodes.codes_grib_get_data(handle)
    eccodes.codes_release(handle)
    lat, lon, value = f.data(("lat", "lon", "value"), flatten=True)
    np.testing.assert_allclose(lat, [p["lat"] for p in ref])
    np.testing.assert_allclose(lon, [p["lon"] for p in ref])
    np.testing.assert_allclose(value, [p["value"] for p in ref])


def test_grib_alternating_rows_read_with_key_type():
    f = from_source("memory", _message("mercator")).to_fieldlist()[0]
    np.testing.assert_allclose(f.metadata("values:d"), VALUES.flatten())
    np.testing.assert_allclose(f.get("metadata.values:d"), VALUES.flatten())


def test_grib_alternating_rows_handle():
    message = _message("mercator")
    values = VALUES.flatten()
    handle = GribCodesHandle.from_message(message)
    for read in (
        handle.get_values,
        lambda: handle.get("values"),
        lambda: handle.get("values", default=None),
        lambda: handle.get("values:d"),
        lambda: handle.get("values:d", default=None),
        lambda: handle.get("values", ktype=float),
        lambda: handle["values"],
        lambda: handle["values:float"],
        lambda: handle.get_array("values"),
        lambda: dict(handle.items())["values"],
    ):
        np.testing.assert_allclose(read(), values)

    for write in (
        lambda h, v: h.set_values(v),
        lambda h, v: h.set("values", v),
        lambda h, v: h.set_array("values", v),
        lambda h, v: h.__setitem__("values", v),
    ):
        handle = GribCodesHandle.from_message(message)
        write(handle, values + 10)
        np.testing.assert_allclose(_stored_values(handle.get_buffer()), STORED + 10)


def test_grib_alternating_rows_bitmap():
    # "bitmap" and "codedValues" are the content of the message, in the order in which it is stored
    handle = GribCodesHandle.from_message(_message("mercator", missing=(5, 11)))
    bitmap = handle.get("bitmap") == 1
    np.testing.assert_array_equal(bitmap, ~np.isin(STORED, (5, 11)))
    np.testing.assert_allclose(handle.get("codedValues"), STORED[bitmap])


def test_grib_alternating_rows_missing_values():
    f = from_source("memory", _message("mercator", missing=(5, 11))).to_fieldlist()[0]
    np.testing.assert_allclose(f.to_numpy(), np.where(np.isin(VALUES, (5, 11)), np.nan, VALUES))


def test_grib_alternating_rows_write():
    message = _message("lambert")
    f = from_source("memory", message).to_fieldlist()[0]

    # the message keeps its scanning mode, so the values must go back in the same order
    for encoded in (
        create_encoder("grib").encode(f.set(values=f.values + 10)),
        create_encoder("grib").encode(values=VALUES + 10, template=f),
    ):
        np.testing.assert_allclose(_stored_values(encoded.to_bytes()), STORED + 10)
        res = from_source("memory", encoded.to_bytes()).to_fieldlist()[0]
        assert res.metadata("scanningMode") == 0b01010000
        np.testing.assert_allclose(res.to_numpy(), VALUES + 10)


@pytest.mark.parametrize("template", ["field", "field_with_values", "bytes", "preset"])
@pytest.mark.parametrize("scanning_mode,new_scanning_mode", [(0b01010000, 0b01000000), (0b01000000, 0b01010000)])
def test_grib_alternating_rows_change_scanning_mode(template, scanning_mode, new_scanning_mode):
    message = _message("lambert", scanning_mode, missing=(5,))
    f = from_source("memory", message).to_fieldlist()[0]
    values = f.to_numpy()

    encoder = create_encoder("grib")
    if template == "field_with_values":
        values = VALUES + 10
        template = f.set(values=values)
    elif template == "bytes":
        template = message
    elif template == "preset":
        encoder, template = create_encoder("grib", template=f), None
    else:
        template = f

    encoded = encoder.encode(template=template, scanningMode=new_scanning_mode)
    res = from_source("memory", encoded.to_bytes()).to_fieldlist()[0]
    assert res.metadata("scanningMode") == new_scanning_mode
    np.testing.assert_allclose(res.to_numpy(), values)


@pytest.mark.parametrize(
    "keys",
    [
        {"alternativeRowScanning": 0},
        {"alternateRowScanning": 0},
        {"scanningMode": 0b01000000, "packingType": "grid_ccsds"},
        {"edition": 1},
    ],
)
@pytest.mark.parametrize("modified", [False, True])
def test_grib_alternating_rows_change_other_keys(keys, modified):
    f = from_source("memory", _message("mercator")).to_fieldlist()[0]
    values = VALUES + 10 if modified else VALUES
    encoded = create_encoder("grib").encode(template=f.set(values=values) if modified else f, **keys)

    res = from_source("memory", encoded.to_bytes()).to_fieldlist()[0]
    assert res.metadata("scanningMode") == 0b01000000
    np.testing.assert_allclose(res.to_numpy(), values)


@pytest.mark.parametrize("grid", GRIDS)
def test_grib_alternating_rows_change_grid_type(grid):
    # a lat-lon template, where the flag doesn't matter, gets a grid where it does
    handle = eccodes.codes_grib_new_from_samples("GRIB2")
    for k, v in {"Ni": NI, "Nj": NJ, "scanningMode": 0b01010000, "bitsPerValue": 16}.items():
        eccodes.codes_set(handle, k, v)
    eccodes.codes_set_values(handle, VALUES.flatten())
    template = eccodes.codes_get_message(handle)
    eccodes.codes_release(handle)

    encoded = create_encoder("grib").encode(template=template, **GRIDS[grid])
    res = from_source("memory", encoded.to_bytes()).to_fieldlist()[0]
    assert res.metadata("gridType") == grid
    np.testing.assert_allclose(res.to_numpy(), VALUES)
    handle = eccodes.codes_new_from_message(encoded.to_bytes())
    np.testing.assert_allclose([p["value"] for p in eccodes.codes_grib_get_data(handle)], VALUES.flatten())
    eccodes.codes_release(handle)


@pytest.mark.parametrize("scanning_mode", [0b01000000, 0b01010000, np.int64(0b01000000)])
def test_grib_alternating_rows_values_in_metadata(scanning_mode):
    f = from_source("memory", _message("mercator")).to_fieldlist()[0]
    encoded = create_encoder("grib").encode(
        template=f, metadata={"values": VALUES.flatten() + 10, "scanningMode": scanning_mode}
    )
    res = from_source("memory", encoded.to_bytes()).to_fieldlist()[0]
    np.testing.assert_allclose(res.to_numpy(), VALUES + 10)


@pytest.mark.parametrize("scanning_mode", [0b01000000, 0b01010000])
def test_grib_alternating_rows_same_scanning_mode(scanning_mode):
    # the values are not packed again
    message = _message("lambert", scanning_mode, missing=(5,))
    encoded = create_encoder("grib").encode(template=message, scanningMode=scanning_mode)
    assert encoded.to_bytes() == message


def test_grib_alternating_rows_change_keeps_9999():
    # 9999 is a value here, next to a missing one
    handle = eccodes.codes_new_from_message(_message("lambert"))
    eccodes.codes_set(handle, "bitmapPresent", 1)
    eccodes.codes_set(handle, "missingValue", -999)
    eccodes.codes_set_values(handle, np.where(STORED == 6, 9999, np.where(STORED == 11, -999, STORED)))
    message = eccodes.codes_get_message(handle)
    eccodes.codes_release(handle)

    encoded = create_encoder("grib").encode(template=message, scanningMode=0b01000000)
    res = from_source("memory", encoded.to_bytes()).to_fieldlist()[0]
    ref = np.where(VALUES == 6, 9999, np.where(VALUES == 11, np.nan, VALUES))
    np.testing.assert_allclose(res.to_numpy(), ref, atol=0.1)


@pytest.mark.parametrize("missing", [False, True])
def test_grib_alternating_rows_change_keeps_largest_value(missing):
    # the value which usually marks the missing ones
    largest = float(np.finfo(np.float32).max)
    handle = eccodes.codes_new_from_message(_message("mercator"))
    eccodes.codes_set(handle, "packingType", "grid_ieee")
    eccodes.codes_set(handle, "bitmapPresent", 1)
    eccodes.codes_set(handle, "missingValue", 9999)
    values = STORED.copy()
    values[:2] = largest, 9999 if missing else 2
    eccodes.codes_set_values(handle, values)
    message = eccodes.codes_get_message(handle)
    eccodes.codes_release(handle)

    encoded = create_encoder("grib").encode(template=message, scanningMode=0b01000000)
    handle = eccodes.codes_new_from_message(encoded.to_bytes())
    ref = VALUES.flatten()
    ref[:2] = values[:2]
    np.testing.assert_array_equal(eccodes.codes_get_values(handle), ref)
    assert eccodes.codes_get(handle, "numberOfMissing") == int(missing)
    eccodes.codes_release(handle)


def test_grib_alternating_rows_single_column():
    handle = eccodes.codes_new_from_message(_message("mercator", 0b01000000))
    eccodes.codes_set(handle, "Ni", 1)
    eccodes.codes_set_values(handle, [1.0, 2.0, 3.0])
    message = eccodes.codes_get_message(handle)
    eccodes.codes_release(handle)
    encoded = create_encoder("grib").encode(template=message, scanningMode=0b01010000)
    sections = [GribCodesHandle.from_message(m).get("md5Section7") for m in (message, encoded.to_bytes())]
    assert sections[0] == sections[1]
    assert GribCodesHandle.from_message(encoded.to_bytes()).alternating_rows_shape() is None


@pytest.mark.parametrize("engine", ["earthkit", "cfgrib"])
@pytest.mark.parametrize("grid", GRIDS)
def test_grib_alternating_rows_to_xarray(grid, engine):
    ds = from_source("memory", _message(grid)).to_xarray(engine=engine)
    (name,) = ds.data_vars
    np.testing.assert_allclose(np.squeeze(ds[name].values).reshape(NJ, NI), VALUES)


@pytest.mark.parametrize("grid", GRIDS)
def test_grib_alternating_rows_cfgrib_keys(grid):
    key = "alternativeRowScanning"
    for backend_kwargs in ({"filter_by_keys": {key: 1}}, {"read_keys": [key]}):
        ds = from_source("memory", _message(grid)).to_xarray(
            engine="cfgrib", xarray_open_dataset_kwargs={"backend_kwargs": backend_kwargs}
        )
        (name,) = ds.data_vars
        np.testing.assert_allclose(np.squeeze(ds[name].values).reshape(NJ, NI), VALUES)
        # and once more
        np.testing.assert_allclose(np.squeeze(ds[name].values).reshape(NJ, NI), VALUES)
        assert ds[name].attrs.get(f"GRIB_{key}", 1) == 1


def test_grib_alternating_rows_regular_ll():
    # ecCodes does not use alternativeRowScanning for the coordinates of a lat-lon grid
    handle = eccodes.codes_grib_new_from_samples("regular_ll_sfc_grib2")
    eccodes.codes_set(handle, "scanningMode", 0b00010000)
    values = np.arange(1.0, eccodes.codes_get_size(handle, "values") + 1)
    eccodes.codes_set(handle, "bitsPerValue", 16)
    eccodes.codes_set_values(handle, values)
    f = from_source("memory", eccodes.codes_get_message(handle)).to_fieldlist()[0]
    ref = [p["value"] for p in eccodes.codes_grib_get_data(handle)]
    eccodes.codes_release(handle)
    np.testing.assert_allclose(f.values, ref)
