import pytest
from pymatgen.core import Lattice, Structure
from pymatgen.entries.computed_entries import ComputedStructureEntry

from emmet.builders.materials.corrected_entries import (
    CorrectedEntriesBuilderInput,
    build_corrected_entries_doc,
)
from emmet.core.types.enums import ThermoType


class _MixingScheme:
    """Stand-in for MaterialsProjectDFTMixingScheme: entries pass through."""

    name = "MP DFT mixing scheme"

    def process_entries(self, entries, verbose=False):
        return list(entries)


def _entry(label, functional, idx):
    # as written by MaterialsDoc.from_tasks: the entry id suffix is the
    # functional, except for R2SCAN_PBE_64 entries
    suffix = "R2SCAN_PBE_64" if label == "R2SCAN_PBE_64" else functional
    return ComputedStructureEntry(
        Structure(Lattice.cubic(3.0), ["Si"], [[0, 0, 0]]),
        -5.0,
        parameters={"run_type": functional},
        data={"material_id": f"mp-{idx}", "run_type": label},
        entry_id=f"mp-{idx}-{suffix}",
    )


def _build(entries, compatibilities):
    return build_corrected_entries_doc(
        CorrectedEntriesBuilderInput(entries=entries), compatibilities
    )


def _task_ids(doc, thermo_type):
    return sorted(e.data["material_id"] for e in doc.entries[thermo_type])


@pytest.mark.parametrize(
    "gga_label, r2scan_label",
    [
        # BlessedCalcs field names
        ("GGA_U", "R2SCAN"),
        # RunType spellings
        ("GGA+U", "r2SCAN"),
    ],
)
def test_mixing_scheme_bins(gga_label, r2scan_label):
    doc = _build(
        [
            _entry(gga_label, "GGA+U", 1),
            _entry(r2scan_label, "r2SCAN", 2),
            _entry("R2SCAN_PBE_64", "r2SCAN", 3),
        ],
        [_MixingScheme()],
    )

    # PBE_64 entries get their own bin and are kept out of the mixed one
    assert _task_ids(doc, ThermoType.R2SCAN_PBE_64) == ["mp-3"]
    assert _task_ids(doc, ThermoType.R2SCAN) == ["mp-2"]
    assert _task_ids(doc, ThermoType.GGA_GGA_U_R2SCAN) == ["mp-1", "mp-2"]


def test_mixing_scheme_without_pbe_64():
    doc = _build(
        [_entry("GGA_U", "GGA+U", 1), _entry("R2SCAN", "r2SCAN", 2)],
        [_MixingScheme()],
    )

    assert ThermoType.R2SCAN_PBE_64 not in doc.entries
    assert _task_ids(doc, ThermoType.R2SCAN) == ["mp-2"]
    assert _task_ids(doc, ThermoType.GGA_GGA_U_R2SCAN) == ["mp-1", "mp-2"]


def test_entry_type_from_entry_id_and_functional():
    # no `data["run_type"]` label at all
    entries = [
        _entry("GGA_U", "GGA+U", 1),
        _entry("R2SCAN", "r2SCAN", 2),
        _entry("R2SCAN_PBE_64", "r2SCAN", 3),
    ]
    for entry in entries:
        del entry.data["run_type"]

    doc = _build(entries, [_MixingScheme()])

    assert _task_ids(doc, ThermoType.R2SCAN_PBE_64) == ["mp-3"]
    assert _task_ids(doc, ThermoType.R2SCAN) == ["mp-2"]


def test_multiple_functionals_without_mixing_scheme():
    with pytest.raises(ValueError, match="More than one functional"):
        _build(
            [_entry("GGA_U", "GGA+U", 1), _entry("R2SCAN", "r2SCAN", 2)],
            [None],
        )


def test_unknown_entry_type_without_mixing_scheme():
    entry = _entry("not-a-type", "LDA", 1)
    with pytest.raises(ValueError, match="entry type"):
        _build([entry], [None])
