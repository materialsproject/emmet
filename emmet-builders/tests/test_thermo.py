import gzip
import json

import pytest

from emmet.builders.materials.thermo import (
    ThermoBuilderInput,
    build_thermo_docs_and_phase_diagram_docs,
)
from emmet.builders.vasp.materials import build_material_docs
from emmet.core.tasks import ValidationTaskDoc
from emmet.core.types.enums import ThermoType


@pytest.fixture
def si_entry(test_dir):
    with gzip.open(test_dir / "test_si_tasks.json.gz", "rt") as stream:
        tasks = [ValidationTaskDoc.model_validate(task) for task in json.load(stream)]
    for task in tasks:
        task.batch_id = None
    (material,) = build_material_docs(tasks)
    return material.entries.GGA


def test_thermo_input_rejects_missing_endpoints(si_entry):
    with pytest.raises(ValueError, match=r"missing endpoints \['Yb'\]"):
        ThermoBuilderInput(chemsys="Si-Yb", entries={ThermoType.GGA_GGA_U: [si_entry]})


def test_thermo_input_rejects_empty_entry_lists():
    with pytest.raises(ValueError, match=r"missing endpoints \['Si'\]"):
        ThermoBuilderInput(chemsys="Si", entries={ThermoType.GGA_GGA_U: []})


def test_thermo_input_rejects_entries_outside_chemsys(si_entry):
    with pytest.raises(ValueError, match=r"elements outside the system \['Si'\]"):
        ThermoBuilderInput(chemsys="Li", entries={ThermoType.GGA_GGA_U: [si_entry]})


def test_thermo_build_names_phase_diagram_after_input_chemsys(si_entry):
    output = build_thermo_docs_and_phase_diagram_docs(
        ThermoBuilderInput(chemsys="Si", entries={ThermoType.GGA_GGA_U: [si_entry]})
    )
    diagram = output.phase_diagram_docs[ThermoType.GGA_GGA_U]
    assert diagram.chemsys == "Si"
    assert diagram.phase_diagram_id == "Si_GGA_GGA+U"
    (thermo,) = output.thermo_docs[ThermoType.GGA_GGA_U]
    assert thermo.chemsys == "Si"
