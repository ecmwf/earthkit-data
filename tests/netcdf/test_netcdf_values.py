#!/usr/bin/env python3

# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import numpy as np
import pytest

from earthkit.data import from_object
from earthkit.data.utils.testing import earthkit_examples_file, load_nc_or_xr_source


def check_array(v, shape=None, first=None, last=None, meanv=None, eps=1e-3):
    assert v.shape == shape
    assert np.isclose(v[0], first, eps)
    assert np.isclose(v[-1], last, eps)
    assert np.isclose(v.mean(), meanv, eps)


@pytest.mark.parametrize("mode", ["nc", "xr"])
def test_netcdf_values_surf(mode):
    f = load_nc_or_xr_source(earthkit_examples_file("test.nc"), mode)

    eps = 1e-5

    # whole file
    v = f.values
    assert isinstance(v, np.ndarray)
    assert v.shape == (2, 104)
    v0 = v[0].flatten()
    check_array(
        v0,
        (104,),
        first=270.52048192,
        last=306.06616211,
        meanv=284.1922312822462,
        eps=eps,
    )

    v1 = v[1].flatten()
    check_array(
        v1,
        (104,),
        first=101562.00840702,
        last=101228.9557122,
        meanv=101207.90061842374,
        eps=eps,
    )

    # field
    v0_f = f[0].values
    assert isinstance(v0_f, np.ndarray)
    assert v0_f.shape == (104,)
    assert np.allclose(v0_f, v0, eps)


@pytest.mark.parametrize("mode", ["nc", "xr"])
def test_netcdf_values_upper(mode):
    f = load_nc_or_xr_source(earthkit_examples_file("tuv_pl.nc"), mode)

    eps = 1e-5

    # whole file
    v = f.values
    assert isinstance(v, np.ndarray)
    assert v.shape == (18, 84)
    vf = v[0].flatten()
    check_array(
        vf,
        (84,),
        first=272.5642,
        last=240.56417846679688,
        meanv=279.70703560965404,
        eps=eps,
    )

    vf = v[15].flatten()
    check_array(
        vf,
        (84,),
        first=-0.9902425,
        last=-8.989977,
        meanv=-2.037789,
        eps=eps,
    )


@pytest.mark.parametrize("mode", ["nc", "xr"])
def test_netcdf_to_numpy_surf(mode):
    f = load_nc_or_xr_source(earthkit_examples_file("test.nc"), mode)

    eps = 1e-5
    v = f.to_numpy()
    assert isinstance(v, np.ndarray)
    assert v.shape == (2, 8, 13)

    v0 = v[0].flatten()
    check_array(
        v0,
        (104,),
        first=270.52048192,
        last=306.06616211,
        meanv=284.1922312822462,
        eps=eps,
    )

    v1 = v[1].flatten()
    check_array(
        v1,
        (104,),
        first=101562.00840702,
        last=101228.9557122,
        meanv=101207.90061842374,
        eps=eps,
    )

    # field
    v0_f = f[0].to_numpy()
    assert isinstance(v0_f, np.ndarray)
    assert v0_f.shape == (8, 13)
    assert np.allclose(v0_f.flatten(), v0, eps)


@pytest.mark.parametrize("mode", ["nc", "xr"])
@pytest.mark.parametrize(
    "first,options, expected_shape",
    [
        (False, {}, (2, 8, 13)),
        (False, {"flatten": True}, (2, 104)),
        (False, {"flatten": False}, (2, 8, 13)),
        (True, {}, (8, 13)),
        (True, {"flatten": True}, (104,)),
        (True, {"flatten": False}, (8, 13)),
    ],
)
def test_netcdf_to_numpy_surf_shape(mode, first, options, expected_shape):
    f = load_nc_or_xr_source(earthkit_examples_file("test.nc"), mode)

    eps = 1e-5

    if first:
        data = f[0]
        v_ref = f[0].values
    else:
        data = f
        v_ref = f.values.flatten()

    v1 = data.to_numpy(**options)
    assert isinstance(v1, np.ndarray)
    assert v1.shape == expected_shape
    v1 = v1.flatten()
    assert np.allclose(v_ref, v1, eps)


@pytest.mark.parametrize("mode", ["nc", "xr"])
@pytest.mark.parametrize(
    "options, expected_shape",
    [
        (
            {},
            (
                18,
                7,
                12,
            ),
        ),
        (
            {"flatten": True},
            (
                18,
                84,
            ),
        ),
        ({"flatten": False}, (18, 7, 12)),
    ],
)
def test_netcdf_to_numpy_upper_shape(mode, options, expected_shape):
    f = load_nc_or_xr_source(earthkit_examples_file("tuv_pl.nc"), mode)

    eps = 1e-5

    # whole file
    v = f.to_numpy()
    assert isinstance(v, np.ndarray)
    assert v.shape == (18, 7, 12)
    vf0 = f[0].to_numpy().flatten()
    assert vf0.shape == (84,)
    vf15 = f[15].to_numpy().flatten()
    assert vf15.shape == (84,)

    v1 = f.to_numpy(**options)
    assert isinstance(v1, np.ndarray)
    assert v1.shape == expected_shape
    vr = v1[0].flatten()
    assert np.allclose(vf0, vr, eps)
    vr = v1[15].flatten()
    assert np.allclose(vf15, vr, eps)


@pytest.mark.parametrize("mode", ["nc", "xr"])
@pytest.mark.parametrize("dtype", [np.float32, np.float64])
def test_netcdf_to_numpy_surf_dtype(mode, dtype):
    f = load_nc_or_xr_source(earthkit_examples_file("test.nc"), mode)

    v = f[0].to_numpy(dtype=dtype)
    assert v.dtype == dtype

    v = f.to_numpy(dtype=dtype)
    assert v.dtype == dtype


@pytest.mark.parametrize("mode", ["nc", "xr"])
@pytest.mark.parametrize("dtype", [np.float32, np.float64])
def test_netcdf_to_numpy_upper_dtype(mode, dtype):
    f = load_nc_or_xr_source(earthkit_examples_file("tuv_pl.nc"), mode)

    v = f[0].to_numpy(dtype=dtype)
    assert v.dtype == dtype

    v = f.to_numpy(dtype=dtype)
    assert v.dtype == dtype


@pytest.mark.parametrize("mode", ["nc", "xr"])
def test_netcdf_immutable_values(mode):
    fl = load_nc_or_xr_source(earthkit_examples_file("tuv_pl.nc"), mode)

    # the field accesses the values from the underlying DataArray
    f = fl[0]

    v1 = f.to_numpy(copy=False)
    v2 = f.to_numpy(copy=False)
    assert np.shares_memory(v1, v2)

    v1 = f.to_numpy(copy=False)
    v2 = f.to_numpy(copy=True)
    assert not np.shares_memory(v1, v2)
    assert np.allclose(v1, v2)

    v_ori = f.values.copy()
    with pytest.raises(AttributeError):
        f.values = v_ori + 1

    with pytest.raises(AttributeError):
        f.values += 1

    f.values[:] += 1
    assert np.allclose(f.values, v_ori)

    assert f.values is not f.values
    assert not np.shares_memory(f.values, f.values)


def _mask_999(v):
    return np.ma.masked_equal(v, 999)


def _masked_dataset(method, dtype=float):
    """Create a dataset with 999 below the mask at the second point.

    Apart from "numpy", the values are in a Dask array which does not tell that its chunks are masked.
    """
    import dask
    import dask.array as da
    import xarray as xr

    vals = np.array([[1, 999], [3, 4]], dtype=dtype)
    dims = ("latitude", "longitude")
    coords = {"latitude": [10.0, 0.0], "longitude": [0.0, 10.0]}

    if method == "numpy":
        vals = _mask_999(vals)
    elif method == "delayed":
        vals = da.from_delayed(dask.delayed(_mask_999)(vals), shape=vals.shape, dtype=vals.dtype)
    elif method == "map_blocks":
        vals = da.from_array(vals, chunks=(1, 2)).map_blocks(_mask_999, meta=np.empty((0, 0), dtype=vals.dtype))

    ds = xr.Dataset({"t": (dims, vals)}, coords=coords)
    if method == "apply_ufunc":
        ds = xr.apply_ufunc(_mask_999, ds.chunk(), dask="parallelized", output_dtypes=[vals.dtype])

    return ds


@pytest.mark.parametrize("method", ["numpy", "delayed", "map_blocks", "apply_ufunc"])
@pytest.mark.parametrize(
    "dtype,expected_dtype",
    [("float64", "float64"), ("float32", "float32"), ("int64", "float64")],
)
def test_xarray_masked_values(method, dtype, expected_dtype):
    f = from_object(_masked_dataset(method, dtype=dtype)).to_fieldlist()[0]

    ref = np.array([[1.0, np.nan], [3.0, 4.0]])

    for v in (
        f.to_numpy(),
        f.to_numpy(copy=False),
        f.to_array(),
        f.to_array(copy=False),
        f.values.reshape(ref.shape),
    ):
        assert type(v) is np.ndarray
        assert v.dtype == expected_dtype
        np.testing.assert_array_equal(v, ref)

    np.testing.assert_array_equal(f.to_xarray()["t"].values, ref)


@pytest.mark.parametrize("dtype", ["float32", "int16"])
def test_xarray_dask_values_without_mask(dtype):
    import xarray as xr

    vals = np.array([[1, 999], [3, 4]], dtype=dtype)
    ds = xr.Dataset(
        {"t": (("latitude", "longitude"), vals)},
        coords={"latitude": [10.0, 0.0], "longitude": [0.0, 10.0]},
    ).chunk()

    v = from_object(ds).to_fieldlist()[0].to_numpy()
    assert v.dtype == dtype
    np.testing.assert_array_equal(v, vals)

    # reading the values must not load the dataset itself
    assert ds["t"].chunks is not None


def test_xarray_dask_values_do_not_load_coordinates():
    import dask
    import dask.array as da

    def _fail():
        raise RuntimeError("the coordinate must not be loaded")

    ds = _masked_dataset("delayed")
    aux = da.from_delayed(dask.delayed(_fail)(), shape=(2, 2), dtype=float)
    ds = ds.assign_coords(aux=(("latitude", "longitude"), aux))

    ref = np.array([[1.0, np.nan], [3.0, 4.0]])
    np.testing.assert_array_equal(from_object(ds).to_fieldlist()[0].to_numpy(), ref)
    np.testing.assert_array_equal(from_object(ds["t"]).to_numpy(), ref)


if __name__ == "__main__":
    from earthkit.data.utils.testing import main

    main()
