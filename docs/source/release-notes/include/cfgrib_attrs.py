import earthkit.data as ekd

fl = ekd.from_source("sample", "test.grib").to_fieldlist()

# By default the attributes follow the CF conventions. The variables have
# long_name and units (spelled "kelvin", cfgrib has "K"), and standard_name
# when there is one. The dataset has "Conventions" and "institution".
# There are no GRIB_* attributes.
ds = fl.to_xarray()
print(ds.attrs)
print(list(ds["2t"].attrs))
print(ds["2t"].attrs["units"])

# cfgrib read_keys=["experimentVersionNumber"] becomes variable_attrs. The list
# replaces the default one, so name the CF attributes again if you need them.
# The attribute name is the key without the "metadata." prefix.
ds = fl.to_xarray(
    variable_attrs=[
        "parameter.standard_name",
        "parameter.long_name",
        "parameter.units",
        "metadata.experimentVersionNumber",
    ]
)
print(ds["msl"].attrs["experimentVersionNumber"])

# The same for the dataset attributes (cfgrib: GRIB_edition, GRIB_centre, ...)
ds = fl.to_xarray(global_attrs=[{"Conventions": "CF-1.8"}, "metadata.edition", "metadata.centre"])
print(ds.attrs)

# The "_earthkit" attribute holds a GRIB message. It is needed to write GRIB
# from the dataset later. Switch it off if you do not need it.
ds = fl.to_xarray(add_earthkit_attrs=False)
print(list(ds["2t"].attrs))

# profile="grib" adds the GRIB key typeOfLevel instead of level_type
ds = fl.to_xarray(profile="grib")
print(ds["2t"].attrs["typeOfLevel"])

# A key that varies between the fields cannot be an attribute. Make it a
# dimension with extra_dims (cfgrib: open the file once per value, using
# filter_by_keys). Here the data holds two experiments (the second one is
# made up for this example).
fl = ekd.from_source("sample", "tuv_pl.grib").to_fieldlist()
fl_exp2 = fl.set({"metadata.expver": "0002"})
both = ekd.from_source("multi", fl, fl_exp2).to_fieldlist()
ds = both.to_xarray(extra_dims=["metadata.expver"])
print(ds["t"].dims)

# checks
fl = ekd.from_source("sample", "test.grib").to_fieldlist()
ds = fl.to_xarray()

# default attributes
assert ds.attrs == {"Conventions": "CF-1.8", "institution": "ECMWF"}
t2 = ds["2t"].attrs
assert t2["units"] == "kelvin"
assert t2["long_name"] == "2 metre temperature"
assert t2["level_type"] == "surface"
assert "_earthkit" in t2
assert not [k for k in t2 if k.startswith("GRIB_")]
assert ds["msl"].attrs["standard_name"] == "air_pressure_at_mean_sea_level"

# variable_attrs replaces the default list
ds = fl.to_xarray(
    variable_attrs=[
        "parameter.standard_name",
        "parameter.long_name",
        "parameter.units",
        "metadata.experimentVersionNumber",
    ]
)
assert ds["msl"].attrs["experimentVersionNumber"] == "0001"
assert ds["msl"].attrs["units"] == "pascal"
assert "level_type" not in ds["msl"].attrs
ds = fl.to_xarray(variable_attrs=["metadata.experimentVersionNumber"])
assert set(ds["msl"].attrs) == {"experimentVersionNumber", "_earthkit"}

# global_attrs replaces the default list as well
ds = fl.to_xarray(global_attrs=[{"Conventions": "CF-1.8"}, "metadata.edition", "metadata.centre"])
assert ds.attrs == {"edition": 1, "centre": "ecmf", "Conventions": "CF-1.8"}

# _earthkit can be switched off
ds = fl.to_xarray(add_earthkit_attrs=False)
assert set(ds["2t"].attrs) == {"long_name", "units", "level_type"}

# profile="grib"
ds = fl.to_xarray(profile="grib")
assert ds["2t"].attrs["typeOfLevel"] == "surface"
assert "level_type" not in ds["2t"].attrs

# a key that varies: without extra_dims the fields collide
fl = ekd.from_source("sample", "tuv_pl.grib").to_fieldlist()
both = ekd.from_source("multi", fl, fl.set({"metadata.expver": "0002"})).to_fieldlist()
assert len(both) == 36
try:
    both.to_xarray()
    raise AssertionError("to_xarray() should fail")
except ValueError as e:
    assert "full hypercube" in str(e)

ds = both.to_xarray(extra_dims=["metadata.expver"])
assert ds["t"].dims == ("expver", "level", "latitude", "longitude")
assert list(ds["expver"].values) == ["0001", "0002"]
