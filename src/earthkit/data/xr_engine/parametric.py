# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

"""Attach the CF hybrid sigma-pressure parametric vertical coordinate to the datasets built by the engine.

The work is split into two steps because the datasets are built in several stages:

1. :func:`collect_level_dims` is called before the data variables are built (building a
   variable may release its source fields). It reads the level type and the hybrid coefficients from
   the first field of each variable that has a level dimension.
2. :func:`add_hybrid_coordinates` is called on the final dataset (after the dimensions were renamed) and
   adds the coordinate to every level dimension that qualifies. It also finds the surface pressure for
   the ``ps`` term of the formula (see :func:`add_hybrid_coordinates`).
"""

import logging
import warnings
from typing import NamedTuple, Optional

import numpy as np

LOG = logging.getLogger(__name__)

_HYBRID = "hybrid"

# standard names of the variables that can provide the surface pressure of the formula. The one of the
# logarithm of surface pressure is not (yet) in the CF standard name table, the GRIB lnsp gets it from
# the parameter component (see earthkit.data.field.grib.parameter).
_SP_STANDARD_NAME = "surface_air_pressure"
_LNSP_STANDARD_NAME = "logarithm_of_surface_air_pressure"

# default name of the coordinate computed from lnsp and of the missing surface pressure variable
_PS_NAME = "ps"


class _VarInfo(NamedTuple):
    """Information about a data variable on a level dimension, collected before the build."""

    # name of the variable in the final dataset
    name: str
    level_type: Optional[str]
    # (A, B) half level coefficients as arrays, None when not available
    coefficients: Optional[tuple]


def _get_coefficients(vertical):
    try:
        coeffs = vertical.coefficients()
    except Exception:
        LOG.debug("Could not read the vertical coefficients", exc_info=True)
        return None

    if coeffs is None:
        return None

    try:
        if len(coeffs) != 2:
            return None
        return tuple(np.asarray(x, dtype=np.float64) for x in coeffs)
    except (TypeError, ValueError):
        return None


def collect_level_dims(var_builders, tensor_coords, rename_variable):
    """Collect the information needed to encode the hybrid coordinate of each level dimension.

    Parameters
    ----------
    var_builders: dict
        Mapping from the variable name to a :class:`VariableBuilder`.
    tensor_coords: dict
        Mapping from the (not yet renamed) dimension name to a :class:`Coord`.
    rename_variable: callable
        Gives the name in the final dataset for a variable name in ``var_builders``.

    Returns
    -------
    dict
        Mapping from the not yet renamed level dimension name to the list of :class:`_VarInfo` of the
        variables that have the dimension. The coefficients are read from the first field of each variable
        only, and only for variables with hybrid level type.
    """
    from .coord import LevelCoord

    result = {}
    for name, vb in var_builders.items():
        level_dims = [d for d in vb.var_dims if isinstance(tensor_coords.get(d), LevelCoord)]
        if not level_dims:
            continue

        vertical = vb.tensor.source[0].vertical
        level_type = vertical.level_type()
        coeffs = _get_coefficients(vertical) if level_type == _HYBRID else None
        info = _VarInfo(rename_variable(name), level_type, coeffs)
        for d in level_dims:
            result.setdefault(d, []).append(info)
    return result


def _final_name(profile, dim):
    """Return the name of ``dim`` in the dataset after the renaming done by ``profile``."""
    import xarray

    ds = profile.rename_dataset_dims(xarray.Dataset(coords={dim: [0]}))
    return next(iter(ds.dims))


def _hybrid_model(dim, infos, levels, ps_name):
    """Return the model for the level dimension or None when it does not qualify.

    ``ps_name`` is the name of the variable the ``ps`` term of the formula refers to.
    """
    from earthkit.data.field.cf import AtmosphereHybridSigmaPressureCoordinate

    if any(x.level_type != _HYBRID for x in infos):
        LOG.debug("Level dimension %s is not only used by hybrid levels, no CF hybrid coordinate added", dim)
        return None

    if any(x.coefficients is None for x in infos):
        LOG.debug("Hybrid levels of dimension %s have no coefficients, no CF hybrid coordinate added", dim)
        return None

    A, B = infos[0].coefficients
    for x in infos[1:]:
        if not (np.array_equal(A, x.coefficients[0]) and np.array_equal(B, x.coefficients[1])):
            LOG.warning(
                "The hybrid level coefficients of the variables on dimension %s differ, no CF hybrid coordinate added",
                dim,
            )
            return None

    try:
        return AtmosphereHybridSigmaPressureCoordinate.from_half_levels(A, B, levels=levels, ps_name=ps_name)
    except ValueError as e:
        LOG.warning("Cannot create the CF hybrid coordinate for dimension %s: %s", dim, e)
        return None


def _name_candidates(name):
    yield name
    i = 1
    while True:
        yield f"{name}_{i}"
        i += 1


def _free_name(dataset, name):
    """Return ``name``, or ``name_1``, ``name_2``, ... if it is used, that is not used in ``dataset``.

    Variable, coordinate and dimension names are all taken.
    """
    taken = set(dataset.variables) | set(dataset.dims)
    return next(x for x in _name_candidates(name) if x not in taken)


def _level_type_dims(profile):
    """Return the names in the final dataset of the level type dimensions of ``profile``.

    The dimensions are the active :class:`LevelTypeDim` objects of ``profile.dims``, and their names are
    the ones after the renaming, so the names are not guessed. A level type dimension is only in the
    dataset when it is kept, e.g. when it has one value and ``squeeze`` is False or it is in ``ensure_dims``.
    """
    from .dim import LevelTypeDim

    return {_final_name(profile, d.key) for d in profile.dims.to_list() if d.active and isinstance(d, LevelTypeDim)}


def _find_surface_pressure(dataset, dim, var_dims, ignore_dims=()):
    """Find the surface pressure variable that goes with the hybrid level variables of a level dimension.

    The candidates are the data variables with the ``standard_name`` attribute of the surface pressure
    (:data:`_SP_STANDARD_NAME`) or of the logarithm of the surface pressure (:data:`_LNSP_STANDARD_NAME`).
    A candidate matches when its dimensions are those of every hybrid level variable without the level
    dimension ``dim`` and without the dimensions in ``ignore_dims`` (in the same order). Inside a dataset a
    coordinate name has one set of values, so equal dimensions mean equal coordinates. The logarithm is
    preferred and the first match in the order of the dataset is used.

    Parameters
    ----------
    dataset: xarray.Dataset
        The dataset, before the vertical coordinate is added.
    dim: str
        The name of the level dimension.
    var_dims: iterable of tuple
        The dimensions of the hybrid level variables on ``dim``.
    ignore_dims: iterable of str
        The names of the other vertical dimensions of the hybrid level variables, i.e. the level type
        dimension. The surface pressure does not have them.

    Returns
    -------
    tuple or None
        ``(standard_name, variable name)`` of the match or None.
    """
    skip = {dim, *ignore_dims}
    expected = {tuple(d for d in dims if d not in skip) for dims in var_dims}
    if len(expected) != 1:
        return None
    expected = next(iter(expected))

    found = {}
    for name in dataset.data_vars:
        var = dataset.variables[name]
        standard_name = var.attrs.get("standard_name")
        if (
            isinstance(standard_name, str)
            and standard_name in (_LNSP_STANDARD_NAME, _SP_STANDARD_NAME)
            and standard_name not in found
            and var.dims == expected
        ):
            found[standard_name] = name

    for standard_name in (_LNSP_STANDARD_NAME, _SP_STANDARD_NAME):
        if standard_name in found:
            return standard_name, found[standard_name]
    return None


def _exp(x):
    """Return the exponential of the logarithm of the surface pressure."""
    return np.exp(x)


def _surface_pressure_from_lnsp(lnsp_name, lnsp, lazy):
    """Return the variable ``exp(lnsp)``, i.e. the surface pressure in Pa.

    It has the dimensions and the dtype of ``lnsp``. When ``lazy`` is True nothing is computed here, the
    exponential is applied when the values are read (and the values of ``lnsp`` are read again).
    """
    import xarray

    attrs = {
        "standard_name": _SP_STANDARD_NAME,
        "units": "Pa",
        "long_name": "surface air pressure",
        "comment": f"computed as exp({lnsp_name})",
    }

    lazy_elemwise_func = None
    if lazy:
        try:
            # semi-private xarray function, so it may be missing
            from xarray.coding.variables import lazy_elemwise_func
        except ImportError:
            LOG.debug("Cannot compute the surface pressure lazily, it is computed now", exc_info=True)

    if lazy_elemwise_func is not None:
        # _data is the lazily indexed array of the backend (lazy_load=True)
        data = lazy_elemwise_func(lnsp._data, _exp, lnsp.dtype)
    else:
        data = _exp(lnsp.data)

    return xarray.Variable(lnsp.dims, data, attrs)


def add_hybrid_coordinates(dataset, level_dims, profile):
    """Add the CF hybrid sigma-pressure coordinate to the qualifying level dimensions of a dataset.

    The coordinate (``ap``, ``b``, ``p0``, bounds and ``formula_terms``) is added as coordinates, so the
    data variables are unchanged. The level values remain the model level numbers.

    The ``ps`` term of the ``formula_terms`` is filled from a surface pressure variable of the dataset,
    which is found by its ``standard_name`` attribute and must have the dimensions of the hybrid level
    variables without the level dimension and without the level type dimension, which the hybrid level
    variables keep when it has one value only and ``squeeze`` is False or it is in ``ensure_dims`` (see
    :func:`_find_surface_pressure`):

    - if the logarithm of the surface pressure (``logarithm_of_surface_air_pressure``) is found, the new
      coordinate ``ps`` is added with the values ``exp(lnsp)``. It is computed lazily when ``profile.lazy_load``
      is True and immediately otherwise. The ``ps`` term refers to it.
    - otherwise, if the surface pressure (``surface_air_pressure``) is found, the ``ps`` term refers to it.
      Nothing is added.
    - otherwise the ``ps`` term refers to a variable that is not in the dataset and a :class:`UserWarning` is
      emitted for the level dimension.

    The names of the new variable and of the missing variable are ``ps``, or ``ps_1``, ``ps_2``, ... when
    the name is used in the dataset.

    Parameters
    ----------
    dataset: xarray.Dataset
        The final dataset, i.e. after the dimensions were renamed.
    level_dims: dict
        The output of :func:`collect_level_dims`.
    profile: Profile
        The profile used to build the dataset.

    Returns
    -------
    xarray.Dataset
        ``dataset`` if nothing was added, otherwise a new dataset.
    """
    from earthkit.data.field.cf import add_parametric_vertical

    for dim, infos in level_dims.items():
        if not infos or infos[0].level_type != _HYBRID:
            continue

        name = _final_name(profile, dim)
        if name not in dataset.dims or dataset.variables[name].dims != (name,):
            continue

        var_dims = [dataset.variables[x.name].dims for x in infos if x.name in dataset.variables]
        if not var_dims:
            continue

        found = _find_surface_pressure(dataset, name, var_dims, _level_type_dims(profile))
        kind, source = found if found is not None else (None, None)

        # name of the variable the ps term refers to
        if kind == _SP_STANDARD_NAME:
            ps_name = source
        else:
            ps_name = _free_name(dataset, _PS_NAME)

        model = _hybrid_model(name, infos, dataset.variables[name].values, ps_name)
        if model is None:
            continue

        if kind is None:
            warnings.warn(
                f"No variable with the standard_name {_SP_STANDARD_NAME!r} or {_LNSP_STANDARD_NAME!r} and the "
                f"dimensions of the hybrid level variables without {name!r} and the level type dimension was "
                f"found for the hybrid level dimension {name!r}. The 'ps' term of the formula_terms of the "
                f"parametric vertical coordinate refers to the missing variable {ps_name!r}.",
                UserWarning,
                stacklevel=2,
            )
        elif kind == _LNSP_STANDARD_NAME:
            ps_var = _surface_pressure_from_lnsp(source, dataset.variables[source], profile.lazy_load)
            dataset = dataset.assign_coords({ps_name: ps_var})

        dataset = add_parametric_vertical(dataset, model, name)

    return dataset
