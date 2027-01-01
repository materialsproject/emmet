import logging

import click
import pytest

from emmet.cli import entry_point
from emmet.cli.utils import EmmetCliError


@pytest.fixture
def run_cli(monkeypatch, tmp_path):
    @click.command()
    @click.argument("outcome")
    def outcome(outcome):
        if outcome == "known":
            raise EmmetCliError("Known failure")
        if outcome == "unexpected":
            raise RuntimeError("Unexpected failure")
        click.echo("Success")

    entry_point.emmet.add_command(outcome, "test-outcome")

    def run(*args):
        monkeypatch.setattr(
            "sys.argv", ["emmet", "--state-dir", str(tmp_path), *args]
        )
        with pytest.raises(SystemExit) as exc:
            entry_point.safe_entry_point()
        return exc.value.code

    logger = logging.getLogger("emmet")
    handlers = list(logger.handlers)
    level = logger.level
    try:
        yield run
    finally:
        entry_point.emmet.commands.pop("test-outcome", None)
        logger.handlers[:] = handlers
        logger.setLevel(level)


def test_success_exit_code(run_cli, capsys):
    assert run_cli("test-outcome", "success") == 0
    assert "Success" in capsys.readouterr().out


@pytest.mark.parametrize("verbose", [False, True])
@pytest.mark.parametrize(
    "outcome,message",
    [("known", "Known failure"), ("unexpected", "Unexpected failure")],
)
def test_failure_exit_code(run_cli, capsys, outcome, message, verbose):
    args = ["--verbose"] if verbose else []
    assert run_cli(*args, "test-outcome", outcome) == 1
    assert message in capsys.readouterr().out


def test_help_exit_code(run_cli):
    assert run_cli("--help") == 0
