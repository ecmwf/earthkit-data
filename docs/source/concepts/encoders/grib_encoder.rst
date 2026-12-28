.. _grib_encoder:

GRIB encoder
============

:py:class:`~earthkit.data.encoders.grib.encoder.GribEncoder` encodes data into GRIB messages.
It is selected automatically when writing to a file with a ``.grib``, ``.grb``,
``.grib1``, ``.grib2``, ``.grb1``, or ``.grb2`` extension, or explicitly by passing
``encoder="grib"`` to :func:`~earthkit.data.to_target`.


Constructing a GribEncoder
--------------------------

.. code-block:: python

    from earthkit.data import create_encoder

    # No preset — template and metadata supplied per encode() call
    enc = create_encoder("grib")

    # Preset template and metadata applied to every encode() call
    enc = create_encoder("grib", template=field, shortName="2t")

    # Preset MARS metadata applied to every encode() call (experimental, new in version 1.4.0)
    enc = create_encoder("grib", mars_metadata={"class": "od", "stream": "oper"})

.. list-table:: Constructor parameters
   :header-rows: 1
   :widths: 22 78

   * - Parameter
     - Description
   * - ``template``
     - Default template used as the basis for every encoded message. Accepts a
       :py:class:`~earthkit.data.core.field.Field`, a ``GribCodesHandle``, a raw GRIB
       message as ``bytes``, an ecCodes GRIB sample name as a ``str``, or a raw ecCodes
       handle as a positive ``int``. Any other value raises :exc:`TypeError`. See
       :ref:`grib_encoder_templates` for details.
   * - ``metadata``
     - Dictionary of default ecCodes GRIB keys applied to every message. Keys may
       optionally be prefixed with ``"metadata."`` and format-independent dotted keys
       (e.g. ``"parameter.shortName"``) are also accepted. Per-call metadata passed to
       :meth:`encode` is merged on top, with per-call values taking precedence.
   * - ``mars_metadata``
     - *Experimental, new in version 1.4.0.* Dictionary of default MARS metadata keys (e.g. ``class``, ``stream``, ``type``,
       ``expver``, ``date``, ``time``, ``step``, ``param``, ``levtype``, ``grid``) used to
       build messages without a template. The per-call ``mars_metadata`` passed to
       :meth:`encode` is merged on top, with per-call values taking precedence. Cannot be
       combined with ``template``; doing so raises :exc:`NotImplementedError`. See
       :ref:`grib_encoder_mars` for details.
   * - ``**kwargs``
     - Additional keyword arguments treated as metadata keys, merged into ``metadata``.


.. _grib_encoder_encode:

The encode() method
-------------------

.. py:method:: GribEncoder.encode(data=None, values=None, check_nans=True, metadata=None, template=None, missing_value=9999, target=None, *, mars_metadata=None, **kwargs)

   Encode one or more GRIB messages.

   .. versionchanged:: 1.4.0
      The ``mars_metadata`` argument is keyword-only. The positional order of the other
      arguments (``data``, ``values``, ``check_nans``, ``metadata``, ``template``,
      ``missing_value``, ``target``) is unchanged.

   :param data: Source data. Accepted types: :py:class:`~earthkit.data.core.field.Field`,
       :py:class:`~earthkit.data.core.fieldlist.FieldList`, NumPy array, or xarray
       Dataset/DataArray. Cannot be combined with both ``values`` and ``template``
       simultaneously.
   :param numpy.ndarray values: Raw values array. Takes precedence over any values carried
       by ``data`` or ``template`` when provided. When ``check_nans=True`` (the default),
       ``NaN`` entries are encoded as GRIB missing values, while ``+/-inf`` entries raise
       :exc:`ValueError`. See :ref:`grib_encoder_nan`.
   :param bool check_nans: When ``True`` (default), ``NaN`` values are encoded as GRIB
       missing values (``bitmapPresent`` is set in the encoded message). It applies to
       ``values``, to the values of ``data`` and to the values carried by a ``template``
       field. When ``False`` the values are passed to ecCodes as they are: a raw ``NaN``
       either fails, typically with an ``eccodes.EncodingError``, or is stored as a wrong
       valid number, so this is a documented opt-out to be used with care. See
       :ref:`grib_encoder_nan`.
   :param dict metadata: Per-call metadata merged on top of the encoder's preset metadata.
       Accepts ecCodes GRIB keys, keys prefixed with ``"metadata."``, and format-independent
       dotted keys such as ``"parameter.shortName"``.
   :param template: Per-call template overriding the encoder's preset template. Accepted
       types are the same as for the constructor. Takes precedence over ``data`` when
       forming the GRIB handle, but values are still taken from ``data`` unless ``values``
       is also provided. Cannot be combined with both ``data`` and ``values``.
       ``check_nans`` and ``missing_value`` also apply to the values carried by a template
       :py:class:`~earthkit.data.core.field.Field`.
   :param float missing_value: Marker used for the ``NaN`` entries replaced when
       ``check_nans=True``. Default is ``9999``, a historical value kept for backward
       compatibility. It is used only when ``check_nans=True`` and it must be a finite
       number, a :exc:`ValueError` is raised otherwise. When the data also contains a valid
       value equal to it, the marker falls back to the largest ``float32`` value and a
       warning is logged, so valid values, including a valid ``9999``, are never lost. The
       marker is not stored in the message (the missing points are recorded in the bitmap),
       it only appears in the transient ecCodes key ``missingValue`` of the encoded handle.
       See :ref:`grib_encoder_nan`.
   :param target: Target object passed through from :func:`~earthkit.data.to_target`. Some
       encoders use this to choose a more efficient output path (e.g. bypassing
       re-encoding when writing an unchanged GRIB file to disk).
   :param dict mars_metadata: *Keyword-only.* *Experimental, new in version 1.4.0.* MARS metadata keys (e.g. ``class``, ``stream``, ``type``,
       ``date``, ``step``, ``param``, ``levtype``, ``grid``) used to build a new GRIB
       message directly from ``values``, without a ``template`` or ``data``. The message
       is created with the `metkit <https://github.com/ecmwf/metkit>`_ package. Merged on
       top of the encoder's preset ``mars_metadata``, with per-call values taking
       precedence. Requires ``values`` and cannot be combined with ``template`` or
       ``data``. Must be a dict or another mapping; a :exc:`TypeError` is raised otherwise.
       See :ref:`grib_encoder_mars` for details.
   :param kwargs: Additional metadata keys, merged with ``metadata``.
   :returns: A :py:class:`~earthkit.data.encoders.grib.encoder.GribEncodedData` instance when a
       single message is produced, or a *generator* of
       :py:class:`~earthkit.data.encoders.grib.encoder.GribEncodedData` objects when encoding a
       FieldList or xarray Dataset.


Combining data, values, and template
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

``data``, ``values``, and ``template`` cannot all be specified at once. When two of
them are provided together the following rules apply:

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Combination
     - Behaviour
   * - ``data`` + ``values``
     - Template comes from ``data``; values are taken from ``values``.
   * - ``data`` + ``template``
     - The GRIB handle comes from ``template``; values are taken from ``data``.
   * - ``values`` + ``template``
     - The GRIB handle comes from ``template``; values are taken from ``values``.

The experimental ``mars_metadata`` argument (new in version 1.4.0) is an alternative to
``template``: when it is used, neither ``data`` nor ``template`` may be specified. See
:ref:`grib_encoder_mars` for details.


Encoding from values and metadata only
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

When neither ``data`` nor ``template`` is supplied, a new GRIB handle is constructed
entirely from ``values`` and ``metadata``. This is an experimental path and only
supports:

- **Regular lat/lon grids** — inferred from a 2-D ``values`` shape ``(Nj, Ni)``.
- **Reduced Gaussian grids** — inferred from a 1-D ``values`` shape matching a known
  Gaussian grid size.

Compulsory metadata keys (such as ``shortName`` or ``param``) must be present in
``metadata`` or the encoder's preset; a :exc:`ValueError` is raised if any are missing.
Alternatively, the message can be built from MARS metadata with the experimental ``mars_metadata``
argument (new in version 1.4.0); see :ref:`grib_encoder_mars`.


.. _grib_encoder_mars:

Encoding from MARS metadata
~~~~~~~~~~~~~~~~~~~~~~~~~~~

.. versionadded:: 1.4.0

.. warning::

    Encoding from MARS metadata is an **experimental** feature. Its behaviour and the
    accepted keys may change in future releases.

As an alternative to a template or ``data``, the ``mars_metadata`` argument builds a GRIB
message from scratch out of ``values`` and a set of MARS keys, such as ``class``,
``stream``, ``type``, ``expver``, ``date``, ``time``, ``step``, ``param``, ``levtype`` and
``grid``. Under the hood the `metkit <https://github.com/ecmwf/metkit>`_ package
(``pymetkit``) turns the MARS-style request into a GRIB message. The following example
encodes a surface field on a regular lat/lon grid:

.. code-block:: python

    import numpy as np

    import earthkit.data as ekd

    shape = (181, 360)
    values = np.random.random(shape) * 100.0 + 200  # temperature like values

    mars_metadata = {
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
    }

    encoder = ekd.create_encoder("grib")
    r = encoder.encode(mars_metadata=mars_metadata, values=values)
    f = r.to_field()

The rules for this mode are:

- ``mars_metadata`` is a keyword-only argument: passing it by position raises a
  :exc:`TypeError`. It must be a dict or another mapping; a :exc:`TypeError` is raised
  otherwise (e.g. when a GRIB template such as a Field or a ``GribCodesHandle`` is
  passed by mistake).
- The ``values`` argument is mandatory. If it is missing, a :exc:`ValueError` is raised.
- Since the message is built from scratch, ``mars_metadata`` cannot be combined with
  ``template`` or ``data``. Doing so in :meth:`encode` raises a :exc:`ValueError`; passing
  both to the constructor raises :exc:`NotImplementedError`.
- A preset ``mars_metadata`` given to the constructor is merged with the one passed to
  :meth:`encode`, and the per-call values win.
- The ``edition`` key must not appear in ``mars_metadata``; if it does, encoding fails
  with a :exc:`RuntimeError`.
- The ``date`` key may be an ``int``, a ``str``, or a :py:class:`datetime.date` or
  :py:class:`datetime.datetime` object. Date objects are converted to the ``YYYYMMDD``
  format.
- If metkit cannot build the message, a :exc:`RuntimeError` is raised with the message
  ``Failed to create handle from mars metadata``.
- Using ``mars_metadata`` disables the fast path that writes unchanged GRIB data directly
  to the target file, so the message is always encoded.
- ``values`` may contain ``NaN``: they follow the same rules as on every other encoder path,
  using ``check_nans`` and ``missing_value`` (see :ref:`grib_encoder_nan`). The message is
  built from a finite stand-in of the values and the real values are written into it
  afterwards, so the result does not depend on whether extra ``metadata`` is given.
  ``+/-inf`` raises :exc:`ValueError`.

The ``mars_metadata`` argument can be combined with ``metadata`` and ``**kwargs``. In that
case, encoding is a two step process: first the GRIB message is created from
``mars_metadata`` and ``values``, then the keys in ``metadata`` are set on top of it. This
is useful for GRIB keys that are not part of the MARS vocabulary, such as ``bitsPerValue``:

.. code-block:: python

    metadata = {"bitsPerValue": 12}

    r = encoder.encode(mars_metadata=mars_metadata, metadata=metadata, values=values)


.. _grib_encoder_templates:

Templates
---------

A *template* is the GRIB message used as the structural basis for a new encoded
message. The encoder copies the template handle and then applies new values and
metadata on top.

Accepted template types:

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Type
     - Description
   * - :py:class:`~earthkit.data.core.field.Field`
     - Any earthkit-data Field object. Its GRIB handle is cloned as the starting point and,
       unless ``values`` or ``data`` provides new ones, its values are written back with the
       ``check_nans`` and ``missing_value`` rules of :ref:`grib_encoder_nan`.
   * - ``GribCodesHandle``
     - An earthkit-data internal GRIB handle wrapper.
   * - ``bytes``
     - A raw GRIB message buffer. Parsed into a handle via ecCodes.
   * - ``str``
     - The name of an ecCodes GRIB sample (e.g. ``"regular_ll_sfc_grib2"``).
   * - ``int``
     - A raw ecCodes handle integer (must be positive), e.g. obtained from a low-level
       ecCodes call.
   * - ``None``
     - No template. A handle is constructed from ``data``, ``values``, and ``metadata``,
       or from ``mars_metadata`` and ``values`` when the experimental ``mars_metadata`` (new in
       version 1.4.0) is given. See
       :ref:`grib_encoder_mars`.

Any other value (e.g. a ``float``, a non-positive ``int`` or a ``bool``) is rejected with
a :exc:`TypeError` naming the ``template`` argument, before the value reaches ecCodes.


Metadata keys
-------------

All three sources of metadata (constructor preset, ``metadata`` argument, and
``**kwargs``) are merged together before encoding, with later sources winning:

1. Encoder preset (set at construction time).
2. ``metadata`` dict passed to :meth:`encode`.
3. ``**kwargs`` passed to :meth:`encode`.

Keys are accepted in three formats:

- **Plain ecCodes keys** — e.g. ``shortName="2t"``, ``step=6``, ``edition=2``.
- **``"metadata."``-prefixed keys** — e.g. ``"metadata.shortName"``; the prefix is
  stripped before the key is applied.
- **Format-independent dotted keys** — e.g. ``"parameter.shortName"``; these are
  applied first to produce a base handle, then any plain ecCodes keys are applied on top.


.. _grib_encoder_nan:

NaN handling
------------

The rules described here apply to every set of values the encoder writes: the ``values``
argument, the values of ``data``, the values carried by a ``template`` field and the values
encoded with ``mars_metadata``.

When ``check_nans=True`` (the default), the values are scanned for ``NaN`` before they are
written. When at least one is found:

- The ``NaN`` points are encoded as GRIB missing values: ``bitmapPresent = 1`` is set in the
  message and the missing points are recorded in the bitmap.
- The marker used for the missing points is ``missing_value`` (default ``9999``, a
  historical value kept for backward compatibility). When one of the valid values equals it,
  the largest ``float32`` value is used as the marker instead and a warning is logged, so
  valid values are never lost.
- The marker is not stored in the message: the bitmap is what records the missing points.
  ``missing_value`` only appears in the transient ecCodes key ``missingValue`` of the encoded
  handle.

The following raise :exc:`ValueError` before the message is modified:

- ``+/-inf`` values, because GRIB cannot store infinite values.
- ``NaN`` in a spectral (spherical harmonics) message, because its data section has no
  bitmap.
- a non-finite ``missing_value``.

The number of values is not checked by the encoder: the values may define the grid of a
sample template.

When the message is read back, the points flagged as missing are returned as ``NaN``. A value
equal to the largest ``float32`` value (3.4028235e38) is always read as missing: this is the
convention used by the reader, so such a value cannot be stored as valid data when a bitmap
is written.

With ``check_nans=False`` the values are passed to ecCodes as they are and none of the checks
above are made: a raw ``NaN`` either fails, typically with an ``eccodes.EncodingError``, or
is stored as a wrong valid number. This is a documented opt-out, to be used with care.

Encode a field with two ``NaN`` points:

.. code-block:: python

    import numpy as np

    import earthkit.data as ekd

    f = ekd.from_source("sample", "test.grib").to_fieldlist()[0]

    values = f.values.copy()
    values[:2] = np.nan

    encoder = ekd.create_encoder("grib")
    field = encoder.encode(values=values, template=f).to_field()

    field.get("metadata.bitmapPresent")   # 1
    np.isnan(field.values[:2])            # array([ True,  True])

.. note::

    GRIB2 complex packing (``grid_complex`` and ``grid_complex_spatial_differencing``)
    treats values between 9998.9 and 9999.1 as undefined when the message is packed without
    a bitmap, for example with ``check_nans=False`` or when the data has no ``NaN`` and the
    template carries no bitmap. Such a valid value is dropped from the packed data. This is
    a limitation of the ecCodes packer and it is not caused by this encoder. When this code
    writes a bitmap, because the data contains ``NaN``, these values survive in
    ``grid_complex``.


Usage examples
--------------

Encode with a preset template and override a metadata key:

.. code-block:: python

    import earthkit.data as ekd
    from earthkit.data import create_encoder

    template = ekd.from_source("sample", "test.grib").to_fieldlist()[0]
    encoder = create_encoder("grib", template=template, shortName="msl")

    result = encoder.encode(values=template.values + 1.0, step=6)
    field = result.to_field()
    field.get("parameter.variable")   # "msl"
    field.get("metadata.shortName")   # "msl"
    field.get("metadata.step")        # 6

Encode without a preset template (template supplied per call):

.. code-block:: python

    encoder = create_encoder("grib")
    result = encoder.encode(
        values=template.values + 1.0,
        template=template,
        metadata={"shortName": "msl"},
        step=6,
    )

Encode an entire FieldList and write to a file:

.. code-block:: python

    import earthkit.data as ekd

    fs = ekd.from_source("sample", "test.grib").to_fieldlist()
    ekd.to_target("file", "out.grib", data=fs, encoder="grib")

Encode a FieldList using the encoder directly and iterate over results:

.. code-block:: python

    encoder = create_encoder("grib", template=template)
    for result in encoder.encode(data=fs):
        # result is a GribEncodedData for one field
        result.to_file(open("out.grib", "ab"))


Examples
--------

- :ref:`/tutorials/target/grib_encoder.ipynb`
- :ref:`/tutorials/target/grib_encoder_mars.ipynb`
- :ref:`/tutorials/grib/grib_modify_metadata.ipynb`
- :ref:`/tutorials/grib/grib_modify_values.ipynb`
