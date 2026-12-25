"""Read-only preference schema metadata assembled from config descriptors."""

from collections.abc import Mapping
import copy
from functools import lru_cache
import json
import math
from pathlib import Path
import re
from types import MappingProxyType

from feature_catalog import resource, pairs, nonfinite

ROOT = Path(__file__).resolve().parents[1]


def freeze(value):
    if isinstance(value, dict):
        return MappingProxyType({k: freeze(v) for k, v in value.items()})
    if isinstance(value, list):
        return tuple(freeze(v) for v in value)
    return value


def thaw(value):
    if isinstance(value, Mapping):
        return {k: thaw(v) for k, v in value.items()}
    if isinstance(value, tuple):
        return [thaw(v) for v in value]
    return copy.deepcopy(value)


def assemble(legacy, fragments):
    definitions = {}
    for fragment in [legacy["preferences"], *fragments]:
        for key, value in fragment.items():
            if key in definitions:
                raise ValueError("Duplicate preference owner: " + key)
            definitions[key] = value
    expected = set(legacy["order"])
    if missing := expected - definitions.keys():
        raise ValueError("Missing preference owner: " + sorted(missing)[0])
    if unknown := definitions.keys() - expected:
        raise ValueError("Unknown preference owner: " + sorted(unknown)[0])
    return freeze({key: definitions[key] for key in legacy["order"]})


def fragment_documents(root, fallback=False):
    """Read preference data without starting the backend's UI-resource validation."""

    def read(path):
        return json.loads(
            path.read_text(encoding="utf-8"),
            object_pairs_hook=pairs,
            parse_constant=nonfinite,
        )

    try:
        if fallback:
            raise ValueError("Retain known schema fragments")
        index = read(root / "config/features.json")
        if type(index["version"]) is not int or index["version"] != 1:
            raise ValueError("Unsupported index")
        records = index["features"]
        if len({r["id"] for r in records}) != len(records):
            raise ValueError("Duplicate feature")
        return [read(resource(root, r["descriptor"], ".json")) for r in records]
    except (OSError, ValueError, KeyError, TypeError):
        result = []
        for path in sorted((root / "config").glob("*.json")):
            try:
                value = read(resource(root, path.relative_to(root).as_posix(), ".json"))
                if isinstance(value, dict) and "id" in value and "preferences" in value:
                    result.append(value)
            except (OSError, ValueError):
                continue
        return result


@lru_cache(maxsize=4)
def _cached_fragment_documents(root, fallback=False):
    return tuple(fragment_documents(root, fallback=fallback))


@lru_cache(maxsize=1)
def metadata():
    legacy = json.loads(
        (ROOT / "config/preferences-legacy.json").read_text(encoding="utf-8"),
        object_pairs_hook=pairs,
        parse_constant=nonfinite,
    )
    fragments = [d.get("preferences", {}) for d in _cached_fragment_documents(ROOT)]
    if (
        set(legacy["order"])
        - set(legacy["preferences"])
        - {key for f in fragments for key in f}
    ):
        fragments = [
            d.get("preferences", {})
            for d in _cached_fragment_documents(ROOT, fallback=True)
        ]
    order = list(legacy["order"])
    for fragment in fragments:
        order.extend(key for key in fragment if key not in order)
    return (
        assemble(dict(legacy, order=order), fragments),
        tuple(legacy["appearanceOrder"]),
        frozenset(legacy["preferences"]),
    )


@lru_cache(maxsize=1)
def catalog_bar_and_gestures():
    bars, gestures = set(), set()
    for doc in _cached_fragment_documents(ROOT):
        if not isinstance(doc, dict):
            continue
        bar = doc.get("bar")
        if isinstance(bar, dict) and isinstance(bar.get("id"), str) and bar["id"]:
            bars.add(bar["id"])
        gesture = doc.get("gesture")
        if (
            isinstance(gesture, dict)
            and isinstance(gesture.get("id"), str)
            and gesture["id"]
        ):
            gestures.add(gesture["id"])
    return frozenset(bars), frozenset(gestures)


def portable_keys():
    return frozenset(
        key for key, value in metadata()[0].items() if value.get("portable") is True
    )


def appearance_keys():
    definitions, order, _ = metadata()
    keys = [
        key for key, value in definitions.items() if value.get("appearance") is True
    ]
    return tuple(
        [key for key in order if key in keys]
        + [key for key in keys if key not in order]
    )


@lru_cache(maxsize=1)
def bar_layout():
    source = (ROOT / "qml/bar/BarRegistry.qml").read_text()
    value = re.search(r"property var defaults:\s*\((\{.*?\})\)", source).group(1)
    return json.loads(re.sub(r"(\b(?:left|center|right)):", r'"\1":', value))


class Schema:
    """Composition supplies named existing validators/resolvers; JSON never executes code."""

    def __init__(self, *, legacy_validator=None, validators=None, resolvers=None):
        self._meta = None
        self._legacy = legacy_validator
        self._validators = dict(validators or {})
        self._resolvers = dict(resolvers or {})

    def _ensure_meta(self):
        if self._meta is None:
            self._meta = metadata()
        return self._meta

    @property
    def definitions(self):
        return self._ensure_meta()[0]

    def defaults(self, context=None):
        home = (
            Path(context["home"])
            if isinstance(context, dict) and "home" in context
            else Path.home()
        )
        builtin = {
            "recordingFolder": lambda key: str(home / "Videos/Recordings"),
            "fileSearchRoots": lambda key: [
                str(home / name)
                for name in ("Documents", "Desktop", "Downloads", "Pictures")
            ],
            "barLayout": lambda key: bar_layout(),
        }
        resolvers = {**builtin, **self._resolvers}
        return {
            key: copy.deepcopy(resolvers[definition["defaultResolver"]](key))
            if "defaultResolver" in definition
            else thaw(definition["default"])
            for key, definition in self.definitions.items()
        }

    def validate(self, key, value):
        definition = self.definitions.get(key)
        if definition is None:
            raise ValueError(f"Invalid preference: {key}")
        name = definition.get("validator", definition["type"])
        if name == "legacy":
            if self._legacy is None:
                raise ValueError("Legacy validator is not bound")
            return self._legacy(key, value)
        if name in self._validators:
            return self._validators[name](value)
        if name == "boolean" and type(value) is bool:
            return value
        if name == "integer" and type(value) is int:
            if "enum" in definition:
                if value in definition["enum"]:
                    return value
            elif definition["min"] <= value <= definition["max"] or (
                definition.get("allowZero") is True and value == 0
            ):
                return value
        if (
            name == "number"
            and type(value) in (int, float)
            and math.isfinite(value)
            and definition["min"] <= value <= definition["max"]
        ):
            return float(value)
        if name == "string" and isinstance(value, str):
            if "enum" in definition:
                if value in definition["enum"]:
                    return value
            else:
                if definition.get("noControl") is True and any(
                    ord(c) < 32 or ord(c) == 127 for c in value
                ):
                    raise ValueError(f"Invalid preference: {key}")
                candidate = value.strip() if definition.get("strip") is True else value
                if candidate == "" and definition.get("allowEmpty") is True:
                    return ""
                min_len = definition.get("minLength", 0)
                max_len = definition.get("maxLength")
                if len(candidate) >= min_len and (
                    max_len is None or len(candidate) <= max_len
                ):
                    pattern = definition.get("pattern")
                    if pattern is None or re.fullmatch(pattern, candidate):
                        return (
                            candidate.lower()
                            if definition.get("lower") is True
                            else candidate
                        )
        if name == "stringList" and isinstance(value, list):
            max_items = definition.get("maxItems", 100)
            item_max = definition.get("itemMaxLength", 256)
            if len(value) <= max_items and all(
                isinstance(item, str)
                and 0 < len(item) <= item_max
                and not any(ord(c) < 32 for c in item)
                for item in value
            ):
                return list(dict.fromkeys(value))
            raise ValueError(definition.get("error", f"Invalid preference: {key}"))
        raise ValueError(f"Invalid preference: {key}")
