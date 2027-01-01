# (C) Copyright 2022 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import logging
import math
import threading
from abc import ABCMeta, abstractmethod

import eccodes
import numpy as np

from earthkit.data.utils.message import CodesHandle, CodesReader

LOG = logging.getLogger(__name__)


def check_missing_value(missing_value):
    """Return ``missing_value`` as a float, or None, raising on anything not finite.

    ``None`` is a placeholder meaning "use the default" and is passed through.
    NaN, +/-inf and non-numeric values raise ``ValueError``: they cannot work
    as the equality marker GRIB uses to detect missing values (NaN never
    equals anything, infinite values cannot be stored in a GRIB key).

    Public because the ``mars_metadata`` route of the GRIB encoder
    (:func:`earthkit.data.encoders.grib.mars.handle_from_mars`) validates the
    marker it was given with the same rule, whether or not the values hold a
    non-finite number.
    """
    if missing_value is None:
        return None
    try:
        scalar = float(missing_value)
    except (TypeError, ValueError):
        raise ValueError(f"`missing_value` must be a finite number or None, got {missing_value!r}") from None
    if not math.isfinite(scalar):
        raise ValueError(f"`missing_value` must be a finite number or None, got {missing_value!r}")
    return scalar


def marker_is_exact(marker, dtype):
    """Whether ``dtype`` holds ``marker`` exactly.

    ``marker`` is a float64 value; casting it to a narrower float type rounds it,
    or overflows it to inf, and casting it to an integer type is impossible when
    it is outside the range of that type or is not a whole number. Anything which
    cannot be cast holds the marker inexactly, so it answers ``False``: a dtype
    which cannot hold the marker is, for a float dtype, a dtype in which no value
    can equal it. This does not hold for integer dtypes: a marker outside their
    range can still equal a value after conversion to a double (the maximum of
    int64 becomes ``float(2**63)``), which is why `_marker_collides` does not use
    this function for them.

    The round trip is compared in float64 on purpose: comparing a numpy scalar of
    a narrow dtype with a Python float would round the Python float the same way
    (NEP 50) and report equality even when the value was rounded (9999 becomes
    float16 10000, which then "equals" 9999).
    """
    try:
        with np.errstate(over="ignore", invalid="ignore"):
            casted = np.array(marker, dtype=dtype)
        return float(casted) == float(marker)
    except (OverflowError, ValueError, TypeError):
        # e.g. the encoder's default marker 9999.0 and an int8 array: out of range
        # for that dtype, which therefore cannot hold it exactly.
        return False


def _marker_collides(values, marker):
    """Whether any value of the array ``values`` equals the double ``marker``.

    ``values`` is neither copied nor modified. The comparison is always made in
    float64, because that is the domain in which ecCodes rebuilds the bitmap: it
    receives the values as doubles and compares them with the double set as
    "missingValue". Which leaves two cases, pinned by tests in
    tests/grib/test_grib_set_values.py:

    - integer and bool dtype: no shortcut, the array is compared with the marker
      as a double. The representability of the marker in the dtype is not the
      question here: the maximum of int64 converts to the double float(2**63),
      which is a marker that dtype cannot hold, and ecCodes marks every one of
      those valid values missing. numpy promotes the integer array to float64
      inside the comparison, buffering the cast, so this scans without making a
      second array of the values;
    - float dtype: a value which is not the marker cannot become the marker by
      converting to a double, so when the dtype cannot hold the marker exactly
      (`marker_is_exact`, the same rule which decides the dtype the marker is
      written into) none of the values can equal it and the scan is skipped. When
      the dtype does hold it, comparing with the Python float is exact in that
      dtype (NEP 50).

    Neither comparison can raise: the marker is a finite float (that is what
    `check_missing_value` guarantees) and numpy compares an array of any integer,
    bool or float dtype with such a float in float64, without a cast into the dtype
    of the array (which is what `marker_is_exact` does, and which can overflow).
    """
    if values.size == 0:
        return False
    if values.dtype.kind in "iub":  # signed integer, unsigned integer, bool
        return bool(np.any(values == np.float64(marker)))
    if not marker_is_exact(marker, values.dtype):
        return False
    return bool(np.any(values == marker))


def _reverse_alternate_rows(values, shape):
    """Return a copy of the 1D array ``values`` with every second row reversed.

    Doing it twice gives back the original, so it is used for reading and for writing. ``values`` is
    returned as it is when ``shape`` is None or doesn't fit.
    """
    if shape is None or values.size != math.prod(shape):
        return values
    rows = values.reshape(shape).copy()
    rows[1::2] = rows[1::2, ::-1]
    return rows.ravel()


class GribCodesFloatArrayAccessor:
    HAS_FLOAT_SUPPORT = None
    KEY = None

    def __init__(self):
        if GribCodesFloatArrayAccessor.HAS_FLOAT_SUPPORT is None:
            GribCodesFloatArrayAccessor.HAS_FLOAT_SUPPORT = hasattr(eccodes, "codes_get_float_array")

    def get(self, handle, dtype=None):
        v = eccodes.codes_get_array(handle, self.KEY)
        if dtype is not None:
            return v.astype(dtype)
        else:
            return v


class GribCodesValueAccessor(GribCodesFloatArrayAccessor):
    KEY = "values"

    def __init__(self):
        super().__init__()

    def get(self, handle, dtype=None):
        if dtype is np.float32 and self.HAS_FLOAT_SUPPORT:
            return eccodes.codes_get_array(handle, self.KEY, ktype=dtype)
        else:
            return super().get(handle, dtype=dtype)


class GribCodesLatitudeAccessor(GribCodesFloatArrayAccessor):
    KEY = "latitudes"

    def __init__(self):
        super().__init__()


class GribCodesLongitudeAccessor(GribCodesFloatArrayAccessor):
    KEY = "longitudes"

    def __init__(self):
        super().__init__()


VALUE_ACCESSOR = GribCodesValueAccessor()
LATITUDE_ACCESSOR = GribCodesLatitudeAccessor()
LONGITUDE_ACCESSOR = GribCodesLongitudeAccessor()


class GribCodesHandle(CodesHandle):
    PRODUCT_ID = eccodes.CODES_PRODUCT_GRIB

    def get(self, name, ktype=None, **kwargs):
        if name == "values":
            return self.get_values()
        elif name == "md5GridSection":
            return self.get_md5GridSection()
        elif name == "gridSpec":
            # Temporary measure because from ecCodes 2.41.0, when we ask for the gridSpec
            # ecCodes raises a gribapi.errors.FunctionNotImplementedError exception, which is
            # not caught by the  high level eccodes API even if a default value is provided.
            if "default" in kwargs:
                try:
                    return super().get(name, ktype, **kwargs)
                except Exception as e:
                    e_str = str(type(e))
                    if any(
                        err in e_str
                        for err in [
                            "FunctionNotImplementedError",
                            "GeocalculusError",
                            "BufferTooSmallError",
                            "MissingKeyError",
                            "GridUnknownError",
                        ]
                    ):
                        return kwargs.get("default", None)

        return super().get(name, ktype, **kwargs)

    def _get(self, name, ktype=None):
        return self._reverse_rows_of(name, super()._get(name, ktype=ktype))

    def get_array(self, name):
        return self._reverse_rows_of(name, super().get_array(name))

    def set_array(self, name, value):
        return super().set_array(name, self._reverse_rows_of(name, value))

    def _reverse_rows_of(self, name, value):
        """Return ``value``, with every second row reversed if ``name`` is "values" and the rows alternate.

        "bitmap" and "codedValues" belong together and stay as they are in the message.
        """
        if name.partition(":")[0] == "values" and np.ndim(value) > 0:
            return _reverse_alternate_rows(np.asarray(value).ravel(), self.alternating_rows_shape())
        return value

    def get_md5GridSection(self):
        # Special case because:
        #
        # 1) eccodes is returning size > 1 for 'md5GridSection'
        # (size = 16 : it is the number of bytes of the value)
        # This is already fixed in eccodes 2.27.1
        #
        # 2) sometimes (see below), the value for "shapeOfTheEarth" is inconsistent.
        # This impacts the (computed on-the-fly) value of "md5GridSection".
        # ----------------
        # Example of data with inconsistent values:
        # S2S data, origin='ecmf', param='tp', step='24', number='0', date=['20201203','20200702']
        # the 'md5GridSection' are different
        # This is because one has "shapeOfTheEarth" set to 0, the other to 6.
        # This is only impacting the metadata.
        # Since this has no impact on the data itself,
        # this is unlikely to be fixed. Therefore this hacky patch.
        #
        # Obviously, the patch causes an inconsistency between the value of md5GridSection
        # read by this code, and the value read by another code without this patch.

        save = eccodes.codes_get_long(self._handle, "shapeOfTheEarth")
        eccodes.codes_set_long(self._handle, "shapeOfTheEarth", 255)
        result = eccodes.codes_get_string(self._handle, "md5GridSection")
        eccodes.codes_set_long(self._handle, "shapeOfTheEarth", save)
        return result

    def as_namespace(self, namespace, param="shortName", prefix=""):
        r = {}
        ignore = {
            "distinctLatitudes",
            "distinctLongitudes",
            "distinctLatitudes",
            "latLonValues",
            "latitudes",
            "longitudes",
            "values",
            "bitmap",
        }
        if prefix is None:
            prefix = ""

        for key in self.keys(namespace=namespace):
            if key not in ignore:
                r[prefix + key] = self.get(param if key == "param" else key)
        return r

    # TODO: once missing value handling is implemented in the base class this method
    # can be removed
    def get_values(self, dtype=None):
        eccodes.codes_set(self._handle, "missingValue", CodesHandle.MISSING_VALUE)
        vals = VALUE_ACCESSOR.get(self._handle, dtype=dtype)

        # "missingValuesPresent" tells whether the message can contain missing values
        # (its exact meaning depends on the edition and the packing). It is read with
        # a raw codes_get(): a single call, much cheaper than self.get(), which also
        # converts the key to an array when it is multiply defined (as for complex
        # packing with missing value management, where it is [0, 1]).
        try:
            missing = eccodes.codes_get(self._handle, "missingValuesPresent")
        except Exception:
            missing = None  # ecCodes version without the key: use the checks below

        if missing is None:
            has_missing = self._has_missing_checks(vals)
        elif missing:
            has_missing = True
        else:
            # the key is wrongly 0 for GRIB1 dummy fields (all values missing, no
            # bitmap); there, and only there, numberOfMissing is undefined. When it
            # is defined its count is reliable, otherwise scan for the missing value
            try:
                has_missing = eccodes.codes_get(self._handle, "numberOfMissing") > 0
            except Exception:
                has_missing = vals.size > 0 and vals.max() >= CodesHandle.MISSING_VALUE

        if has_missing:
            # putmask is faster than boolean-index assignment when many values are missing
            np.putmask(vals, vals == CodesHandle.MISSING_VALUE, np.nan)
        return _reverse_alternate_rows(vals, self.alternating_rows_shape())

    def has_alternating_rows(self):
        """Return the flag of the message, whatever the grid is."""
        try:
            # a raw codes_get(): this is all that most messages need
            return bool(eccodes.codes_get(self._handle, "alternativeRowScanning"))
        except eccodes.KeyValueNotFoundError:
            return False  # GRIB1, or not a grid with rows

    def alternating_rows_shape(self):
        """Return the shape (nj, ni) of the grid if every second row is stored from its end to its start, else None.

        NOAA stores the National Blend of Models and NDFD like this. ecCodes returns "values" as they
        are stored, but in "latitudes" and "longitudes" every row goes the same way. Only the grids
        where codes_grib_get_data() takes the flag into account as well are considered.
        """
        if not self.has_alternating_rows():
            return None
        if self.get("scanningMode") & 0b11110000 == 0b01010000 and self.get("gridType", default=None) in (
            "lambert",
            "mercator",
            "polar_stereographic",
        ):
            shape = self.get("Nj"), self.get("Ni")
            return shape if min(shape) > 1 else None
        return None

    def change_row_order(self, shape):
        """Store the values as a grid with this `alternating_rows_shape` needs them. The keys stay as they are."""
        missing_value = eccodes.codes_get(self._handle, "missingValue", ktype=float)
        num_missing = eccodes.codes_get(self._handle, "numberOfMissing")
        marker = float(CodesHandle.MISSING_VALUE)
        while True:
            eccodes.codes_set(self._handle, "missingValue", marker)
            vals = eccodes.codes_get_values(self._handle)
            if np.count_nonzero(vals == marker) <= num_missing:
                break
            marker = float(np.nextafter(marker, 0.0))  # it is a valid value of this field, so take another one
        vals = _reverse_alternate_rows(vals, self.alternating_rows_shape())
        eccodes.codes_set_values(self._handle, _reverse_alternate_rows(vals, shape))
        eccodes.codes_set(self._handle, "missingValue", missing_value)

    def _has_missing_checks(self, vals):
        """Detection fallback for ecCodes versions without "missingValuesPresent"."""
        has_missing = None
        if self.get_string("packingType") in ("grid_simple", "grid_ccsds"):
            # these packings can only mark missing values with a bitmap, and
            # ecCodes counts them cheaply. The count is not available for
            # GRIB1 dummy fields (all values missing), which use the check below.
            n_missing = self.get("numberOfMissing", ktype=int, default=None)
            if n_missing is not None:
                has_missing = n_missing > 0
        if has_missing is None:
            # missing values can be present without a bitmap (e.g. complex
            # packing); the max check avoids a full comparison when there are none
            has_missing = vals.size > 0 and (self.get_long("bitmapPresent") or vals.max() >= CodesHandle.MISSING_VALUE)
        return has_missing

    def get_latitudes(self, dtype=None):
        return LATITUDE_ACCESSOR.get(self._handle, dtype=dtype)

    def get_longitudes(self, dtype=None):
        return LONGITUDE_ACCESSOR.get(self._handle, dtype=dtype)

    # def get_data_points(self):
    #     return eccodes.codes_grib_get_data(self._handle)

    def set(self, name, value):
        return super().set(name, self._reverse_rows_of(name, value))

    def set_values(self, values, check_nans=False, missing_value=None, check_size=False):
        """Set the values in the handle.

        ``values`` are in the order of the latitudes and longitudes, like those of `get_values`.

        When ``check_nans`` is True, NaNs are encoded as GRIB missing values
        with a bitmap. Otherwise they are passed to ecCodes as they are, which
        either fails or stores a valid number (typically the minimum of the
        field) in their place. The default is False so that this low-level
        method stays a pure pass-through for callers which do their own
        checking; the higher level paths (``Field.message()``, the GRIB
        encoder and its templates) pass True explicitly.

        ``missing_value`` is the value which marks the missing points in the
        encoded message. It is only used when ``check_nans`` is True and must
        be a finite number or None (the default float32 max); NaN, +/-inf and
        non-numeric values raise ``ValueError``.

        The marker actually written is the first of ``missing_value`` and
        float32 max which does not equal any valid (non-NaN) value; a warning
        is logged when ``missing_value`` had to be replaced. If even float32
        max is a valid value, that point becomes missing, which is the
        convention of the reader (see `get_values`); a warning is logged then
        too. Valid values are never otherwise touched: in particular, a valid
        9999 is not lost when the message already has a bitmap, because the
        bitmap is rebuilt by comparing every value to the marker. The equality
        is the exact one: a marker which the dtype of ``values`` cannot hold
        exactly (9999 in a float16 array) equals none of its values, and the
        array the NaN are replaced in is then built as float64, so that the
        marker reaches ecCodes unrounded.

        ``values`` is never modified: NaNs are replaced in a copy. When all
        the values are finite no array is copied and the only scan done is
        the one checking finiteness.

        With ``check_nans=True`` the following raise ``ValueError``, before
        the handle is modified: +/-inf in the values (GRIB cannot store them)
        and any NaN in a spectral (spherical harmonics) message (its data
        section has no bitmap).

        ``check_size``, which works with either value of ``check_nans``,
        raises ``ValueError`` when the number of elements of ``values`` does
        not match the number of datapoints of the message. It is opt-in
        because a message may legitimately be resized by the values written
        into it: the encoder lets ``values`` define the grid of a sample
        template, so it must not pass ``check_size``. Callers which write the
        values of an existing field back into that field's own message pass
        True.
        """
        try:
            assert self.path is None, "Only cloned handles can have values changed"
            if check_size:
                self._check_number_of_values(np.asarray(values))
            if check_nans:
                values, marker, has_nan = self._values_with_missing_values(values, missing_value)
                # "missingValue" is a transient ecCodes key: it is never stored
                # in the message, but when values are written into a message
                # which has (or gets) a bitmap, ecCodes rebuilds the bitmap by
                # comparing every value to it. It is only set when the message
                # has or gets a bitmap, so that all other handles are left
                # exactly as they were found.
                if marker is not None:
                    eccodes.codes_set(self._handle, "missingValue", marker)
                if has_nan:
                    eccodes.codes_set(self._handle, "bitmapPresent", 1)
            else:
                values = np.asarray(values).flatten()
            eccodes.codes_set_values(self._handle, _reverse_alternate_rows(values, self.alternating_rows_shape()))
        except ValueError:
            # the errors raised by this method, which are meant to be seen by
            # the user as they are. EcCodes errors are not ValueError
            # subclasses and keep the logging below.
            raise
        except Exception as e:
            LOG.error("Error setting values")
            LOG.exception(e)
            raise

    def _values_with_missing_values(self, values, missing_value):
        """Prepare ``values`` for ecCodes, replacing NaN with a GRIB marker.

        Returns ``(values, marker, has_nan)``: the array to write (the
        caller's own when it can be written as it is, a copy when NaNs had to
        be replaced), the value to set as ``missingValue`` (None when the
        handle must keep the one it has) and whether NaNs were replaced.

        Raises
        ------
        ValueError
            For infinite values, NaN in a spectral message and a
            non-finite ``missing_value``. Everything which can fail is
            checked before any handle key is set.
        """
        # for a contiguous array `ravel` is a view: nothing is copied here
        flat = np.asarray(values).ravel()
        missing_value = check_missing_value(missing_value)

        finite = np.isfinite(flat)
        if not finite.all():
            bad = flat[~finite]
            if not np.isnan(bad).all():
                n_inf = int(np.count_nonzero(~np.isnan(bad)))
                raise ValueError(
                    f"Cannot write {n_inf} infinite value(s) into a GRIB message: GRIB cannot "
                    "store +/-inf. Replace them with finite values, or use check_nans=False."
                )
            if self._is_spectral():
                raise ValueError(
                    "Cannot write NaN values into a spectral (spherical harmonics) GRIB message: "
                    "its data section has no bitmap, so missing values cannot be represented. "
                    "Use a gridded template, or replace the NaNs, or use check_nans=False."
                )
            # flat is passed as the valid values: NaN never equals any marker,
            # so the comparison below ignores the missing positions without
            # materialising a copy of the valid ones
            marker = self._missing_value_marker(flat, missing_value)
            if marker_is_exact(marker, flat.dtype):
                # the dtype of the array holds the marker exactly: np.where keeps
                # it, so no extra memory is used
                replaced = np.where(finite, flat, marker)
            else:
                # ecCodes rebuilds the bitmap by comparing the values, converted to
                # double, with the double set as "missingValue". Under NEP 50
                # np.where() rounds a Python float marker to the dtype of the
                # array (9999 becomes float16 10000), which would leave the
                # replaced points unequal to that marker and turn them into valid
                # data. float64 is the dtype of the marker: build the replacement
                # in it, which is also what is passed to ecCodes.
                replaced = np.where(finite, flat, np.float64(marker))
            return replaced, marker, True

        if self._has_bitmap():
            # ecCodes rebuilds the bitmap when the values are written; the
            # handle's missing value must not equal any valid value, or that
            # value would be marked missing.
            return flat, self._missing_value_marker(flat, missing_value), False

        return flat, None, False

    def _check_number_of_values(self, values):
        """Check the number of elements of ``values`` against the message.

        Only called by `set_values` when ``check_size`` is True: a message may
        be resized by the values written into it (the encoder uses this to let
        ``values`` define the grid of a sample template).

        The size of the data section is the number of datapoints, which for a
        message with a bitmap is larger than the number of coded values.
        ``numberOfDataPoints`` is the key which matches the values array for
        every template (GRIB1/GRIB2, regular, reduced and spectral), as a run
        over all the GRIB files of the test data showed.
        """
        n = self.get("numberOfDataPoints", ktype=int, default=None)
        if n is not None and values.size != n:
            raise ValueError(f"Expected {n} values, but the array has {values.size}")

    def _missing_value_marker(self, valid, missing_value):
        """Return the value to mark missing points, free of collisions.

        ``valid`` holds the values which will be written as they are (NaNs
        included, which never compare equal to anything); the marker must not
        equal any of them, because ecCodes detects the missing points by
        comparing every value to the marker.

        The comparison is the exact one, in float64: ecCodes receives the values
        as double and compares them with the double written into "missingValue".
        An integer or bool array is therefore scanned in that domain, where its
        values may round to a marker the dtype itself cannot hold; for a float
        dtype a marker the dtype cannot hold exactly equals none of the values and
        needs no scan at all. See `_marker_collides`, which also states the rule
        that chooses the dtype of the array the marker is written into (with
        `_values_with_missing_values`).
        """
        if missing_value is not None and _marker_collides(valid, missing_value):
            LOG.warning(
                "The GRIB missing value %r equals a valid value: using float32 max instead.",
                missing_value,
            )
            missing_value = None
        if missing_value is not None:
            return float(missing_value)
        if _marker_collides(valid, CodesHandle.MISSING_VALUE):
            LOG.warning("float32 max equals a valid value: it will be encoded as missing and read back as NaN.")
        return CodesHandle.MISSING_VALUE

    def _is_spectral(self):
        # "isGridded" is 0 for spectral (spherical harmonics) messages and 1
        # for the spatial ones. A run over all the GRIB files of the test data
        # and the ecCodes samples showed no false positive.
        return self.get("isGridded", ktype=int, default=1) == 0

    def _has_bitmap(self):
        return self.get("bitmapPresent", ktype=int, default=0) == 1


class GribCodesReader(CodesReader):
    PRODUCT_ID = eccodes.CODES_PRODUCT_GRIB
    HANDLE_TYPE = GribCodesHandle


class GribHandle(metaclass=ABCMeta):
    @property
    @abstractmethod
    def handle(self):
        pass

    @abstractmethod
    def release(self):
        pass

    def __contains__(self, key):
        return self.handle.__contains__(key)

    def __getattr__(self, name):
        """Delegate attribute access to the underlying handle."""
        return getattr(self.handle, name)

    def deflate(self):
        """Shrink the memory used by the handle."""
        return DeflatedGribHandle.from_handle(self.handle)


class FileGribHandle(GribHandle):
    _handle = None

    def __init__(self, path, offset, length):
        self.path = path
        self.offset = offset
        self.length = length

    @property
    def handle(self):
        if self._handle is None:
            self._handle = self._create_handle()
        return self._handle

    def _create_handle(self):
        return GribCodesReader.from_cache(self.path).at_offset(self.offset)

    def release(self):
        self._handle = None

    @staticmethod
    def from_part(part, policy, manager=None):
        if policy == "cache":
            return ManagedGribHandle(part.path, part.offset, part.length, manager)
        elif policy == "temporary":
            return TemporaryGribHandle(part.path, part.offset, part.length)
        elif policy == "persistent":
            return FileGribHandle(part.path, part.offset, part.length)
        else:
            raise ValueError(f"Unknown policy {policy}")

    def __getstate__(self):
        # state = super().__getstate__()
        # print("FileGribHandle getstate")
        state = {}
        state["path"] = self.path
        state["offset"] = self.offset
        state["length"] = self.length
        # state["use_metadata_cache"] = self._use_metadata_cache
        return state

    def __setstate__(self, state):
        # print("FileGribHandle setstate")
        self.path = state["path"]
        self.offset = state["offset"]
        self.length = state["length"]
        # self._use_metadata_cache = state["use_metadata_cache"]
        # self._handle_manager = None


class ManagedGribHandle(FileGribHandle):
    """A GribHandle that is managed by a handle manager."""

    def __init__(self, path, offset, length, manager):
        super().__init__(path, offset, length)
        self.manager = manager
        assert manager is not None, "handle_manager must be provided for ManagedGribHandle"

    @property
    def handle(self):
        try:
            handle = self.manager.get(self, self._create_handle)
        except Exception as e:
            LOG.warning("Error occurred while getting handle:", e)
        if handle is None:
            raise RuntimeError(f"Could not get a handle for offset={self.offset} in {self.path}")
        return handle

    def release(self):
        self.manager.remove(self)

    def __getstate__(self):
        state = super().__getstate__()
        state["manager"] = self.manager
        return state

    def __setstate__(self, state):
        super().__setstate__(state)
        self.manager = state["manager"]

        # self.path = state["path"]
        # self._offset = state["offset"]
        # self._length = state["length"]
        # self._use_metadata_cache = state["use_metadata_cache"]
        # self._handle_manager = None


class TemporaryGribHandle(FileGribHandle):
    @property
    def handle(self):
        return self._create_handle()

    def release(self):
        pass

    # def __getstate__(self):
    #     # print("ManagedFileGribHandle Getstate")
    #     state = super().__getstate__()
    #     state["manager"] = self.manager
    #     return state

    # def __setstate__(self, state):
    #     super().__setstate__(state)
    #     self.manager = state["manager"]


# class TemporaryGribHandle(FileGribHandle):
#     @property
#     def handle(self):
#         return self._create_handle()


class MemoryGribHandle(GribHandle):
    def __init__(self, handle):
        self._handle = handle

    @classmethod
    def from_raw_handle(cls, handle):
        """Create a MemoryGribHandle from an existing handle."""
        return cls(GribCodesHandle(handle, None, None))

    @classmethod
    def from_message(cls, message):
        """Create a MemoryGribHandle from an existing handle."""
        return cls(GribCodesHandle.from_message(message))

    @property
    def handle(self):
        return self._handle

    def release(self):
        self._handle = None

    def __getstate__(self):
        return {"message": self._handle.get_buffer()}

    def __setstate__(self, state):
        self.__init__(GribCodesHandle.from_message(state["message"]))


class DeflatedGribHandle(MemoryGribHandle):
    """A GribHandle that has been shrunk to only contain the headers."""

    def __init__(self, handle, bits_per_value=None):
        super().__init__(handle)
        self.bits_per_value = bits_per_value

    @classmethod
    def from_handle(cls, handle, bits_per_value=None):
        handle_new = handle.clone(headers_only=True)
        key = "bitsPerValue"
        if bits_per_value is None:
            bits_per_value = handle.get(key, default=None)
        return cls(handle_new, bits_per_value=bits_per_value)

    def deflate(self):
        """Deflate the handle to only contain the headers."""
        # This method is a no-op for ShrunkGribHandle as it is already shrunk.
        return self


class GribHandleCache:
    def __init__(self, cache_size=None):
        self.cache_size = cache_size
        if cache_size is None or self.cache_size <= 0:
            raise ValueError('grib_handle_cache_size must be greater than 0 when grib_handle_policy="cache"')

        from lru import LRU

        self.cache = LRU(self.cache_size)
        self.lock = threading.Lock()
        self._handle_create_count = 0

    def get(self, handle, create):
        key = (handle.path, handle.offset)
        with self.lock:
            if key in self.cache:
                return self.cache[key]
            else:
                # print("Creating new handle for", key)
                # import traceback

                # traceback.print_stack()
                raw = create()
                self.cache[key] = raw
                self._handle_created()
                return raw

    def remove(self, handle):
        key = (handle.path, handle.offset)
        with self.lock:
            self.cache.pop(key, None)

    def _handle_created(self):
        self._handle_create_count += 1

    def __getstate__(self):
        # print("GribHandleCache getstate")
        state = {}
        state["cache_size"] = self.cache_size
        return state

    def __setstate__(self, state):
        # print("GribHandleCache setstate")
        cache_size = state["cache_size"]
        self.__init__(cache_size)

    def _diag(self):
        """Return diagnostic information about the cache."""
        from collections import defaultdict

        r = defaultdict(int)
        r["grib_handle_cache_size"] = self.cache_size
        if self.cache is not None:
            r["handle_cache_size"] = len(self.cache)

        r["handle_create_count"] = self._handle_create_count
        return r


# class GribHandleManager(metaclass=ABCMeta):
#     handle_create_count = 0

#     def __init__(self, **kwargs):
#         pass

#     @abstractmethod
#     def create_handle(self, part):
#         pass

#     @abstractmethod
#     def get_raw(self, field, create):
#         pass

#     @abstractmethod
#     def remove(self, field):
#         pass

#     @staticmethod
#     def create(name, **kwargs):
#         return MANAGERS[name](**kwargs)

#     def _handle_created(self):
#         self.handle_create_count += 1


# class CachedGribHandleManager(GribHandleManager):
#     name = "cache"

#     def __init__(self, cache_size=None):
#         self.cache_size = cache_size
#         if cache_size is None or self.cache_size <= 0:
#             raise ValueError('grib_handle_cache_size must be greater than 0 when grib_handle_policy="cache"')

#         from lru import LRU

#         self.cache = LRU(self.cache_size)
#         self.lock = threading.Lock()

#         self.handle_create_count = 0

#     def create_handle(self, part):
#         return ManagedGribHandle(component.path, component.offset, component.length, self)

#     def get_raw(self, handle, create):
#         key = (handle.path, handle.offset)
#         with self.lock:
#             if key in self.cache:
#                 return self.cache[key]
#             else:
#                 raw = create()
#                 self._handle_created()
#                 self.cache[key] = raw
#                 return raw

#     def remove_raw(self, handle):
#         key = (handle.path, handle.offset)
#         with self.lock:
#             self.cache.pop(key, None)

#     def _handle_created(self):ß
#         self.handle_create_count += 1


# class PersistentGribHandleManager(GribHandleManager):
#     name = "persistent"

#     def create_handle(self, part):
#         return FileGribHandle(component.path, component.offset, component.length)

#     def get_raw(self, handle, create):
#         pass

#     def remove_raw(self, handle):
#         pass


# class TemporaryGribHandleManager(GribHandleManager):
#     name = "temporary"

#     def create_handle(self, part):
#         return ManagedGribHandle(component.path, component.offset, component.length, self)

#     def get_raw(self, handle, create):
#         self._handle_created()
#         return create()

#     def remove_raw(self, handle):
#         pass


# MANAGERS = {
#     "cache": CachedGribHandleManager,
#     "persistent": PersistentGribHandleManager,
#     "temporary": TemporaryGribHandleManager,
# }


# class GribHandleManager:
#     # TODO: split into policies
#     def __init__(self, policy, cache_size):
#         self.policy = policy
#         self.max_cache_size = cache_size
#         self.cache = None
#         self.lock = threading.Lock()

#         if self.policy == "cache":
#             if self.max_cache_size > 0:
#                 from lru import LRU

#                 self.cache = LRU(self.max_cache_size)
#             else:
#                 raise ValueError(
#                     'grib_handle_cache_size must be greater than 0 when grib_handle_policy="cache"'
#                 )

#         self.handle_create_count = 0

#         # check consistency
#         if self.cache is not None:
#             self.policy == "cache"
#         else:
#             self.policy in ["persistent", "temporary"]

#     def handle(self, field, create):
#         if self.policy == "cache":
#             key = (field.path, field.offset)
#             with self.lock:
#                 if key in self.cache:
#                     return self.cache[key]
#                 else:
#                     handle = create()
#                     self._handle_created()
#                     self.cache[key] = handle
#                     return handle
#         elif self.policy == "persistent":
#             if field._handle is None:
#                 with self.lock:
#                     if field._handle is None:
#                         field._handle = create()
#                         self._handle_created()
#                     return field._handle
#             return field._handle
#         elif self.policy == "temporary":
#             self._handle_created()
#             return create()

#     def remove(self, field):
#         if self.policy == "cache":
#             key = (field.path, field.offset)
#             with self.lock:
#                 self.cache.pop(key, None)

#         elif self.policy == "persistent":
#             with self.lock:
#                 field._handle = None

#     def _handle_created(self):
#         self.handle_create_count += 1

#     def diag(self):
#         r = defaultdict(int)
#         r["grib_handle_policy"] = self.policy
#         r["grib_handle_cache_size"] = self.max_cache_size
#         if self.cache is not None:
#             r["handle_cache_size"] = len(self.cache)

#         r["handle_create_count"] = self.handle_create_count
#         return r

#     def __getstate__(self):
#         # print("GribHandleManager getstate")
#         state = {}
#         state["policy"] = self.policy
#         state["cache_size"] = self.max_cache_size
#         return state

#     def __setstate__(self, state):
#         # print("GribHandleManager setstate")
#         policy = state["policy"]
#         max_cache_size = state["cache_size"]
#         self.__init__(policy, max_cache_size)
