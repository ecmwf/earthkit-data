import earthkit.data as ekd

# one date, one step, one member: these dimensions have size 1
fl = ekd.from_source("sample", "tuv_pl.grib").to_fieldlist()

# default: dimensions of size 1 are dropped (cfgrib keeps them as scalar coordinates)
ds = fl.to_xarray()

# keep all of them as dimensions of size 1 (cfgrib: squeeze=False)
ds_all = fl.to_xarray(squeeze=False)

# keep only some of them
ds_step = fl.to_xarray(ensure_dims=["step"])

# keep the value of a dropped dimension as a variable attribute
ds_attr = fl.to_xarray(dims_as_attrs=["forecast_reference_time"])

# checks
assert dict(ds.sizes) == {"level": 6, "latitude": 7, "longitude": 12}
assert "step" not in ds.coords
assert "forecast_reference_time" not in ds.coords

assert dict(ds_all.sizes) == {
    "member": 1,
    "forecast_reference_time": 1,
    "step": 1,
    "level": 6,
    "level_type": 1,
    "latitude": 7,
    "longitude": 12,
}

assert dict(ds_step.sizes) == {"step": 1, "level": 6, "latitude": 7, "longitude": 12}
assert "forecast_reference_time" not in ds_step.coords

assert dict(ds_attr.sizes) == {"level": 6, "latitude": 7, "longitude": 12}
assert "forecast_reference_time" not in ds_attr.coords
assert ds_attr["t"].attrs["forecast_reference_time"] == "2018-08-01T12:00:00"
