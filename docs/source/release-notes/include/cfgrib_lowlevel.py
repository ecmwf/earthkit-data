import earthkit.data as ekd

fl = ekd.from_source("sample", "tuv_pl.grib").to_fieldlist()

# cfgrib: for offset, msg in FileStream(path).items(): msg["shortName"], ...
# The fields of a fieldlist are accessed with get()
for field in fl[:3]:
    print(field.get("parameter.variable"), field.get("vertical.level"))

# Any ecCodes key can be used with the prefix "metadata."
field = fl[1]
print(field.get("metadata.shortName"), field.get("metadata.typeOfLevel"))
print(field.get(["metadata.paramId", "metadata.level"]))
print(field.get("metadata.offset"))  # position of the message in the file
print(field.get("metadata.noSuchKey", default="not found"))

# Unique values, selection, sorting and a summary of the fields
print(fl.unique("parameter.variable"))
t_fields = fl.sel({"parameter.variable": "t", "vertical.level": [500, 850]})
print(t_fields.get(["parameter.variable", "vertical.level"]))
by_level = fl.order_by(["vertical.level", "parameter.variable"])
print(by_level.get("vertical.level")[:4])
print(fl.ls(n=3))

# cfgrib.open_file(path).dimensions: the sizes of the dataset
print(dict(fl.to_xarray().sizes))

# checks
assert len(fl) == 18
assert [f.get("parameter.variable") for f in fl[:3]] == ["t", "u", "v"]
assert [f.get("vertical.level") for f in fl[:3]] == [1000, 1000, 1000]

# ecCodes keys
assert field.get("metadata.shortName") == "u"
assert field.get("metadata.typeOfLevel") == "isobaricInhPa"
assert field.get(["metadata.paramId", "metadata.level"]) == [131, 1000]
assert field.get("metadata.level:int") == 1000
assert field.get("metadata.offset") == 240
assert field.get("metadata.noSuchKey", default="not found") == "not found"
assert field.get("metadata.noSuchKey") is None

# unique, sel, order_by, ls
assert fl.unique("parameter.variable") == {"parameter.variable": ("t", "u", "v")}
assert fl.unique("vertical.level") == {"vertical.level": (1000, 850, 700, 500, 400, 300)}
assert len(t_fields) == 2
assert sorted(t_fields.get("vertical.level")) == [500, 850]
assert by_level.get(["vertical.level", "parameter.variable"])[:4] == [[300, "t"], [300, "u"], [300, "v"], [400, "t"]]

df = fl.ls(n=3)
assert len(df) == 3
assert list(df["parameter.variable"]) == ["t", "u", "v"]
assert "vertical.level" in df.columns

# the dataset
assert dict(fl.to_xarray().sizes) == {"level": 6, "latitude": 7, "longitude": 12}
