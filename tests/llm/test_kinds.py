import pytest
from pydantic import BaseModel

from app.llm import kinds
from app.llm.kinds import JobKind, UnknownKind


class Answer(BaseModel):
    ok: bool


def test_registered_kind_can_be_looked_up():
    kind = kinds.register(JobKind("test_lookup", lambda data: "prompt", Answer))

    assert kinds.get("test_lookup") is kind
    assert "test_lookup" in kinds.registered()
    assert kinds.register(kind) is kind  # registering the same kind again is harmless


def test_unknown_kind_and_name_clash_are_errors():
    kinds.register(JobKind("test_clash", lambda data: "a", Answer))

    with pytest.raises(UnknownKind, match="app/kinds.py"):
        kinds.get("never_registered")
    with pytest.raises(ValueError, match="already registered"):
        kinds.register(JobKind("test_clash", lambda data: "b", Answer))
