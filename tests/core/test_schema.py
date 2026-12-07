from sqlalchemy import create_engine, text

from app.core.schema import SchemaState, _scripts, report, schema_state

HEADS = frozenset(_scripts().get_heads())
HEAD = next(iter(HEADS))
OLDER = _scripts().get_revision(HEAD).down_revision


def engine_at(*revisions: str):
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        if revisions:
            connection.execute(text("create table alembic_version (version_num varchar(32))"))
            for revision in revisions:
                connection.execute(text("insert into alembic_version values (:r)"), {"r": revision})
    return engine


def test_a_database_at_the_heads_is_current():
    state = schema_state(engine_at(HEAD))
    assert state.current
    assert "as this code expects" in state.describe()


def test_a_database_behind_the_code_is_not_current_and_says_how_it_catches_up():
    state = schema_state(engine_at(OLDER))
    assert not state.current
    assert state.unknown == frozenset()
    assert OLDER in state.describe() and HEAD in state.describe()
    assert "Fly deploys" in state.describe()


def test_a_database_never_migrated_is_not_current():
    state = schema_state(engine_at())
    assert not state.current
    assert "no revision" in state.describe()


def test_a_revision_the_code_doesnt_know_says_a_newer_version_was_deployed():
    state = schema_state(engine_at("ffffffffffff"))
    assert not state.current
    assert state.unknown == {"ffffffffffff"}
    assert "no migration for" in state.describe()


def test_report_tells_github_actions_to_run_the_rest(tmp_path, capsys):
    output, summary = tmp_path / "output", tmp_path / "summary"
    env = {
        "GITHUB_ACTIONS": "true",
        "GITHUB_OUTPUT": str(output),
        "GITHUB_STEP_SUMMARY": str(summary),
    }
    report(SchemaState(database=HEADS, code=HEADS, unknown=frozenset()), env)
    assert output.read_text() == "current=true\n"
    assert not summary.exists()
    assert "::warning" not in capsys.readouterr().out


def test_report_skips_the_run_with_a_warning_when_the_database_is_behind(tmp_path, capsys):
    output, summary = tmp_path / "output", tmp_path / "summary"
    env = {
        "GITHUB_ACTIONS": "true",
        "GITHUB_OUTPUT": str(output),
        "GITHUB_STEP_SUMMARY": str(summary),
    }
    report(SchemaState(database=frozenset({OLDER}), code=HEADS, unknown=frozenset()), env)
    assert output.read_text() == "current=false\n"
    assert summary.read_text().startswith("**Run skipped.**")
    assert "::warning title=Run skipped::" in capsys.readouterr().out


def test_report_outside_github_actions_only_prints(capsys):
    report(SchemaState(database=frozenset({OLDER}), code=HEADS, unknown=frozenset()), {})
    out = capsys.readouterr().out
    assert "expects" in out and "::warning" not in out
