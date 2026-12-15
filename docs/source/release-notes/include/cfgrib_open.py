import xarray as xr

import earthkit.data as ekd

# read a GRIB file (here a small sample file) into a fieldlist
data = ekd.from_source("sample", "tuv_pl.grib")
fl = data.to_fieldlist()

# way 1: convert the fieldlist to an xarray Dataset
ds = fl.to_xarray()

# way 2: open the data with xarray and the "earthkit" engine
# the input can be the path of a GRIB file ...
ds_from_path = xr.open_dataset(data.path, engine="earthkit")
# ... or a fieldlist
ds_from_fieldlist = xr.open_dataset(fl, engine="earthkit")

# step-by-step migration: earthkit-data reads the GRIB messages, cfgrib builds the Dataset
ds_cfgrib = fl.to_xarray(engine="cfgrib")

# checks
# the three earthkit routes give the same Dataset
assert ds.identical(ds_from_path)
assert ds.identical(ds_from_fieldlist)
assert dict(ds.sizes) == {"level": 6, "latitude": 7, "longitude": 12}
assert set(ds.data_vars) == {"t", "u", "v"}
assert ds["t"].dtype == "float64"

# the cfgrib engine gives cfgrib-style dimensions and dtypes
# (size-1 dimensions are kept: this engine is set up with squeeze=False)
assert dict(ds_cfgrib.sizes) == {
    "number": 1,
    "time": 1,
    "step": 1,
    "isobaricInhPa": 6,
    "latitude": 7,
    "longitude": 12,
}
assert "valid_time" in ds_cfgrib.coords
assert ds_cfgrib["t"].dtype == "float32"
