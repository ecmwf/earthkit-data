import earthkit.data as ekd

fl = ekd.from_source("sample", "pl.grib").to_fieldlist()

# cf2cdm.translate_coords(ds, cf2cdm.ECMWF): the time dimension is "time" and
# the levels are in decreasing order
ds = fl.to_xarray(rename_dims={"forecast_reference_time": "time"})
ds = ds.sortby("level", ascending=False)
print(dict(ds.sizes))

# cf2cdm.translate_coords(ds, cf2cdm.CDS): other names, the pressure in Pa and
# increasing latitude. A "time" coordinate holds the valid time.
ds = fl.to_xarray(
    add_valid_time_coord=True,
    rename_dims={"step": "leadtime", "level": "plev", "latitude": "lat", "longitude": "lon"},
)
print(dict(ds.sizes))

# rename_dims only renames dimensions. Units, order and the name of the
# valid_time coordinate are changed with xarray.
ds = ds.assign_coords(plev=ds["plev"] * 100)  # hPa to Pa
ds["plev"].attrs["units"] = "Pa"
ds = ds.sortby("lat").sortby("plev", ascending=False)
ds = ds.rename_vars(valid_time="time")
print(ds["plev"].values)

# checks
# ECMWF names
ds = fl.to_xarray(rename_dims={"forecast_reference_time": "time"})
assert dict(ds.sizes) == {"time": 4, "step": 2, "level": 2, "latitude": 19, "longitude": 36}
assert list(ds["level"].values) == [500, 700]
assert list(ds.sortby("level", ascending=False)["level"].values) == [700, 500]

# CDS names: rename_dims alone changes the names, not the values
ds = fl.to_xarray(
    add_valid_time_coord=True,
    rename_dims={"step": "leadtime", "level": "plev", "latitude": "lat", "longitude": "lon"},
)
assert dict(ds.sizes) == {"forecast_reference_time": 4, "leadtime": 2, "plev": 2, "lat": 19, "lon": 36}
assert list(ds["plev"].values) == [500, 700]
assert ds["plev"].attrs["units"] == "hPa"
assert ds["lat"].values[0] == 90
assert ds["valid_time"].dims == ("forecast_reference_time", "leadtime")

# the xarray calls
ds = ds.assign_coords(plev=ds["plev"] * 100)
ds["plev"].attrs["units"] = "Pa"
ds = ds.sortby("lat").sortby("plev", ascending=False)
ds = ds.rename_vars(valid_time="time")
assert list(ds["plev"].values) == [70000, 50000]
assert ds["plev"].attrs["units"] == "Pa"
assert ds["lat"].values[0] == -90
assert ds["lat"].values[-1] == 90
assert ds["time"].dims == ("forecast_reference_time", "leadtime")
assert ds["t"].dims == ("forecast_reference_time", "leadtime", "plev", "lat", "lon")
