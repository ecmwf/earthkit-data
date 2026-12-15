import xarray as xr

import earthkit.data as ekd

fl = ekd.from_source("sample", "pl.grib").to_fieldlist()

# The data are float64 by default (cfgrib: float32). Use dtype to change this,
# for example to halve the memory. cfgrib: backend_kwargs={"values_dtype": ...}
ds = fl.to_xarray()
print(ds["t"].dtype)

ds = fl.to_xarray(dtype="float32")
print(ds["t"].dtype)

# Like in cfgrib the data are loaded lazily, when you use them. Use
# lazy_load=False to read all the data into memory straight away.
ds = fl.to_xarray()
ds = fl.to_xarray(lazy_load=False)

# With dask installed you can get dask arrays with chunks, as in
# xr.open_dataset(path, engine="cfgrib", chunks=...)
ds = fl.to_xarray(chunks={"level": 1})
print(ds["t"].chunks)

ds = xr.open_dataset(fl, engine="earthkit", chunks={"level": 1})
print(ds["t"].chunks)

# checks
# dtype
ds64 = fl.to_xarray()
ds32 = fl.to_xarray(dtype="float32")
assert ds64["t"].dtype == "float64"
assert ds32["t"].dtype == "float32"
assert float(abs(ds32["t"] - ds64["t"]).max()) < 1e-3

# lazy_load: the default dataset reads the data when they are needed, the
# other one holds them in memory (the check looks at xarray internals)
lazy = fl.to_xarray()
eager = fl.to_xarray(lazy_load=False)
assert "TensorBackendArray" in repr(lazy["t"].variable._data)
assert "TensorBackendArray" not in repr(eager["t"].variable._data)
assert lazy["t"].equals(eager["t"])
assert lazy["t"].chunks is None
assert eager["t"].chunks is None

# chunks give dask arrays with the same values
ds = fl.to_xarray(chunks={"level": 1})
assert ds["t"].chunks == ((4,), (2,), (1, 1), (19,), (36,))
assert ds["t"].dtype == "float64"
assert ds["t"].equals(ds64["t"])

ds = xr.open_dataset(fl, engine="earthkit", chunks={"level": 1})
assert ds["t"].chunks == ((4,), (2,), (1, 1), (19,), (36,))
assert ds["t"].equals(ds64["t"])
