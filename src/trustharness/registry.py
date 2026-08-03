"""Built-in and third-party preset discovery."""

from __future__ import annotations

import importlib
import sys
from importlib.metadata import entry_points
from pathlib import Path

from trustharness.errors import DefinitionError, UnknownPresetError
from trustharness.preset import Preset


def _builtins() -> dict[str, Preset]:
    from trustharness.presets import BUILTIN_PRESETS

    return BUILTIN_PRESETS


def list_presets() -> dict[str, Preset]:
    discovered = dict(_builtins())
    for entry_point in entry_points(group="trustharness.presets"):
        loaded = entry_point.load()
        preset = loaded() if callable(loaded) and not isinstance(loaded, Preset) else loaded
        if not isinstance(preset, Preset):
            raise DefinitionError(f"Entry point {entry_point.name!r} did not provide a Preset.")
        discovered.setdefault(entry_point.name, preset)
    return discovered


def get_preset(name: str) -> Preset:
    try:
        return list_presets()[name]
    except KeyError as exc:
        raise UnknownPresetError(f"Unknown preset {name!r}.") from exc


def load_preset(reference: str) -> Preset:
    """Load a built-in, installed entry point, or ``module:object`` preset."""

    if ":" not in reference:
        return get_preset(reference)
    module_name, object_name = reference.split(":", 1)
    current_directory = str(Path.cwd())
    if current_directory not in sys.path:
        sys.path.insert(0, current_directory)
    module = importlib.import_module(module_name)
    loaded = getattr(module, object_name)
    preset = loaded() if callable(loaded) and not isinstance(loaded, Preset) else loaded
    if not isinstance(preset, Preset):
        raise DefinitionError(f"{reference!r} did not resolve to a Preset.")
    return preset
