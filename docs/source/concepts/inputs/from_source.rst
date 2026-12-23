.. _data-sources:

Data sources
++++++++++++++++++++++++++++++

Getting data from a source
----------------------------

We can get data from a given source by using :func:`from_source`.


from_source
===============

.. py:function:: from_source(name, *args, **kwargs)

  Read data from a source.

  :param str name: The source (see below)
  :param tuple \*args: Specifies the data location and additional parameters to access the data
  :param dict \*\*kwargs: Provides **additional functionalities** including caching, filtering, sorting and indexing
  :return: a :ref:`data object <data-object>` containing the data read from the source

  **earthkit-data** has the following built-in sources:

  .. list-table:: Data sources
    :widths: 30 70
    :header-rows: 1

    * - Name
      - Description
    * - :ref:`data-sources-file`
      - read data from a file/files
    * - :ref:`data-sources-file-pattern`
      - read data from a list of files  created from a pattern
    * - :ref:`data-sources-url`
      - read data from a URL
    * - :ref:`data-sources-url-pattern`
      - read data from a list of URLs created from a pattern
    * - :ref:`data-sources-sample`
      - read example data
    * - :ref:`data-sources-stream`
      - read data from a stream
    * - :ref:`data-sources-memory`
      - read data from a memory buffer
    * - :ref:`data-sources-forcings`
      - generate forcing data
    * - :ref:`data-sources-lod`
      - read data from a list of dictionaries
    * - :ref:`data-sources-multi`
      - read data from multiple sources
    * - :ref:`data-sources-ads`
      - retrieve data from the `Copernicus Atmosphere Data Store <https://ads.atmosphere.copernicus.eu/>`_ (ADS)
    * - :ref:`data-sources-cds`
      - retrieve data from the `Copernicus Climate Data Store <https://cds.climate.copernicus.eu/>`_ (CDS)
    * - :ref:`data-sources-cmems`
      - retrieve data from the `Copernicus Marine Service <https://marine.copernicus.eu/>`_ (CMEMS)
    * - :ref:`data-sources-dss`
      - retrieve data from the ECMWF Data Stores Service (DSS), e.g. the CDS, ADS or EWDS, with ecmwf-datastores-client_
    * - :ref:`data-sources-ecfs`
      - retrieve data from the ECMWF `ECFS File Storage system <https://confluence.ecmwf.int/display/UDOC/ECFS+user+documentation>`_
    * - :ref:`data-sources-eod`
      - retrieve `ECMWF open data <https://www.ecmwf.int/en/forecasts/datasets/open-data>`_
    * - :ref:`data-sources-ewds`
      - retrieve data from the `CEMS Early Warning Data Store <https://ewds.climate.copernicus.eu/>`_ (EWDS)
    * - :ref:`data-sources-fdb`
      - retrieve data from the `Fields DataBase <https://fields-database.readthedocs.io/en/latest/>`_ (FDB)
    * - :ref:`data-sources-gribjump`
      - retrieve data from the `FDB (Fields DataBase)`_ using the `gribjump`_ library
    * - :ref:`data-sources-mars`
      - retrieve data from the ECMWF `MARS archive <https://confluence.ecmwf.int/display/UDOC/MARS+user+documentation>`_
    * - :ref:`data-sources-opendap`
      - retrieve NetCDF data from `OPEnDAP <https://en.wikipedia.org/wiki/OPeNDAP>`_ services
    * - :ref:`data-sources-polytope`
      - retrieve fields from the `Polytope services <https://polytope.readthedocs.io/en/latest/>`_
    * - :ref:`data-sources-s3`
      - retrieve data from Amazon S3 buckets
    * - :ref:`data-sources-sql`
      - read the result of an SQL query from a database
    * - :ref:`data-sources-wekeo`
      - retrieve data from `WEkEO`_ using the WEkEO grammar
    * - :ref:`data-sources-wekeo-cds`
      - retrieve `CDS <https://cds.climate.copernicus.eu/>`_ data stored on `WEkEO`_ using the `cdsapi`_ grammar
    * - :ref:`data-sources-wekeocds-deprecated`
      - deprecated, use :ref:`data-sources-wekeo-cds` instead
    * - :ref:`data-sources-zarr`
      - load data from a `Zarr <https://zarr.readthedocs.io/en/stable/>`_ store
    * - :ref:`data-sources-zenodo`
      - retrieve data from a `Zenodo <https://zenodo.org/>`_ record

----------------------------------

.. _data-sources-file:

file
----

.. py:function:: from_source("file", path, expand_user=True, expand_vars=False, unix_glob=True, recursive_glob=True, filter=None, parts=None,  merger=None, *, skip_unknown_warning=None)
  :noindex:

  Read data from a local file/list of files.

  :param path: Input path(s). Each path can be a file path or a directory path. If it is a directory path, it is recursively scanned for supported files. When a path is an archive format such as ``.zip``, ``.tar``, ``.tar.gz``, etc, *earthkit-data* will attempt to open it and extract any usable files, which are then stored in the :ref:`cache <caching>`. Each filepath can contain the :ref:`parts <parts>` defining the byte ranges to read.
  :type path: str, list, tuple
  :param bool expand_user: Replace the leading ~ or ~user in ``path`` by that user's home directory. See ``os.path.expanduser``
  :param bool expand_vars:  Expand shell environment variables in ``path``. See ``os.path.expandpath``
  :param bool unix_glob: Allow UNIX globbing in ``path``
  :param bool recursive_glob: Allow recursive scanning of directories. Only used when ``uxix_glob`` is True
  :param filter: Apply filter to the files read from directories or archives. The filter can be a callable or a string. If it is a string, it is interpreted as a UNIX glob pattern. If it is a callable, it should accept the full file path as a string and return a boolean.
  :type filter: str, callable
  :param parts: The :ref:`parts <parts>` to read from the file(s) specified by ``path``. Cannot be used when ``path`` already defines the :ref:`parts <parts>`.
  :type parts: pair, list or tuple of pairs, None
  :param merger: When None, an attempt is made to merge multiple inputs by their classes (using the nearest common class). When False, no merging is attempted (available from *version 1.3*). Otherwise ``merger`` specifies a custom merger (see details :ref:`here <mergers-details>`), which is used in a lazy way when conversion to fieldlst, Xarray or pandas is requested. For further details about the merging process consult the :ref:`mergers` section.
  :type merger: None, False, object, callable, str, or tuple
  :param bool stream: If ``True``, the data is read as a :ref:`stream <streams>`. Directories and archives are supported. Stream based access is only available for GRIB, BUFR and CoverageJson data. See details about streams :ref:`here <streams>`. *New in version 0.11.0*
  :param skip_unknown_warning: If ``True``, the warning stating that a file has an unknown file type and no reader is available for it is not logged. Applies to all the files that cannot be read, including the members of archive formats such as ``.zip``, ``.tar`` or ``.tar.gz``, even when these are nested. These files are still skipped, they just do not generate a warning. This also applies when ``stream=True``. Default is ``None``. ``None`` means that the warning is logged, ``True`` hides it, while ``False`` logs it. *New in version 1.4.0*
  :type skip_unknown_warning: bool or None


  The ``path`` can be used in a flexible way:

  .. code:: python

      import earthkit.data as ekd

      # UNIX globbing is allowed by default
      d = ekd.from_source("file", "path/to/t_*.grib")

      # list of files can be specified
      d = ekd.from_source("file", ["path/to/f1.grib", "path/to/f2.grib"])

      # a path can be a directory, in this case it is recursively scanned for supported files
      d = ekd.from_source("file", "path/to/dir")


  The following examples use parts:

  .. code:: python

      import earthkit.data as ekd

      # reading only certain parts (byte ranges) from a single file
      d = ekd.from_source("file", "my.grib", parts=[(0, 150), (400, 160)])

      # reading only certain parts (byte ranges) from multiple files
      d = ekd.from_source(
          "file",
          [
              ("a.grib", (0, 150)),
              ("b.grib", (240, 120)),
              ("c.grib", None),
              ("d.grib", [(240, 120), (720, 120)]),
          ],
      )



  Further examples:

    - :ref:`/tutorials/source/files.ipynb`
    - :ref:`/tutorials/source/multi_files.ipynb`
    - :ref:`/tutorials/source/file_parts.ipynb`
    - :ref:`/tutorials/source/file_stream.ipynb`
    - :ref:`/tutorials/source/tar_files.ipynb`
    - :ref:`/tutorials/grib/grib_overview.ipynb`
    - :ref:`/tutorials/bufr/bufr_temp.ipynb`
    - :ref:`/tutorials/netcdf/netcdf.ipynb`
    - :ref:`/tutorials/odb/odb.ipynb`
    - :ref:`/tutorials/geopoints/geopoints.ipynb`
    - :ref:`/tutorials/sql/sql.ipynb`
    - :ref:`/how-tos/read_file_list.ipynb`

.. _data-sources-file-pattern:

file-pattern
--------------

.. py:function:: from_source("file-pattern", pattern, *args, hive_partitioning=False, skip_unknown_warning=None, **kwargs)
  :noindex:

  Read data from paths specified by a :ref:`pattern <patterns>`.

  :param pattern: Input path pattern using ``{}`` brackets to define parameters that can be substituted. See :ref:`patterns <patterns>` for details.
  :type pattern: str
  :param tuple \*args: Specify the values to substitute into the parameters ``pattern``. Each parameter can be a list/tuple or a single value.
  :param hive_partitioning: Control how the ``pattern`` is interpreted. See details below.
  :type hive_partitioning: bool
  :param skip_unknown_warning: If ``True``, the warning stating that a file has an unknown file type and no reader is available for it is not logged. Applies to all the files that cannot be read, including the members of archive formats such as ``.zip``, ``.tar`` or ``.tar.gz``, even when these are nested. These files are still skipped, they just do not generate a warning. Passed to the underlying :ref:`file source <data-sources-file>`. Default is ``None``. ``None`` means that the warning is logged, ``True`` hides it, while ``False`` logs it. *New in version 1.4.0*
  :type skip_unknown_warning: bool or None
  :param dict \*\*kwargs: Other keyword arguments specifying the parameter values

  The actual behaviour and the type of the returned object depend on ``hive_partitioning``:

hive_partitioning=False
============================

  When ``hive_partitioning`` is ``False``, first, the pattern parameters are substituted with the values specified by the ``*args`` and ``**kwargs``, see :ref:`patterns <patterns>` for details. For this, all the possible values must be specified for each pattern parameter. Next, the paths are constructed by taking the Cartesian product of the substituted values. Finally, the resulting paths are read and :ref:`from_source <data-sources-file-pattern>` returns a single object (for GRIB data it will be a :py:class:`Fieldlist`).

  .. code-block:: python

      import datetime
      import earthkit.data as ekd

      d = ekd.from_source(
          "file-pattern",
          "path/to/data-{my_date:date(%Y-%m-%d)}-{run_time}-{param}.grib",
          {
              "my_date": datetime.datetime(2020, 5, 2),
              "run_time": [12, 18],
              "param": ["t2", "msl"],
          },
      )


  The code above substitutes "my_date", "run_time" and "param" into the ``pattern`` and constructs the following file paths read into single GRIB :py:class:`Fieldlist`::

      path/to/data-2020-05-02-12-t2.grib
      path/to/data-2020-05-02-12-msl.grib
      path/to/data-2020-05-02-18-t2.grib
      path/to/data-2020-05-02-18-msl.grib


.. _file-pattern-hive-partitioning:

hive_partitioning=True
==============================

    When ``hive_partitioning`` is ``True``, the ``pattern`` defines a Hive partitioning with each pattern parameter interpreted as a metadata key. The returned object is a :py:class:`~earthkit.data.data.hive.HiveFilePatternData` and has a limited scope, we need to call its :py:func:`~earthkit.data.data.hive.HiveFilePatternData.to_fieldlist` method with the filter conditions to extract the data as a fieldlist.

    The extraction to fieldlist is done in two steps. First, a filesystem scan is performed to find all the files matching the filter conditions. For this check only the keys appearing in the hive pattern definition are used and only the file paths are inspected, the files themselves are not opened. The matching files are loaded into a FieldList. Second, if there are other keys in the filter conditions that are not part of the hive pattern definition, then :py:meth:`~earthkit.data.core.fieldlist.FieldList.sel` is called on the FieldList with these keys as filter conditions. This produces the final FieldList.

    This approach allows for enormous optimisation, since, depending on the pattern, no files need to be opened to extract their metadata. Another advantage is that during the scan entire file system branches can be skipped based simply on inspecting the actual file path.

    Pattern values are optional, but can be still specified to restrict the search to a specific set of values.

    For the hive partitioning example below let us suppose we have the following directory structure containing several years of GRIB data:

    .. code-block:: text

        mydir/
            20230101/
                myfile_t.grib
                myfile_r.grib
                myfile_u.grib
                myfile_v.grib
            20230102/
                myfile_t.grib
                myfile_r.grib
                myfile_u.grib
                myfile_v.grib
            20230103/
                myfile_t.grib
                myfile_r.grib
                myfile_u.grib
                myfile_v.grib
            20230104/
            ...

    .. code-block:: python

        import datetime
        import earthkit.data as ekd

        # At this point nothing is scanned/read yet.
        d = from_source(
            "file-pattern", "mydir/{date}/myfile_{param}.grib", hive_partitioning=True
        )

        # The following line will trigger a filesystem scan
        # for all the matching files. The scan will be limited to the
        # "mydir/20230101/" sub-directory and non of the GRIB files will be
        # opened to extract their metadata. The returned object will
        # be a Fieldlist.
        fl = d.to_fieldlist(date="20230101", param=["t", "r"])


    Further examples:

    - :ref:`/tutorials/source/files.ipynb`


.. _data-sources-url:

url
-----

.. py:function:: from_source("url", url, *  parts=None, chunk_size=1024 * 1024, verify=True, range_method="auto", http_headers=None, fake_headers=None, auth=None, session=None, update_if_out_of_date=False, force=None, stream=False, filter=None, merger=None, split=False, skip_unknown_warning=None, **kwargs)
  :noindex:

  Download data from the URL(s) specified.

  The results are stored in the :ref:`cache <caching>`. The supported data formats are the same as for the :ref:`file <data-sources-file>` data source above. The download is performed using the `multiurl`_ package.

  .. warning::
      When multiple URLs are specified, with the default settings (``split=False``) they are all downloaded into a **single** file in the :ref:`cache <caching>`, effectively concatenating their contents. This works well for formats that support concatenation at the file level, such as GRIB or BUFR. For formats that do not, e.g. NetCDF or TAR archives, this concatenation produces an unusable result. In such cases you need to download each URL in a separate ``from_source("url", ...)`` call.

  :param url: The URL(s) to download. Each URL can contain the :ref:`parts <parts>` defining the byte ranges to read. A single url can be a str or a list/tuple of two items. The first item is the url as a str, while the second item defines the parts for the given url. In this case the ``parts`` kwargs cannot be used. Multiple urls can be provided as a list/tuple of of the single url formats above. Mixing single url formats in a list/tuple is not allowed.
  :type url: str, list, tuple or an iterable of these
  :param parts: The :ref:`parts <parts>` to read from the resource(s) specified by ``url``. Cannot be used when ``url`` already defines the :ref:`parts <parts>`.
  :type parts: pair, list or tuple of pairs, None
  :param int chunk_size: The size of the chunks to read from the URL(s). Default is 1024 * 1024 bytes. See `multiurl`_ for details.
  :param bool verify: Whether to verify the SSL certificate for HTTPS requests. Default is True. See `multiurl`_ for details.
  :param str range_method: The method to use for HTTP range requests. Default is "auto". See `multiurl`_ for details.
  :param dict http_headers: Additional HTTP headers to include in the request. See `multiurl`_ for details.
  :param dict fake_headers: Fake HTTP headers to include when the HEAD request is not allowed but you know the size. See `multiurl`_ for details.
  :param auth: Authentication information for the request. See `multiurl`_ for details.
  :param session: A requests session to use for the request. See `multiurl`_ for details.
  :param bool update_if_out_of_date: If ``True``, the cached data will be updated if it is out of date. Default is False.
  :param bool force: If ``True``, the data will be downloaded even if it is already in the cache. Default is None.
  :param bool stream: If ``True``, the data is read as a :ref:`stream <streams>`. Otherwise the data is retrieved into a file and stored in the :ref:`cache <caching>`. This option only works for GRIB and BUFR data. No archive formats supported (``unpack`` is ignored). ``stream`` only works for ``http`` and ``https`` URLs. Cannot be used together with ``split=True``. See details about streams :ref:`here <streams>`.
  :param filter: A filter passed to the underlying :ref:`file source <data-sources-file>` that reads the downloaded data.
  :param merger: A merger passed to the underlying :ref:`file source <data-sources-file>` that reads the downloaded data.
  :param bool split: If ``True`` and multiple URLs are provided, each URL is downloaded into its own target file instead of merging all the URLs into a single target file. Has no effect when a single URL is given. Cannot be used together with ``stream=True``. Default is ``False``. *New in version 1.3.0*
  :param skip_unknown_warning: If ``True``, the warning stating that a downloaded file has an unknown file type and no reader is available for it is not logged. Applies to all the files that cannot be read, including the members of archive formats such as ``.zip``, ``.tar`` or ``.tar.gz``, even when these are nested. These files are still skipped, they just do not generate a warning. Passed to the underlying :ref:`file source <data-sources-file>`. This also applies when ``stream=True``. Default is ``None``. ``None`` means that the warning is logged, ``True`` hides it, while ``False`` logs it. *New in version 1.4.0*
  :type skip_unknown_warning: bool or None
  :param dict \*\*kwargs: Other keyword arguments.

  .. code-block:: python

      >>> import earthkit.data as ekd
      >>> fl = ekd.from_source(
      ...     "url",
      ...     "https://sites.ecmwf.int/repository/earthkit-data/tutorials/test4.grib",
      ... ).to_fieldlist()
      >>> fl.ls()
        centre shortName    typeOfLevel  level  dataDate  dataTime stepRange dataType  number    gridType
      0   ecmf         t  isobaricInhPa    500  20070101      1200         0       an       0  regular_ll
      1   ecmf         z  isobaricInhPa    500  20070101      1200         0       an       0  regular_ll
      2   ecmf         t  isobaricInhPa    850  20070101      1200         0       an       0  regular_ll
      3   ecmf         z  isobaricInhPa    850  20070101      1200         0       an       0  regular_ll

  .. code-block:: python

      >>> import earthkit.data as ekd
      >>> fl = ekd.from_source(
      ...     "url",
      ...     "https://sites.ecmwf.int/repository/earthkit-data/tutorials/test4.grib",
      ...     parts=[(0, 130428), (260856, 130428)],
      ... ).to_fieldlist()
      >>> fl.ls()
        centre shortName    typeOfLevel  level  dataDate  dataTime stepRange dataType  number    gridType
      0   ecmf         t  isobaricInhPa    500  20070101      1200         0       an       0  regular_ll
      1   ecmf         t  isobaricInhPa    850  20070101      1200         0       an       0  regular_ll

  Further examples:

    - :ref:`/tutorials/source/url.ipynb`
    - :ref:`/tutorials/source/url_parts.ipynb`
    - :ref:`/tutorials/source/url_stream.ipynb`


.. _data-sources-url-pattern:


url-pattern
-----------

.. py:function:: from_source("url-pattern", url, sort_urls=False, skip_unknown_warning=None, **kwargs)
  :noindex:

  Download data from the URL(s) specified by a :ref:`pattern <patterns>`.

  The ``url-pattern`` source will build urls from the pattern specified,
  using the other arguments to fill the pattern. Each argument can be a list
  to iterate and create the cartesian product of all lists.
  Then each url is downloaded and stored in the :ref:`cache <caching>`. The
  supported download the data from the address data formats are the same as
  for the *file* and *url* data sources above.

  :param bool sort_urls: Whether to sort the generated URLs before downloading. Defaults to ``False``.
  :param skip_unknown_warning: If ``True``, the warning stating that a downloaded file has an unknown file type and no reader is available for it is not logged. Applies to all the files that cannot be read, including the members of archive formats such as ``.zip``, ``.tar`` or ``.tar.gz``, even when these are nested. These files are still skipped, they just do not generate a warning. Passed to the underlying :ref:`url source <data-sources-url>`. Default is ``None``. ``None`` means that the warning is logged, ``True`` hides it, while ``False`` logs it. *New in version 1.4.0*
  :type skip_unknown_warning: bool or None
  :param dict \*\*kwargs: Other keyword arguments passed to the underlying :ref:`url <data-sources-url>` source.

  .. code-block:: python

      import earthkit.data as ekd

      d = ekd.from_source(
          "url-pattern",
          "https://www.example.com/data-{foo}-{bar}-{qux}.csv",
          foo=[1, 2, 3],
          bar=["a", "b"],
          qux="unique",
      )

  The code above will download and process the data from the six following urls::

    https://www.example.com/data-1-a-unique.csv
    https://www.example.com/data-2-a-unique.csv
    https://www.example.com/data-3-a-unique.csv
    https://www.example.com/data-1-b-unique.csv
    https://www.example.com/data-2-b-unique.csv
    https://www.example.com/data-3-b-unique.csv

  If the urls are pointing to archive format, the data will be unpacked by
  ``url-pattern`` according to the **unpack** argument, similarly to what
  the source ``url`` does (see above the :ref:`data-sources-url` source).



.. _data-sources-sample:

sample
------

.. py:function:: from_source("sample", name_or_path, *, skip_unknown_warning=None)
  :noindex:

  Download example data prepared for earthkit.

  The results are stored in the :ref:`cache <caching>`. The supported data formats are the same as for the :ref:`file <data-sources-file>` data source above.

  :param name_or_path: Input file name(s) or relative path(s) to the root of the remote storage folder.
  :type name_or_path: str, list, tuple
  :param skip_unknown_warning: If ``True``, the warning stating that a downloaded file has an unknown file type and no reader is available for it is not logged. Applies to all the files that cannot be read, including the members of archive formats such as ``.zip``, ``.tar`` or ``.tar.gz``, even when these are nested. These files are still skipped, they just do not generate a warning. Passed to the underlying :ref:`url source <data-sources-url>`. Default is ``None``. ``None`` means that the warning is logged, ``True`` hides it, while ``False`` logs it. *New in version 1.4.0*
  :type skip_unknown_warning: bool or None

  .. code-block:: python

    >>> import earthkit.data as ekd
    >>> fl = ekd.from_source("sample", "storm_ophelia_wind_850.grib").to_fieldlist()
    >>> fl.ls()
      centre shortName    typeOfLevel  level  dataDate  dataTime stepRange dataType  number    gridType
    0   ecmf         u  isobaricInhPa    850  20171016         0         0       an       0  regular_ll
    1   ecmf         v  isobaricInhPa    850  20171016         0         0       an       0  regular_ll



.. _data-sources-stream:

stream
--------------

.. py:function:: from_source("stream", stream, *, skip_unknown_warning=None)
  :noindex:

  Read data from a stream (or streams).

  The stream (or streams) can be an FDB stream, a standard Python IO stream or any object implementing the necessary stream methods. At the moment it only works for GRIB, BUFR and CoverageJson data. For more details see :ref:`here <streams>`.

  :param stream: The stream(s)
  :type stream: stream, list, tuple
  :param skip_unknown_warning: If ``True``, the warning stating that stream data has an unknown type and no reader is available for it is not logged. Applies to each stream when a list of streams is specified. Streams that cannot be read are still skipped, they just do not generate a warning. Default is ``None``. ``None`` means that the warning is logged, ``True`` hides it, while ``False`` logs it. *New in version 1.4.0*
  :type skip_unknown_warning: bool or None

  In the examples below, for simplicity, we create a file stream from a GRIB file. By default :ref:`from_source() <data-sources-stream>` returns an object that can only be used as an iterator.

  .. code-block:: python

      >>> import earthkit.data as ekd
      >>> stream = open("docs/tutorials/test4.grib", "rb")
      >>> fl = ekd.from_source("stream", stream).to_fieldlist()

      # f is a GribField
      >>> for f in fl:
      ...     print(f)
      ...
      GribField(t,500,20070101,1200,0,0)
      GribField(z,500,20070101,1200,0,0)
      GribField(t,850,20070101,1200,0,0)
      GribField(z,850,20070101,1200,0,0)

  We can also iterate through the stream in batches of fixed size using ``batched()``:

    .. code-block:: python

      >>> import earthkit.data as ekd
      >>> stream = open("docs/tutorials/test4.grib", "rb")
      >>> fl = ekd.from_source("stream", stream).to_fieldlist()

       # f is a FieldList
      >>> for f in fl.batched(2):
      ...     print(f"len={len(f)} {f.get(('parameter.variable', 'vertical.level'))}")
      ...
      len=2 [('t', 500), ('z', 500)]
      len=2 [('t', 850), ('z', 850)]


  When using ``group_by()`` we can iterate through the stream in groups defined by metadata keys. In this case each iteration step yields a :obj:`FieldList <data.readers.grib.index.FieldList>`.

    .. code-block:: python

      >>> import earthkit.data as ekd
      >>> stream = open("docs/tutorials/test4.grib", "rb")
      >>> fl = ekd.from_source("stream", stream).to_fieldlist()

      # f is a FieldList
      >>> for f in fl.group_by("vertical.level"):
      ...     print(f"len={len(f)} {f.get(('parameter.variable', 'vertical.level'))}")
      ...
      len=2 [('t', 500), ('z', 500)]
      len=2 [('t', 850), ('z', 850)]


  See the following notebook examples for further details:

    - :ref:`/tutorials/source/data_from_stream.ipynb`
    - :ref:`/tutorials/source/fdb.ipynb`
    - :ref:`/tutorials/source/url_stream.ipynb`
    - :ref:`/tutorials/bufr/bufr_file_stream.ipynb`


.. _data-sources-memory:

memory
--------------

.. py:function:: from_source("memory", buffer, *, skip_unknown_warning=None)
  :noindex:

  Read data from a memory buffer.

  Currently it only works for a ``buffer`` storing GRIB or BUFR data or a single CoverageJson object. The result can be converted to a FieldList (for GRIB) or FeatureList (for BUFR) storing all the data in memory.

  :param skip_unknown_warning: If ``True``, the warning stating that the data in the buffer has an unknown type and no reader is available for it is not logged. Default is ``None``. ``None`` means that the warning is logged, ``True`` hides it, while ``False`` logs it. *New in version 1.4.0*
  :type skip_unknown_warning: bool or None

  .. code-block:: python

      import earthkit.data as ekd

      # buffer storing a GRIB message
      buffer = ...

      fl = ekd.from_source("memory", buffer).to_fieldlist()

      # f is the only GribField in fl
      f = fl[0]


  Please note that if the given input can be read as a stream we can also use the :ref:`stream source <data-sources-stream>` to read the ``buffer`` using ``io.BytesIO``. The equivalent code to the example above using a stream is as follows:

  .. code-block:: python

      import io
      import earthkit.data as ekd

      # buffer storing a GRIB message
      buffer = ...
      stream = io.BytesIO(buffer)

      fl = ekd.from_source("stream", stream).to_fieldlist(read_all=True)

      # f is the only GribField in fl
      f = fl[0]


  Further examples:

    - :ref:`/how-tos/read_grib_message_from_memory.ipynb`
    - :ref:`/how-tos/read_bufr_message_from_memory.ipynb`


.. _data-sources-forcings:

forcings
--------------

.. py:function:: from_source("forcings", source_or_dataset=None, *, request={}, **kwargs)
  :noindex:

  Generate forcings fields.

  :param source_or_dataset: The input data. It can the object returned from :py:func:`from_source` or a FieldList. If it is None a :ref:`data-sources-lod` source is built from the ``request``. The first field in this data is used a template to build the forcing fields.
  :type source_or_dataset: Source, FieldList or None
  :param request: Specify the request
  :type request: dict
  :param dict \*\*kwargs: Other keyword arguments specifying the request


.. _data-sources-lod:

list-of-dicts
--------------

.. py:function:: from_source("list-of-dicts", list_of_dicts)
  :noindex:

  Read data from a list of dictionaries.

  Each dictionary represents a single field and the resulting object is a FieldList.

  Further examples:

      - :ref:`/tutorials/dict/fields_from_dict_in_loop.ipynb`
      - :ref:`/tutorials/dict/list_of_dicts_overview.ipynb`
      - :ref:`/tutorials/dict/list_of_dicts_geography.ipynb`

.. _data-sources-multi:

multi
--------------

.. py:function:: from_source("multi", *data_or_sources, merger=None, **kwargs)
  :noindex:

  Read multiple :ref:`Data <data-object>` objects or/and sources.

  .. note::
    The ``multi`` source is primarily used internally. To concatenate multiple Data objects, use function :ref:`concat <concat>` instead if no custom merger is needed.

  :param tuple \*data_or_sources: :ref:`Data <data-object>` objects and/or sources.
  :param merger: When None, an attempt is made to merge the items in ``data_or_sources`` by their classes (using the nearest common class). When False, no merging is attempted (available from *version 1.3*). Otherwise ``merger`` specifies a custom merger (see details :ref:`here <mergers-details>`), which is used in a lazy way when conversion to fieldlst, Xarray or pandas is requested. For further details about the merging process consult the :ref:`mergers` section.
  :type merger: None, False, object, callable, str, or tuple
  :param dict \*\*kwargs: Other keyword arguments


.. note::

    Since version 1.0.0, :func:`from_source` now always returns a :py:class:`Data <earthkit.data.data.Data>` object -- see :ref:`data-object`. So in practice, the user provided input to the ``multi`` source is most typically a :ref:`Data <data-object>` object.

.. _data-sources-ads:

ads
---

.. py:function:: from_source("ads", dataset, *args, request=None, prompt=True, skip_unknown_warning=None, **kwargs)
  :noindex:

  Retrieve data from the `Copernicus Atmosphere Data Store`_ (ADS).

  The retrieval is performed using the cdsapi_ package.

  :param str dataset: The name of the ADS dataset
  :param tuple \*args: Positional arguments representing request dictionaries. Each item can be dictionary or
          a list/tuple of dictionaries. Specifying the request this way is still accepted but is discouraged, use ``request`` instead.
  :param request: Specify the request as a dictionary or a list/tuple of dicts. As opposed to using ``*args`` or ``**kwargs``, this is the recommended way to specify the request. *New in version 0.18.0*
  :type request: dict, list/tuple of dicts, None
  :param bool prompt: If ``True`` (default), a prompt is offered to specify the credentials for cdsapi_ when the RC file ``~/.adsapirc`` does not exist and the answers are written into this file. If ``False``, no prompt is issued and a ``FileNotFoundError`` is raised when ``~/.adsapirc`` does not exist.
  :param skip_unknown_warning: Controls the logging of the warning stating that a retrieved file has an unknown file type and no reader is available for it. ``None`` selects an automatic behaviour: the warning is hidden when every request specifies an output format with the ``format`` or ``data_format`` request key, because such a request can return a zip file containing extra files, e.g. ``provenance.json``, that no reader can handle. These files are still skipped, they just do not generate a warning. The automatic behaviour can be overridden: ``True`` hides the warning in all cases, while ``False`` always logs it. Default is ``None``. *New in version 1.4.0*
  :type skip_unknown_warning: bool or None
  :param dict \*\*kwargs: Other keyword arguments specifying the request. Specifying the request this way is still accepted but is discouraged, use ``request`` instead.

  .. note::

    .. include:: ../misc/request_args.rst


  The requests can contain GRIB post-processing options such as ``grid`` and ``area`` for regridding and sub-area extraction, respectively. They can
  also contain the earthkit-data specific :ref:`split_on <split_on>` parameter.

  .. note::

    The credentials used to access ADS are stored in the RC file ``~/.adsapirc``. This file name is an earthkit-data convention used to keep the ADS configuration apart from the one stored in ``~/.cdsapirc``: the default RC file of cdsapi_ can hold only a single service definition (one ``url`` and ``key``). Otherwise ``~/.adsapirc`` has the same content format as ``~/.cdsapirc``. However, cdsapi_ itself does not know this file name, so the ADS source neither reads ``~/.cdsapirc`` nor uses the environment variables of cdsapi_ (``CDSAPI_RC``, ``CDSAPI_URL`` and ``CDSAPI_KEY``).

  .. note::

    Before downloading data from a dataset you have to accept its Terms of Use on the dataset's ADS web page.
    Retrievals for datasets with an unaccepted licence are rejected.


  The following example retrieves CAMS global reanalysis GRIB data for 2 parameters:

  .. code-block:: python

      import earthkit.data as ekd

      d = ekd.from_source(
          "ads",
          "cams-global-reanalysis-eac4",
          request=dict(
              variable=["particulate_matter_10um", "particulate_matter_1um"],
              area=[50, -50, 20, 50],  # N,W,S,E
              date="2012-12-12",
              time="12:00",
          ),
      )

  Data downloaded from the ADS is stored in the the :ref:`cache <caching>`.

  To access data from the ADS, you will need to register and retrieve an access token. The process is described `here <https://ads.atmosphere.copernicus.eu/how-to-api>`__. For more information, see the `ADS_knowledge base`_.

  Further examples:

      - :ref:`/tutorials/source/ads.ipynb`


.. _data-sources-cds:

cds
---

.. py:function:: from_source("cds", dataset, *args, request=None, prompt=True, skip_unknown_warning=None, **kwargs)
  :noindex:

  Retrieve data from the `Copernicus Climate Data Store`_ (CDS).

  The retrieval is performed using the cdsapi_ package.

  :param str dataset: The name of the CDS dataset
  :param tuple \*args: Positional arguments representing request dictionaries. Each item can be dictionary or
          a list/tuple of dictionaries. Specifying the request this way is still accepted but is discouraged, use ``request`` instead.
  :param request: Specify the request as a dictionary or a list/tuple of dicts. As opposed to using ``*args`` or ``**kwargs``, this is the recommended way to specify the request. *New in version 0.18.0*
  :type request: dict, list/tuple of dicts, None
  :param bool prompt: If ``True``, it can offer a prompt to specify the credentials for cdsapi_ and write them into the default RC file ``~/.cdsapirc``. The prompt only appears when:

    - no cdsapi_ RC file exists at the default location ``~/.cdsapirc``
    - no cdsapi_ RC file exists at the location specified via the ``CDSAPI_RC`` environment variable
    - no credentials specified via the ``CDSAPI_URL`` and ``CDSAPI_KEY`` environment variables
  :param skip_unknown_warning: Controls the logging of the warning stating that a retrieved file has an unknown file type and no reader is available for it. ``None`` selects an automatic behaviour: the warning is hidden when every request specifies an output format with the ``format`` or ``data_format`` request key, because such a request can return a zip file containing extra files, e.g. ``provenance.json``, that no reader can handle. These files are still skipped, they just do not generate a warning. The automatic behaviour can be overridden: ``True`` hides the warning in all cases, while ``False`` always logs it. Default is ``None``. *New in version 1.4.0*
  :type skip_unknown_warning: bool or None
  :param dict \*\*kwargs: Other keyword arguments specifying the request. Specifying the request this way is still accepted but is discouraged, use ``request`` instead.

  .. note::

    .. include:: ../misc/request_args.rst

  The requests can contain GRIB post-processing options such as ``grid`` and ``area`` for regridding and sub-area extraction, respectively. They can
  also contain the earthkit-data specific :ref:`split_on <split_on>` parameter.

  The following example retrieves ERA5 reanalysis GRIB data for a subarea for 2 surface parameters. The request is specified using ``kwargs``:

  .. code-block:: python

      import earthkit.data as ekd

      d = ekd.from_source(
          "cds",
          "reanalysis-era5-single-levels",
          request=dict(
              product_type="reanalysis",
              area=[50, -10, 40, 10],  # N,W,S,E
              grid=[2, 2],
              date="2012-05-10",
          ),
      )

  Data downloaded from the CDS is stored in the the :ref:`cache <caching>`.

  To access data from the CDS, you will need to register and retrieve an access token. The process is described `here <https://cds.climate.copernicus.eu/how-to-api>`__. For more information, see the `CDS_knowledge base`_.

  Further examples:

      - :ref:`/tutorials/source/cds.ipynb`


.. _data-sources-cmems:

cmems
-----

.. py:function:: from_source("cmems", dataset, *, request, prompt=True, skip_unknown_warning=None)
  :noindex:

  Retrieve data from the `Copernicus Marine Service`_ (CMEMS).

  The retrieval is performed using the copernicusmarine_ package. Only dataset subsetting is supported: the requested
  subset is retrieved as a NetCDF (default) or CSV file and stored in the :ref:`cache <caching>`.

  :param str dataset: The ID of the Copernicus Marine dataset.
  :param request: Specify the request as a dictionary or a list/tuple of dicts. It contains the subsetting options
          and the ``file_format`` option, which controls the format of the retrieved data (see below).
  :type request: dict, list/tuple of dicts
  :param bool prompt: when True (default), ask the user to provide the credentials when they are not available. See
          the credentials note below.
  :param skip_unknown_warning: If ``True``, the warning stating that a retrieved file has an unknown file type and no reader is available for it is not logged. These files are still skipped, they just do not generate a warning. Default is ``None``. ``None`` means that the warning is logged, ``True`` hides it, while ``False`` logs it. *New in version 1.4.0*
  :type skip_unknown_warning: bool or None

  The request is passed to the ``subset`` function of the copernicusmarine_ package. The full list of options can be
  found in the `Copernicus Marine Toolbox documentation`_.

  The format of the retrieved data is selected by the ``file_format`` option of the request. It can be ``"netcdf"``
  (default) or ``"csv"``. NetCDF data can be loaded into Xarray with ``to_xarray()``, while CSV data can be loaded
  into Pandas with ``to_pandas()``. It is part of the request, so the same request in a different format is cached
  separately. Credentials are never stored in the cache.

  The example below retrieves the potential water temperature (``thetao``) for a small area of the IBI
  (Iberia-Biscay-Ireland) Multiyear reanalysis dataset, containing monthly mean physical variables. The retrieved
  NetCDF data can be converted to an :py:class:`xarray.Dataset` with ``to_xarray()``:

  .. code-block:: python

      import earthkit.data as ekd

      request = dict(
          variables=["thetao"],
          minimum_longitude=-10,
          maximum_longitude=-9,
          minimum_latitude=40,
          maximum_latitude=41,
          start_datetime="2020-01-01",
          end_datetime="2020-01-01T23:59:59",
          minimum_depth=0,
          maximum_depth=1,
      )

      d = ekd.from_source("cmems", "cmems_mod_ibi_phy-temp_my_0.027deg_P1M-m", request=request)
      ds = d.to_xarray()

  The same request in CSV format, using the ``file_format`` option of the request. The retrieved CSV data can be
  loaded into a :py:class:`pandas.DataFrame` with ``to_pandas()``:

  .. code-block:: python

      d = ekd.from_source(
          "cmems",
          "cmems_mod_ibi_phy-temp_my_0.027deg_P1M-m",
          request=dict(request, file_format="csv"),
      )
      df = d.to_pandas()

  Data retrieved from the CMEMS is stored in the :ref:`cache <caching>`.

  .. note::

    Accessing Copernicus Marine data requires a (free) account. The credentials must be available in the ``COPERNICUSMARINE_SERVICE_USERNAME`` and ``COPERNICUSMARINE_SERVICE_PASSWORD`` environment variables or in the default credentials file ``~/.copernicusmarine/.copernicusmarine-credentials``, which can be created with the ``copernicusmarine login`` command. When they cannot be found and ``prompt`` is True (default), the user is asked for the username and password, which are then stored in the default credentials file. With ``prompt=False`` no question is asked and an error is raised. Credentials are never stored in the cache.

  To access data from the CMEMS you will need to register. The process is described `here <https://help.marine.copernicus.eu/en/>`__. For more information, see the `Copernicus Marine Service`_ website.

  Further examples:

      - :ref:`/tutorials/source/cmems.ipynb`


.. _data-sources-dss:

dss
---

.. py:function:: from_source("dss", dataset, *, request, prompt=True, url=None, key=None, accept_licences=False, skip_unknown_warning=None)
  :noindex:

  *New in version 1.5.0*

  Retrieve data from the ECMWF Data Stores Service (DSS), which serves the Copernicus data stores such as the `Copernicus Climate Data Store`_ (CDS), the `Copernicus Atmosphere Data Store`_ (ADS) and the `CEMS Early Warning Data Store`_ (EWDS).

  The retrieval is performed using the ecmwf-datastores-client_ package. Unlike the :ref:`data-sources-cds`, :ref:`data-sources-ads` and :ref:`data-sources-ewds` sources, the data store accessed is not determined by the source but by the API ``url`` configured, so the same source can be used for all of them.

  :param str dataset: The name of the dataset
  :param request: Specify the request as a dictionary. A list/tuple of dicts can be used to specify multiple requests. It may contain the :ref:`split_on <split_on>` key. This argument is required and can only be specified by keyword, i.e. the request cannot be given as positional arguments or as separate keyword arguments.
  :type request: dict, list/tuple of dicts
  :param bool prompt: If ``True`` (default), a prompt is offered to specify the credentials when none are configured (see below) and the answers are written into the RC file. If ``False``, no prompt is issued and a ``FileNotFoundError`` is raised when no credentials are configured. It also controls whether the user is asked to accept the licences and site policies a request needs (see :ref:`below <data-sources-dss-licences>`).
  :param url: The API url. When ``None`` (default), it is taken from the configuration (see below). When specified, it is also part of the :ref:`cache <caching>` key, since different data stores can serve datasets with the same name.
  :type url: str or None
  :param key: The API key. When ``None`` (default), it is taken from the configuration (see below).
  :type key: str or None
  :param bool accept_licences: If ``True``, the dataset licences and site policies that the server reports as not accepted are accepted without asking, and the request is sent again. Only use it after reading them. Default is ``False``.
  :param skip_unknown_warning: Controls the logging of the warning stating that a retrieved file has an unknown file type and no reader is available for it. ``None`` selects an automatic behaviour: the warning is hidden when every request specifies an output format with the ``format`` or ``data_format`` request key, because such a request can return a zip file containing extra files, e.g. ``provenance.json``, that no reader can handle. These files are still skipped, they just do not generate a warning. The automatic behaviour can be overridden: ``True`` hides the warning in all cases, while ``False`` always logs it. Default is ``None``.
  :type skip_unknown_warning: bool or None

  The requests can contain GRIB post-processing options such as ``grid`` and ``area`` for regridding and sub-area extraction, respectively. They can
  also contain the earthkit-data specific :ref:`split_on <split_on>` parameter. Apart from ``split_on``, the requests are passed to the server as given: unlike in the :ref:`data-sources-cds` source, ``area`` is not normalised, so it has to be specified in the format the dataset expects. Note that the output format is
  specified with the ``data_format`` request key instead of ``format``.

  .. note::

    The credentials are read in the same way as ecmwf-datastores-client_ does: the ``url`` and ``key`` not given as arguments are taken from the ``ECMWF_DATASTORES_URL`` and ``ECMWF_DATASTORES_KEY`` environment variables, or from the RC file ``~/.ecmwfdatastoresrc``. The location of the RC file can be changed with the ``ECMWF_DATASTORES_RC_FILE`` environment variable. The RC file contains one ``url: ...`` and one ``key: ...`` line, the same format as ``~/.cdsapirc``.

  .. _data-sources-dss-licences:

  .. note::

    Before downloading data you have to accept the licences of the dataset and the site policies of the data store, e.g. its terms of use. When the server rejects a request because some of them have not been accepted:

    - with ``accept_licences=True``, they are accepted and the request is sent again
    - otherwise, when ``prompt=True`` and the session is interactive, they are listed with a link to their text and you are asked whether to accept them. If you answer yes, they are accepted and the request is sent again
    - otherwise a ``LicenceNotAcceptedError`` (a ``PermissionError``) is raised, listing them

    The licences of a dataset can also be accepted beforehand:

    .. code-block:: python

        from earthkit.data.sources.dss import accept_licences

        accept_licences("s2s-forecasts")  # asks before accepting
        accept_licences("s2s-forecasts", confirm=False)  # accepts without asking

    They can also be accepted on the dataset's web page.

  The following example retrieves 2m temperature and mean sea level pressure data from the ``reanalysis-era5-single-levels`` dataset in GRIB format:

  .. code-block:: python

      import earthkit.data as ekd

      d = ekd.from_source(
          "dss",
          "reanalysis-era5-single-levels",
          request=dict(
              variable=["2m_temperature", "mean_sea_level_pressure"],
              product_type="reanalysis",
              area=[50, -50, 20, 50],
              date="2012-12-12",
              time="12:00",
              data_format="grib",
          ),
      )

  Data downloaded from the DSS is stored in the :ref:`cache <caching>`.


.. _data-sources-ecfs:

ecfs
-------------------

.. py:function:: from_source("ecfs", path, skip_unknown_warning=None, **kwargs)
  :noindex:

  Retrieve data from the `ECMWF's File Storage system <https://confluence.ecmwf.int/display/UDOC/ECFS+user+documentation>`_.

  .. warning::
    This service is only available at ECMWF.

  :param str path: The path to read. It must start with ``ec:`` followed by the path to the file to retrieve.
  :param skip_unknown_warning: If ``True``, the warning stating that a retrieved file has an unknown file type and no reader is available for it is not logged. Passed to the underlying :ref:`file source <data-sources-file>`. Default is ``None``. ``None`` means that the warning is logged, ``True`` hides it, while ``False`` logs it. *New in version 1.4.0*
  :type skip_unknown_warning: bool or None
  :param dict \*\*kwargs: Other keyword arguments passed to the underlying :ref:`file source <data-sources-file>` that reads the retrieved data.


.. _data-sources-eod:

ecmwf-open-data
-------------------

.. py:function:: from_source("ecmwf-open-data", *args, source="ecmwf", model="ifs", resol="0p25", request=None, skip_unknown_warning=None, **kwargs)
  :noindex:

  Retrieve data from the `ECMWF open data`_ service.

  `ECMWF open data`_ is a subset of ECMWF real-time forecast data made available to the public free of charge.  It uses the `ecmwf-opendata <https://github.com/ecmwf/ecmwf-opendata>`_ package.

  :param tuple \*args: Positional arguments representing request dictionaries. Each item can be dictionary or
          a list/tuple of dictionaries. Specifying the request this way is still accepted but is discouraged, use ``request`` instead.
  :param request: Specify the request as a dictionary or a list/tuple of dicts. As opposed to using ``*args`` or ``**kwargs``, this is the recommended way to specify the request. *New in version 0.18.0*
  :type request: dict, list/tuple of dicts, None
  :param str source: Either the name of the server to contact or a fully qualified URL. Possible values are "ecmwf" to access ECMWF's servers, or "azure" to access data hosted on Microsoft's Azure. Default is "ecmwf".
  :param str model: Name of the model that produced the data. Use "ifs" for the physics-driven model and "aifs" for the data-driven model. Please note that "aifs" is currently experimental and only produces a small subset of fields. Default is "ifs".
  :param str resol: The resolution of the data (e.g. "0p25"). It is passed to the ``ecmwf.opendata.Client``. It can also be specified in the request, in which case the value in the request overrides this value. Default is "0p25". *New in version 1.4.0*
  :param skip_unknown_warning: If ``True``, the warning stating that a retrieved file has an unknown file type and no reader is available for it is not logged. These files are still skipped, they just do not generate a warning. Default is ``None``. ``None`` means that the warning is logged, ``True`` hides it, while ``False`` logs it. *New in version 1.4.0*
  :type skip_unknown_warning: bool or None
  :param dict \*\*kwargs: Other keyword arguments. Keyword arguments whose names match the options of the ``ecmwf.opendata.Client`` constructor (e.g. ``maximum_retries``, ``retry_after``, ``use_server_retry_after``, ``verify``, ``beta``) are passed to the client. The ``source``, ``model`` and ``resol`` arguments are not affected by this, they remain separate arguments of ``from_source()``. Any other keyword arguments are still accepted as request keys, but this is discouraged and will be removed in a future version; please use ``request`` instead.

  By default, earthkit-data passes ``preserve_request_order=True`` to the client, unless it is specified explicitly. The full list of client options and their meaning can be found in the `ecmwf-opendata documentation <https://github.com/ecmwf/ecmwf-opendata>`__. Please note that the retry options (``maximum_retries``, ``retry_after`` and ``use_server_retry_after``) require ecmwf-opendata 0.3.34 or later. By default, ecmwf-opendata retries failed requests up to 500 times, waiting 120 seconds between attempts (or the time suggested by the server), which can result in very long waits. These options can be used to change this behaviour.

  .. note::

    .. include:: ../misc/request_args.rst

  Details about the request format can be found `here <https://github.com/ecmwf/ecmwf-opendata>`__.

  The following example retrieves forecast for 2 surface parameters from the latest forecast:

  .. code-block:: python

      import earthkit.data

      d = earthkit.data.from_source(
          "ecmwf-open-data",
          request=dict(param=["2t", "msl"], levtype="sfc", step=[0, 6, 12]),
      )

  The next example uses the same request, but also passes options to the ``ecmwf.opendata.Client`` to limit the number of retries and the waiting time between them:

  .. code-block:: python

      import earthkit.data

      d = earthkit.data.from_source(
          "ecmwf-open-data",
          request=dict(param=["2t", "msl"], levtype="sfc", step=[0, 6, 12]),
          maximum_retries=5,
          retry_after=10,
      )


  The resulting GRIB data files are stored in the :ref:`cache <caching>`.

  Further examples:

      - :ref:`/tutorials/source/ecmwf_open_data.ipynb`


.. _data-sources-ewds:

ewds
----

.. py:function:: from_source("ewds", dataset, *, request, prompt=True, skip_unknown_warning=None)
  :noindex:

  *New in version 1.4.0*

  Retrieve data from the `CEMS Early Warning Data Store`_ (EWDS).

  The retrieval is performed using the cdsapi_ package.

  :param str dataset: The name of the EWDS dataset
  :param request: Specify the request as a dictionary. A list/tuple of dicts can be used to specify multiple requests. It may contain the :ref:`split_on <split_on>` key. This argument is required and can only be specified by keyword, i.e. the request cannot be given as positional arguments or as separate keyword arguments.
  :type request: dict, list/tuple of dicts
  :param bool prompt: If ``True`` (default), a prompt is offered to specify the credentials for cdsapi_ when the RC file ``~/.ewdsapirc`` does not exist and the answers are written into this file. If ``False``, no prompt is issued and a ``FileNotFoundError`` is raised when ``~/.ewdsapirc`` does not exist.
  :param skip_unknown_warning: Controls the logging of the warning stating that a retrieved file has an unknown file type and no reader is available for it. ``None`` selects an automatic behaviour: the warning is hidden when every request specifies an output format with the ``format`` or ``data_format`` request key, because such a request can return a zip file containing extra files, e.g. ``provenance.json``, that no reader can handle. These files are still skipped, they just do not generate a warning. The automatic behaviour can be overridden: ``True`` hides the warning in all cases, while ``False`` always logs it. Default is ``None``. *New in version 1.4.0*
  :type skip_unknown_warning: bool or None

  The requests can contain GRIB post-processing options such as ``grid`` and ``area`` for regridding and sub-area extraction, respectively. They can
  also contain the earthkit-data specific :ref:`split_on <split_on>` parameter. Note that the output format is
  specified with the ``data_format`` request key instead of ``format``.

  .. note::

    The credentials used to access EWDS are stored in the RC file ``~/.ewdsapirc``. This file name is an earthkit-data convention used to keep the EWDS configuration apart from the one stored in ``~/.cdsapirc``: the default RC file of cdsapi_ can hold only a single service definition (one ``url`` and ``key``). Otherwise ``~/.ewdsapirc`` has the same content format as ``~/.cdsapirc``. However, cdsapi_ itself does not know this file name, so the EWDS source neither reads ``~/.cdsapirc`` nor uses the environment variables of cdsapi_ (``CDSAPI_RC``, ``CDSAPI_URL`` and ``CDSAPI_KEY``).

  .. note::

    Before downloading data from a dataset you have to accept its Terms of Use on the dataset's EWDS web page.
    Retrievals for datasets with an unaccepted licence are rejected.

  The following example retrieves fire weather index data from the ``cems-fire-seasonal`` dataset in GRIB format:

  .. code-block:: python

      import earthkit.data as ekd

      d = ekd.from_source(
          "ewds",
          "cems-fire-seasonal",
          request=dict(
              variable="fire_weather_index",
              release_version="5",
              year="1991",
              month="09",
              day="01",
              leadtime_hour="12",
              data_format="grib",
          ),
      )

  Data downloaded from the EWDS is stored in the :ref:`cache <caching>`.

  To access data from the EWDS, you will need to register and retrieve an access token. The process is described `here <https://ewds.climate.copernicus.eu/how-to-api>`__.

  Further examples:

      - :ref:`/tutorials/source/ewds.ipynb`


.. _data-sources-fdb:

fdb
---

.. py:function:: from_source("fdb", *args, config=None, app_config=None, user_config=None, userconfig=None, request=None, stream=True, lazy=False, skip_unknown_warning=None, **kwargs)
  :noindex:

  Retrieve data from the `FDB (Fields DataBase) <https://fields-database.readthedocs.io/en/latest/>`_.

  ``FDB`` is a domain-specific object store developed at ECMWF for storing, indexing and retrieving GRIB data. Earthkit-data uses the `pyfdb <https://pyfdb.readthedocs.io/en/latest>`_ package to retrieve data from FDB.

  :param tuple \*args: Positional arguments representing request dictionaries. Each item can be dictionary or
          a list/tuple of dictionaries, but current only one request is supported. Specifying the request this way is still accepted but is discouraged, use ``request`` instead.
  :param dict,str config: The FDB configuration directly passed to ``pyfdb.FDB()``. If not provided, the configuration is either read from the environment or the default configuration is used. *New in version 0.11.0*
  :param dict,str app_config: The FDB application configuration passed to ``pyfdb.FDB()``, under the name the installed ``pyfdb`` version expects. If not provided, the configuration is either read from the environment or the default configuration is used. *New in version 1.4.1*
  :param dict,str user_config: Deprecated alias for ``app_config`` and will be removed in a future release. *New in version 1.2.0, deprecated in version 1.4.1*
  :param dict,str userconfig: Deprecated alias for ``app_config`` and will be removed in a future release. *Deprecated in version 1.2.0*

  Only one of ``app_config``, ``user_config`` and ``userconfig`` can be given, otherwise a ValueError is raised.

  :param request: Specify the request as a dictionary or a list/tuple of dicts, but current only one request is supported. Specifying the request this way is the recommended approach. *New in version 0.18.0*
  :type request: dict, list/tuple of dicts, None
  :param bool stream: If ``True``, the data is read as a :ref:`stream <streams>`. Otherwise it is retrieved into a file and stored in the :ref:`cache <caching>`. Stream-based access only works for GRIB, BUFR and CoverageJson data. See details about streams :ref:`here <streams>`.
  :param bool lazy: If ``True``, the data is read in a lazy way. This means the following:

    - GRIB data is not retrieved until it is explicitly/implictly requested for a given field
    - metadata related calls (e.g. :func:`metadata` or :func:`sel`) work without retrieving the GRIB data
    - :meth:`~earthkit.data.core.fieldlist.FieldList.to_xarray` works without retrieving the GRIB data
    - the retrieved GRIB data is not cached (either in memory or on disk) but gets deleted as soon as the data values are extracted. Repeated request for the data values will trigger a new retrieval.
    - the resulting :py:class:`FieldList` always retrieves one GRIB field as a reference and stores it in memory throughout the lifetime of the :py:class:`FieldList`. This is managed internally.

    When ``lazy=True`` the ``stream`` option is ignored. Please note that this is an **experimental** feature. *New in version 0.14.0*
  :param skip_unknown_warning: If ``True``, the warning stating that the retrieved data has an unknown type and no reader is available for it is not logged. FDB stores GRIB data, so this warning is rarely seen. It can appear for the stream read when ``stream=True`` or for the file stored in the :ref:`cache <caching>` otherwise. Data that cannot be read is still skipped, it just does not generate a warning. Default is ``None``. ``None`` means that the warning is logged, ``True`` hides it, while ``False`` logs it. *New in version 1.4.0*
  :type skip_unknown_warning: bool or None
  :param dict \*\*kwargs: Other keyword arguments specifying the request. Specifying the request this way is still accepted but is discouraged, use ``request`` instead.

  .. note::

    .. include:: ../misc/request_args.rst

  The following example retrieves analysis GRIB data for 3 surface parameters as stream.
  By default we will consume one message at a time and ``ds`` can only be used as an iterator:

  .. code-block:: python

      >>> import earthkit.data as ekd
      >>> request = {
      ...     "class": "od",
      ...     "expver": "0001",
      ...     "stream": "oper",
      ...     "date": "20240421",
      ...     "time": [0, 12],
      ...     "domain": "g",
      ...     "type": "an",
      ...     "levtype": "sfc",
      ...     "step": 0,
      ...     "param": [151, 167, 168],
      ... }
      >>>
      >>> fl = ekd.from_source("fdb", request=request).to_fieldlist()
      >>> for f in fl:
      ...     print(f)
      ...
      GribField(msl,None,20240421,0,0,0)
      GribField(2t,None,20240421,0,0,0)
      GribField(2d,None,20240421,0,0,0)
      GribField(msl,None,20240421,1200,0,0)
      GribField(2t,None,20240421,1200,0,0)
      GribField(2d,None,20240421,1200,0,0)

  We can also iterate through the stream in batches of fixed size using ``batched``:

  .. code-block:: python

      >>> fl = ekd.from_source("fdb", request=request).to_fieldlist()
      >>> for f in fl.batched(2):
      ...     print(f"len={len(f)} {f.get(('parameter.variable', 'vertical.level'))}")
      ...
      len=2 [('msl', 0), ('2t', 0)]
      len=2 [('2d', 0), ('msl', 0)]
      len=2 [('2t', 0), ('2d', 0)]

  We can use ``batch_size=2`` to read 2 fields at a time. ``fl`` is still just an iterato   r, but ``f`` is now a :obj:`FieldList <data.readers.grib.index.FieldList>` containing 2 fields:

  When using ``group_by()`` we can iterate through the stream in groups defined by metadata keys. In this case each iteration step yields a :obj:`FieldList <data.readers.grib.index.FieldList>`.

  .. code-block:: python

      >>> fl = ekd.from_source("fdb", request=request).to_fieldlist()
      >>> for f in fl.group_by("time"):
      ...     print(f"len={len(f)} {f.get(('parameter.variable', 'vertical.level'))}")
      ...
      len=3 [('msl', 0), ('2t', 0), ('2d', 0)]
      len=3 [('msl', 0), ('2t', 0), ('2d', 0)]


  Further examples:

      - :ref:`/tutorials/source/fdb.ipynb`
      - :ref:`/tutorials/grib/grib_fdb_write.ipynb`
      - :ref:`/tutorials/grib/grib_fdb_lazy.ipynb`



.. _data-sources-gribjump:

gribjump
--------

.. py:function:: from_source("gribjump", request, *, ranges=None, mask=None, indices=None, fetch_coords_from_fdb=False, fdb_kwargs=None, **kwargs)
  :noindex:

  *New in version 0.17.0*

  Retrieve GRIB data from the `FDB (Fields DataBase)`_ using the `gribjump <https://github.com/ecmwf/gribjump/>`_ library.

  The ``gribjump`` source enables fast retrieval of GRIB message subsets from the `FDB (Fields DataBase)`_. Both `pygribjump <https://pypi.org/project/pygribjump/>`_ and `pyfdb`_ must be installed. The `pygribjump`_ package uses `findlibs <https://github.com/ecmwf/findlibs>`_ to locate an installation of the `gribjump`_ library.
  If the library is not available on your system, you can install it via the `gribjumplib <https://pypi.org/project/gribjumplib/>`_ wheel from PyPI.
  Installing `gribjumplib` from PyPI will also automatically install `fdb5lib <https://pypi.org/project/fdb5lib/>`_ and other dependencies, which may take priority over any existing installations on your system.

  .. warning::
    ⚠️ This source is **experimental** and may change in future versions without
    warning. It performs **no validation** that the specified grid indices,
    masks, or ranges correspond to the fields' actual underlying grids.
    **Incorrect usage may silently return wrong data points.**
    The provided ranges or masks might correspond to unexpected points on the
    grid.  This source is also currently **not thread-safe**.

  Exactly one of the parameters ``ranges``, ``mask`` or ``indices`` must be specified at a time.

  :param request: The FDB request as a dictionary. GribJump requires strict value formatting
      (e.g., hdates as "YYYYMMDD", not "YYYY-MM-DD"). Format errors may result in "DataNotFound" errors.
  :type request: dict
  :param ranges: A list of tuples specifying the ranges of 1D grid indices to retrieve in the form
      [(start1, end1), (start2, end2), ...]. Ranges are exclusive, meaning that the end index is not included in the range.
  :type ranges: list[tuple[int, int]], optional
  :param mask: A 1D boolean mask specifying which grid points to retrieve
  :type mask: numpy.array, optional
  :param indices: A 1D array of grid indices to retrieve
  :type indices: numpy.array, optional
  :param fetch_coords_from_fdb: If ``True``, loads the first field's metadata from
      the FDB to extract the coordinates at the specified indices. If ``False``, the
      coordinates are not loaded and no separate FDB request is made.
      Default is ``False``. Please note that no validation is performed to
      ensure that all fields in the requests share the same grid.
  :type fetch_coords_from_fdb: bool, optional
  :param fdb_kwargs: Only used when ``fetch_coords_from_fdb=True``. A dict of
      keyword arguments passed to the `pyfdb.FDB` constructor. This allows to
      specify the FDB configuration, user configuration, etc. If not provided,
      the default configuration is used. These arguments are only passed to the
      FDB when fetching coordinates and are not used by GribJump for the
      extraction itself.
  :type fdb_kwargs: dict, optional


  The following example retrieves a subset from a GRIB message in the FDB using a boolean mask:

  .. code-block:: python

      import earthkit.data as ekd
      import numpy as np

      request = {
          "class": "od",
          "type": "fc",
          "stream": "oper",
          "expver": "0001",
          "repres": "gg",
          "levtype": "sfc",
          "param": "2t",
          "date": "20250703",
          "time": 0,
          "step": list(range(0, 24, 6)),
          "domain": "g",
      }

      ranges = [(0, 10), (20, 30)]

      d = ekd.from_source("gribjump", request, ranges=ranges)
      ds = d.to_xarray()

  Further examples:

      - :ref:`/tutorials/source/gribjump.ipynb`


.. _data-sources-mars:

mars
--------------

.. py:function:: from_source("mars", *args, request=None, prompt=True, log="default", skip_unknown_warning=None, **kwargs)
  :noindex:

  Retrieve data from the ECMWF `MARS <https://confluence.ecmwf.int/display/UDOC/MARS+user+documentation>`_ (Meteorological Archival and Retrieval System)  archive.

  :param tuple \*args: Positional arguments representing request dictionaries. Each item can be dictionary or
          a list/tuple of dictionaries. Specifying the request this way is still accepted but is discouraged, use ``request`` instead.
  :param request: Specify the request as a dictionary or a list/tuple of dicts. This is the recommended way to specify the request. *New in version 0.18.0*
  :type request: dict, list/tuple of dicts, None
  :param bool prompt: If ``True``, it can offer a prompt to specify the credentials for `web API`_ and write them into the default RC file ``~/.ecmwfapirc``. The prompt only appears when:

    - no `web API`_ RC file exists at the default location ``~/.ecmwfapirc``
    - no `web API`_ RC file exists at the location specified via the ``ECMWF_API_RC_FILE`` environment variable
    - no credentials specified via the ``ECMWF_API_URL`` and ``ECMWF_API_KEY``  environment variables
  :param log: Control the logging of the retrieval. The behaviour depends on the underlying MARS client used:

    - `web API`_ based access:

      - "default": the built-in logging of `web API`_ is used (the log is written to stdout)
      - None: turn off logging
      - callable: the log is written to the specified callable. The callable should accept a single argument, a string with the log message.

      .. code-block:: python

          import earthkit.data as ekd


          def my_logging_function(msg):
              print("message=", msg)


          request = {...}
          d = ekd.from_source("mars", request, log=my_logging_function)

    - direct MARS access:

      - "default": log is written to stdout
      - None: turn off logging
      - dict specifying the "stdout" or/and the "stderr" kwargs for Pythons's ``subrocess.run()`` method

  :type log: str, None, callable, dict
  :param skip_unknown_warning: If ``True``, the warning stating that a retrieved file has an unknown file type and no reader is available for it is not logged. These files are still skipped, they just do not generate a warning. Default is ``None``. ``None`` means that the warning is logged, ``True`` hides it, while ``False`` logs it. *New in version 1.4.0*
  :type skip_unknown_warning: bool or None
  :param dict \*\*kwargs: Other keyword arguments specifying the request. Specifying the request this way is still accepted but is discouraged, use ``request`` instead.

  .. include:: ../misc/request_args.rst

  The requests can contain GRIB post-processing options such as ``grid`` and ``area`` for regridding and sub-area extraction, respectively. They can
  also contain the earthkit-data specific :ref:`split_on <split_on>` parameter.

  To figure out which data you need, or discover relevant data available in MARS, see the publicly accessible `MARS catalog`_ (or this `access restricted catalog <https://apps.ecmwf.int/mars-catalogue/>`_).

  If the ``use-standalone-mars-client-when-available`` :ref:`config option<config>` is True and the MARS client is installed (e.g. at ECMWF) the MARS access is direct. In this case the MARS client command can be specified via the ``MARS_CLIENT_EXECUTABLE`` environment variable. When it is not set the ``"/usr/local/bin/mars"`` path will be used.

  If the standalone MARS client is not available or not enabled the `web API`_ will be used. In order to use the `web API`_ you will need to register and retrieve an access token. For a more extensive documentation about MARS, please refer to the `MARS user documentation`_.

  The following example retrieves analysis GRIB data for a subarea for 2 surface parameters:

  .. code-block:: python

      import earthkit.data as ekd

      d = ekd.from_source(
          "mars",
          request={
              "param": ["2t", "msl"],
              "levtype": "sfc",
              "area": [50, -50, 20, 50],
              "grid": [2, 2],
              "date": "2023-05-10",
          },
      )

  Data downloaded from MARS is stored in the :ref:`cache <caching>`.

  Further examples:

      - :ref:`/tutorials/source/mars.ipynb`


.. _data-sources-opendap:

opendap
--------

.. py:function:: from_source("opendap", url)
  :noindex:

  Retrieve NetCDF data from `OPeNDAP <https://en.wikipedia.org/wiki/OPeNDAP>`_ services.

  OPenDAP is an acronym for "Open-source Project for a Network Data Access Protocol".

  :param str url: The url of the remote NetCDF file

  Examples:

      - :ref:`/tutorials/source/netcdf_opendap.ipynb`


.. _data-sources-polytope:

polytope
--------

.. py:function:: from_source("polytope", collection, *args, address=None, user_email=None, user_key=None, request=None, stream=True, skip_unknown_warning=None, **kwargs)
  :noindex:

  Retrieve data from the the `Polytope web services <https://polytope.readthedocs.io/en/latest/>`_.

  The retrieval is performed using the polytope-client_ package.

  :param str collection: The name of the polytope collection
  :param tuple \*args: Positional arguments representing request dictionaries. Each item can be dictionary or a list/tuple of dictionaries. Specifying the request this way is still accepted but is discouraged, use ``request`` instead.
  :param str address: Specify the address of the polytope service
  :param str user_email: Specify the user email credential. Must be used together with ``user_key``. This is an alternative to using the ``POLYTOPE_USER_EMAIL`` environment variable. *New in version 0.7.0*
  :param str user_key: Specify the user key credential. Must be used together with ``user_email``. This is an alternative to using the ``POLYTOPE_USER_KEY`` environment variable. *New in version 0.7.0*
  :param request: Specify the request as a dictionary or a list/tuple of dicts. Specifying the request this way is the recommended approach. *New in version 0.18.0*
  :type request: dict, list/tuple of dicts, None
  :param bool stream: If ``True``, the data is read as a :ref:`stream <streams>`. Otherwise it is retrieved into a file and stored in the :ref:`cache <caching>`. Stream-based access only works for GRIB, BUFR and CoverageJson data. See details about streams :ref:`here <streams>`.
  :param skip_unknown_warning: If ``True``, the warning stating that a retrieved file has an unknown file type and no reader is available for it is not logged. These files are still skipped, they just do not generate a warning. This also applies when ``stream=True``. Default is ``None``. ``None`` means that the warning is logged, ``True`` hides it, while ``False`` logs it. *New in version 1.4.0*
  :type skip_unknown_warning: bool or None
  :param dict \*\*kwargs: Other keyword arguments, these can include options passed to the polytope-client_. Specifying the request this way is still accepted but is discouraged, use ``request`` instead.

  The following logic is applied to build the **requests**:

    1. All individual dictionaries found in ``request`` and ``*args`` are used as separate requests.
    2.  If a request contains the :ref:`split_on <split_on>` key, the request is split into multiple requests based on the specified keys and their values.

  Please note that the preferred way to specify requests is via the ``request`` parameter, as it improves code readability.

  The following example retrieves GRIB data from the "ecmwf-mars" polytope collection:

  .. code-block:: python

      import earthkit.data as ekd

      request = {
          "stream": "oper",
          "levtype": "pl",
          "levellist": "1",
          "param": "130.128",
          "step": "0/12",
          "time": "00:00:00",
          "date": "20200915",
          "type": "fc",
          "class": "rd",
          "expver": "hsvs",
          "domain": "g",
      }

      d = ekd.from_source("polytope", "ecmwf-mars", request=request, stream=False)

  Data downloaded from the polytope service is stored in the :ref:`cache <caching>`.

  To access data from polytope, you will need to register and retrieve an access token.

  Further examples:

      - :ref:`/tutorials/source/polytope.ipynb`
      - :ref:`/tutorials/source/polytope_feature.ipynb`
      - :ref:`/tutorials/covjson/polytope_time_series.ipynb`
      - :ref:`/tutorials/covjson/polytope_polygon_coverage.ipynb`
      - :ref:`/tutorials/covjson/polytope_vertical_profile.ipynb`

.. _data-sources-s3:

s3
---

.. py:function:: from_source("s3", *args, anon=True, aws_access_key=None, aws_secret_access_key=None, aws_token=None, stream=False, skip_unknown_warning=None)
  :noindex:

  *New in version 0.11.0*

  Retrieve data from `Amazon S3 <https://aws.amazon.com/s3/>`_ buckets.

  :param tuple \*args: Positional arguments specifying the request(s). Each request is represented by a dict. See detailed description below. A sequence of dicts can also be used to specify multiple requests.
  :param bool anon: If ``True`` use anonymous access, this will only work for public buckets. If ``False``, use the ``aws_access_key``, ``aws_secret_access_key`` and ``aws_token`` credentials. These can also be specified as part of the request (request values override the kwargs). If no credentials provided use :xref:`botocore` to load the `aws credentials`_ from:

    - `environment variables <https://boto3.amazonaws.com/v1/documentation/api/latest/guide/configuration.html#using-environment-variables>`_
    - `a configuration file <https://boto3.amazonaws.com/v1/documentation/api/latest/guide/configuration.html#using-a-configuration-file>`_. Note that this does not include :xref:`s3cmd` configuration files (e.g. ".s3cfg").
  :param str aws_access_key: The AWS access key. Can be overridden in a request. Used when ``anon=False``.
  :param str aws_secret_access_key: The AWS secret access key. Can be overridden in a request. Used when ``anon=False``.
  :param str aws_token: The AWS token only used for AWS Security Token Service (AWS STS) temporary credentials. Can be overridden in a request. Used when ``anon=False``.
  :param bool stream: If ``True``, the data is read as a :ref:`stream <streams>`. Otherwise it is retrieved into a file and stored in the :ref:`cache <caching>`. Stream-based access only works for GRIB, BUFR and CoverageJson data. See details about streams :ref:`here <streams>`.
  :param skip_unknown_warning: If ``True``, the warning stating that a retrieved file has an unknown file type and no reader is available for it is not logged. Applies to all the files that cannot be read, including the members of archive formats such as ``.zip``, ``.tar`` or ``.tar.gz``, even when these are nested. These files are still skipped, they just do not generate a warning. Default is ``None``. ``None`` means that the warning is logged, ``True`` hides it, while ``False`` logs it. *New in version 1.4.0*
  :type skip_unknown_warning: bool or None


  A **request** is a dictionary describing a single or multiple objects in a given bucket. It has the following format:

      .. code-block::

          {
              "endpoint": endpoint,  # optional
              "region": region,  # optional
              "bucket": bucket,
              "objects": objects,
              "aws_access_key": aws_access_key,  # optional
              "aws_secret_access_key": aws_secret_access_key,  # optional
              "aws_token": aws_token,  # optional
          }

  where:

        - "endpoint": specifies the S3 endpoint (optional). Defaults to ``"s3.amazonaws.com"``
        - "region": specifies the AWS region (optional). Defaults to ``"eu-west-2"``
        - "bucket": specifies the bucket name
        - "objects": specifies the object in the bucket. A list/tuple of objects can be provided.
        - "aws_access_key": the AWS access key (optional). It overrides ``aws_access_key``. Only used when ``anon=False``.
        - "aws_secret_access_key": the AWS secret access key (optional). It overrides ``aws_secret_access_key``. Only used when ``anon=False``.
        - "aws_token": the AWS token (optional). It overrides ``aws_token``. Only used when ``anon=False``.


  An object can be:

    - the name of the object as a str
    - a dict in the following format:

      .. code-block::

          {"object": name, "parts": parts}

      where the optional "parts" can specify the :ref:`parts <parts>` (byte ranges) to read.


  The following examples retrieve GRIB data from a publicly available bucket on the European Weather Cloud (EWC).

  .. code-block:: python

    >>> import earthkit.data as ekd
    >>> req = {
    ...     "endpoint": "object-store.os-api.cci1.ecmwf.int",
    ...     "bucket": "earthkit-test-data-public",
    ...     "objects": "test6.grib",
    ... }
    >>> fl = ekd.from_source("s3", req, anon=True).to_fieldlist()
    >>> fl.ls()
      centre shortName    typeOfLevel  level  dataDate  dataTime stepRange dataType  number    gridType
    0   ecmf         t  isobaricInhPa   1000  20180801      1200         0       an       0  regular_ll
    1   ecmf         u  isobaricInhPa   1000  20180801      1200         0       an       0  regular_ll
    2   ecmf         v  isobaricInhPa   1000  20180801      1200         0       an       0  regular_ll
    3   ecmf         t  isobaricInhPa    850  20180801      1200         0       an       0  regular_ll
    4   ecmf         u  isobaricInhPa    850  20180801      1200         0       an       0  regular_ll
    5   ecmf         v  isobaricInhPa    850  20180801      1200         0       an       0  regular_ll


  .. code-block:: python

    >>> req = {
    ...     "endpoint": "object-store.os-api.cci1.ecmwf.int",
    ...     "bucket": "earthkit-test-data-public",
    ...     "objects": [
    ...         {"object": "test6.grib", "parts": (0, 240)},
    ...         {"object": "tuv_pl.grib", "parts": (2400, 240)},
    ...     ],
    ... }
    >>>
    >>> fl = ekd.from_source("s3", req, anon=True).to_fieldlist()
    >>> fl.ls()
      centre shortName    typeOfLevel  level  dataDate  dataTime stepRange dataType  number    gridType
    0   ecmf         t  isobaricInhPa   1000  20180801      1200         0       an       0  regular_ll
    1   ecmf         u  isobaricInhPa    500  20180801      1200         0       an       0  regular_ll


  Further examples:

      - :ref:`/tutorials/source/s3.ipynb`


.. _data-sources-sql:

sql
---

.. py:function:: from_source("sql", url, sql)
  :noindex:

  The ``sql`` source reads the result of an SQL query from any database supported by `SQLAlchemy <https://www.sqlalchemy.org/>`_. Requires the ``sql`` optional dependency, plus the database driver (e.g. ``psycopg`` for PostgreSQL). The database is only accessed when the data is converted.

  .. warning::
    ⚠️ This source is **experimental** and may change in future versions without
    warning.

  :param str url: the `SQLAlchemy database URL <https://docs.sqlalchemy.org/en/20/core/engines.html#database-urls>`_, e.g. ``"postgresql://user:password@host/db"`` or ``"sqlite:///path/to/file.db"``
  :param str sql: an SQL query, e.g. ``"SELECT * FROM stations"``. Use ``:name`` placeholders for parameters and pass their values with ``params``, e.g. ``to_pandas(params={"name": value})``

  The data can be converted with:

  - ``to_pandas(**kwargs)``: uses :func:`pandas.read_sql_query`, ``kwargs`` are passed to it (except ``chunksize``, which is not supported)
  - ``to_geopandas(geom_col="geom", **kwargs)``: uses :func:`geopandas.read_postgis`, ``kwargs`` are passed to it. The geometry column must be in WKB format. ``chunksize`` is not supported.

  .. code-block:: python

      import earthkit.data as ekd

      ds = ekd.from_source(
          "sql",
          "postgresql://user:password@host/db",
          "SELECT * FROM stations WHERE country = 'DE'",
      )
      df = ds.to_pandas()

  Further examples:

      - :ref:`/tutorials/source/sql_source.ipynb`
      - :ref:`/tutorials/sql/sql.ipynb`


.. _data-sources-wekeo:

wekeo
-----

.. py:function:: from_source("wekeo", dataset, *args, request=None, prompt=True, skip_unknown_warning=None, **kwargs)
  :noindex:

  Retrieve data from the `WEkEO`_ service.

  `WEkEO`_ is the Copernicus DIAS reference service for environmental data and virtual processing environments. The ``wekeo`` source provides access to `WEkEO`_ using the WEkEO grammar. The retrieval is based on the hda_ Python API.

  :param str dataset: The name of the WEkEO dataset
  :param tuple \*args: Positional arguments representing request dictionaries. Each item can be dictionary or
          a list/tuple of dictionaries. Specifying the request this way is still accepted but is discouraged, use ``request`` instead.
  :param request: Specify the request as a dictionary or a list/tuple of dicts. This is the recommended way to specify the request. *New in version 0.18.0*
  :type request: dict, list/tuple of dicts, None
  :param bool prompt: If ``True``, it can offer a prompt to specify the credentials for hda_ and write them into the default RC file ``~/.hdarc``. The prompt only appears when:

    - no hda_ RC file exists at the default location ``~/.hdarc``
    - no hda_ RC file exists at the location specified via the ``HDA_RC`` environment variable
    - no credentials specified via the ``HDA_USER`` and ``HDA_PASSWORD`` environment variables
  :param skip_unknown_warning: If ``True``, the warning stating that a retrieved file has an unknown file type and no reader is available for it is not logged. Applies to all the files that cannot be read, including the members of archive formats such as ``.zip``, ``.tar`` or ``.tar.gz``, even when these are nested. These files are still skipped, they just do not generate a warning. Default is ``None``. ``None`` means that the warning is logged, ``True`` hides it, while ``False`` logs it. *New in version 1.4.0*
  :type skip_unknown_warning: bool or None
  :param dict \*\*kwargs: Other keyword arguments specifying the request. Specifying the request this way is still accepted but is discouraged, use ``request`` instead.

  .. include:: ../misc/request_args.rst

  The following example retrieves Normalized Difference Vegetation Index data derived from EO satellite imagery in NetCDF format:

  .. code-block:: python

      import earthkit.data as ekd

      d = ekd.from_source(
          "wekeo",
          "EO:CLMS:DAT:CLMS_GLOBAL_BA_300M_V3_MONTHLY_NETCDF",
          request={
              "dataset_id": "EO:CLMS:DAT:CLMS_GLOBAL_BA_300M_V3_MONTHLY_NETCDF",
              "startdate": "2019-01-01T00:00:00.000Z",
              "enddate": "2019-01-01T23:59:59.999Z",
          },
      )


  Data downloaded from WEkEO is stored in the the :ref:`cache <caching>`.

  To access data from WEkEO, you will need to register and set up the Harmonized Data Access (HDA) API client. The process is described `here <https://help.wekeo.eu/en/articles/6751608-what-is-the-hda-api-python-client-and-how-to-use-it>`_.

  Further examples:

      - :ref:`/tutorials/source/wekeo.ipynb`


.. _data-sources-wekeo-cds:

wekeo-cds
---------

*Added in version 1.2.0 replacing the deprecated* ``wekeocds`` *source.*

.. py:function:: from_source("wekeo-cds", dataset, *args, request=None, prompt=True, skip_unknown_warning=None, **kwargs)
  :noindex:

  Retrieve data from the `Copernicus Climate Data Store`_ (CDS) datasets via the `WEkEO`_ service.

  `WEkEO`_ is the Copernicus DIAS reference service for environmental data and virtual processing environments. The ``wekeo-cds`` source provides access to `Copernicus Climate Data Store`_ (CDS) datasets served on `WEkEO`_ using the `cdsapi`_ grammar. The retrieval is based on the hda_ Python API.

  :param str dataset: The name of the WEkEO dataset
  :param tuple \*args: Positional arguments representing request dictionaries. Each item can be dictionary or
          a list/tuple of dictionaries. Specifying the request this way is still accepted but is discouraged, use ``request`` instead.
  :param request: Specify the request as a dictionary or a list/tuple of dicts. This is the recommended way to specify the request. *New in version 0.18.0*
  :type request: dict, list/tuple of dicts, None
  :param bool prompt: If ``True``, it can offer a prompt to specify the credentials for hda_ and write them into the default RC file ``~/.hdarc``. The prompt only appears when:

    - no hda_ RC file exists at the default location ``~/.hdarc``
    - no hda_ RC file exists at the location specified via the ``HDA_RC`` environment variable
    - no credentials specified via the ``HDA_USER`` and ``HDA_PASSWORD`` environment variables
  :param skip_unknown_warning: If ``True``, the warning stating that a retrieved file has an unknown file type and no reader is available for it is not logged. Applies to all the files that cannot be read, including the members of archive formats such as ``.zip``, ``.tar`` or ``.tar.gz``, even when these are nested. These files are still skipped, they just do not generate a warning. Default is ``None``. ``None`` means that the warning is logged, ``True`` hides it, while ``False`` logs it. *New in version 1.4.0*
  :type skip_unknown_warning: bool or None
  :param dict \*\*kwargs: Other keyword arguments specifying the request. Specifying the request this way is still accepted but is discouraged, use ``request`` instead.

  .. include:: ../misc/request_args.rst

  The following example retrieves ERA5 surface data for multiple days in GRIB format:

  .. code-block:: python

      import earthkit.data as ekd

      d = ekd.from_source(
          "wekeo-cds",
          "EO:ECMWF:DAT:REANALYSIS_ERA5_SINGLE_LEVELS_MONTHLY_MEANS_MONTHLY_MEANS",
          request=dict(
              variable=["2m_temperature", "mean_sea_level_pressure"],
              product_type=["monthly_averaged_reanalysis_by_hour_of_day"],
              year=["2012"],
              month=["12"],
              time=["11:00"],
              data_format="grib",
              download_format="zip",
          ),
      )

  Data downloaded from WEkEO is stored in the the :ref:`cache <caching>`.

  To access data from WEkEO, you will need to register and set up the Harmonized Data Access (HDA) API client. The process is described `here <https://help.wekeo.eu/en/articles/6751608-what-is-the-hda-api-python-client-and-how-to-use-it>`_.

  Further examples:

      - :ref:`/tutorials/source/wekeo.ipynb`


.. _data-sources-wekeocds-deprecated:

wekeocds
---------

This is a deprecated source since version 1.2.0 and will be removed in a future release. Please use the :ref:`data-sources-wekeo-cds` source instead.

.. _data-sources-zarr:

zarr
--------

.. py:function:: from_source("zarr", path)
  :noindex:

  *New in version 0.15.0*

  Read data from a `Zarr <https://zarr.readthedocs.io/en/stable/>`_  store.

  Internally the data is loaded via the :py:meth:`xarray.open_zarr` method,  so only Zarr data supported by Xarray can be accessed. Requires ``zarr >= 3`` version.

  :param str path: Path or URL to the Zarr store


.. _data-sources-zenodo:

zenodo
--------

.. py:function:: from_source("zenodo", identifier, filter=None, skip_unknown_warning=None, **kwargs)
  :noindex:

  *New in version 1.4.0*

  `Zenodo <https://zenodo.org/>`_ is an open repository for research data and related information.
  The ``zenodo`` source provides access to files attached to a Zenodo record via the Zenodo API.

  :param identifier: a record ID, URL or DOI.
  :type identifier: int, str
  :param filter: the files to select from the record. Accepts a glob pattern that is matched against the file names in the record, a callable or an explicit list of file names to select. A callable is called with each file name in the record and should return a boolean. By default, all files in the record are selected.
  :type filter: str, callable, sequence of str, None
  :param skip_unknown_warning: If ``True``, the warning stating that a downloaded file has an unknown file type and no reader is available for it is not logged. Applies to all the files that cannot be read, including the members of archive formats such as ``.zip``, ``.tar`` or ``.tar.gz``, even when these are nested. These files are still skipped, they just do not generate a warning. Passed to the underlying :ref:`url source <data-sources-url>`. Default is ``None``. ``None`` means that the warning is logged, ``True`` hides it, while ``False`` logs it. *New in version 1.4.0*
  :type skip_unknown_warning: bool or None
  :param dict \*\*kwargs: other keyword arguments passed to the :ref:`url <data-sources-url>` source.


.. _MARS catalog: https://apps.ecmwf.int/archive-catalogue/
.. _MARS user documentation: https://confluence.ecmwf.int/display/UDOC/MARS+user+documentation
.. _web API: https://www.ecmwf.int/en/forecasts/access-forecasts/ecmwf-web-api

.. _Copernicus Climate Data Store: https://cds.climate.copernicus.eu/
.. _Copernicus Atmosphere Data Store: https://ads.atmosphere.copernicus.eu/
.. _CEMS Early Warning Data Store: https://ewds.climate.copernicus.eu/
.. _cdsapi: https://pypi.org/project/cdsapi/
.. _ecmwf-datastores-client: https://pypi.org/project/ecmwf-datastores-client/
.. _Copernicus Marine Service: https://marine.copernicus.eu/
.. _copernicusmarine: https://pypi.org/project/copernicusmarine/
.. _Copernicus Marine Toolbox documentation: https://copernicusmarine.readthedocs.io/
.. _CDS_knowledge base: https://confluence.ecmwf.int/pages/viewpage.action?pageId=151530614
.. _ADS_knowledge base: https://confluence.ecmwf.int/pages/viewpage.action?pageId=151530675

.. _ECMWF open data: https://www.ecmwf.int/en/forecasts/datasets/open-data

.. _WEkEO: https://www.wekeo.eu/
.. _hda: https://pypi.org/project/hda

.. _polytope-client: https://pypi.org/project/polytope-client

.. _aws credentials: http://boto3.readthedocs.io/en/latest/guide/configuration.html#configuring-credentials

.. _multiurl: https://github.com/ecmwf/multiurl
