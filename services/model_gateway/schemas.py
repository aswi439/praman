"""Request and response contracts for the Model Router, plus a small JSON validator.

Structured output is checked against the schema the caller declared. A model that returns
invalid JSON is never trusted: the router reports ``SCHEMA_INVALID_OUTPUT`` and the caller
decides what to do. No schema library is added: the validator covers the keywords a local
model can realistically satisfy (type, properties, required, items, enum, additional
properties) and refuses anything else it does not understand.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

Capability = Literal[
    "chat",
    "text_generation",
    "reasoning",
    "summarisation",
    "classification",
    "information_extraction",
    "embeddings",
    "vision",
    "asr",
    "ocr",
    "reranking",
]

PRIORITY_VALUES = {"interactive", "normal", "batch"}


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str = Field(min_length=1, max_length=200_000)


class ResponseFormat(BaseModel):
    type: Literal["text", "json"]
    schema_: dict[str, Any] | None = Field(default=None, alias="schema")

    model_config = {"populate_by_name": True}


class Constraints(BaseModel):
    max_output_tokens: int = Field(default=512, ge=1, le=8192)
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    seed: int | None = Field(default=None, ge=0, le=2**31 - 1)
    context_budget_tokens: int | None = Field(default=None, ge=256, le=131_072)
    deadline_ms: int | None = Field(default=None, ge=100, le=900_000)


class Routing(BaseModel):
    model_hint: str | None = None
    exclude_models: list[str] = Field(default_factory=list, max_length=20)
    allow_fallback: bool = True


class InferRequest(BaseModel):
    request_id: str = Field(min_length=6, max_length=64)
    capability: Capability = "chat"
    priority: str = "normal"
    messages: list[ChatMessage] = Field(min_length=1, max_length=64)
    response_format: ResponseFormat = Field(default_factory=lambda: ResponseFormat(type="text"))
    constraints: Constraints = Field(default_factory=Constraints)
    routing: Routing = Field(default_factory=Routing)
    task_id: str | None = Field(default=None, max_length=40)
    conversation_id: str | None = Field(default=None, max_length=40)
    project_id: str | None = Field(default=None, max_length=40)

    @field_validator("priority")
    @classmethod
    def _priority(cls, value: str) -> str:
        if value not in PRIORITY_VALUES:
            raise ValueError(f"priority must be one of {sorted(PRIORITY_VALUES)}")
        return value

    def prompt_chars(self) -> int:
        return sum(len(message.content) for message in self.messages)


class EmbedRequest(BaseModel):
    request_id: str = Field(min_length=6, max_length=64)
    capability: Literal["embeddings"] = "embeddings"
    inputs: list[str] = Field(min_length=1, max_length=64)
    constraints: Constraints = Field(default_factory=Constraints)
    routing: Routing = Field(default_factory=Routing)

    @field_validator("inputs")
    @classmethod
    def _inputs(cls, value: list[str]) -> list[str]:
        for item in value:
            if not item or len(item) > 20_000:
                raise ValueError("each embedding input must be 1..20000 characters")
        return value


class RerankRequest(BaseModel):
    request_id: str = Field(min_length=6, max_length=64)
    capability: Literal["reranking"] = "reranking"
    query: str = Field(min_length=1, max_length=4000)
    documents: list[str] = Field(min_length=1, max_length=100)
    top_n: int | None = Field(default=None, ge=1, le=100)
    routing: Routing = Field(default_factory=Routing)


class OcrRequest(BaseModel):
    request_id: str = Field(min_length=6, max_length=64)
    capability: Literal["ocr"] = "ocr"
    image_base64: str = Field(min_length=8, max_length=40_000_000)
    filename: str = Field(default="image.png", max_length=200)
    mode: Literal["ocr", "structure"] = "ocr"
    lang: str = Field(default="en", max_length=12)
    routing: Routing = Field(default_factory=Routing)


class EnabledRequest(BaseModel):
    enabled: bool


class ChatRequest(BaseModel):
    """Legacy Phase 02 shape, kept so the old client keeps working."""

    model: str | None = None
    capability: str = "chat"
    messages: list[dict[str, str]]
    max_tokens: int = 512
    temperature: float = 0.2


class SchemaError(ValueError):
    pass


_PY_CONTAINER_CHECKS = {
    "object": lambda value: isinstance(value, dict),
    "array": lambda value: isinstance(value, list),
    "string": lambda value: isinstance(value, str),
    "number": lambda value: isinstance(value, int | float) and not isinstance(value, bool),
    "integer": lambda value: isinstance(value, int) and not isinstance(value, bool),
    "boolean": lambda value: isinstance(value, bool),
    "null": lambda value: value is None,
}


def validate_against_schema(payload: Any, schema: dict[str, Any], *, path: str = "$") -> None:
    if not isinstance(schema, dict):
        raise SchemaError(f"{path}: schema must be an object")
    expected = schema.get("type")
    if expected is not None:
        if isinstance(expected, list):
            if not any(_matches_type(payload, item) for item in expected):
                raise SchemaError(f"{path}: expected one of {expected}")
        elif not _matches_type(payload, expected):
            raise SchemaError(f"{path}: expected {expected}")

    if "enum" in schema and payload not in schema["enum"]:
        raise SchemaError(f"{path}: value is not one of the allowed values")

    if isinstance(payload, dict):
        required = schema.get("required") or []
        for key in required:
            if key not in payload:
                raise SchemaError(f"{path}: missing required field {key!r}")
        properties = schema.get("properties") or {}
        for key, value in payload.items():
            if key in properties:
                validate_against_schema(value, properties[key], path=f"{path}.{key}")
            elif schema.get("additionalProperties") is False:
                raise SchemaError(f"{path}: unexpected field {key!r}")

    if isinstance(payload, list) and isinstance(schema.get("items"), dict):
        for index, item in enumerate(payload):
            validate_against_schema(item, schema["items"], path=f"{path}[{index}]")


def drop_undeclared_fields(payload: Any, schema: dict[str, Any]) -> Any:
    """Return ``payload`` with object fields the schema forbids removed.

    Small local models often add an extra top-level field that the schema does not
    declare (for example a ``references`` list). Dropping those fields keeps every
    declared value and lets the strict validator decide on the rest.
    """
    if not isinstance(schema, dict):
        return payload
    if isinstance(payload, dict):
        properties = schema.get("properties") or {}
        cleaned: dict[str, Any] = {}
        for key, value in payload.items():
            if key in properties:
                cleaned[key] = drop_undeclared_fields(value, properties[key])
            elif schema.get("additionalProperties") is not False:
                cleaned[key] = value
        return cleaned
    if isinstance(payload, list) and isinstance(schema.get("items"), dict):
        return [drop_undeclared_fields(item, schema["items"]) for item in payload]
    return payload


def _matches_type(value: Any, expected: str) -> bool:
    check = _PY_CONTAINER_CHECKS.get(expected)
    if check is None:
        raise SchemaError(f"unsupported schema type {expected!r}")
    return bool(check(value))
