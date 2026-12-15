import earthkit.data as ekd

fl = ekd.from_source("sample", "test.grib").to_fieldlist()

# by default the variables are named after the ecCodes shortName
ds = fl.to_xarray()
# "2t" is not a valid Python name, so use ds["2t"] instead of ds.2t
t2 = ds["2t"]

# to get the names cfgrib uses (the ecCodes cfVarName, i.e. "t2m" for "2t") set variable_key
ds_cf = fl.to_xarray(variable_key="metadata.cfVarName")
t2m = ds_cf["t2m"]

# checks
assert set(ds.data_vars) == {"2t", "msl"}
assert set(ds_cf.data_vars) == {"t2m", "msl"}
assert (t2.values == t2m.values).all()
