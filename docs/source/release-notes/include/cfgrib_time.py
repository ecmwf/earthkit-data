import earthkit.data as ekd

fl = ekd.from_source("sample", "pl.grib").to_fieldlist()

# default: the dimensions are the forecast reference time and the step
ds = fl.to_xarray()

# cfgrib always adds a "valid_time" coordinate, in earthkit-data it has to be requested
ds_valid = fl.to_xarray(add_valid_time_coord=True)

# one dimension with the valid time only (cfgrib: time_dims=("valid_time",))
ds_vt = fl.to_xarray(time_dims=["valid_time"])

# separate dimensions for the date, the time and the step
ds_dts = fl.to_xarray(time_dims=["date", "time", "step"])

# checks
assert dict(ds.sizes) == {"forecast_reference_time": 4, "step": 2, "level": 2, "latitude": 19, "longitude": 36}
assert ds["forecast_reference_time"].dtype == "datetime64[ns]"
assert ds["step"].dtype == "timedelta64[ns]"
assert "valid_time" not in ds.coords

assert ds_valid["valid_time"].dims == ("forecast_reference_time", "step")
assert ds_valid["valid_time"].dtype == "datetime64[ns]"

assert dict(ds_vt.sizes) == {"valid_time": 8, "level": 2, "latitude": 19, "longitude": 36}
assert ds_vt["valid_time"].dtype == "datetime64[ns]"

assert dict(ds_dts.sizes) == {"date": 2, "time": 2, "step": 2, "level": 2, "latitude": 19, "longitude": 36}
assert ds_dts["date"].dtype == "datetime64[ns]"
assert ds_dts["time"].dtype == "timedelta64[ns]"
assert ds_dts["step"].dtype == "timedelta64[ns]"
