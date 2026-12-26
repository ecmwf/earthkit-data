# (C) Copyright 2023 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import logging

LOG = logging.getLogger(__name__)


# class TemplateHandleMaker:
#     """Create a new GribCodesHandle from a template."""

#     def __init__(self, template=None):
#         self.template = self.handle_from_template(template, clone=False)
#         self._bbox = {}

#     def make(self, values_shape=None, template=None, field_metadata=None):
#         """Create a new GribCodesHandle from a template, field or metadata.

#         May modify existing metadata

#         Parameters
#         ----------
#         values_shape: tuple, optional
#             The shape of the values to encode
#         metadata: dict, optional
#             Metadata to encode
#         template: GribCoder, optional
#             A template to use for encoding
#         field_metadata: dict, optional
#             Metadata to be set on the field before encoding.
#         """
#         if template is None:
#             template = self.template

#         handle = self.handle_from_template(
#             template, values_shape=values_shape, field_metadata=field_metadata, clone=True
#         )


#         # if handle is None:
#         #     if values_shape is None:
#         #         raise ValueError("No values to encode")
#         #     if field_metadata:
#         #         raise ValueError("Cannot provide field_metadata without a template or handle")
#         #     handle = self.handle_from_metadata(values_shape, metadata, _COMPULSORY)

#         return handle


def handle_from_template(
    template, values_shape=None, field_metadata=None, clone=True, check_nans=True, missing_value=None
):
    """Create a new GribCodesHandle from a template, field or metadata.

    May modify existing metadata

    Parameters
    ----------
    values_shape: tuple, optional
        The shape of the values to encode
    metadata: dict, optional
        Metadata to encode
    template: GribCoder, optional
        A template to use for encoding. Can be a Field, a GribCodesHandle, a GRIB message
        as bytes, an ecCodes GRIB sample name as string, a raw ecCodes handle as a positive
        integer, or None. Any other value raises a :exc:`TypeError`.
    field_metadata: dict, optional
        Metadata to be set on the field before encoding.
    check_nans: bool
        When the ``template`` is a Field carrying its own values (and ``values_shape``
        is None), check these values for NaNs and encode them as GRIB missing values
        (see :meth:`GribCodesHandle.set_values`). Ignored for the other template types.
    missing_value: float, optional
        The value marking the NaNs when ``check_nans`` is True. None (the default)
        uses the largest float32 value.

    Raises
    ------
    TypeError
        If ``template`` is of an unsupported type. Checked before the value reaches
        ecCodes, because cloning an invalid raw handle (e.g. a negative integer) can
        crash the interpreter.
    """
    handle = None
    if template is not None:
        from earthkit.data.core.field import Field

        def _result(handle):
            if field_metadata:
                from earthkit.data.field.grib.create import create_grib_field

                field = create_grib_field(handle)
                field = field.set(**field_metadata)
                # it clones the handle internally, so we don't need to clone it again here
                return handle_from_field(field, check_nans=check_nans, missing_value=missing_value)
            return handle.clone() if clone else handle

        if isinstance(template, Field):
            if field_metadata:
                template = template.set(**field_metadata)
            return handle_from_field(
                template,
                values_shape=values_shape,
                check_nans=check_nans,
                missing_value=missing_value,
            )
        # GribMetadata or GribHandle
        elif hasattr(template, "handle"):
            handle = template.handle
            if handle is not None:
                return _result(handle)
        else:
            from earthkit.data.readers.grib.handle import GribCodesHandle

            if isinstance(template, GribCodesHandle):
                return _result(template)

            # message buffer as bytes
            elif isinstance(template, bytes):
                handle = GribCodesHandle.from_message(template)
                if handle is not None:
                    return _result(handle)
            # GRIB sample as string
            elif isinstance(template, str):
                handle = GribCodesHandle.from_sample(template)
                if handle is not None:
                    return _result(handle)
            # raw ecCodes handle. The value must be checked before it reaches ecCodes:
            # cloning an invalid raw handle id can crash the interpreter.
            elif isinstance(template, int) and not isinstance(template, bool):
                if template <= 0:
                    raise TypeError(
                        f"Invalid GRIB template: {template!r} is not a valid raw ecCodes handle. A raw"
                        " ecCodes handle must be a positive integer. If a number such as a missing value"
                        " was intended, note that the 'template' argument of GribEncoder.encode() expects"
                        " a GRIB template."
                    )
                try:
                    handle = GribCodesHandle._from_raw_handle(template)
                    if handle is not None:
                        return _result(handle)
                except Exception:
                    pass
            else:
                raise TypeError(
                    f"Invalid GRIB template of type {type(template).__name__} ({template!r:.80}). The"
                    " 'template' argument can be a Field, a GribCodesHandle, a GRIB message as bytes,"
                    " an ecCodes GRIB sample name (str), a raw ecCodes handle as a positive integer"
                    " (int), or None."
                )

    return None


def handle_from_field(field, values_shape=None, check_nans=True, missing_value=None):
    """Create a new GribCodesHandle from a Field.

    The field's handle is cloned and, unless ``values_shape`` is given (the
    caller provides its own values later), the field's own values are written
    back into the clone.

    Parameters
    ----------
    field: Field
        The field to encode.
    values_shape: tuple, optional
        The shape of the values which will be written into the handle later.
        When provided, the field's own values are not written.
    check_nans: bool
        Check the field's values for NaNs and encode them as GRIB missing
        values (see :meth:`GribCodesHandle.set_values`).
    missing_value: float, optional
        The value marking the NaNs when ``check_nans`` is True. None (the
        default) uses the largest float32 value.
    """
    r = {}
    field = field.sync()
    field._get_grib_context(r)
    handle = r.pop("handle", None)

    if handle is not None:
        handle = handle.clone()
        if values_shape is None:
            if "values" in r:
                # the field's own values go back into the field's own message
                handle.set_values(
                    r["values"],
                    check_nans=check_nans,
                    missing_value=missing_value,
                    check_size=True,
                )

    return handle
