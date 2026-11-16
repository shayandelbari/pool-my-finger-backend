"""The registry of job kinds. Pure code.

The worker is generic, but every kind of job needs three things of its own: how to turn
the job's input into a prompt, what shape the answer must have, and (optionally) which
models to try. Producers register their kinds; `app/kinds.py` imports the producers so
the worker can find them without this package ever importing a producer.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel


class UnknownKind(LookupError):
    pass


@dataclass(frozen=True)
class JobKind:
    name: str
    # Builds the full prompt from a job's `input`. Also used to show a user the exact
    # prompt before it is sent (plan generator), so preview and reality can't differ.
    build_prompt: Callable[[dict[str, Any]], str]
    # The answer must be JSON that validates against this model.
    response_model: type[BaseModel]
    # Models to try, cheapest first. None: use the default chain from settings.
    models: tuple[str, ...] | None = None


_registry: dict[str, JobKind] = {}


def register(kind: JobKind) -> JobKind:
    known = _registry.get(kind.name)
    if known is not None and known != kind:
        raise ValueError(f"job kind {kind.name!r} is already registered")
    _registry[kind.name] = kind
    return kind


def get(name: str) -> JobKind:
    try:
        return _registry[name]
    except KeyError:
        raise UnknownKind(
            f"no job kind named {name!r}: is its producer imported in app/kinds.py?"
        ) from None


def registered() -> list[str]:
    return sorted(_registry)
