import pytest
from monty.serialization import loadfn
from pydantic import TypeAdapter
from pymatgen.entries.computed_entries import ComputedStructureEntry

from emmet.core import ARROW_COMPATIBLE
from emmet.core.thermo import ThermoDoc, ThermoType

if ARROW_COMPATIBLE:
    import pyarrow as pa

    from emmet.core.arrow import arrowize
    from emmet.core.types.pymatgen_types.computed_entries_adapter import (
        ComputedStructureEntryType,
    )


@pytest.fixture(scope="session")
def Fe3O4_structure(test_dir):
    structure = loadfn(test_dir / "thermo/Fe3O4_structure.json.gz")
    return structure


@pytest.fixture(scope="session")
def Fe2O3a_structure(test_dir):
    structure = loadfn(test_dir / "thermo/Fe2O3a_structure.json.gz")
    return structure


@pytest.fixture(scope="session")
def Fe2O3b_structure(test_dir):
    structure = loadfn(test_dir / "thermo/Fe2O3b_structure.json.gz")
    return structure


@pytest.fixture(scope="session")
def Fe_structure(test_dir):
    structure = loadfn(test_dir / "thermo/Fe_structure.json.gz")
    return structure


@pytest.fixture(scope="session")
def O_structure(test_dir):
    structure = loadfn(test_dir / "thermo/O_structure.json.gz")
    return structure


@pytest.fixture
def entries(
    Fe3O4_structure, Fe2O3a_structure, Fe2O3b_structure, Fe_structure, O_structure
):
    return TypeAdapter(list[ComputedStructureEntryType]).validate_python(
        [
            {
                "@module": "pymatgen.entries.computed_entries",
                "@class": "ComputedStructureEntry",
                "correction": 0.0,
                "structure": Fe3O4_structure.as_dict(),
                "entry_id": "mp-1-UNKNOWN",
                "energy": -382.146593528,
                "composition": {"Fe": 24.0, "O": 32.0},
                "name": "Fe3O4",
                "parameters": {},
                "data": {
                    "material_id": "mp-1",
                    "run_type": "Unknown",
                    "task_id": "mp-10",
                },
                "attribute": None,
                "@version": "2020.4.29",
            },
            {
                "@module": "pymatgen.entries.computed_entries",
                "@class": "ComputedStructureEntry",
                "correction": 0.0,
                "structure": Fe2O3a_structure.as_dict(),
                "entry_id": "mp-2-UNKNOWN",
                "energy": -270.38765404,
                "composition": {"Fe": 16.0, "O": 24.0},
                "name": "Fe2O3",
                "parameters": {},
                "data": {
                    "material_id": "mp-2",
                    "run_type": "Unknown",
                    "task_id": "mp-20",
                },
                "attribute": None,
                "@version": "2020.4.29",
            },
            {
                "@module": "pymatgen.entries.computed_entries",
                "@class": "ComputedStructureEntry",
                "correction": 0.0,
                "structure": O_structure.as_dict(),
                "entry_id": "mp-3-UNKNOWN",
                "energy": -92.274692568,
                "composition": {"O": 24.0},
                "name": "O",
                "parameters": {},
                "data": {
                    "material_id": "mp-3",
                    "run_type": "Unknown",
                    "task_id": "mp-30",
                },
                "attribute": None,
                "@version": "2020.4.29",
            },
            {
                "@module": "pymatgen.entries.computed_entries",
                "@class": "ComputedStructureEntry",
                "correction": 0.0,
                "structure": Fe_structure.as_dict(),
                "entry_id": "mp-4-UNKNOWN",
                "energy": -13.00419661,
                "composition": {"Fe": 2.0},
                "name": "Fe",
                "parameters": {},
                "data": {
                    "material_id": "mp-4",
                    "run_type": "Unknown",
                    "task_id": "mp-40",
                },
                "attribute": None,
                "@version": "2020.4.29",
            },
            {
                "@module": "pymatgen.entries.computed_entries",
                "@class": "ComputedStructureEntry",
                "correction": 0.0,
                "structure": Fe2O3b_structure.as_dict(),
                "entry_id": "mp-5-UNKNOWN",
                "energy": -1080.82678592,
                "composition": {"Fe": 64.0, "O": 96.0},
                "name": "Fe2O3",
                "attribute": None,
                "parameters": {},
                "data": {
                    "material_id": "mp-5",
                    "run_type": "Unknown",
                    "task_id": "mp-50",
                },
                "@version": "2020.4.29",
            },
        ]
    )


def test_from_entries(entries):
    docs = ThermoDoc.from_entries(entries, thermo_type="UNKNOWN", deprecated=False)

    assert len(docs) == len(entries)

    assert all([d.energy_type == "Unknown" for d in docs])
    unstable_doc = next(d for d in docs if d.material_id == "mp-5")
    assert unstable_doc.is_stable is False
    assert all([d.is_stable for d in docs if d != unstable_doc])


@pytest.mark.parametrize(
    "label, functional", [("GGA", "GGA"), ("GGA_U", "GGA+U"), ("gga+u", "GGA+U")]
)
@pytest.mark.parametrize("r2scan_label", ["R2SCAN", "r2SCAN"])
def test_from_entries_prefers_r2scan(
    entries, Fe2O3a_structure, label, functional, r2scan_label
):
    # `data["run_type"]` is the kind of entry (BlessedCalcs field name),
    # `parameters["run_type"]` is the functional
    mp2 = next(e for e in entries if e.data["material_id"] == "mp-2")
    duplicates = [
        ComputedStructureEntry(
            Fe2O3a_structure,
            mp2.energy,
            parameters={"run_type": "r2SCAN"},
            data={"material_id": "mp-2", "run_type": r2scan_label, "task_id": "mp-21"},
            entry_id="mp-2-r2SCAN",
        ),
        ComputedStructureEntry(  # lower in total energy, though not per atom
            Fe2O3a_structure * (1, 1, 2),
            2 * mp2.energy + 0.8,
            parameters={"run_type": functional},
            data={"material_id": "mp-2", "run_type": label, "task_id": "mp-22"},
            entry_id=f"mp-2-{functional}",
        ),
    ]

    docs = ThermoDoc.from_entries(
        [e for e in entries if e is not mp2] + duplicates,
        thermo_type=ThermoType.GGA_GGA_U_R2SCAN,
        deprecated=False,
    )

    doc = next(d for d in docs if d.material_id == "mp-2")
    assert doc.energy_type == "r2SCAN"
    assert doc.origins[0].task_id == "mp-21"


def test_from_entries_prefers_pbe_64(entries, Fe2O3a_structure):
    # both r2SCAN entries have the same functional, only the entry type tells
    # them apart
    mp2 = next(e for e in entries if e.data["material_id"] == "mp-2")
    duplicates = [
        ComputedStructureEntry(
            Fe2O3a_structure * (1, 1, 2),  # lower in total energy
            2 * mp2.energy - 0.8,
            parameters={"run_type": "r2SCAN"},
            data={"material_id": "mp-2", "run_type": "R2SCAN", "task_id": "mp-21"},
            entry_id="mp-2-r2SCAN",
        ),
        ComputedStructureEntry(
            Fe2O3a_structure,
            mp2.energy,
            parameters={"run_type": "r2SCAN"},
            data={
                "material_id": "mp-2",
                "run_type": "R2SCAN_PBE_64",
                "task_id": "mp-22",
            },
            entry_id="mp-2-R2SCAN_PBE_64",
        ),
    ]

    docs = ThermoDoc.from_entries(
        [e for e in entries if e is not mp2] + duplicates,
        thermo_type=ThermoType.GGA_GGA_U_R2SCAN,
        deprecated=False,
    )

    doc = next(d for d in docs if d.material_id == "mp-2")
    assert doc.origins[0].task_id == "mp-22"


@pytest.mark.skipif(
    not ARROW_COMPATIBLE, reason="pyarrow must be installed to run this test."
)
def test_arrow(entries):
    doc = ThermoDoc.from_entries(entries, thermo_type="UNKNOWN", deprecated=False)[0]

    arrow_struct = pa.scalar(
        doc.model_dump(context={"format": "arrow"}), type=arrowize(ThermoDoc)
    )
    test_arrow_doc = ThermoDoc(**arrow_struct.as_py(maps_as_pydicts="strict"))

    assert doc.model_dump() == test_arrow_doc.model_dump()
