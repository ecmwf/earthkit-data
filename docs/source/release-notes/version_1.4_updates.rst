.. _release-notes-1.4:

Version 1.4 Updates
///////////////////////

Version 1.4.0
==============

New Features
++++++++++++

- Added the :ref:`data-sources-zenodo` source for retrieving the files attached to a `Zenodo <https://zenodo.org/>`_ record identified by its record ID, URL or DOI. The ``filter`` argument selects the files to download (:pr:`933`). See:

    - :ref:`/tutorials/source/zenodo.ipynb`

- Added the :ref:`data-sources-ewds` source for retrieving data from the CEMS Early Warning Data Store (EWDS) using ``cdsapi``. The request must be given by the keyword-only ``request`` argument. Credentials are read from ``~/.ewdsapirc``; when the file is missing the user is prompted, unless ``prompt=False`` is set (:pr:`1224`). See:

    - :ref:`/tutorials/source/ewds.ipynb`

- Added the :ref:`data-sources-cmems` source for retrieving subsets of `Copernicus Marine <https://marine.copernicus.eu/>`_ (CMEMS) datasets using the ``copernicusmarine`` package. The format of the retrieved data is selected by the ``file_format`` request option: NetCDF (default), which can be read with ``to_xarray()``, or CSV, which can be read with ``to_pandas()`` (:pr:`1236`). See:

    - :ref:`/tutorials/source/cmems.ipynb`

- Added support for the Metview ``geopoints`` data format. Files starting with the ``#GEO`` or ``#GEOPOINTSET`` header, in the standard, XYV, XY_VECTOR, POLAR_VECTOR and NCOLS variants, are read with the :ref:`data-sources-file` source and can be converted to a Pandas DataFrame, an Xarray dataset, a featurelist or a fieldlist (:pr:`1218`). See:

    - :ref:`geopoints`
    - :ref:`/tutorials/geopoints/geopoints.ipynb`

- Added a ``geopoints`` encoder, which writes data to Metview geopoints files (``.gpt``) via :py:meth:`to_target`. Geopoints data objects are copied as they are, featurelists are written block by block and fields and fieldlists are written in the standard (TRADITIONAL) format, one block per field (:pr:`1222`). See:

    - :ref:`geopoints-writing`
    - :ref:`encoders`
    - :ref:`/tutorials/geopoints/geopoints_to_file.ipynb`
    - :ref:`/tutorials/target/grib_to_geopoints.ipynb`

- Added experimental support for building GRIB messages from MARS metadata to the GRIB encoder. The new ``mars_metadata`` argument of ``create_encoder("grib", ...)`` and of ``encode()``, which is keyword-only in the latter, takes a dictionary of MARS keys (e.g. ``class``, ``stream``, ``type``, ``date``, ``param``, ``levtype``, ``grid``). The `metkit <https://github.com/ecmwf/metkit>`_ package uses these keys and ``values`` to construct the message, without a template or input data (:pr:`1177`, :pr:`1254`). See:

    - :ref:`grib_encoder_mars`
    - :ref:`/tutorials/target/grib_encoder_mars.ipynb`

- Added the ``skip_unknown_warning`` option to all the sources that retrieve files (see :ref:`data-sources`). When ``True``, the warning stating that a file or stream has an unknown type and no reader is available for it is not logged, but the data is still skipped. It applies to the members of archive files (``.zip``, ``.tar``, ``.tar.gz``), even when they are nested, and to streams, including the :ref:`data-sources-file` source with ``stream=True``. The default is ``None``, which means that the warning is logged, except for the ``cds``, ``ads`` and ``ewds`` sources, where ``None`` selects an automatic mode: the warning is hidden when every request names the output format via the ``format`` or ``data_format`` request option; ``True`` or ``False`` overrides it (:pr:`1246`, :pr:`1256`)

Changes
++++++++++++

- Keyword arguments of the :ref:`data-sources-eod` source matching the options of ``ecmwf.opendata.Client`` (e.g. ``maximum_retries``, ``retry_after``, ``use_server_retry_after``, ``verify``, ``beta``) are now passed to the client instead of being treated as request keys. Added the ``resol`` argument (default ``"0p25"``) and made ``preserve_request_order`` configurable (default ``True``). Specifying the request via top-level keyword arguments is now discouraged in favour of ``request`` (:pr:`1210`)
- Refactored the internal handling of ``from_source()``: sources are now resolved from an explicit registry with cached plugin lookups and typed overloads. The names ``empty``, ``dummy-source``, ``virtual`` and ``virtual-directory`` are no longer accepted by ``from_source()`` and unknown source names now raise ``NameError: Source '<name>' does not exist.`` (:pr:`1169`)
- The :ref:`data-sources-ads` source now honours the ``prompt`` argument (default ``True``): when it is set to ``False`` no credential prompt is issued and a ``FileNotFoundError`` is raised if ``~/.adsapirc`` does not exist (:pr:`1224`)
- The extension of the cached file produced by the :ref:`data-sources-cds`, :ref:`data-sources-ads` and :ref:`data-sources-ewds` sources is now also taken from the ``data_format`` request option when ``format`` is not specified (:pr:`1224`)
- The GRIB encoder implementation was refactored and ``GribEncoder`` moved to ``earthkit.data.encoders.grib.encoder``; the ``earthkit.data.encoders.grib.GribEncoder`` import path still works (:pr:`1177`)
- Unsupported values of the GRIB encoder's ``template`` argument (e.g. a non-positive integer, a boolean, a float, a list or a dictionary) and a ``mars_metadata`` which is not a mapping, given either to ``GribEncoder.encode()`` or as a preset in its constructor, now raise a clear ``TypeError`` instead of failing later or with a misleading error. ``None`` is still accepted for both, and positive raw ecCodes handle integers, fields, handles and bytes are still valid templates (:pr:`1254`)

Fixes
++++++++++++

- Fixed coordinate computation for GRIB fields on projected grids (Lambert conformal, polar stereographic, Mercator, Lambert azimuthal equal-area): the grid specification is now used when it names the earth figure (it was never used before), while specifications without a figure are still left to the legacy ecCodes computation to avoid position shifts of up to about 0.03-0.07 degrees (:pr:`1232`)
- Fixed GRIB encoding where specifying a new ``gridSpec`` inherited the ``scanningMode`` of the template and corrupted the resulting grid; the scanning mode is now reset unless it is set explicitly (:pr:`1233`)
- Fixed GRIB data loading where missing values were not converted to NaN when the message used a packing without a bitmap (e.g. complex packing). The fix needs extra checks on the decoded values, so reading GRIB values can be slightly slower, mainly for packing types other than ``grid_simple`` and ``grid_ccsds`` (:pr:`1234`, :pr:`1253`)
- ``latlons()`` now returns ``(None, None)``, and ``latitudes()`` and ``longitudes()`` return ``None``, when the coordinates are not available (e.g. for spectral fields) instead of failing (:pr:`1235`). See: :ref:`geography_component`
- Fixed ``ls()`` replacing missing metadata values with ``NaN`` instead of keeping ``None`` when pandas 3.0 or later is used (:pr:`1222`)
- Requests of the :ref:`data-sources-cds`, :ref:`data-sources-ads` and :ref:`data-sources-ewds` sources that name the format via the ``format`` or ``data_format`` request option no longer log "Unknown file type, no reader available" warnings for the unreadable files (e.g. ``provenance.json``) inside the returned archives; these files are still skipped. This is the automatic mode of the ``skip_unknown_warning`` option, which can be overridden by setting it to ``True`` or ``False`` (:pr:`1239`, :pr:`1256`)
- Fixed the conversion of Mercator projections to Cartopy CRS objects: the ``true_scale_latitude`` key and a single-valued ``standard_parallels`` are now mapped to Cartopy's ``latitude_true_scale``, so ``to_cartopy_crs()`` no longer fails for such projections (:pr:`1247`). See:

    - :ref:`/tutorials/misc/projection.ipynb`

Dependencies
++++++++++++

- Added new required dependencies: ``pymetkit>=1.22.0.33`` (:pr:`1177`) and ``requests`` (:pr:`933`)
- Increased the minimum version requirement for the ``multiurl`` dependency to ``0.3.10`` (:pr:`1206`)
- Increased the version requirement for the ``earthkit-utils`` dependency from ``>=1.0.3`` to ``>=1.1.0,<2`` (:pr:`1259`)
- Added a new optional dependency for Copernicus Marine support (:pr:`1236`):

    .. code-block:: ini

        optional-dependencies.cmems = ["copernicusmarine>=2.0"]

- Increased the minimum version requirement for the ``cdsapi`` dependency of the ``cds`` extra to ``0.7.7`` (:pr:`1224`) and for the ``ecmwf-opendata`` dependency of the ``ecmwf-opendata`` extra to ``0.3.34`` (:pr:`1210`)


New tutorials
++++++++++++++++++++++++++++

- :ref:`/tutorials/source/zenodo.ipynb`
- :ref:`/tutorials/source/ewds.ipynb`
- :ref:`/tutorials/source/cmems.ipynb`
- :ref:`/tutorials/geopoints/geopoints.ipynb`
- :ref:`/tutorials/geopoints/geopoints_to_file.ipynb`
- :ref:`/tutorials/target/grib_encoder_mars.ipynb`
- :ref:`/tutorials/target/grib_to_geopoints.ipynb`
