import earthkit.data as ekd

# cfgrib.open_datasets() splits a file into datasets by itself. In
# earthkit-data you say which key(s) to split on with split_dims. The result
# is a tuple: the list of datasets and a list with the key values of each one.

# Pressure levels and model levels in one file: split on the level type
fl_levels = ekd.from_source("sample", "mixed_pl_ml.grib").to_fieldlist()
datasets, keys = fl_levels.to_xarray(split_dims=["vertical.level_type"])
print(keys)
for ds in datasets:
    print(dict(ds.sizes))

# Fields on different grids: split on the grid. The unique grid id tells all
# grids apart, even two latitude-longitude grids with different resolutions.
fl_grids = ekd.from_source("sample", "grids_3.grib").to_fieldlist()
datasets, keys = fl_grids.to_xarray(split_dims=["geography.unique_grid_id"])
for ds in datasets:
    print(dict(ds.sizes))

fl_res = ekd.from_source("sample", "different_grid_resolutions.grib").to_fieldlist()
datasets, keys = fl_res.to_xarray(split_dims=["geography.unique_grid_id"])
for ds in datasets:
    print(dict(ds.sizes))

# checks
# without split_dims the calls fail
try:
    fl_levels.to_xarray()
    raise AssertionError("to_xarray() should fail")
except ValueError as e:
    assert "Dimension 'level_type' of variable 't' cannot have multiple values" in str(e)

try:
    fl_grids.to_xarray()
    raise AssertionError("to_xarray() should fail")
except ValueError as e:
    assert "Fields do not have the same grid geometry" in str(e)

try:
    fl_res.to_xarray()
    raise AssertionError("to_xarray() should fail")
except ValueError as e:
    assert "Fields do not have the same grid geometry" in str(e)

# split on the level type
datasets, keys = fl_levels.to_xarray(split_dims=["vertical.level_type"])
assert isinstance(datasets, list)
assert keys == [{"vertical.level_type": "hybrid"}, {"vertical.level_type": "pressure"}]
for ds in datasets:
    assert list(ds.data_vars) == ["t", "u"]
    assert dict(ds.sizes) == {"forecast_reference_time": 4, "step": 2, "level": 2, "latitude": 19, "longitude": 36}
assert list(datasets[0]["level"].values) == [90, 137]
assert list(datasets[1]["level"].values) == [500, 700]

# split on the grid
datasets, keys = fl_grids.to_xarray(split_dims=["geography.unique_grid_id"])
assert len(datasets) == 3
assert len(keys) == 3
for k in keys:
    assert list(k) == ["geography.unique_grid_id"]
shapes = [tuple(ds.sizes.items()) for ds in datasets]
assert (("latitude", 37), ("longitude", 72)) in shapes
assert (("values", 5248),) in shapes
assert (("values", 3072),) in shapes

datasets, keys = fl_res.to_xarray(split_dims=["geography.unique_grid_id"])
assert len(datasets) == 2
shapes = [tuple(ds.sizes.items()) for ds in datasets]
assert (("latitude", 37), ("longitude", 72)) in shapes
assert (("latitude", 46), ("longitude", 90)) in shapes

# the grid type separates grids of different types ...
datasets, keys = fl_grids.to_xarray(split_dims=["geography.grid_type"])
assert [k["geography.grid_type"] for k in keys] == ["healpix", "reduced_gg", "regular_ll"]

# ... but not two grids of the same type
try:
    fl_res.to_xarray(split_dims=["geography.grid_type"])
    raise AssertionError("to_xarray() should fail")
except ValueError as e:
    assert "Fields do not have the same grid geometry" in str(e)
