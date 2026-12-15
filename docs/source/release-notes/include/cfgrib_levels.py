import earthkit.data as ekd

fl = ekd.from_source("sample", "tuv_pl.grib").to_fieldlist()

# default: the vertical dimension is called "level" for all level types
ds = fl.to_xarray()

# one dimension per level type, named after the level type: "pressure"
ds_per_type = fl.to_xarray(level_dim_mode="level_per_type")

# with the "grib" profile the name is the ecCodes typeOfLevel, as in cfgrib: "isobaricInhPa"
ds_grib = fl.to_xarray(profile="grib", level_dim_mode="level_per_type")

# level and level type in a single dimension, with values like "500pressure"
ds_both = fl.to_xarray(level_dim_mode="level_and_type")

# checks
assert dict(ds.sizes) == {"level": 6, "latitude": 7, "longitude": 12}
assert ds["level"].dtype == "int64"
assert ds["level"].values.tolist() == [300, 400, 500, 700, 850, 1000]

assert "pressure" in ds_per_type.sizes
assert "level" not in ds_per_type.sizes

assert "isobaricInhPa" in ds_grib.sizes
assert ds_grib["isobaricInhPa"].values.tolist() == [300, 400, 500, 700, 850, 1000]

assert "level_and_type" in ds_both.sizes
assert "500pressure" in ds_both["level_and_type"].values
