#!/usr/bin/env python3

# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import datetime
import json
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "grib")))

from grib_fixtures import load_grib_data  # noqa: E402

from earthkit.data import create_encoder, from_source
from earthkit.data.utils.testing import (
    NO_ECCODES_GRID,
    NO_ECKIT_GRID,
    earthkit_examples_file,
    earthkit_test_data_file,
)

_LABELS = {"my_label": "my_val"}
_LABELS_SET_ARGS = {"labels.my_label": "my_val"}


@pytest.mark.parametrize(
    "_kwargs,expected_value",
    [({}, 16), ({"metadata.bitsPerValue": 12}, 12)],
)
def test_grib_encoder_bits_per_value_fieldlist(
    _kwargs,
    expected_value,
):
    ds = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()

    assert ds[0].get("metadata.bitsPerValue") == 16

    encoder = create_encoder("grib")
    r = encoder.encode(data=ds, **_kwargs)
    f_r = [x.to_field() for x in r]
    assert [f.get("metadata.bitsPerValue") for f in f_r] == [expected_value] * len(ds)


@pytest.mark.parametrize("array", [True, False])
@pytest.mark.parametrize(
    "_kwargs,expected_value",
    [({}, 16), ({"metadata.bitsPerValue": 12}, 12)],
)
def test_grib_encoder_bits_per_value_single_field(array, _kwargs, expected_value):
    ds = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()
    assert ds[0].get("metadata.bitsPerValue") == 16
    if array:
        ds = ds.to_fieldlist()

    encoder = create_encoder("grib")
    r = encoder.encode(data=ds[0], **_kwargs)
    f_r = r.to_field()
    assert f_r.get("metadata.bitsPerValue") == expected_value


# TODO: if we use missing_value = np.finfo(np.float32).max the test fails
@pytest.mark.parametrize("missing_value", [100000.0, np.finfo(np.float32).max - 1])
def test_grib_encoder_missing_value_1(missing_value):
    fld = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()[0]

    values = fld.values
    values[0] = np.nan
    assert not np.isnan(values[1])

    encoder = create_encoder("grib")
    r = encoder.encode(
        values=values,
        template=fld,
        check_nans=True,
        missing_value=missing_value,
    )
    f_r = r.to_field()
    assert f_r.get("metadata.bitmapPresent") == 1
    assert np.isnan(f_r.values[0])
    assert not np.isnan(values[1])


@pytest.mark.parametrize("_kwargs", [{}, {"metadata.step": 6}])
@pytest.mark.parametrize(
    "fl_type",
    ["file", ("numpy", None, np.float32), ("numpy", None, np.float64)],
    ids=["file", "float32", "float64"],
)
def test_grib_encoder_template_values_with_nan(fl_type, _kwargs):
    # the values of a Field used as a template are checked for NaNs and encoded
    # as GRIB missing values (the default of check_nans is honoured for them)
    f, _ = load_grib_data("test_single_with_missing.grib", fl_type, folder="data")
    f = f[0]
    values = f.to_numpy(flatten=True)
    assert np.count_nonzero(np.isnan(values)) == 38

    r = create_encoder("grib").encode(template=f, **_kwargs)
    f_r = r.to_field()
    assert f_r.get("metadata.bitmapPresent") == 1
    assert np.allclose(f_r.values, values, atol=0.01, equal_nan=True)


@pytest.mark.parametrize("_args,_kwargs", [(("<f>",), {}), ((), {"data": "<f>"}), ((), {"template": "<f>"})])
def test_grib_encoder_field_1(_args, _kwargs):
    f = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()[0]

    _args = tuple(f if v == "<f>" else v for v in _args)
    _kwargs = {k: (f if v == "<f>" else v) for k, v in _kwargs.items()}

    encoder = create_encoder("grib")
    r = encoder.encode(*_args, **_kwargs)

    assert r.to_bytes() == f.message()

    f_r = r.to_field()
    assert f is not f_r
    assert f.message() == f_r.message()
    assert np.allclose(f.values, f_r.values)
    assert f.get("parameter.variable") == f_r.get("parameter.variable")


@pytest.mark.parametrize("array", [True, False])
def test_grib_encoder_field_as_template(array):
    data = np.random.random((7, 12))

    ds = from_source("file", earthkit_examples_file("test6.grib")).to_fieldlist()
    if array:
        ds = ds.to_fieldlist()

    encoder = create_encoder("grib")
    r = encoder.encode(
        metadata=dict(date=20010101, generatingProcessIdentifier=255, param="pt", bitsPerValue=16),
        values=data,
        template=ds[0],
    )
    f_r = r.to_field()

    assert f_r.get("metadata.date") == 20010101
    assert f_r.get("metadata.shortName") == "pt"
    assert f_r.get("metadata.levtype") == "pl"
    assert f_r.get("metadata.edition") == 1
    assert f_r.get("metadata.generatingProcessIdentifier") == 255
    assert f_r.get("metadata.bitsPerValue") == 16

    assert np.allclose(f_r.to_numpy(), data, rtol=1e-2, atol=1e-2)


@pytest.mark.parametrize("init_encoder", [None, ["template"]])
@pytest.mark.parametrize("template_arg", ["field", "field_labels", "message", "handle", "raw_handle"])
def test_grib_encoder_field_template_only(init_encoder, template_arg):
    fl = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()

    template = fl[1]

    if template_arg == "message":
        template_arg_d = template.message()
    elif template_arg == "field":
        template_arg_d = template
    elif template_arg == "field_labels":
        template = template.set(_LABELS_SET_ARGS)
        template_arg_d = template
    elif template_arg == "handle":
        template_arg_d = template._get_grib().handle
    elif template_arg == "raw_handle":
        # this is the clone of the raw handle
        template_arg_d = template._get_grib().handle._raw_handle()
    else:
        raise ValueError(f"Invalid template_arg: {template_arg}")

    assert template.get("parameter.variable") == "msl"

    encoder_kwargs = {}
    encode_kwargs = {"template": template_arg_d}
    if init_encoder is not None:
        for key in init_encoder:
            if key in encode_kwargs:
                encoder_kwargs[key] = encode_kwargs.pop(key)

    encoder = create_encoder("grib", **encoder_kwargs)
    r = encoder.encode(**encode_kwargs)

    assert r.to_bytes() == template.message()

    f_r = r.to_field()
    assert f_r.message() is not None
    assert template.message() == f_r.message()
    assert np.allclose(template.values, f_r.values)
    assert f_r.get("parameter.variable") == "msl"
    if template_arg == "field_labels":
        assert f_r.labels.to_dict() == _LABELS


@pytest.mark.parametrize("init_encoder", [None, ["template"]])
@pytest.mark.parametrize("template_arg", ["field", "field_labels", "message", "handle", "raw_handle"])
def test_grib_encoder_field_data_and_template(init_encoder, template_arg):
    fl = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()

    f = fl[0]
    template = fl[1]

    if template_arg == "message":
        template_arg_d = template.message()
    elif template_arg == "field":
        template_arg_d = template
    elif template_arg == "field_labels":
        template = template.set(_LABELS_SET_ARGS)
        template_arg_d = template
    elif template_arg == "handle":
        template_arg_d = template._get_grib().handle
    elif template_arg == "raw_handle":
        template_arg_d = template._get_grib().handle._raw_handle()
    else:
        raise ValueError(f"Invalid template_arg: {template_arg}")

    assert f.get("parameter.variable") == "2t"
    assert template.get("parameter.variable") == "msl"

    encoder_kwargs = {}
    encode_kwargs = {"template": template_arg_d}
    if init_encoder is not None:
        for key in init_encoder:
            if key in encode_kwargs:
                encoder_kwargs[key] = encode_kwargs.pop(key)

    encoder = create_encoder("grib", **encoder_kwargs)
    r = encoder.encode(data=f, **encode_kwargs)

    assert r.to_bytes() != f.message()

    f_r = r.to_field()
    assert f is not f_r
    assert f_r.message() is not None
    assert f.message() != f_r.message()
    assert f_r.message() == r.to_bytes()
    np.testing.assert_allclose(f.values, f_r.values)
    assert f.get("parameter.variable") == "2t"
    assert f_r.get("parameter.variable") == "msl"
    if template_arg == "field_labels":
        assert f_r.labels.to_dict() == _LABELS


@pytest.mark.parametrize("init_encoder", [None, ["template"]])
@pytest.mark.parametrize("template_arg", ["field", "field_labels", "message", "handle", "raw_handle"])
def test_grib_encoder_field_values_and_template(init_encoder, template_arg):
    fl = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()

    f = fl[0]
    vals = f.values + 1.0
    template = fl[1]

    if template_arg == "message":
        template_arg_d = template.message()
    elif template_arg == "field":
        template_arg_d = template
    elif template_arg == "field_labels":
        template = template.set(_LABELS_SET_ARGS)
        template_arg_d = template
    elif template_arg == "handle":
        template_arg_d = template._get_grib().handle
    elif template_arg == "raw_handle":
        template_arg_d = template._get_grib().handle._raw_handle()
    else:
        raise ValueError(f"Invalid template_arg: {template_arg}")

    assert f.get("parameter.variable") == "2t"
    assert template.get("parameter.variable") == "msl"

    encoder_kwargs = {}
    encode_kwargs = {"template": template_arg_d}
    if init_encoder is not None:
        for key in init_encoder:
            if key in encode_kwargs:
                encoder_kwargs[key] = encode_kwargs.pop(key)

    encoder = create_encoder("grib", **encoder_kwargs)
    r = encoder.encode(values=vals, **encode_kwargs)

    assert r.to_bytes() != f.message()

    f_r = r.to_field()
    assert f is not f_r
    assert f_r.message() is not None
    assert f.message() != f_r.message()
    assert f_r.message() == r.to_bytes()
    assert np.allclose(f.values + 1.0, f_r.values)
    assert f.get("parameter.variable") == "2t"
    assert f_r.get("parameter.variable") == "msl"
    if template_arg == "field_labels":
        assert f_r.labels.to_dict() == _LABELS


def test_grib_encoder_field_data_and_values_and_template():
    fl = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()

    f = fl[0]
    vals = f.values + 1.0
    template = fl[1]

    encoder = create_encoder("grib")
    with pytest.raises(ValueError):
        encoder.encode(data=f, values=vals, template=template)


@pytest.mark.parametrize("init_encoder", [None, ["template", "metadata"], ["template"], ["metadata"]])
def test_grib_encoder_field_grib_metadata_1(init_encoder):
    fl = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()

    f = fl[0]

    encoder_kwargs = {}
    encode_kwargs = {"template": f, "metadata": {"date": 19980502}}
    if init_encoder is not None:
        for key in init_encoder:
            if key in encode_kwargs:
                encoder_kwargs[key] = encode_kwargs.pop(key)

    encoder = create_encoder("grib", **encoder_kwargs)
    r = encoder.encode(data=f, **encode_kwargs)

    f_r = r.to_field()
    assert f is not f_r
    assert f.message() != f_r.message()
    assert np.allclose(f.values, f_r.values)
    assert f.get("time.base_datetime") == datetime.datetime(2020, 5, 13, 12, 0)
    assert f_r.get("time.base_datetime") == datetime.datetime(1998, 5, 2, 12)


def test_grib_encoder_field_grib_metadata_2():
    fl = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()

    f = fl[0]

    encoder = create_encoder("grib", metadata={"time": 0})
    r = encoder.encode(data=f, template=f, metadata={"date": 19980502})

    f_r = r.to_field()
    assert f is not f_r
    assert f.message() != f_r.message()
    assert np.allclose(f.values, f_r.values)
    assert f.get("time.base_datetime") == datetime.datetime(2020, 5, 13, 12, 0)
    assert f_r.get("time.base_datetime") == datetime.datetime(1998, 5, 2, 0)


def test_grib_encoder_field_grib_metadata_3():
    fl = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()

    f = fl[0]
    vals = f.values + 1.0

    encoder = create_encoder("grib", metadata={"time": 0})
    r = encoder.encode(values=vals, template=f, metadata={"date": 19980502})

    f_r = r.to_field()
    assert f is not f_r
    assert f.message() != f_r.message()
    assert np.allclose(f.values + 1.0, f_r.values)

    assert f.get("time.base_datetime") == datetime.datetime(2020, 5, 13, 12, 0)
    assert f.get("time.valid_datetime") == datetime.datetime(2020, 5, 13, 12, 0)
    assert f.get("time.step") == datetime.timedelta(hours=0)
    assert f.get("metadata.dataDate") == 20200513
    assert f.get("metadata.dataTime") == 1200
    assert f.get("metadata.step") == 0
    assert f.get("metadata.validityDate") == 20200513
    assert f.get("metadata.validityTime") == 1200

    assert f_r.get("time.base_datetime") == datetime.datetime(1998, 5, 2, 0)
    assert f_r.get("time.valid_datetime") == datetime.datetime(1998, 5, 2, 0)
    assert f_r.get("time.step") == datetime.timedelta(hours=0)
    assert f_r.get("metadata.dataDate") == 19980502
    assert f_r.get("metadata.dataTime") == 0
    assert f_r.get("metadata.step") == 0
    assert f_r.get("metadata.validityDate") == 19980502
    assert f_r.get("metadata.validityTime") == 0


@pytest.mark.parametrize("init_encoder", [None, ["template", "metadata"], ["template"], ["metadata"]])
@pytest.mark.parametrize(
    "new_base_datetime_metadata", [19980502, datetime.datetime(1998, 5, 2, 0, 0), "1998-05-02T00:00:00"]
)
def test_grib_encoder_field_hl_metadata_1(init_encoder, new_base_datetime_metadata):
    fl = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()

    f = fl[0]

    encoder_kwargs = {}
    encode_kwargs = {"template": f, "metadata": {"time.base_datetime": new_base_datetime_metadata}}
    if init_encoder is not None:
        for key in init_encoder:
            if key in encode_kwargs:
                encoder_kwargs[key] = encode_kwargs.pop(key)

    encoder = create_encoder("grib", **encoder_kwargs)
    r = encoder.encode(data=f, **encode_kwargs)

    f_r = r.to_field()
    assert f is not f_r
    assert f.message() != f_r.message()
    assert np.allclose(f.values, f_r.values)

    assert f.get("time.base_datetime") == datetime.datetime(2020, 5, 13, 12, 0)
    assert f.get("time.valid_datetime") == datetime.datetime(2020, 5, 13, 12, 0)
    assert f.get("time.step") == datetime.timedelta(hours=0)
    assert f.get("metadata.dataDate") == 20200513
    assert f.get("metadata.dataTime") == 1200
    assert f.get("metadata.step") == 0
    assert f.get("metadata.validityDate") == 20200513
    assert f.get("metadata.validityTime") == 1200

    assert f_r.get("time.base_datetime") == datetime.datetime(1998, 5, 2, 0)
    assert f_r.get("time.valid_datetime") == datetime.datetime(1998, 5, 2, 0)
    assert f_r.get("time.step") == datetime.timedelta(hours=0)
    assert f_r.get("metadata.dataDate") == 19980502
    assert f_r.get("metadata.dataTime") == 0
    assert f_r.get("metadata.step") == 0
    assert f_r.get("metadata.validityDate") == 19980502
    assert f_r.get("metadata.validityTime") == 0


def test_grib_encoder_field_hl_metadata_2():
    fl = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()

    f = fl[0]

    encoder = create_encoder("grib", metadata={"time.step": 6})
    r = encoder.encode(data=f, template=f, metadata={"time.base_datetime": datetime.datetime(1998, 5, 2, 0, 0)})

    f_r = r.to_field()
    assert f is not f_r
    assert f.message() != f_r.message()
    assert np.allclose(f.values, f_r.values)

    assert f.get("time.base_datetime") == datetime.datetime(2020, 5, 13, 12, 0)
    assert f.get("time.valid_datetime") == datetime.datetime(2020, 5, 13, 12, 0)
    assert f.get("time.step") == datetime.timedelta(hours=0)
    assert f.get("metadata.dataDate") == 20200513
    assert f.get("metadata.dataTime") == 1200
    assert f.get("metadata.step") == 0
    assert f.get("metadata.validityDate") == 20200513
    assert f.get("metadata.validityTime") == 1200

    assert f_r.get("time.base_datetime") == datetime.datetime(1998, 5, 2, 0)
    assert f_r.get("time.valid_datetime") == datetime.datetime(1998, 5, 2, 6)
    assert f_r.get("time.step") == datetime.timedelta(hours=6)
    assert f_r.get("metadata.dataDate") == 19980502
    assert f_r.get("metadata.dataTime") == 0
    assert f_r.get("metadata.step") == 6
    assert f_r.get("metadata.validityDate") == 19980502
    assert f_r.get("metadata.validityTime") == 600


def test_grib_encoder_field_hl_metadata_3():
    fl = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()

    f = fl[0]
    vals = f.values + 1.0

    encoder = create_encoder("grib", metadata={"time.step": 6})
    r = encoder.encode(values=vals, template=f, metadata={"time.base_datetime": datetime.datetime(1998, 5, 2, 0, 0)})

    f_r = r.to_field()
    assert f is not f_r
    assert f.message() != f_r.message()
    assert np.allclose(f.values + 1.0, f_r.values)

    assert f.get("time.base_datetime") == datetime.datetime(2020, 5, 13, 12, 0)
    assert f.get("time.valid_datetime") == datetime.datetime(2020, 5, 13, 12, 0)
    assert f.get("time.step") == datetime.timedelta(hours=0)
    assert f.get("metadata.dataDate") == 20200513
    assert f.get("metadata.dataTime") == 1200
    assert f.get("metadata.step") == 0
    assert f.get("metadata.validityDate") == 20200513
    assert f.get("metadata.validityTime") == 1200

    assert f_r.get("time.base_datetime") == datetime.datetime(1998, 5, 2, 0)
    assert f_r.get("time.valid_datetime") == datetime.datetime(1998, 5, 2, 6)
    assert f_r.get("time.step") == datetime.timedelta(hours=6)
    assert f_r.get("metadata.dataDate") == 19980502
    assert f_r.get("metadata.dataTime") == 0
    assert f_r.get("metadata.step") == 6
    assert f_r.get("metadata.validityDate") == 19980502
    assert f_r.get("metadata.validityTime") == 600


def test_grib_encoder_field_mixed_metadata():
    fl = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()

    f = fl[0]
    vals = f.values + 1.0

    encoder = create_encoder("grib", metadata={"metadata.step": 5, "metadata.time": 600})
    r = encoder.encode(values=vals, template=f, metadata={"time.base_datetime": datetime.datetime(1998, 5, 2, 0, 0)})

    f_r = r.to_field()
    assert f is not f_r
    assert f.message() != f_r.message()
    assert np.allclose(f.values + 1.0, f_r.values)

    assert f.get("time.base_datetime") == datetime.datetime(2020, 5, 13, 12, 0)
    assert f.get("time.valid_datetime") == datetime.datetime(2020, 5, 13, 12, 0)
    assert f.get("time.step") == datetime.timedelta(hours=0)
    assert f.get("metadata.dataDate") == 20200513
    assert f.get("metadata.dataTime") == 1200
    assert f.get("metadata.step") == 0
    assert f.get("metadata.validityDate") == 20200513
    assert f.get("metadata.validityTime") == 1200

    assert f_r.get("time.base_datetime") == datetime.datetime(1998, 5, 2, 6)
    assert f_r.get("time.valid_datetime") == datetime.datetime(1998, 5, 2, 11)
    assert f_r.get("time.step") == datetime.timedelta(hours=5)
    assert f_r.get("metadata.dataDate") == 19980502
    assert f_r.get("metadata.dataTime") == 600
    assert f_r.get("metadata.step") == 5
    assert f_r.get("metadata.validityDate") == 19980502
    assert f_r.get("metadata.validityTime") == 1100


@pytest.mark.parametrize("_args,_kwargs", [(("<f>",), {}), ((), {"data": "<f>"}), ((), {"template": "<f>"})])
def test_grib_encoder_field_labels_1(_args, _kwargs):
    f = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()[0]

    f = f.set({"labels.my_label": "val"})

    _args = tuple(f if v == "<f>" else v for v in _args)
    _kwargs = {k: (f if v == "<f>" else v) for k, v in _kwargs.items()}

    encoder = create_encoder("grib")
    r = encoder.encode(*_args, **_kwargs)

    assert r.to_bytes() == f.message()

    f_r = r.to_field()
    assert f is not f_r
    assert f.message() == f_r.message()
    assert np.allclose(f.values, f_r.values)
    assert f.get("parameter.variable") == f_r.get("parameter.variable")
    assert f.get("labels.my_label") == "val"


@pytest.mark.parametrize(
    "_kwargs,ref_source,ref_result",
    [
        (
            dict(metadata={"level": 500}),
            {
                "vertical.level": 1000,
                "vertical.level_type": "pressure",
                "parameter.variable": "t",
                "metadata.levelist": 1000,
                "metadata.level": 1000,
                "metadata.levtype": "pl",
                "metadata.typeOfLevel": "isobaricInhPa",
            },
            {
                "vertical.level": 500,
                "vertical.level_type": "pressure",
                "parameter.variable": "t",
                "metadata.levelist": 500,
                "metadata.level": 500,
                "metadata.levtype": "pl",
                "metadata.typeOfLevel": "isobaricInhPa",
            },
        ),
        (
            dict(metadata={"levelist": 500}),
            {
                "vertical.level": 1000,
                "vertical.level_type": "pressure",
                "parameter.variable": "t",
                "metadata.levelist": 1000,
                "metadata.level": 1000,
                "metadata.levtype": "pl",
                "metadata.typeOfLevel": "isobaricInhPa",
            },
            {
                "vertical.level": 500,
                "vertical.level_type": "pressure",
                "parameter.variable": "t",
                "metadata.levelist": 500,
                "metadata.level": 500,
                "metadata.levtype": "pl",
                "metadata.typeOfLevel": "isobaricInhPa",
            },
        ),
        (
            dict(metadata={"level": 500, "levtype": "pl"}),
            {
                "vertical.level": 1000,
                "vertical.level_type": "pressure",
                "parameter.variable": "t",
                "metadata.levelist": 1000,
                "metadata.level": 1000,
                "metadata.levtype": "pl",
                "metadata.typeOfLevel": "isobaricInhPa",
            },
            {
                "vertical.level": 500,
                "vertical.level_type": "pressure",
                "parameter.variable": "t",
                "metadata.levelist": 500,
                "metadata.level": 500,
                "metadata.levtype": "pl",
                "metadata.typeOfLevel": "isobaricInhPa",
            },
        ),
        (
            dict(metadata={"level": 500, "typeOfLevel": "isobaricInhPa"}),
            {
                "vertical.level": 1000,
                "vertical.level_type": "pressure",
                "parameter.variable": "t",
                "metadata.levelist": 1000,
                "metadata.level": 1000,
                "metadata.levtype": "pl",
                "metadata.typeOfLevel": "isobaricInhPa",
            },
            {
                "vertical.level": 500,
                "vertical.level_type": "pressure",
                "parameter.variable": "t",
                "metadata.levelist": 500,
                "metadata.level": 500,
                "metadata.levtype": "pl",
                "metadata.typeOfLevel": "isobaricInhPa",
            },
        ),
        (
            dict(metadata={"vertical.level": 500, "vertical.level_type": "pressure"}),
            {
                "vertical.level": 1000,
                "vertical.level_type": "pressure",
                "parameter.variable": "t",
                "metadata.levelist": 1000,
                "metadata.level": 1000,
                "metadata.levtype": "pl",
                "metadata.typeOfLevel": "isobaricInhPa",
            },
            {
                "vertical.level": 500,
                "vertical.level_type": "pressure",
                "parameter.variable": "t",
                "metadata.levelist": 500,
                "metadata.level": 500,
                "metadata.levtype": "pl",
                "metadata.typeOfLevel": "isobaricInhPa",
            },
        ),
        (
            dict(metadata={"levelist": 500, "levtype": "pl"}),
            {
                "vertical.level": 1000,
                "vertical.level_type": "pressure",
                "parameter.variable": "t",
                "metadata.levelist": 1000,
                "metadata.level": 1000,
                "metadata.levtype": "pl",
                "metadata.typeOfLevel": "isobaricInhPa",
            },
            {
                "vertical.level": 500,
                "vertical.level_type": "pressure",
                "parameter.variable": "t",
                "metadata.levelist": 500,
                "metadata.level": 500,
                "metadata.levtype": "pl",
                "metadata.typeOfLevel": "isobaricInhPa",
            },
        ),
        (
            dict(metadata={"levelist": 500, "typeOfLevel": "isobaricInhPa"}),
            {
                "vertical.level": 1000,
                "vertical.level_type": "pressure",
                "parameter.variable": "t",
                "metadata.levelist": 1000,
                "metadata.level": 1000,
                "metadata.levtype": "pl",
                "metadata.typeOfLevel": "isobaricInhPa",
            },
            {
                "vertical.level": 500,
                "vertical.level_type": "pressure",
                "parameter.variable": "t",
                "metadata.levelist": 500,
                "metadata.level": 500,
                "metadata.levtype": "pl",
                "metadata.typeOfLevel": "isobaricInhPa",
            },
        ),
        (
            dict(metadata={"level": 320, "typeOfLevel": "theta"}),
            {
                "vertical.level": 1000,
                "vertical.level_type": "pressure",
                "parameter.variable": "t",
                "metadata.levelist": 1000,
                "metadata.level": 1000,
                "metadata.levtype": "pl",
                "metadata.typeOfLevel": "isobaricInhPa",
            },
            {
                "vertical.level": 320,
                "vertical.level_type": "potential_temperature",
                "parameter.variable": "t",
                "metadata.levelist": 320,
                "metadata.level": 320,
                "metadata.levtype": "pt",
                "metadata.typeOfLevel": "theta",
            },
        ),
        (
            dict(metadata={"levelist": 320, "typeOfLevel": "theta"}),
            {
                "vertical.level": 1000,
                "vertical.level_type": "pressure",
                "parameter.variable": "t",
                "metadata.levelist": 1000,
                "metadata.level": 1000,
                "metadata.levtype": "pl",
                "metadata.typeOfLevel": "isobaricInhPa",
            },
            {
                "vertical.level": 320,
                "vertical.level_type": "potential_temperature",
                "parameter.variable": "t",
                "metadata.levelist": 320,
                "metadata.level": 320,
                "metadata.levtype": "pt",
                "metadata.typeOfLevel": "theta",
            },
        ),
        (
            dict(metadata={"level": 320, "levtype": "pt"}),
            {
                "vertical.level": 1000,
                "vertical.level_type": "pressure",
                "parameter.variable": "t",
                "metadata.levelist": 1000,
                "metadata.level": 1000,
                "metadata.levtype": "pl",
                "metadata.typeOfLevel": "isobaricInhPa",
            },
            {
                "vertical.level": 320,
                "vertical.level_type": "potential_temperature",
                "parameter.variable": "t",
                "metadata.levelist": 320,
                "metadata.level": 320,
                "metadata.levtype": "pt",
                "metadata.typeOfLevel": "theta",
            },
        ),
        (
            dict(metadata={"levelist": 320, "levtype": "pt"}),
            {
                "vertical.level": 1000,
                "vertical.level_type": "pressure",
                "parameter.variable": "t",
                "metadata.levelist": 1000,
                "metadata.level": 1000,
                "metadata.levtype": "pl",
                "metadata.typeOfLevel": "isobaricInhPa",
            },
            {
                "vertical.level": 320,
                "vertical.level_type": "potential_temperature",
                "parameter.variable": "t",
                "metadata.levelist": 320,
                "metadata.level": 320,
                "metadata.levtype": "pt",
                "metadata.typeOfLevel": "theta",
            },
        ),
        (
            dict(metadata={"levtype": "sfc"}),
            {
                "vertical.level": 1000,
                "vertical.level_type": "pressure",
                "parameter.variable": "t",
                "metadata.levelist": 1000,
                "metadata.level": 1000,
                "metadata.levtype": "pl",
                "metadata.typeOfLevel": "isobaricInhPa",
            },
            {
                "vertical.level": 0,
                "vertical.level_type": "surface",
                "parameter.variable": "t",
                "metadata.levelist": None,
                "metadata.level": 1000,
                "metadata.levtype": "sfc",
                "metadata.typeOfLevel": "surface",
            },
        ),
    ],
)
def test_grib_encoder_level_keys_ok(_kwargs, ref_source, ref_result):
    f = from_source("file", earthkit_examples_file("tuv_pl.grib")).to_fieldlist()[0]

    encoder = create_encoder("grib")
    r = encoder.encode(data=f, **_kwargs)

    f_r = r.to_field()
    assert f is not f_r

    assert f.get(list(ref_source.keys()), output=dict) == ref_source
    assert f_r.get(list(ref_result.keys()), output=dict) == ref_result


@pytest.mark.parametrize(
    "_kwargs,error",
    [
        (dict(metadata={"level": 500, "levtype": "pl", "typeOfLevel": "theta"}), ValueError),
        (dict(metadata={"levelist": 500, "levtype": "pl", "typeOfLevel": "theta"}), ValueError),
        (dict(metadata={"level": 500, "levtype": "hl"}), ValueError),
        (dict(metadata={"levelist": 500, "levtype": "hl"}), ValueError),
    ],
)
def test_grib_encoder_level_keys_bad(_kwargs, error):
    f = from_source("file", earthkit_examples_file("tuv_pl.grib")).to_fieldlist()[0]

    encoder = create_encoder("grib")

    with pytest.raises(error):
        encoder.encode(data=f, **_kwargs)


def test_grib_encoder_deflate():
    f = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()[0]

    message = f._get_grib().message(deflate=True)

    from earthkit.data.field.grib.create import create_grib_field_from_message

    # this calls the encoder under the hood
    r = create_grib_field_from_message(message, no_values=True)
    f_r = r.to_field()

    assert f_r.get("parameter.variable") == "2t"


#
# A new grid is defined by a gridSpec, but ecCodes applies it on top of the scanning mode
# of the template, which is not part of the spec. The samples below all have a non zero
# scanning mode: "mercator.grib" (GRIB2, 80), "polar_stereographic_12x10.grib1" and
# "lambert_12x10.grib1" (GRIB1, 64).
#

_GRIDSPEC_TEMPLATES = ["mercator.grib", "polar_stereographic_12x10.grib1", "lambert_12x10.grib1"]

# target grid spec and the number of values it needs
_GRIDSPEC_TARGETS = [({"grid": "O32"}, 5248), ({"grid": [10, 10]}, 684)]


def _grid_spec_field(name):
    f = from_source("file", earthkit_test_data_file(name)).to_fieldlist()[0]
    # the template must be a projected grid with a scanning mode to inherit
    assert f.get("metadata.scanningMode") != 0
    return f


def _check_grid_spec(encoded, spec):
    # re-read the encoded message and check the grid it describes
    f = from_source("memory", encoded.to_bytes()).to_fieldlist()[0]

    assert f.get("metadata.scanningMode") == 0

    gs = f.geography.grid_spec()
    # the earth figure is inherited from the template, it is not part of the grid spec
    assert {k: v for k, v in gs.items() if k != "figure"} == spec


@pytest.mark.skipif(NO_ECCODES_GRID or NO_ECKIT_GRID, reason="No eckit-geo grid support in eccodes")
@pytest.mark.parametrize("template", _GRIDSPEC_TEMPLATES)
@pytest.mark.parametrize("spec,n", _GRIDSPEC_TARGETS)
def test_grib_encoder_grid_spec_resets_scanning_mode(template, spec, n):
    # encoding a field whose geography was changed with field.set()
    f = _grid_spec_field(template)

    encoder = create_encoder("grib")
    r = encoder.encode(f.set({"values": np.ones(n), "geography.grid_spec": spec}))

    _check_grid_spec(r, spec)


@pytest.mark.skipif(NO_ECCODES_GRID or NO_ECKIT_GRID, reason="No eckit-geo grid support in eccodes")
@pytest.mark.parametrize("template", _GRIDSPEC_TEMPLATES)
@pytest.mark.parametrize("spec,n", _GRIDSPEC_TARGETS)
def test_grib_encoder_grid_spec_resets_scanning_mode_metadata(template, spec, n):
    # encoding with the gridSpec ecCodes key given in the metadata (as a JSON string)
    f = _grid_spec_field(template)

    encoder = create_encoder("grib")
    r = encoder.encode(values=np.ones(n), template=f, metadata={"gridSpec": json.dumps(spec)})

    _check_grid_spec(r, spec)


@pytest.mark.skipif(NO_ECCODES_GRID or NO_ECKIT_GRID, reason="No eckit-geo grid support in eccodes")
@pytest.mark.parametrize("path", ["set", "metadata"])
def test_grib_encoder_grid_spec_order(path):
    # the order in a grid spec is applied on top of the reset scanning mode
    spec = {"grid": [10, 10], "order": "i+j+"}
    f = _grid_spec_field("mercator.grib")

    encoder = create_encoder("grib")
    if path == "set":
        r = encoder.encode(f.set({"values": np.ones(684), "geography.grid_spec": spec}))
    else:
        r = encoder.encode(values=np.ones(684), template=f, metadata={"gridSpec": json.dumps(spec)})

    f_r = from_source("memory", r.to_bytes()).to_fieldlist()[0]
    assert f_r.get("metadata.scanningMode") == 64
    assert f_r.get("metadata.jScansPositively") == 1
    assert f_r.geography.grid_spec() == spec


@pytest.mark.skipif(NO_ECCODES_GRID or NO_ECKIT_GRID, reason="No eckit-geo grid support in eccodes")
@pytest.mark.parametrize(
    "metadata",
    [
        {"scanningMode": 16, "gridSpec": json.dumps({"grid": [10, 10]})},
        {"gridSpec": json.dumps({"grid": [10, 10]}), "scanningMode": 16},
    ],
    ids=["scanningMode-first", "gridSpec-first"],
)
def test_grib_encoder_grid_spec_explicit_scanning_mode(metadata):
    # a scanning mode set by the caller is not reset
    f = _grid_spec_field("mercator.grib")

    encoder = create_encoder("grib")
    r = encoder.encode(values=np.ones(684), template=f, metadata=dict(metadata))

    f_r = from_source("memory", r.to_bytes()).to_fieldlist()[0]
    assert f_r.get("metadata.scanningMode") == 16
    # 16 only holds the point ordering bit, which ecCodes keeps when it applies
    # a grid spec with no order, whichever way round the two keys are given
    assert f_r.geography.grid_spec() == {"grid": [10, 10], "order": "i+-j-"}
