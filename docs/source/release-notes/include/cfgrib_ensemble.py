import earthkit.data as ekd

# control forecast and two perturbed members, two steps
fl = ekd.from_source("sample", "ens_cf_pf.grib").to_fieldlist()

# default: the ensemble dimension is called "member" and its labels are strings
ds = fl.to_xarray()

# to get cfgrib's "number" dimension with integer labels:
# take the member labels from the ecCodes "number" key and rename the dimension
ds_number = fl.to_xarray(
    dim_roles={"member": "metadata.number"},
    rename_dims={"member": "number"},
)

# checks
assert dict(ds.sizes) == {"member": 3, "step": 2, "latitude": 19, "longitude": 36}
assert ds["member"].dtype.kind == "U"
assert ds["member"].values.tolist() == ["0", "1", "2"]
assert ds["t"].sel(member="1").shape == (2, 19, 36)

assert dict(ds_number.sizes) == {"number": 3, "step": 2, "latitude": 19, "longitude": 36}
assert ds_number["number"].dtype == "int64"
assert ds_number["number"].values.tolist() == [0, 1, 2]
assert ds_number["t"].sel(number=1).shape == (2, 19, 36)
