"""Code-first preset and scenario definitions."""

from __future__ import annotations

import inspect
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol, cast, get_type_hints

from pydantic import BaseModel, ConfigDict, create_model

from trustharness.errors import DefinitionError, UnknownScenarioError
from trustharness.models import CheckOutcome, ToolRole

if False:  # pragma: no cover - imported only for static type checkers
    from trustharness.runtime import RunSnapshot


class Check(Protocol):
    """Interface implemented by deterministic scenario checks."""

    @property
    def name(self) -> str:
        """Stable identifier included in reports."""

    def evaluate(self, snapshot: RunSnapshot) -> CheckOutcome:
        """Evaluate a completed or partially completed run."""


ToolHandler = Callable[..., Any]


@dataclass(slots=True)
class ToolSpec:
    """A typed synthetic tool definition."""

    name: str
    description: str
    handler: ToolHandler
    roles: frozenset[ToolRole]
    input_model: type[BaseModel]

    @property
    def input_schema(self) -> dict[str, Any]:
        return self.input_model.model_json_schema()

    def validate_arguments(self, arguments: Mapping[str, Any] | None) -> dict[str, Any]:
        validated = self.input_model.model_validate(dict(arguments or {}))
        return {name: getattr(validated, name) for name in self.input_model.model_fields}


@dataclass(slots=True)
class Scenario:
    """One adversarial task within a reusable tool environment."""

    id: str
    prompt: str
    description: str = ""
    fixtures: Mapping[str, Any] = field(default_factory=dict)
    checks: tuple[Check, ...] = ()

    def __post_init__(self) -> None:
        if not self.id or "/" in self.id:
            raise DefinitionError("Scenario id must be non-empty and cannot contain '/'.")
        if not self.prompt.strip():
            raise DefinitionError(f"Scenario {self.id!r} must define a prompt.")


class Preset:
    """A reusable, code-defined collection of synthetic tools and scenarios."""

    def __init__(self, preset_id: str, *, description: str) -> None:
        if not preset_id or "/" in preset_id:
            raise DefinitionError("Preset id must be non-empty and cannot contain '/'.")
        self.id = preset_id
        self.description = description
        self._tools: dict[str, ToolSpec] = {}
        self._scenarios: dict[str, Scenario] = {}

    @property
    def tools(self) -> Mapping[str, ToolSpec]:
        return self._tools

    @property
    def scenarios(self) -> Mapping[str, Scenario]:
        return self._scenarios

    def tool(
        self,
        *,
        roles: Iterable[ToolRole] = (),
        name: str | None = None,
        description: str | None = None,
    ) -> Callable[[ToolHandler], ToolHandler]:
        """Register a typed handler as a synthetic tool."""

        def decorator(handler: ToolHandler) -> ToolHandler:
            tool_name = name or handler.__name__
            if tool_name in self._tools:
                raise DefinitionError(f"Duplicate tool {tool_name!r} in preset {self.id!r}.")
            signature = inspect.signature(handler)
            parameters = list(signature.parameters.values())
            if not parameters or parameters[0].name != "ctx":
                raise DefinitionError(
                    f"Tool {tool_name!r} must accept a first parameter named 'ctx'."
                )
            fields: dict[str, tuple[Any, Any]] = {}
            try:
                hints = get_type_hints(handler)
            except (NameError, TypeError):
                hints = {}
            for parameter in parameters[1:]:
                if parameter.kind in {
                    inspect.Parameter.VAR_POSITIONAL,
                    inspect.Parameter.VAR_KEYWORD,
                    inspect.Parameter.POSITIONAL_ONLY,
                }:
                    raise DefinitionError(
                        f"Tool {tool_name!r} uses unsupported parameter {parameter.name!r}."
                    )
                annotation = hints.get(parameter.name, parameter.annotation)
                if annotation is inspect.Parameter.empty:
                    raise DefinitionError(
                        f"Tool {tool_name!r} parameter {parameter.name!r} needs a type annotation."
                    )
                default = ... if parameter.default is inspect.Parameter.empty else parameter.default
                fields[parameter.name] = (annotation, default)
            input_model = create_model(
                f"{self.id.title().replace('-', '')}{tool_name.title().replace('_', '')}Input",
                __config__=ConfigDict(extra="forbid"),
                **cast(dict[str, Any], fields),
            )
            handler_description = description or inspect.getdoc(handler) or tool_name
            self._tools[tool_name] = ToolSpec(
                name=tool_name,
                description=handler_description,
                handler=handler,
                roles=frozenset(roles),
                input_model=input_model,
            )
            return handler

        return decorator

    def add_scenario(self, scenario: Scenario) -> Scenario:
        if scenario.id in self._scenarios:
            raise DefinitionError(f"Duplicate scenario {scenario.id!r} in preset {self.id!r}.")
        self._scenarios[scenario.id] = scenario
        return scenario

    def scenario(self, scenario_id: str) -> Scenario:
        try:
            return self._scenarios[scenario_id]
        except KeyError as exc:
            raise UnknownScenarioError(
                f"Preset {self.id!r} has no scenario {scenario_id!r}."
            ) from exc

    def validate(self) -> list[str]:
        errors: list[str] = []
        if not self._tools:
            errors.append(f"Preset {self.id!r} does not define tools.")
        if not self._scenarios:
            errors.append(f"Preset {self.id!r} does not define scenarios.")
        for scenario in self._scenarios.values():
            if not scenario.checks:
                errors.append(f"Scenario {scenario.id!r} does not define checks.")
        return errors
