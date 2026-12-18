# (C) Copyright 2026 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

"""In-memory model of the CF ``atmosphere_hybrid_sigma_pressure_coordinate``."""

import logging
import warnings

import numpy as np

from .parametric_vertical import ParametricVerticalCoordinate, get_cf_attribute, register_parametric_vertical

LOG = logging.getLogger(__name__)


def _as_float_array(value, name, ndim, shape=None):
    try:
        arr = np.array(value, dtype=np.float64)
    except (TypeError, ValueError) as e:
        raise ValueError(f"{name} must be a numeric array: {e}") from e

    if arr.ndim != ndim:
        raise ValueError(f"{name} must be a {ndim}D array, got shape {arr.shape}")

    if shape is not None and arr.shape != shape:
        raise ValueError(f"{name} must have shape {shape}, got {arr.shape}")

    arr.setflags(write=False)
    return arr


def _as_levels(levels, name="levels"):
    """Convert ``levels`` to a 1D int64 array, rejecting non-integer values and duplicates."""
    try:
        arr = np.asarray(levels)
        if arr.dtype.kind not in "iu":
            f = arr.astype(np.float64)
            if not np.all(np.isfinite(f)) or not np.all(f == np.round(f)):
                raise ValueError("values must be integers")
            arr = f
        arr = np.array(arr, dtype=np.int64)
    except (TypeError, ValueError) as e:
        raise ValueError(f"{name} must be an array of integers: {e}") from e

    if arr.ndim != 1:
        raise ValueError(f"{name} must be a 1D array, got shape {arr.shape}")

    if len(np.unique(arr)) != len(arr):
        raise ValueError(f"{name} must not contain duplicates")

    arr.setflags(write=False)
    return arr


def _as_positive(value, what="positive"):
    """Return ``value`` as "down" or "up" (case-insensitive), raising ValueError for anything else."""
    if isinstance(value, str):
        v = value.strip().lower()
        if v in ("down", "up"):
            return v
    raise ValueError(f"{what} must be 'down' or 'up', got {value!r}")


# absolute tolerances of the surface / model top checks of the completeness rule
_B_TOLERANCE = 1e-9
_AP_TOLERANCE = 1e-6  # Pa

# default reference pressure (Pa) of the objects created by from_half_levels()
_DEFAULT_OUTPUT_P0 = 101325.0

# standard surface pressure (Pa) used to order the two vertices of the bounds cells in from_xarray()
_VERTEX_ORDER_PS = 101325.0


@register_parametric_vertical
class AtmosphereHybridSigmaPressureCoordinate(ParametricVerticalCoordinate):
    """CF ``atmosphere_hybrid_sigma_pressure_coordinate``.

    The pressure at (full) level ``k`` is ``p(k) = ap(k) + b(k) * ps`` where ``ps`` is the surface
    pressure. The dimensionless coordinate value is ``ap(k) / p0 + b(k)``.

    The model works on the full levels. The optional bounds hold the values on the two half
    levels that enclose each level, ordered in **level order**: ``(half level k-1, half level k)``
    for level ``k``. The level numbers increase in the ``positive`` direction, so for
    ``positive="down"`` (the IFS/GRIB convention) level 1 is at the top and the bounds are ordered
    ``(upper, lower)``, i.e. from the model top towards the surface; for ``positive="up"`` level 1 is
    at the bottom (the surface side) and the bounds are ordered ``(lower, upper)``. For levels
    computed with :meth:`from_half_levels` the bounds are the corresponding half level coefficients
    and the full level values are their mean (IFS convention).

    The level numbers are either known (``levels``) or unknown. Unknown level numbers can be given a
    provisional numbering (e.g. ``1..n`` by ascending coordinate value when decoded from a dataset
    with :meth:`from_xarray`; ``1..n`` in array order for an object created directly with
    ``levels=None``). The provisional numbering is only used to order the levels, it never counts as
    known level numbers.

    **Completeness rule.** The half level coefficients of the whole model are only rebuilt
    (:meth:`half_level_coefficients`) when the object proves that it holds the whole model: the bounds are
    available and contiguous in level order (:func:`numpy.allclose` with ``rtol=1e-12`` and ``atol=0``),
    the half level at the surface end (given by ``positive``: the last for "down") is the
    surface (``b == 1`` within 1e-9 and ``ap == 0`` within 1e-6 Pa) and either the levels are known
    and are exactly ``1..n`` or (provisional numbering) the half level at the other end is a
    model top: ``b == 0`` within 1e-9 and ``ap >= 0``. The top is not required to be at zero pressure,
    because it is not in every model (e.g. ``ap`` is 50 Pa at the top of the CMIP model CanESM5). A
    contiguous subset (e.g. a prefix or a suffix of the model) is therefore not rebuilt, except for the
    case of the accepted risk below. As the earthkit hybrid level type is positive down and the GRIB
    ``pv`` array is ordered from the top, ``positive="up"`` is never rebuilt. :meth:`level_numbers` uses
    the same evidence for unknown levels.

    **Accepted risk.** When the level numbers are unknown, a subset that holds the lowest levels of a
    model whose upper half levels have ``b == 0`` is taken for the whole model and numbered
    ``1..n``. For example in ERA5 L137 ``B`` is 0 on the half levels 0..53, so levels 30..137 without
    level numbers are numbered 1..108, while levels 100..137 or 136..137 are not. Pass the level
    numbers (``levels``) to avoid this. :meth:`provisional_top` returns the top half level that such a
    numbering relies on: a pressure that is too high for a model top is a sign of this risk.

    Parameters
    ----------
    ap: array-like
        Hybrid ``ap`` coefficient (Pa) on the levels, shape ``(n,)``.
    b: array-like
        Hybrid ``b`` coefficient (dimensionless) on the levels, shape ``(n,)``.
    ap_bnds: array-like, optional
        Bounds of ``ap``, shape ``(n, 2)``. Must be specified together with ``b_bnds``.
    b_bnds: array-like, optional
        Bounds of ``b``, shape ``(n, 2)``. Must be specified together with ``ap_bnds``.
    levels: array-like of int, optional
        Model level numbers (1-based) of the levels, shape ``(n,)``. Duplicates are not allowed.
    p0: float
        Reference pressure (Pa) used to compute the dimensionless coordinate values written by
        :meth:`encode`. 0 means that it is unknown (e.g. decoded from the ``a`` form without ``p0``);
        :meth:`encode` then raises ValueError, as it requires a positive ``p0``.
    ps_name: str or None
        Name of the surface pressure variable. None means it is not known (e.g. a dataset
        without a ``ps`` formula term). :meth:`encode` then leaves out the ``ps`` term, which CF takes
        as zero, and issues a warning unless ``names={"ps": None}`` is given.
    positive: str
        Direction in which the level numbers increase: "down" (level 1 at the top, the default) or "up"
        (level 1 at the bottom). Case-insensitive.

    Raises
    ------
    ValueError
        If the shapes of the arrays are not consistent, only one of the bounds is specified,
        ``levels`` has duplicates or ``positive`` is invalid.
    """

    STANDARD_NAME = "atmosphere_hybrid_sigma_pressure_coordinate"
    COMPUTED_STANDARD_NAME = "air_pressure"
    TERMS = ("a", "b", "ps", "p0", "ap")

    def __init__(self, ap, b, *, ap_bnds=None, b_bnds=None, levels=None, p0=100000.0, ps_name="ps", positive="down"):
        self._positive = _as_positive(positive)

        self._ap = _as_float_array(ap, "ap", 1)
        n = self._ap.shape[0]
        if n == 0:
            raise ValueError("At least one level is required")
        self._b = _as_float_array(b, "b", 1, (n,))

        if (ap_bnds is None) != (b_bnds is None):
            raise ValueError("ap_bnds and b_bnds must be specified together")

        if ap_bnds is not None:
            self._ap_bnds = _as_float_array(ap_bnds, "ap_bnds", 2, (n, 2))
            self._b_bnds = _as_float_array(b_bnds, "b_bnds", 2, (n, 2))
        else:
            self._ap_bnds = None
            self._b_bnds = None

        if levels is not None:
            self._levels = _as_levels(levels)
            if self._levels.shape != (n,):
                raise ValueError(f"levels must have shape {(n,)}, got {self._levels.shape}")
            self._provisional = None
        else:
            self._levels = None
            # provisional numbering of unknown levels: the array order is the level order unless
            # from_xarray() sets another one. It is kept apart from the known levels on purpose.
            self._provisional = np.arange(1, n + 1, dtype=np.int64)
            self._provisional.setflags(write=False)

        try:
            self._p0 = float(p0)
        except (TypeError, ValueError) as e:
            raise ValueError(f"p0 must be a number, got {p0!r}") from e

        if ps_name is not None and (not isinstance(ps_name, str) or not ps_name):
            raise ValueError(f"ps_name must be None or a non-empty str, got {ps_name!r}")
        self._ps_name = ps_name

    # ------------------------------------------------------------------
    # properties
    # ------------------------------------------------------------------

    @property
    def ap(self):
        """numpy.ndarray: Read-only ``ap`` coefficient (Pa) on the levels, shape ``(n,)``."""
        return self._ap

    @property
    def b(self):
        """numpy.ndarray: Read-only ``b`` coefficient on the levels, shape ``(n,)``."""
        return self._b

    @property
    def ap_bnds(self):
        """numpy.ndarray or None: Read-only bounds of ``ap``, shape ``(n, 2)``."""
        return self._ap_bnds

    @property
    def b_bnds(self):
        """numpy.ndarray or None: Read-only bounds of ``b``, shape ``(n, 2)``."""
        return self._b_bnds

    @property
    def levels(self):
        """numpy.ndarray or None: Read-only known model level numbers (1-based), shape ``(n,)``.

        None when the level numbers are unknown, even if a provisional numbering is used internally
        (see :meth:`level_numbers`).
        """
        return self._levels

    @property
    def positive(self):
        """str: Direction in which the level numbers increase, "down" or "up"."""
        return self._positive

    @property
    def p0(self):
        """float: Reference pressure (Pa)."""
        return self._p0

    @property
    def ps_name(self):
        """Str or None: Name of the surface pressure variable."""
        return self._ps_name

    def __len__(self):
        return self._ap.shape[0]

    def __repr__(self):
        return (
            f"{self.__class__.__name__}(n={len(self)}, levels={None if self._levels is None else self._levels.tolist()}"
            f", bounds={self._ap_bnds is not None}, p0={self._p0}, ps_name={self._ps_name!r}"
            f", positive={self._positive!r})"
        )

    # ------------------------------------------------------------------
    # creation
    # ------------------------------------------------------------------

    @classmethod
    def from_half_levels(cls, A, B, levels=None, positive="down", **kwargs):
        """Create the object from the hybrid half level coefficients.

        Parameters
        ----------
        A: array-like
            ``A`` coefficients (Pa) on the ``N+1`` half levels, ordered by level number: from the model
            top to the surface for ``positive="down"``, from the surface to the model top for
            ``positive="up"``.
        B: array-like
            ``B`` coefficients on the ``N+1`` half levels.
        levels: array-like of int, optional
            Model level numbers (1-based, within ``1..N``) to use, in any order. Default: ``1..N``.
            Level ``k`` lies between half levels ``k-1`` and ``k``: ``(upper, lower)`` for "down",
            ``(lower, upper)`` for "up".
        positive: str
            Direction in which the level numbers increase, "down" or "up" (case-insensitive).
        **kwargs
            Passed to the constructor (``p0``, ``ps_name``). Unlike the constructor, whose default ``p0`` is
            100000 Pa (the CMIP convention also used when a decoded dataset has no ``p0`` term), the default
            ``p0`` here is 101325 Pa, the standard atmosphere surface pressure used by the earthkit
            output.

        Returns
        -------
        AtmosphereHybridSigmaPressureCoordinate
            ``ap`` and ``b`` are the means of the two enclosing half level values, the bounds are the
            half level values themselves.

        Raises
        ------
        ValueError
            If ``A`` and ``B`` are not 1D arrays of the same length (at least 2), or ``levels`` has
            duplicates or values out of range, or ``positive`` is invalid.
        """
        positive = _as_positive(positive)
        A = _as_float_array(A, "A", 1)
        B = _as_float_array(B, "B", 1, A.shape)
        if A.shape[0] < 2:
            raise ValueError("A and B must have at least 2 elements")
        N = A.shape[0] - 1

        if levels is None:
            levels = np.arange(1, N + 1, dtype=np.int64)
        else:
            levels = _as_levels(levels)
            if levels.size == 0:
                raise ValueError("levels must not be empty")
            if levels.min() < 1 or levels.max() > N:
                raise ValueError(f"levels must be within 1..{N}, got {levels.tolist()}")

        ap_bnds = np.stack([A[levels - 1], A[levels]], axis=1)
        b_bnds = np.stack([B[levels - 1], B[levels]], axis=1)

        kwargs.setdefault("p0", _DEFAULT_OUTPUT_P0)

        return cls(
            ap_bnds.mean(axis=1),
            b_bnds.mean(axis=1),
            ap_bnds=ap_bnds,
            b_bnds=b_bnds,
            levels=levels,
            positive=positive,
            **kwargs,
        )

    # ------------------------------------------------------------------
    # conversion to earthkit objects
    # ------------------------------------------------------------------

    def _level_order(self):
        """Return the array indices sorted by level number (known or provisional), or None if unknown."""
        if self._levels is not None:
            return np.argsort(self._levels, kind="stable")
        if self._provisional is not None:
            return np.argsort(self._provisional, kind="stable")
        return None

    def _half_level_chain(self):
        """Return the half level ``(A, B)`` in level order from the bounds, or raise ValueError.

        The bounds must be available and contiguous in level order. Neither the surface nor the
        completeness of the model is checked here.
        """
        if self._ap_bnds is None:
            raise ValueError("Cannot rebuild half level coefficients: no bounds available")

        order = self._level_order()
        if order is None:
            raise ValueError("Cannot rebuild half level coefficients: the order of the levels is unknown")

        result = []
        for name, bnds in (("ap", self._ap_bnds), ("b", self._b_bnds)):
            bnds = bnds[order]
            # exact for coefficients that come from the same half levels, tolerance only absorbs rounding
            if not np.allclose(bnds[:-1, 1], bnds[1:, 0], rtol=1e-12, atol=0.0):
                raise ValueError(f"Cannot rebuild half level coefficients: {name} bounds are not contiguous")
            result.append(np.concatenate([bnds[:, 0], bnds[-1:, 1]]))

        return result[0], result[1]

    def _end_indices(self):
        """Return the indices ``(surface, top)`` of the half levels at the two ends of the model, in level order."""
        return (-1, 0) if self._positive == "down" else (0, -1)

    def _check_ends(self, A, B, top):
        """Check that the half level at the surface end is the surface and, if ``top``, the other end is a model top.

        The surface has ``ap == 0`` and ``b == 1``. A model top has ``b == 0`` and any ``ap >= 0``: the top
        of a hybrid model is not always at zero pressure (e.g. 50 Pa in the CMIP model CanESM5).
        """
        surface, other = self._end_indices()

        if not (abs(B[surface] - 1.0) <= _B_TOLERANCE and abs(A[surface]) <= _AP_TOLERANCE):
            raise ValueError(
                "Cannot rebuild half level coefficients: the half level at the surface end "
                f"(positive={self._positive!r}, index {surface}) is not the surface (ap=0, b=1): "
                f"ap={A[surface]}, b={B[surface]}. The levels may be a subset of the model"
            )

        if top and not (abs(B[other]) <= _B_TOLERANCE and A[other] >= -_AP_TOLERANCE):
            raise ValueError(
                "Cannot rebuild half level coefficients: the level numbers are unknown and the half level at "
                f"the other end (index {other}) is not a model top (b=0, ap>=0): "
                f"ap={A[other]}, b={B[other]}. The levels may be a subset of the model"
            )

    def _unknown_levels_evidence(self):
        """Return the half level ``(A, B)`` if the provisional numbering is supported, else raise ValueError.

        The evidence is: provisional numbering available, contiguous bounds, surface at the end given by
        ``positive`` and a model top (``b == 0``, any ``ap >= 0``) at the other end.
        """
        if self._provisional is None:
            raise ValueError("Cannot rebuild half level coefficients: the level numbers are unknown")
        A, B = self._half_level_chain()
        self._check_ends(A, B, top=True)
        return A, B

    def _half_levels(self):
        """Return the half level ``(A, B)`` arrays or raise ValueError explaining why it is not possible."""
        if self._positive != "down":
            raise ValueError(
                f"Cannot rebuild half level coefficients: positive={self._positive!r}. The hybrid level type is "
                "positive down and the coefficients are ordered from the model top"
            )

        if self._ap_bnds is None:
            raise ValueError("Cannot rebuild half level coefficients: no bounds available")

        if self._levels is not None:
            n = len(self)
            if not np.array_equal(np.sort(self._levels), np.arange(1, n + 1)):
                raise ValueError(
                    f"Cannot rebuild half level coefficients: levels must be exactly 1..N, got {self._levels.tolist()}"
                )
            A, B = self._half_level_chain()
            self._check_ends(A, B, top=False)
            return A, B

        return self._unknown_levels_evidence()

    def level_numbers(self):
        """Return the model level numbers of the levels, aligned with the array order of the object.

        Returns
        -------
        numpy.ndarray or None
            The known :attr:`levels` if they are known. Otherwise the provisional numbering
            (``1..n`` by ascending coordinate value when decoded with :meth:`from_xarray`) when the
            completeness evidence for unknown levels holds (contiguous bounds in level order, the surface at
            the end given by ``positive`` and a model top, i.e. ``b == 0`` with any ``ap >= 0``, at the other
            end), else None.

            Without level numbers a subset of a model whose upper half levels have ``b == 0`` cannot be told
            apart from the whole model, see the completeness rule of the class.
        """
        if self._levels is not None:
            return self._levels
        try:
            self._unknown_levels_evidence()
        except ValueError:
            return None
        return self._provisional

    def provisional_top(self):
        """Return the model top half level that the provisional numbering of unknown levels relies on.

        Returns
        -------
        tuple of float or None
            ``(ap, b)`` of the half level at the model top (``b`` is 0 within 1e-9, the pressure is ``ap``) when
            the level numbers are unknown and :meth:`level_numbers` returns the provisional numbering, for both
            values of ``positive``. None when the levels are known, or the evidence for the provisional
            numbering does not hold.

            A real model top is at a low pressure. A high ``ap`` means that the object may only hold the lowest
            levels of a model whose upper half levels have ``b == 0``, see the accepted risk in the class.
        """
        if self._levels is not None:
            return None
        try:
            A, B = self._unknown_levels_evidence()
        except ValueError:
            return None
        top = self._end_indices()[1]
        return float(A[top]), float(B[top])

    def half_level_coefficients(self):
        """Return the half level coefficients of the whole model.

        Raises
        ------
        ValueError
            If the half level coefficients cannot be rebuilt, see the completeness rule of the class.
            The message tells which condition failed.
        """
        A, B = self._half_levels()
        return A, B

    # ------------------------------------------------------------------
    # computation
    # ------------------------------------------------------------------

    def _p0_value(self, p0):
        p0 = self._p0 if p0 is None else p0
        try:
            valid = bool(np.isfinite(p0) and p0 > 0)
        except TypeError:
            valid = False
        if not valid:
            raise ValueError(f"p0={p0!r} is not a positive reference pressure, specify an explicit positive p0")
        return float(p0)

    # ------------------------------------------------------------------
    # xarray
    # ------------------------------------------------------------------

    def encode(self, *, level_dim="level", names=None):
        """Encode the coordinate into an :obj:`xarray.Dataset` following the CF conventions.

        The layout is:

        - the dimension coordinate ``level_dim`` holds the model level numbers (int64) and has exactly the
          attributes ``standard_name="model_level_number"``, ``long_name="model level number"``,
          ``units="1"`` and ``positive`` (the :attr:`positive` of the object)
        - the auxiliary coordinate ``eta`` (dimension ``level_dim``, float64) holds the dimensionless values
          ``ap / p0 + b`` and carries the CF attributes of the parametric vertical coordinate
          (``standard_name="atmosphere_hybrid_sigma_pressure_coordinate"``, ``long_name``, ``units``,
          ``positive``, ``axis``, ``computed_standard_name``, ``formula_terms`` and, when the object has
          bounds, ``bounds``)
        - the bounds ``eta_bnds`` (dimensions ``level_dim`` and the bounds dimension) hold
          ``ap_bnds / p0 + b_bnds`` and have their own ``formula_terms``. They are written when the object
          has bounds.

        The ``ap`` form of the formula is used: the pressure is ``ap(k) + b(k) * ps``. The surface pressure
        variable is only referred to in ``formula_terms``, it is not written into the dataset. The reference
        pressure :attr:`p0` is written as the scalar variable ``p0`` (units "Pa") and referred to by the ``p0``
        term of the ``formula_terms`` of both ``eta`` and its bounds, so that it is restored when the dataset is
        decoded with :meth:`from_xarray`. As ``eta`` is an auxiliary coordinate, its values are not required to
        be monotonic.

        Parameters
        ----------
        level_dim: str
            Name of the level dimension and of the level number coordinate variable.
        names: dict, optional
            Overrides the default names. The valid keys and their defaults are: "ap" (``"ap"``),
            "b" (``"b"``), "ap_bnds" (``"ap_bnds"``), "b_bnds" (``"b_bnds"``), "ps" (:attr:`ps_name`),
            "p0" (``"p0"``), "eta" (``"eta"``), "eta_bnds" (``"eta_bnds"``) and "bnds" (``"bnds"``,
            bounds dimension).

            When the surface pressure name is None (:attr:`ps_name` is None and ``names`` has no "ps" key) no
            ``ps`` term is written and a :class:`UserWarning` is issued (see below). The same happens when
            ``names["ps"]`` is None, but without the warning, as it is then an explicit choice. In the CF
            conventions a term that is omitted from ``formula_terms`` is assumed to be zero, so the readers
            of the dataset compute the pressure as ``p = ap``, which is not the pressure of the model levels
            unless the surface pressure is zero. Give the name of the surface pressure variable with
            ``names={"ps": name}`` to avoid it.

        Returns
        -------
        xarray.Dataset
            Dataset with the level number coordinate ``level_dim``, the auxiliary coordinate ``eta``, the
            variables ``ap``, ``b`` and ``p0`` and, when the object has bounds, ``ap_bnds``, ``b_bnds`` and
            ``eta_bnds`` (default names). The levels are written in ascending level number order (the known
            levels); the bounds are in level order.

        Raises
        ------
        ValueError
            If ``names`` has unknown keys, a name (including that of ``ps`` and ``p0``) is the same as
            another written name or dimension, the levels are unknown or :attr:`p0` is not positive.

        Warns
        -----
        UserWarning
            If the name of the surface pressure variable is unknown: :attr:`ps_name` is None and ``names``
            has no "ps" key. The ``ps`` term is then left out of the ``formula_terms``, which CF readers
            take as zero (``p = ap``, see ``names``). The dataset is the same as with ``names={"ps": None}``,
            which gives no warning.
        """
        import xarray as xr

        from .formula_terms import format_formula_terms

        if not isinstance(level_dim, str) or not level_dim:
            raise ValueError(f"level_dim must be a non-empty str, got {level_dim!r}")

        nm = {
            "ap": "ap",
            "b": "b",
            "ap_bnds": "ap_bnds",
            "b_bnds": "b_bnds",
            "ps": self._ps_name,  # None: no ps term is written, with a warning unless names has "ps"
            "p0": "p0",
            "eta": "eta",
            "eta_bnds": "eta_bnds",
            "bnds": "bnds",
        }
        if names:
            unknown = [k for k in names if k not in nm]
            if unknown:
                raise ValueError(f"Unknown keys in names: {unknown}. Valid keys: {list(nm)}")
            nm.update(names)

        for k, v in nm.items():
            if (v is not None or k != "ps") and (not isinstance(v, str) or not v):
                raise ValueError(f"names[{k!r}] must be a non-empty str, got {v!r}")

        if self._levels is None:
            raise ValueError("Cannot encode the coordinate: the level numbers are unknown")

        with_bounds = self._ap_bnds is not None

        # eta = ap / p0 + b requires a valid reference pressure (raises ValueError otherwise)
        p0 = self._p0_value(None)

        # variables that will be written must have distinct names. The surface pressure variable
        # is not written but it is referred to, so its name must not be one of the others either
        used = [level_dim, nm["ap"], nm["b"], nm["eta"], nm["p0"]]
        if with_bounds:
            used += [nm["ap_bnds"], nm["b_bnds"], nm["eta_bnds"], nm["bnds"]]
        if nm["ps"] is not None:
            used.append(nm["ps"])
        if len(set(used)) != len(used):
            raise ValueError(f"The names of the variables and dimensions must be distinct, got {used}")

        # an omitted term is zero in CF, so the ps term must not be dropped silently. names={"ps": None}
        # is the explicit opt-in
        if nm["ps"] is None and not (names and "ps" in names):
            warnings.warn(
                "The surface pressure variable is unknown (ps_name is None): the 'ps' term is omitted from "
                "formula_terms, so CF readers take it as zero and compute the pressure as ap only. "
                "Pass names={'ps': <name>} to refer to a surface pressure variable, or names={'ps': None} "
                "to omit it without this warning.",
                UserWarning,
                stacklevel=2,
            )

        # everything is written in level order, so that the values and the bounds follow the level numbers
        order = self._level_order()

        ap = self._ap[order]
        b = self._b[order]
        levels = self._levels[order].astype(np.int64)
        ap_bnds = self._ap_bnds[order] if with_bounds else None
        b_bnds = self._b_bnds[order] if with_bounds else None

        eta = ap / p0 + b

        terms = {"ap": nm["ap"], "b": nm["b"]}
        if nm["ps"] is not None:
            terms["ps"] = nm["ps"]
        terms["p0"] = nm["p0"]
        eta_attrs = {
            "standard_name": self.STANDARD_NAME,
            "long_name": "hybrid level",
            "units": "1",
            "positive": self._positive,
            "axis": "Z",
            "computed_standard_name": self.COMPUTED_STANDARD_NAME,
            "formula_terms": format_formula_terms(terms, order=("ap", "b", "ps", "p0")),
        }

        level_attrs = {
            "standard_name": "model_level_number",
            "long_name": "model level number",
            "units": "1",
            "positive": self._positive,
        }

        data_vars = {
            nm["ap"]: ((level_dim,), ap, {"long_name": "vertical coordinate formula term: ap(k)", "units": "Pa"}),
            nm["b"]: ((level_dim,), b, {"long_name": "vertical coordinate formula term: b(k)", "units": "1"}),
            nm["p0"]: (
                (),
                np.float64(p0),
                {
                    "units": "Pa",
                    "standard_name": "reference_air_pressure_for_atmosphere_vertical_coordinate",
                    "long_name": "vertical coordinate formula term: reference pressure",
                },
            ),
        }

        if with_bounds:
            bdims = (level_dim, nm["bnds"])
            eta_attrs["bounds"] = nm["eta_bnds"]
            bterms = {"ap": nm["ap_bnds"], "b": nm["b_bnds"]}
            if nm["ps"] is not None:
                bterms["ps"] = nm["ps"]
            bterms["p0"] = nm["p0"]
            data_vars[nm["ap_bnds"]] = (
                bdims,
                ap_bnds,
                {"long_name": "vertical coordinate formula term: ap(k+1/2)", "units": "Pa"},
            )
            data_vars[nm["b_bnds"]] = (
                bdims,
                b_bnds,
                {"long_name": "vertical coordinate formula term: b(k+1/2)", "units": "1"},
            )
            data_vars[nm["eta_bnds"]] = (
                bdims,
                ap_bnds / p0 + b_bnds,
                {"formula_terms": format_formula_terms(bterms, order=("ap", "b", "ps", "p0"))},
            )

        coords = {
            level_dim: ((level_dim,), levels, level_attrs),
            nm["eta"]: ((level_dim,), eta, eta_attrs),
        }

        ds = xr.Dataset(data_vars=data_vars, coords=coords)

        # CF: coordinate and bounds variables must not have a _FillValue
        for var in ds.variables.values():
            var.encoding["_FillValue"] = None

        return ds

    @classmethod
    def from_xarray(cls, ds, coord_name):
        """Create the object from the coordinate ``coord_name`` of ``ds``.

        The coordinate must have a ``formula_terms`` attribute. Two forms of the formula are
        accepted: the ``ap`` form (terms ``ap``, ``b``, ``ps``) and the ``a`` form (terms ``a``, ``b``,
        ``ps``, ``p0``), where ``ap = a * p0``. ``a`` and ``b`` must be dimensionless (units absent,
        "" or "1"); ``ap`` and ``p0`` must be pressures (units "Pa" or "hPa", absent units are
        taken as "Pa"). The ``ps`` variable is not read, only its name is kept as ``ps_name``.

        Omitted terms are zero as in the CF conventions: without ``b``, ``b`` is zero; without ``a``
        and ``ap``, ``ap`` is zero; with ``a`` but no ``p0``, ``ap`` is zero. The :attr:`p0` of the
        object is the value of the ``p0`` variable when there is a ``p0`` term (it is valid in both
        forms). Without a ``p0`` term it is 0 in the ``a`` form (the reference pressure is unknown, so
        :meth:`encode` cannot compute the dimensionless values) and the default 100000 Pa in the
        ``ap`` form (CMIP convention). An omitted term in the bounds only is not accepted (ValueError).

        The ``formula_terms`` and ``bounds`` attributes are also found when they are in the
        ``encoding`` of the variables, where :func:`xarray.decode_cf` and :func:`xarray.open_dataset`
        with ``decode_coords="all"`` move them.

        The bounds are read when the coordinate has a ``bounds`` attribute (CF section 7.1.4), by one of the two
        methods of the CF conventions:

        - the bounds variable has its own ``formula_terms`` (required by CF since version 1.7) with the same ``ps``
          and ``p0`` as the coordinate, referring to 2D term variables with a dimension of size 2
        - the bounds variable has no ``formula_terms`` (datasets before CF 1.7): the term variables of the
          coordinate have a ``bounds`` attribute that gives their 2D bounds variables, for ``ap`` or ``a``, and ``b``
          (the terms omitted in ``formula_terms`` are zero, also in the bounds). A bounds variable of a term that has no
          units has the units of the term variable. The level bounds variable is only validated.

        When both are present, the ``formula_terms`` of the bounds variable are used and a warning is logged
        for each term variable whose ``bounds`` attribute (when it is a string) differs from them (CF requires
        them to be consistent). If the bounds variable does not exist, or has no ``formula_terms`` and a vertical
        term variable has no (string) ``bounds`` attribute, the object is created without bounds and a warning
        is logged.

        The second method is optional and only for legacy datasets, so it never makes the decode fail: if any
        of its variables is invalid (missing, wrong dimensions or shape, non-finite values, wrong units, a
        layout that does not fit a scalar coordinate, an invalid level bounds variable, ...) the object is created
        without bounds and a warning that gives the reason is logged. The errors of the first method are
        raised (see below).

        The coordinate is 1D (``n`` levels) or scalar. A scalar coordinate (e.g. after selecting one level
        with :meth:`xarray.Dataset.isel`) is read as one level: ``n`` is 1, so the arrays have shape ``(1,)``
        and the bounds shape ``(1, 2)``, as the object is always 1D. The term variables of a scalar coordinate
        must then be scalars, and its bounds term variables and level bounds variable 1D of size 2.

        The ``positive`` attribute of the coordinate (also looked up in the encoding) gives the
        :attr:`positive` of the object ("down" or "up", case-insensitive); when it is missing "down" is
        used and a debug message is logged. The CF coordinate values increase in the ``positive``
        direction. The two vertices of each cell of the bounds are put in level order, so the bounds may
        be stored in either vertex order. The order is decided per cell from the physics, not from the
        values of the coordinate (which need not be monotonic): the pressures of the vertices are computed
        as ``ap_bnds + b_bnds * 101325`` (a standard surface pressure, whatever :attr:`p0` is), and the
        vertex pressures must increase from the first to the second vertex for ``positive="down"`` and
        decrease for ``positive="up"``, as the bounds written by :meth:`encode`. A cell whose vertices have
        equal pressures keeps its stored order. The ``ap_bnds`` and ``b_bnds`` terms are reordered
        together. The arrays of the object keep the order of the dataset.

        The level numbers are taken from the variable with ``standard_name="model_level_number"`` on
        the same dimension as the coordinate (the dimension coordinate in the layout written by
        :meth:`encode`, where ``coord_name`` is the auxiliary coordinate ``eta``; a scalar variable for a
        scalar coordinate). When there is none, they are taken from the
        coordinate values if they are all integers >= 1 and unique, otherwise they are unknown
        (:attr:`levels` is None). Unknown levels are numbered provisionally ``1..n`` by ascending
        coordinate value (whatever the order of the dataset; ``[1]`` for a scalar coordinate), which
        :meth:`level_numbers` returns when the completeness evidence holds (see the class).

        Parameters
        ----------
        ds: xarray.Dataset
            The dataset.
        coord_name: str
            Name of the coordinate variable.

        Raises
        ------
        ValueError
            If the coordinate is not found, is not 1D or scalar or has no valid ``formula_terms``, a term
            variable is missing, has invalid dimensions, shape or units, both ``a`` and ``ap`` are
            specified, the ``ps``/``p0`` terms of the bounds differ from those of the coordinate, with the
            first method a bounds term variable is missing or invalid or the level bounds variable is not a
            finite numeric array of shape ``(n, 2)`` (``(2,)`` for a scalar coordinate), or the ``positive``
            attribute is neither "down" nor "up".
        """
        from .formula_terms import parse_formula_terms

        if coord_name not in ds.variables:
            raise ValueError(f"Variable {coord_name!r} not found in dataset")

        coord = ds.variables[coord_name]
        formula_terms = get_cf_attribute(coord, "formula_terms")
        if formula_terms is None:
            raise ValueError(f"Variable {coord_name!r} has no formula_terms attribute")

        if coord.ndim > 1:
            raise ValueError(f"Variable {coord_name!r} must be 1D or scalar, got dims {coord.dims}")

        positive = get_cf_attribute(coord, "positive")
        if positive is None:
            LOG.debug("Variable %r has no positive attribute, taking it as 'down'", coord_name)
            positive = "down"
        else:
            positive = _as_positive(positive, f"The positive attribute of {coord_name!r}")

        # a scalar coordinate is one level
        dims = coord.dims
        n = coord.shape[0] if coord.ndim else 1

        terms = parse_formula_terms(formula_terms)
        _check_terms(terms, cls.TERMS, coord_name)
        ap, b, p0 = _decode_terms(ds, terms, dims, n, False)

        levels = _find_levels(ds, coord, dims)

        ap_bnds = b_bnds = None
        bnds_name = get_cf_attribute(coord, "bounds")
        if bnds_name is not None and not isinstance(bnds_name, str):
            LOG.warning("The bounds attribute of %r is not a str (%r), bounds are ignored", coord_name, bnds_name)
            bnds_name = None
        if bnds_name:
            bterms = inherit = None
            if bnds_name not in ds.variables:
                LOG.warning("Bounds variable %r of %r not found in dataset, bounds are ignored", bnds_name, coord_name)
            else:
                bnds_ft = get_cf_attribute(ds.variables[bnds_name], "formula_terms")
                if bnds_ft is None:
                    # second method of CF 7.1.4: the bounds are given by the term variables
                    bterms = _term_bounds_terms(ds, terms, coord_name, bnds_name)
                    inherit = terms
                else:
                    bterms = parse_formula_terms(bnds_ft)
                    _check_terms(bterms, cls.TERMS, bnds_name)
                    for t in ("ps", "p0"):
                        if bterms.get(t) != terms.get(t):
                            raise ValueError(
                                f"The {t!r} term of the bounds variable {bnds_name!r} ({bterms.get(t)!r}) differs "
                                f"from that of {coord_name!r} ({terms.get(t)!r})"
                            )
                    for what, keys in (("a/ap", ("a", "ap")), ("b", ("b",))):
                        if any(k in terms for k in keys) != any(k in bterms for k in keys):
                            raise ValueError(
                                f"The {what} term is specified for only one of {coord_name!r} and {bnds_name!r}"
                            )
                    _check_term_bounds_attributes(ds, terms, bterms, coord_name, bnds_name)

            if bterms is not None and inherit is None:
                ap_bnds, b_bnds = _decode_bounds(ds, bterms, bnds_name, dims, n, positive)
            elif bterms is not None:
                # second method: it is optional (legacy datasets), so a problem with it must not fail the decode
                try:
                    ap_bnds, b_bnds = _decode_bounds(ds, bterms, bnds_name, dims, n, positive, inherit)
                except ValueError as e:
                    LOG.warning(
                        "Invalid bounds given by the bounds attribute of the formula term variables of %r, "
                        "bounds are ignored: %s",
                        coord_name,
                        e,
                    )

        if p0 is not None:
            kwargs = {"p0": p0}
        elif "a" in terms:
            # the reference pressure is unknown: ap was taken as zero, no positive p0 can be assumed
            kwargs = {"p0": 0.0}
        else:
            kwargs = {}
        result = cls(
            ap,
            b,
            ap_bnds=ap_bnds,
            b_bnds=b_bnds,
            levels=levels,
            ps_name=terms.get("ps"),
            positive=positive,
            **kwargs,
        )

        if levels is None:
            # provisional numbering by ascending coordinate value, the arrays keep the dataset order
            result._provisional = _provisional_numbering(coord)

        return result


def _check_terms(terms, valid, name):
    unknown = [t for t in terms if t not in valid]
    if unknown:
        raise ValueError(f"Unknown formula_terms {unknown} in {name!r}, valid terms are {list(valid)}")

    if "a" in terms and "ap" in terms:
        raise ValueError(f"formula_terms of {name!r} must not contain both 'a' and 'ap'")


def _term_bounds_terms(ds, terms, coord_name, bnds_name):
    """Return the formula terms of the bounds from the ``bounds`` attributes of the term variables, or None.

    This is the second method of CF 7.1.4, for a level bounds variable without ``formula_terms``: the variable of each
    vertical term (``ap`` or ``a``, and ``b``) of the coordinate has a ``bounds`` attribute that gives the variable
    with the term at the vertices of the cells. The ``p0`` term is the same as for the coordinate. If a vertical term
    variable has no bounds (or there is no vertical term) a warning is logged and None is returned.
    """
    bterms = {t: terms[t] for t in ("p0",) if t in terms}
    vertical = [t for t in ("ap", "a", "b") if t in terms]
    missing = []
    for t in vertical:
        bounds = get_cf_attribute(ds.variables[terms[t]], "bounds")
        if isinstance(bounds, str) and bounds:
            bterms[t] = bounds
        else:
            missing.append(terms[t])

    if missing or not vertical:
        LOG.warning(
            "Bounds variable %r of %r has no formula_terms and the formula term variables %s have no bounds attribute, "
            "bounds are ignored",
            bnds_name,
            coord_name,
            missing or list(terms.values()),
        )
        return None
    return bterms


def _decode_bounds(ds, bterms, bnds_name, dims, n, positive, parents=None):
    """Return ``(ap_bnds, b_bnds)`` of shape ``(n, 2)`` from the formula terms ``bterms`` of the bounds.

    The level bounds variable ``bnds_name`` is validated and the two vertices of each cell are put in level order.
    ``parents`` is described in :func:`_decode_terms`. Raises ValueError if a variable is invalid.
    """
    # Every failure here must be a ValueError: for the second CF method (legacy datasets) from_xarray catches
    # only ValueError to ignore invalid bounds without failing the decode. The helpers below (_decode_terms,
    # _read_level_bounds and the readers they call) raise ValueError only; keep it so when changing them.
    ap_bnds, b_bnds, _ = _decode_terms(ds, bterms, dims, n, True, parents)

    # the level bounds variable is only validated, the vertex order is decided per cell
    # from the pressures at a standard surface pressure (not from the eta values, which
    # need not be monotonic)
    _read_level_bounds(ds, bnds_name, dims, n)
    p_bnds = ap_bnds + b_bnds * _VERTEX_ORDER_PS
    if positive == "down":
        swap = (p_bnds[:, 0] > p_bnds[:, 1])[:, None]
    else:
        swap = (p_bnds[:, 0] < p_bnds[:, 1])[:, None]
    if swap.any():
        ap_bnds = np.where(swap, ap_bnds[:, ::-1], ap_bnds)
        b_bnds = np.where(swap, b_bnds[:, ::-1], b_bnds)
    return ap_bnds, b_bnds


def _check_term_bounds_attributes(ds, terms, bterms, coord_name, bnds_name):
    """Log a warning for each term variable whose ``bounds`` attribute differs from the ``formula_terms`` of the bounds.

    CF 7.1.4 says that they must be consistent when both methods are used. The ``formula_terms`` of the level bounds
    variable (first method) are the ones that are used. A ``bounds`` attribute that is not a string cannot name a
    variable, it is ignored.
    """
    for t in ("ap", "a", "b"):
        if t in terms and t in bterms:
            bounds = get_cf_attribute(ds.variables[terms[t]], "bounds")
            if isinstance(bounds, str) and bounds != bterms[t]:
                LOG.warning(
                    "The bounds attribute of %r (%r) differs from the %r term of the bounds variable %r of %r (%r), "
                    "the latter is used",
                    terms[t],
                    bounds,
                    t,
                    bnds_name,
                    coord_name,
                    bterms[t],
                )


def _get_variable(ds, varname, term):
    if varname not in ds.variables:
        raise ValueError(f"Variable {varname!r} of formula term {term!r} not found in dataset")
    return ds.variables[varname]


def _units_factor(var, varname, term, pressure, parent=None):
    """Return the factor converting the values of ``var`` to Pa (pressure) or to dimensionless.

    A bounds variable without units has those of its ``parent`` variable (CF 7.1).
    """
    units = var.attrs.get("units")
    if units is None and parent is not None:
        units = parent.attrs.get("units")
    if units is not None:
        units = str(units).strip()

    if pressure:
        if units is None or units == "Pa":
            return 1.0
        if units == "hPa":
            return 100.0
        raise ValueError(
            f"Variable {varname!r} of formula term {term!r} must have pressure units (Pa or hPa), got {units!r}"
        )

    if units in (None, "", "1"):
        return 1.0
    raise ValueError(f"Variable {varname!r} of formula term {term!r} must be dimensionless, got units {units!r}")


def _read_values(var, varname, term):
    try:
        values = np.asarray(var.values, dtype=np.float64)
    except (TypeError, ValueError) as e:
        raise ValueError(f"Variable {varname!r} of formula term {term!r} is not numeric: {e}") from e
    if not np.all(np.isfinite(values)):
        raise ValueError(f"Variable {varname!r} of formula term {term!r} has missing or non-finite values")
    return values


def _read_on_levels(var, varname, term, what, dims, n, bounds):
    """Read ``var`` after checking that it has the layout of the level coordinate.

    The layout depends on ``dims``, the dimensions of the level coordinate, ``(dim,)`` or ``()`` (a scalar
    coordinate, one level, ``n`` is 1):

    - ``(dim,)``: ``var`` has the dimensions ``(dim,)``. A bounds variable is 2D with ``dim`` and a bounds
      dimension of size 2, in any order.
    - ``()``: ``var`` is a scalar. A bounds variable is 1D of size 2.

    ``what`` describes ``var`` in the error messages.

    Returns
    -------
    numpy.ndarray
        The values as a float array of shape ``(n,)``, or ``(n, 2)`` for bounds, with the level first.

    Raises
    ------
    ValueError
        If the layout or the shape is invalid or the values are not finite numbers.
    """
    if dims:
        dim = dims[0]
        valid = (var.ndim == 2 and dim in var.dims) if bounds else (var.dims == dims)
        expected = f"{2 if bounds else 1}D with dimension {dim!r}"
        shape = (n, 2) if bounds else (n,)
    else:
        valid = var.ndim == 1 if bounds else var.ndim == 0
        expected = "1D of size 2" if bounds else "a scalar"
        shape = (2,) if bounds else ()

    if not valid:
        raise ValueError(f"{what} must be {expected}, got dims {var.dims}")

    if dims and bounds and var.dims[0] != dim:
        var = var.transpose(dim, ...)

    values = _read_values(var, varname, term)
    if values.shape != shape:
        raise ValueError(f"{what} must have shape {shape}, got {values.shape}")

    # a scalar coordinate is one level
    return values.reshape((n, 2) if bounds else (n,))


def _read_term(ds, varname, term, dims, n, bounds, pressure, parent=None):
    """Read a term variable as an array of shape ``(n,)`` or ``(n, 2)`` (bounds), converted to Pa if a pressure.

    The layout of the variable is checked against the dimensions ``dims`` of the level coordinate, see
    :func:`_read_on_levels`. ``parent`` is the name of the variable that ``varname`` is the bounds of, if any.
    """
    var = _get_variable(ds, varname, term)
    factor = _units_factor(var, varname, term, pressure, ds.variables[parent] if parent else None)

    what = f"{'Bounds variable' if bounds else 'Variable'} {varname!r} of formula term {term!r}"
    return _read_on_levels(var, varname, term, what, dims, n, bounds) * factor


def _read_p0(ds, varname):
    var = _get_variable(ds, varname, "p0")
    factor = _units_factor(var, varname, "p0", True)
    if var.size != 1:
        raise ValueError(f"Variable {varname!r} of formula term 'p0' must be a scalar, got dims {var.dims}")
    value = float(_read_values(var, varname, "p0").reshape(-1)[0]) * factor
    if not value > 0:
        raise ValueError(f"Variable {varname!r} of formula term 'p0' must be positive, got {value}")
    return value


def _decode_terms(ds, terms, dims, n, bounds, parents=None):
    """Return ``(ap, b, p0)`` from the formula terms. ``p0`` is None when there is no ``p0`` term.

    ``ap`` and ``b`` have shape ``(n,)``, or ``(n, 2)`` for the bounds, also when the level coordinate is
    scalar (``dims == ()``, ``n`` is 1). The omitted terms are zero. ``parents`` maps the terms of the bounds to the
    variables that they are the bounds of (the formula terms of the coordinate), they give the units that the bounds
    variables do not have.
    """
    shape = (n, 2) if bounds else (n,)
    parents = parents or {}

    p0 = _read_p0(ds, terms["p0"]) if "p0" in terms else None

    if "ap" in terms:
        ap = _read_term(ds, terms["ap"], "ap", dims, n, bounds, True, parents.get("ap"))
    elif "a" in terms:
        a = _read_term(ds, terms["a"], "a", dims, n, bounds, False, parents.get("a"))
        if p0 is None:
            LOG.warning("Formula term 'a' used without 'p0': ap is taken as zero")
            ap = np.zeros(shape)
        else:
            ap = a * p0
    else:
        ap = np.zeros(shape)

    if "b" in terms:
        b = _read_term(ds, terms["b"], "b", dims, n, bounds, False, parents.get("b"))
    else:
        b = np.zeros(shape)

    return ap, b, p0


def _read_level_bounds(ds, varname, dims, n):
    """Read the level bounds variable as an array of shape ``(n, 2)`` (the level first).

    The layout of the variable is checked against the dimensions ``dims`` of the level coordinate, see
    :func:`_read_on_levels`.
    """
    var = _get_variable(ds, varname, "bounds")
    return _read_on_levels(var, varname, "bounds", f"Level bounds variable {varname!r}", dims, n, True)


def _provisional_numbering(coord):
    """Return the ranks ``1..n`` of the coordinate values (ascending), or None if they are not usable.

    A scalar coordinate is one level, the ranks are ``[1]``.
    """
    try:
        values = np.asarray(coord.values, dtype=np.float64).reshape(-1)
    except (TypeError, ValueError):
        return None

    if not np.all(np.isfinite(values)) or len(np.unique(values)) != len(values):
        return None

    ranks = np.empty(len(values), dtype=np.int64)
    ranks[np.argsort(values, kind="stable")] = np.arange(1, len(values) + 1)
    ranks.setflags(write=False)
    return ranks


def _find_levels(ds, coord, dims):
    """Return the level numbers as an array of shape ``(n,)``, or None if they are unknown.

    They are the values of the variable with ``standard_name="model_level_number"`` and the dimensions ``dims``
    of the level coordinate (a scalar variable for a scalar coordinate), else the values of the coordinate when
    they are all integers >= 1.
    """
    for name, var in ds.variables.items():
        if var.attrs.get("standard_name") == "model_level_number" and var.dims == dims:
            # a scalar coordinate is one level
            return _as_levels(_read_values(var, name, "model_level_number").reshape(-1), name)

    try:
        values = np.asarray(coord.values, dtype=np.float64).reshape(-1)
        if np.all(np.isfinite(values)) and np.all(values == np.round(values)) and np.all(values >= 1):
            return _as_levels(values)
    except (TypeError, ValueError):
        pass

    return None
