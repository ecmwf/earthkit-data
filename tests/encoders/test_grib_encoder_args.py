#!/usr/bin/env python3

# (C) Copyright 2026 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import inspect
import subprocess
import sys
from types import MappingProxyType

import numpy as np
import pytest

from earthkit.data import create_encoder, from_source
from earthkit.data.encoders.grib.encoder import GribEncoder
from earthkit.data.utils.testing import earthkit_examples_file


def test_grib_encoder_encode_signature():
    """The positional parameter order of encode() must match the pre-1.4 signature
    with mars_metadata keyword-only after target.
    """
    params = inspect.signature(GribEncoder.encode).parameters
    assert list(params) == [
        "self",
        "data",
        "values",
        "check_nans",
        "metadata",
        "template",
        "missing_value",
        "target",
        "mars_metadata",
        "kwargs",
    ]
    assert params["check_nans"].default is True
    assert params["missing_value"].default == 9999
    assert params["target"].kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
    assert params["mars_metadata"].kind is inspect.Parameter.KEYWORD_ONLY
    assert params["mars_metadata"].default is None
    assert params["kwargs"].kind is inspect.Parameter.VAR_KEYWORD


def test_grib_encoder_encode_positional_template():
    """An old-style call with the template in the 5th position must work like the
    keyword call.
    """
    fl = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()
    f = fl[0]
    values = f.values + 1.0
    md = {"date": 20010101}

    encoder = create_encoder("grib")
    r_kw = encoder.encode(data=None, values=values, check_nans=True, metadata=md, template=f)
    # old signature: data, values, check_nans, metadata, template
    r_pos = encoder.encode(None, values, True, md, f)

    assert r_pos.to_bytes() == r_kw.to_bytes()

    f_r = r_pos.to_field()
    assert f_r.get("metadata.date") == 20010101
    assert f_r.get("parameter.variable") == f.get("parameter.variable")
    np.testing.assert_allclose(values, f_r.values, rtol=1e-4, atol=1e-4)


def test_grib_encoder_encode_positional_missing_value():
    """An old-style call with missing_value in the 6th position must be used as
    the missing value, not as a template.
    """
    values = np.zeros((8, 10))
    values[0, 0] = np.nan
    values[3, 7] = np.nan
    md = {"date": 20240101, "param": "2t"}

    encoder = create_encoder("grib")
    # old signature: ..., metadata, template, missing_value
    r = encoder.encode(None, values, True, md, None, -999)

    assert r.get("metadata.missingValue") == -999
    f_r = r.to_field()
    # the two NaN entries are marked missing (decode back as NaN), not filled with 9999
    assert np.isnan(f_r.values).sum() == 2


class _StubTarget:
    _name = "file"


def test_grib_encoder_encode_positional_full_old_call():
    """A full old-style 7 positional call (with target in the 7th position) must
    behave like the equivalent keyword call.
    """
    fl = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()
    f = fl[0]
    values = f.values + 1.0
    md = {"date": 20010101}

    encoder = create_encoder("grib")
    r_kw = encoder.encode(data=None, values=values, check_nans=True, metadata=md, template=f, target=None)
    # float missing_value: stays crash-safe even if the positional slots shifted again
    r_pos = encoder.encode(None, values, True, md, f, 1234.5, _StubTarget())

    assert r_pos.to_bytes() == r_kw.to_bytes()


def test_grib_encoder_encode_positional_target_forwarded(monkeypatch):
    """A target passed as the 7th positional argument (old-style call) must be forwarded
    to the encoding internals. With the shifted signature the target landed in
    ``missing_value`` and the internals received ``target=None``, which this test detects.
    """
    fl = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()
    f = fl[0]
    target = _StubTarget()

    encoder = create_encoder("grib")

    seen = []
    original = GribEncoder._encode_field

    def spy(self, field, *, target=None, **kwargs):
        seen.append(target)
        return original(self, field, target=target, **kwargs)

    monkeypatch.setattr(GribEncoder, "_encode_field", spy)

    # old signature: data, values, check_nans, metadata, template, missing_value, target
    # (float missing_value keeps the test crash-safe even if the positional slots shifted again)
    encoder.encode(f, None, True, None, None, 1234.5, target)
    assert seen == [target]

    seen.clear()
    encoder.encode(data=f, target=target)
    assert seen == [target]


def test_grib_encoder_encode_mars_metadata_positional():
    """mars_metadata is keyword-only: passing it by position must raise a TypeError."""
    fl = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()
    values = fl[0].values

    encoder = create_encoder("grib")
    with pytest.raises(TypeError):
        # 8 positional arguments: the 8th would be mars_metadata, which is keyword-only
        encoder.encode(None, values, True, None, None, 9999, None, {"class": "od"})


@pytest.mark.parametrize(
    "template",
    [-999.0, 9999.0, np.float64(-999.0), np.int64(5), [1, 2], {"a": 1}],
    ids=["float-neg", "float-mv", "np-float", "np-int", "list", "dict"],
)
def test_grib_encoder_encode_bogus_template_raises(template):
    """A template value that cannot describe a GRIB message must raise a clear
    TypeError instead of reaching ecCodes. Plain ints and bools (which would hit
    the raw-handle clone path and could crash the interpreter if the validation
    regressed) are exercised in test_grib_encoder_bogus_template_no_segfault.
    """
    values = np.zeros((8, 10))
    encoder = create_encoder("grib")

    with pytest.raises(TypeError, match="template"):
        encoder.encode(values=values, template=template)


def test_grib_encoder_ctor_bogus_template_raises():
    """The constructor preset goes through the same validation."""
    with pytest.raises(TypeError, match="template"):
        create_encoder("grib", template=-1.5)


@pytest.mark.parametrize("kind", ["field", "handle", "int", "str", "list"])
def test_grib_encoder_bogus_mars_metadata_raises(kind):
    """mars_metadata must be a mapping and never a Field or a GRIB handle."""
    fl = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()
    f = fl[0]
    values = f.values

    arg = {
        "field": f,
        "handle": f._get_grib().handle,
        "int": 42,
        "str": "abc",
        "list": [1, 2, 3],
    }[kind]

    encoder = create_encoder("grib")
    with pytest.raises(TypeError, match="mars_metadata"):
        encoder.encode(values=values, mars_metadata=arg)


@pytest.mark.parametrize("kind", ["field", "handle", "int", "list", "str"])
def test_grib_encoder_bogus_mars_metadata_preset_raises(kind):
    """The constructor preset mars_metadata is validated the same way as the encode()
    argument: a Field, a GRIB handle or any non-mapping must raise a clear TypeError.
    """
    fl = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()
    f = fl[0]

    arg = {
        "field": f,
        "handle": f._get_grib().handle,
        "int": 42,
        "list": [1, 2, 3],
        "str": "abc",
    }[kind]

    with pytest.raises(TypeError, match="mars_metadata"):
        create_encoder("grib", mars_metadata=arg)


def test_grib_encoder_mars_metadata_preset_non_dict_mapping():
    """A mapping (not a dict) preset mars_metadata must work and merge with the
    per-call value.
    """
    shape = (181, 360)
    data = np.random.random(shape)

    preset = MappingProxyType({
        "origin": "ecmf",
        "type": "fc",
        "class": "od",
        "stream": "oper",
        "expver": "0001",
        "date": 20010101,
        "time": 0,
        "step": 6,
        "param": 167,
        "levtype": "sfc",
        "packing": "ccsds",
        "grid": "1/1",
    })

    encoder = create_encoder("grib", mars_metadata=preset)

    # no per-call mars_metadata: the mapping preset is used
    f_r = encoder.encode(values=data).to_field()
    assert f_r.get("metadata.date") == 20010101
    assert f_r.get("metadata.shortName") == "2t"

    # per-call mars_metadata is merged on top of the preset
    f_r = encoder.encode(values=data, mars_metadata={"step": 12}).to_field()
    assert f_r.get("metadata.mars.step") == 12
    assert f_r.get("metadata.date") == 20010101


# The script below reproduces the inputs which, before the argument validation was
# added, reached ecCodes' grib_clone with an invalid raw handle id (-999) and segfaulted
# the interpreter. Plain ints and bools must therefore never be fed to the real ecCodes
# library in-process: they are run here, in a subprocess, so that a validation
# regression fails one test instead of killing the whole pytest run.
_SUBPROCESS_SCRIPT = """
import numpy as np
from earthkit.data import create_encoder

encoder = create_encoder("grib")

values = np.zeros((8, 10))
values[0, 0] = np.nan
md = {"date": 20240101, "param": "2t"}

# old-style call: data, values, check_nans, metadata, template, missing_value
r = encoder.encode(None, values, True, md, None, -999)
assert r.get("metadata.missingValue") == -999, "missing_value not honoured"

# bogus int/bool templates must raise TypeError, never reach grib_clone
for bad in (-999, 0, -1, True, False):
    try:
        encoder.encode(values=values, template=bad)
    except TypeError as e:
        assert "template" in str(e)
    else:
        raise AssertionError(f"TypeError expected for template={bad!r}")

# the constructor preset goes through the same validation
try:
    create_encoder("grib", template=-999)
except TypeError as e:
    assert "template" in str(e)
else:
    raise AssertionError("TypeError expected for constructor template=-999")

print("GRIB-ENCODE-ARGS-SUBPROCESS-OK")
"""


def test_grib_encoder_bogus_template_no_segfault():
    """Run the historically crashing calls in a subprocess: a clean exit code 0
    proves the interpreter was not crashed.
    """
    proc = subprocess.run(
        [sys.executable, "-c", _SUBPROCESS_SCRIPT],
        capture_output=True,
        text=True,
        timeout=300,
    )
    # a negative return code means the process was killed by a signal (e.g. SIGSEGV)
    assert proc.returncode == 0, f"subprocess failed (rc={proc.returncode}):\n{proc.stdout}\n{proc.stderr}"
    assert "GRIB-ENCODE-ARGS-SUBPROCESS-OK" in proc.stdout
