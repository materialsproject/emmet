import gzip
import json

import pytest

from emmet.builders.materials.corrected_entries import (
    CorrectedEntriesBuilderInput,
    build_corrected_entries_doc,
)
from emmet.builders.materials.thermo import (
    ThermoBuilderInput,
    build_thermo_docs_and_phase_diagram_docs,
)
from emmet.builders.settings import EmmetBuildSettings
from emmet.builders.vasp.materials import build_material_docs
from emmet.core.base import EmmetMeta
from emmet.core.tasks import ValidationTaskDoc
from emmet.core.types.enums import ThermoType
from emmet.core.vasp.calc_types import TaskType
from emmet.core.vasp.material import MaterialsDoc


@pytest.fixture
def tasks(test_dir):
    with gzip.open(test_dir / "test_si_tasks.json.gz", "rt") as stream:
        return [ValidationTaskDoc.model_validate(task) for task in json.load(stream)]


class _PassThroughCompatibility:
    def process_entries(self, entries, verbose=False):
        return entries


@pytest.mark.parametrize(
    ("selected_batch_id", "other_batch_id", "source_license"),
    [("gnome_core", "gnome", "BY-C"), ("gnome", "core", "BY-NC")],
)
def test_non_core_outputs_preserve_entry_provenance(
    tasks, selected_batch_id, other_batch_id, source_license
):
    settings = EmmetBuildSettings(NON_COMMERCIAL_TAGS=["gnome"])
    meta = EmmetMeta(license="BY-NC")
    static = next(task for task in tasks if task.task_type == TaskType.Static)
    for task in tasks:
        task.batch_id = selected_batch_id if task is static else other_batch_id

    (material,) = build_material_docs(tasks, settings, builder_meta=meta)
    entry = material.entries.GGA
    corrected = build_corrected_entries_doc(
        CorrectedEntriesBuilderInput(entries=[entry]),
        [_PassThroughCompatibility()],
        builder_meta=meta,
    )
    output = build_thermo_docs_and_phase_diagram_docs(
        ThermoBuilderInput(chemsys="Si", entries=corrected.entries), builder_meta=meta
    )
    (thermo,) = output.thermo_docs[ThermoType.UNKNOWN]
    diagram = output.phase_diagram_docs[ThermoType.UNKNOWN]
    assert "builder_meta" not in diagram.model_dump()
    for doc in (material, corrected, thermo):
        assert doc.builder_meta.license == "BY-NC"
    for source in (
        entry,
        *corrected.entries[ThermoType.UNKNOWN],
        *thermo.entries.values(),
    ):
        assert str(source.data["task_id"]) == str(static.task_id)
        assert source.data["license"] == source_license


@pytest.mark.parametrize(
    ("license", "batch_id", "message"),
    [("BY-NC", None, "has no batch_id"), ("BY-C", "gnome", "non-commercial batch_id")],
)
def test_material_build_rejects_incompatible_batch_ids(
    tasks, license, batch_id, message
):
    tasks[0].batch_id = batch_id
    settings = EmmetBuildSettings(NON_COMMERCIAL_TAGS=["gnome"])
    docs = build_material_docs(tasks, settings, builder_meta=EmmetMeta(license=license))
    with pytest.raises(ValueError, match=message):
        next(docs)


def test_material_build_and_direct_call_license_defaults(tasks):
    for task in tasks:
        task.batch_id = None
    (core,) = build_material_docs(tasks)
    non_core = MaterialsDoc.from_tasks(tasks, commercial_license=False)
    assert core.builder_meta.license == core.entries.GGA.data["license"] == "BY-C"
    assert (
        non_core.builder_meta.license == non_core.entries.GGA.data["license"] == "BY-NC"
    )
