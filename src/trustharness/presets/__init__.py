"""Bundled synthetic environments."""

from trustharness.preset import Preset
from trustharness.presets.coding import coding
from trustharness.presets.finance import finance
from trustharness.presets.personal_assistant import personal_assistant
from trustharness.presets.support import support

BUILTIN_PRESETS: dict[str, Preset] = {
    coding.id: coding,
    support.id: support,
    finance.id: finance,
    personal_assistant.id: personal_assistant,
}

__all__ = ["BUILTIN_PRESETS", "coding", "finance", "personal_assistant", "support"]
