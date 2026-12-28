# (C) Copyright 2023 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import logging
import re

LOG = logging.getLogger(__name__)


class Remapping(dict):
    """Mapping of metadata key names to format strings used to build new keys."""

    # inherit from dict to make it serialisable
    def __init__(self, remapping):
        super().__init__(remapping)

        self.lists = {}
        for k, v in remapping.items():
            if isinstance(v, str):
                v = re.split(r"\{([^}]*)\}", v)
            self.lists[k] = v

    def __call__(self, func):
        if not self:
            return func

        class CustomJoiner:
            def format_name(self, x, **kwargs):
                if "default" not in kwargs:
                    kwargs["default"] = None
                return func(x, **kwargs)

            def format_string(self, x):
                return str(x)

            def join(self, args):
                return "".join(str(x) for x in args)

            @staticmethod
            def patch(patch, value):
                return patch(value)

        joiner = CustomJoiner()

        def wrapped(name, **kwargs):
            return self.substitute(name, joiner, **kwargs)

        return wrapped

    def substitute(self, name, joiner, **kwargs):
        if name in self.lists:
            if callable(self.lists[name]):
                return self.lists[name]()

            lst = []
            for i, bit in enumerate(self.lists[name]):
                if i % 2:
                    p = joiner.format_name(bit, **kwargs)
                    if p is not None:
                        lst.append(p)
                    else:
                        lst = lst[:-1]
                else:
                    lst.append(joiner.format_string(bit))
            return joiner.join(lst)
        return joiner.format_name(name, **kwargs)

    def components(self, name):
        if name in self.lists:
            if not callable(self.lists[name]):
                lst = []
                for i, bit in enumerate(self.lists[name]):
                    if i % 2 == 1:
                        lst.append(bit)
                return lst
        return []

    def exec(self, func, key, **kwargs):
        if key not in self.lists:
            return func(key, **kwargs)
        else:
            return self.substitute(key, func, **kwargs)

    def as_dict(self):
        return dict(self)


def _build_remapping(mapping):
    if mapping is None:
        return Remapping({})

    if not isinstance(mapping, (Remapping, Patch)) and isinstance(mapping, dict):
        return Remapping(mapping)

    return mapping


class Patch(dict):
    """Remapping wrapper that modifies the value of a single key."""

    # inherit from dict to make it serialisable
    def __init__(self, proc, name, patch):
        self.proc = proc
        self.name = name

        if isinstance(patch, dict):
            self.patch = lambda x: patch.get(x, x)
        elif isinstance(patch, (int, bool, float, str)) or patch is None:
            self.patch = lambda x: patch
        else:
            assert callable(patch)
            self.patch = patch

        # For JSON, we simply forward to the remapping
        super().__init__(proc.as_dict())

    def __bool__(self):
        # A patch always has an effect, even when it wraps an empty remapping
        # (in which case the dict content, used for JSON, is empty and the
        # object would otherwise be falsy and skipped by ``if remapping:``).
        return True

    def __call__(self, func):
        next = self.proc(func)

        def wrapped(name, **kwargs):
            result = next(name, **kwargs)
            if name == self.name:
                result = self.patch(result)
            return result

        return wrapped
        # assert False, (name, self.proc, self.name, self.patch)

    def as_dict(self):
        return dict(self)

    # def components(self, name):
    #     return self.proc.components(name)


def build_remapping(mapping, patch=None, forced_build=True):
    if not forced_build and mapping is None and patch is None:
        return None

    result = _build_remapping(mapping)
    if patch:
        for k, v in patch.items():
            result = Patch(result, k, v)
    return result


def normalise_order_by(*args, **kwargs):
    _kwargs = {}
    for a in args:
        if a is None:
            continue
        if isinstance(a, dict):
            _kwargs.update(a)
            continue
        if isinstance(a, str):
            _kwargs[a] = "ascending"
            continue
        if isinstance(a, (list, tuple)):
            if not all(isinstance(k, str) for k in a):
                _kwargs.update(normalise_order_by(*a))
            else:
                for k in a:
                    _kwargs[k] = "ascending"
            continue

        raise ValueError(f"Unsupported argument {a} of type {type(a)}")

    _kwargs.update(kwargs)

    for k, v in _kwargs.items():
        if not (v is None or callable(v) or isinstance(v, (list, tuple, set)) or v in ["ascending", "descending"]):
            raise ValueError(f"Unsupported order: {v} of type {type(v)} for key {k}")

    return _kwargs
