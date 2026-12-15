import earthkit.data as ekd

fl = ekd.from_source("sample", "tuv_pl.grib").to_fieldlist()
ds = fl.to_xarray()

# netCDF: write the dataset with xarray as usual. The "_earthkit" attribute of
# the variables is written to the file as well.
ds.to_netcdf("with_earthkit_attr.nc")

# Leave the "_earthkit" attribute out of the file (ds itself is not changed) ...
ds.earthkit.to_netcdf("without_earthkit_attr.nc", remove_earthkit_attrs=True)

# ... or do not create it in the first place
ds_no_attr = fl.to_xarray(add_earthkit_attrs=False)
ds_no_attr.to_netcdf("without_earthkit_attr_2.nc")

# GRIB (cfgrib: the experimental to_grib(), which fails with recent xarray).
# Write the fields of a fieldlist ...
fl.to_target("file", "fields.grib")

# ... or a dataset made by earthkit-data. Its "_earthkit" attribute provides
# the GRIB metadata, the values come from the dataset.
ds.earthkit.to_target("file", "dataset.grib")

# checks
# netCDF files
keys = ["parameter.variable", "vertical.level"]
back = ekd.from_source("file", "with_earthkit_attr.nc").to_xarray()
assert "_earthkit" in back["t"].attrs
assert dict(back.sizes) == {"level": 6, "latitude": 7, "longitude": 12}

for path in ["without_earthkit_attr.nc", "without_earthkit_attr_2.nc"]:
    back = ekd.from_source("file", path).to_xarray()
    assert "_earthkit" not in back["t"].attrs
    assert back["t"].attrs["units"] == "kelvin"
    assert dict(back.sizes) == {"level": 6, "latitude": 7, "longitude": 12}

# the dataset itself still has the attribute
assert "_earthkit" in ds["t"].attrs
assert "_earthkit" not in ds_no_attr["t"].attrs

# GRIB files: same fields and values (the dataset orders them by variable and level)
ref = fl.order_by(keys).to_numpy()
for path in ["fields.grib", "dataset.grib"]:
    back = ekd.from_source("file", path).to_fieldlist()
    assert len(back) == 18
    assert back.unique("parameter.variable") == {"parameter.variable": ("t", "u", "v")}
    assert float(abs(back.order_by(keys).to_numpy() - ref).max()) < 1e-6

# without the "_earthkit" attribute the dataset cannot be written as GRIB
try:
    ds_no_attr.earthkit.to_target("file", "no_attr.grib")
    raise AssertionError("to_target() should fail")
except ValueError as e:
    assert "'_earthkit' attribute" in str(e)
