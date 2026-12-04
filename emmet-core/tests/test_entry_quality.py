import pytest
from pymatgen.entries.computed_entries import ComputedEntry

from emmet.core.entry_quality import (
    ENTRY_QUALITY,
    THERMO_TYPE_PREFERENCE,
    entry_quality,
    entry_type_of,
    preferred_thermo_type,
)
from emmet.core.types.enums import EntryType, ThermoType


def _entry(data=None, parameters=None, entry_id=None):
    return ComputedEntry(
        "Si", -5.0, parameters=parameters or {}, data=data or {}, entry_id=entry_id
    )


@pytest.mark.parametrize(
    "label, expected",
    [
        # BlessedCalcs field names
        ("GGA", EntryType.GGA),
        ("GGA_U", EntryType.GGA_U),
        ("R2SCAN", EntryType.R2SCAN),
        ("R2SCAN_PBE_64", EntryType.R2SCAN_PBE_64),
        # RunType spellings, any case
        ("GGA+U", EntryType.GGA_U),
        ("r2SCAN", EntryType.R2SCAN),
        ("r2scan", EntryType.R2SCAN),
    ],
)
def test_entry_type_of_data_label(label, expected):
    assert entry_type_of(_entry(data={"run_type": label})) is expected


def test_entry_type_of_label_beats_functional():
    # the functional is r2SCAN for both kinds of r2SCAN entry
    entry = _entry(
        data={"run_type": "R2SCAN_PBE_64"}, parameters={"run_type": "r2SCAN"}
    )
    assert entry_type_of(entry) is EntryType.R2SCAN_PBE_64


def test_entry_type_of_falls_back_on_entry_id():
    assert entry_type_of(_entry(entry_id="mp-1-GGA+U")) is EntryType.GGA_U
    assert (
        entry_type_of(
            _entry(entry_id="mp-1-R2SCAN_PBE_64", parameters={"run_type": "r2SCAN"})
        )
        is EntryType.R2SCAN_PBE_64
    )
    # an unusable label also falls through to the entry id
    assert (
        entry_type_of(_entry(data={"run_type": "wat"}, entry_id="mp-1-GGA"))
        is EntryType.GGA
    )


def test_entry_type_of_falls_back_on_functional():
    assert entry_type_of(_entry(parameters={"run_type": "r2SCAN"})) is EntryType.R2SCAN
    assert entry_type_of(_entry(parameters={"run_type": "GGA+U"})) is EntryType.GGA_U


def test_entry_type_of_unknown():
    assert entry_type_of(_entry()) is None
    assert entry_type_of(_entry(parameters={"run_type": "LDA"})) is None


def test_entry_quality_ranking():
    def quality(label):
        return entry_quality(_entry(data={"run_type": label}))

    assert (
        quality("GGA")
        < quality("GGA_U")
        < quality("SCAN")
        < quality("R2SCAN")
        < quality("R2SCAN_PBE_64")
    )
    assert entry_quality(_entry()) == 0
    # not ranked
    assert quality("PBESol") == 0
    assert quality("HSE") == 0
    assert set(ENTRY_QUALITY) <= set(EntryType)


def test_thermo_type_preference_covers_all_thermo_types():
    assert set(THERMO_TYPE_PREFERENCE) == set(ThermoType)


def test_preferred_thermo_type():
    assert (
        preferred_thermo_type(["GGA_GGA+U", "R2SCAN_PBE_64", "GGA_GGA+U_R2SCAN"])
        is ThermoType.R2SCAN_PBE_64
    )
    assert (
        preferred_thermo_type([ThermoType.GGA_GGA_U, ThermoType.GGA_GGA_U_R2SCAN])
        is ThermoType.GGA_GGA_U_R2SCAN
    )
    assert preferred_thermo_type(["GGA_GGA+U_R2SCAN", "R2SCAN"]) is (
        ThermoType.GGA_GGA_U_R2SCAN
    )
    assert preferred_thermo_type(["R2SCAN", "GGA_GGA+U"]) is ThermoType.R2SCAN
    assert preferred_thermo_type(["GGA_GGA+U", "UNKNOWN"]) is ThermoType.GGA_GGA_U


def test_preferred_thermo_type_run_type_spelling():
    # RunType spelling of a thermo type
    assert preferred_thermo_type(["r2SCAN", "GGA_GGA+U"]) is ThermoType.R2SCAN


def test_preferred_thermo_type_none():
    assert preferred_thermo_type([]) is None
    assert preferred_thermo_type(["not-a-thermo-type"]) is None
    assert preferred_thermo_type(["not-a-thermo-type", "GGA_GGA+U"]) is (
        ThermoType.GGA_GGA_U
    )
