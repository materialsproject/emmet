from pathlib import Path

import pytest
from monty.serialization import dumpfn

from emmet.core.types.enums import (
    DocEnum,
    EntryType,
    IgnoreCaseEnum,
    ThermoType,
    ValueEnum,
)
from emmet.core.vasp.calc_types import RunType


def test_value_enum(tmp_path):
    class TempEnum(ValueEnum):
        A = "A"
        B = "B"

    assert str(TempEnum.A) == "A"
    assert str(TempEnum.B) == "B"

    dumpfn(TempEnum, tmp_path / "temp.json")
    assert Path(tmp_path, "temp.json").is_file()


def test_doc_enum():
    class TestEnum(DocEnum):
        A = "A", "Describes A"
        B = "B", "Might describe B"

    assert str(TestEnum.A) == "A"
    assert TestEnum.B.__doc__ == "Might describe B"


def test_ignore_case_enum_equality():
    # members equal their value regardless of case
    assert RunType.r2SCAN == "r2SCAN"
    assert RunType.r2SCAN == "R2SCAN"
    assert "R2SCAN" == RunType.r2SCAN
    assert RunType.GGA_U == "gga+u"
    assert RunType.r2SCAN != "R2SCAN_PBE_64"
    assert ThermoType.R2SCAN_PBE_64 == "r2scan_pbe_64"

    # strings that are not members compare unequal rather than raising
    assert RunType.r2SCAN != "not-a-run-type"

    # members of different enums are never equal
    assert RunType.r2SCAN != ThermoType.R2SCAN
    assert ThermoType.R2SCAN != RunType.r2SCAN


def test_value_enum_ordering():
    assert [str(x) for x in sorted([RunType.r2SCAN, RunType.GGA_U, RunType.GGA])] == [
        "GGA",
        "GGA+U",
        "r2SCAN",
    ]
    assert RunType.GGA < RunType.r2SCAN
    assert RunType.r2SCAN <= "R2SCAN"

    # ordering across enums, or against None, is not defined
    with pytest.raises(TypeError):
        RunType.r2SCAN < ThermoType.R2SCAN_PBE_64
    with pytest.raises(TypeError):
        RunType.r2SCAN < None


def test_ignore_case_enum_lookup():
    class Temp(IgnoreCaseEnum):
        A = "Alpha"

    assert Temp("alpha") is Temp.A
    with pytest.raises(ValueError):
        Temp("beta")


@pytest.mark.parametrize(
    "value, expected",
    [
        ("GGA", EntryType.GGA),
        ("GGA_U", EntryType.GGA_U),
        ("GGA+U", EntryType.GGA_U),
        ("gga+u", EntryType.GGA_U),
        ("R2SCAN", EntryType.R2SCAN),
        ("r2SCAN", EntryType.R2SCAN),
        ("R2SCAN_PBE_64", EntryType.R2SCAN_PBE_64),
        ("PBEsol", EntryType.PBESol),
        ("PBESol", EntryType.PBESol),
        ("HSE06", EntryType.HSE),
        ("hse", EntryType.HSE),
        ("SCAN", EntryType.SCAN),
    ],
)
def test_entry_type_lookup(value, expected):
    assert EntryType(value) is expected


def test_entry_type_unknown():
    with pytest.raises(ValueError):
        EntryType("not-an-entry-type")
    with pytest.raises(ValueError):
        EntryType("")


def test_entry_type_from_run_type():
    assert EntryType.from_run_type(RunType.GGA_U) is EntryType.GGA_U
    assert EntryType.from_run_type(RunType.r2SCAN) is EntryType.R2SCAN
    assert EntryType.from_run_type("PBEsol") is EntryType.PBESol
    assert EntryType.from_run_type(RunType.LDA) is None
    assert EntryType.from_run_type(None) is None
