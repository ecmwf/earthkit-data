import earthkit.data as ekd

# pressure level and surface data
fl = ekd.from_source("sample", "mixed_pl_sfc.grib").to_fieldlist()

# select first, then convert to xarray (instead of filter_by_keys)

# by parameter
ds_t = fl.sel({"parameter.variable": "t"}).to_xarray()

# by level
ds_500 = fl.sel({"vertical.level": 500}).to_xarray()

# by a list of values, combining two keys
ds_tu = fl.sel({"parameter.variable": ["t", "u"], "vertical.level": [500, 850]}).to_xarray()

# by any raw ecCodes key: use "metadata.<key>"
ds_sfc = fl.sel({"metadata.typeOfLevel": "surface"}).to_xarray()

# checks
assert set(ds_t.data_vars) == {"t"}
assert ds_t["level"].values.tolist() == [300, 400, 500, 700, 850, 1000]

# a single level is dropped from the dimensions
assert set(ds_500.data_vars) == {"r", "t", "u", "v", "z"}
assert "level" not in ds_500.sizes

assert set(ds_tu.data_vars) == {"t", "u"}
assert ds_tu["level"].values.tolist() == [500, 850]

assert set(ds_sfc.data_vars) == {"2t", "msl"}
assert "level" not in ds_sfc.sizes
