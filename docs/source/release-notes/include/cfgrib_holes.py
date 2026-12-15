import earthkit.data as ekd

# One field is missing in an otherwise complete set of fields. cfgrib fills the
# gap with NaN without a message. earthkit-data raises an error, unless you
# allow holes.
fl = ekd.from_source("sample", "pl.grib").to_fieldlist()
holey = fl[1:]  # leave out the first field: t at 700 hPa, first time, step 0
ds = holey.to_xarray(allow_holes=True)
print(int(ds["t"].isnull().sum()))

# Variables on different levels: here t and v are on 6 levels, u only on 2.
# cfgrib skips u and logs an error message. earthkit-data raises an error,
# unless you allow holes. Then u is NaN on the levels where it is missing.
fl_holes = ekd.from_source("sample", "tuv_pl_holes.grib").to_fieldlist()
ds = fl_holes.to_xarray(allow_holes=True)
print(ds["u"].isnull().all(["latitude", "longitude"]).values)

# Or put each variable in its own dataset (like cfgrib.open_datasets())
datasets, keys = fl_holes.to_xarray(split_dims=["parameter.variable"])
for ds in datasets:
    print(dict(ds.sizes))

# checks
# a hole in a complete set of fields
assert len(fl) == 32
assert len(holey) == 31
try:
    holey.to_xarray()
    raise AssertionError("to_xarray() should fail")
except ValueError as e:
    assert "Input does not form a full hypercube" in str(e)

ds = holey.to_xarray(allow_holes=True)
assert dict(ds.sizes) == {"forecast_reference_time": 4, "step": 2, "level": 2, "latitude": 19, "longitude": 36}
assert int(ds["t"].isnull().sum()) == 19 * 36
assert int(ds["r"].isnull().sum()) == 0
first = ds["t"].isel(forecast_reference_time=0, step=0)
assert bool(first.sel(level=700).isnull().all())
assert not bool(first.sel(level=500).isnull().any())

# variables on different levels
try:
    fl_holes.to_xarray()
    raise AssertionError("to_xarray() should fail")
except ValueError as e:
    assert 'Variable "u" has inconsistent dimension "vertical.level"' in str(e)

ds = fl_holes.to_xarray(allow_holes=True)
assert dict(ds.sizes) == {"level": 6, "latitude": 7, "longitude": 12}
assert list(ds["level"].values) == [300, 400, 500, 700, 850, 1000]
assert list(ds["u"].isnull().all(["latitude", "longitude"]).values) == [True, True, False, False, True, True]
assert int(ds["t"].isnull().sum()) == 0
assert int(ds["v"].isnull().sum()) == 0

datasets, keys = fl_holes.to_xarray(split_dims=["parameter.variable"])
assert keys == [{"parameter.variable": "t"}, {"parameter.variable": "u"}, {"parameter.variable": "v"}]
assert [len(ds["level"]) for ds in datasets] == [6, 2, 6]
assert [list(ds.data_vars) for ds in datasets] == [["t"], ["u"], ["v"]]
assert list(datasets[1]["level"].values) == [500, 700]
