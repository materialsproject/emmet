import pytest

from emmet.core import ARROW_COMPATIBLE
from emmet.core.entry_quality import entry_type_of
from emmet.core.mpid import AlphaID
from emmet.core.types.enums import ENTRY_TYPE_ALIASES, EntryType
from emmet.core.vasp.calc_types import RunType, TaskType
from emmet.core.vasp.material import BlessedCalcs, MaterialsDoc, _vasp_major_minor

if ARROW_COMPATIBLE:
    import pyarrow as pa

    from emmet.core.arrow import arrowize


def test_make_mat(si_tasks):
    material = MaterialsDoc.from_tasks(si_tasks)
    assert material.formula_pretty == "Si"
    assert len(material.task_ids) == 4
    assert len(material.entries.model_dump(exclude_none=True)) == 1

    bad_task_group = [
        task for task in si_tasks if task.task_type != TaskType.Structure_Optimization
    ]

    with pytest.raises(Exception):
        MaterialsDoc.from_tasks(bad_task_group, use_statics=False)


def test_make_deprecated_mat(si_tasks):
    bad_task_group = [
        task for task in si_tasks if task.task_type != TaskType.Structure_Optimization
    ]

    material = MaterialsDoc.construct_deprecated_material(bad_task_group)

    assert material.deprecated
    assert material.formula_pretty == "Si"
    assert len(material.task_ids) == 3
    assert material.entries is None


def _with_r2scan_tasks(si_tasks, versions):
    base = next(t for t in si_tasks if t.task_type == TaskType.Structure_Optimization)
    ids = [AlphaID(1000 + i, prefix="mp") for i in range(len(versions))]
    r2scan_tasks = [
        base.model_copy(
            update={"run_type": RunType.r2SCAN, "vasp_version": v, "task_id": i}
        )
        for v, i in zip(versions, ids)
    ]
    return si_tasks + r2scan_tasks, [str(i).split("-")[1] for i in ids]


def test_blessed_calcs_matches_entry_type():
    assert {n: f.alias for n, f in BlessedCalcs.model_fields.items()} == {
        m.name: ENTRY_TYPE_ALIASES.get(m.name) for m in EntryType
    }


@pytest.mark.parametrize(
    "version, expected",
    [
        ("6.4.2", (6, 4)),
        ("5.4.4.18Apr17-6-g9f103f2a35", (5, 4)),
        ("6", (6,)),
        ("", (0,)),
        (None, (0,)),
        ("vasp.6.4.1", (0,)),
    ],
)
def test_vasp_major_minor(version, expected):
    assert _vasp_major_minor(version) == expected


def test_entry_type_label(si_tasks):
    entries = MaterialsDoc.from_tasks(si_tasks).entries.model_dump(exclude_none=True)
    for name, entry in entries.items():
        # the kind of entry is the BlessedCalcs field name,
        # the functional stays in parameters
        assert entry["data"]["run_type"] == name
        assert entry["parameters"]["run_type"] == "GGA"


def test_r2scan_entries_split_by_vasp_version(si_tasks):
    tasks, ids = _with_r2scan_tasks(si_tasks, ["6.4.2", "6.3.1"])
    versions = [t.vasp_version for t in tasks]

    for _ in range(2):  # inputs are not modified, so building twice is fine
        entries = MaterialsDoc.from_tasks(tasks).entries
        assert entries.R2SCAN is not None and entries.R2SCAN_PBE_64 is not None

        assert str(entries.R2SCAN.data["task_id"]).endswith(ids[1])
        assert str(entries.R2SCAN_PBE_64.data["task_id"]).endswith(ids[0])
        assert str(entries.R2SCAN.entry_id).endswith("-r2SCAN")
        assert str(entries.R2SCAN_PBE_64.entry_id).endswith("-R2SCAN_PBE_64")
        assert entries.R2SCAN.entry_id != entries.R2SCAN_PBE_64.entry_id

        # same functional, different kind of entry
        assert entries.R2SCAN.parameters["run_type"] == "r2SCAN"
        assert entries.R2SCAN_PBE_64.parameters["run_type"] == "r2SCAN"
        assert entry_type_of(entries.R2SCAN) is EntryType.R2SCAN
        assert entry_type_of(entries.R2SCAN_PBE_64) is EntryType.R2SCAN_PBE_64

        assert [t.vasp_version for t in tasks] == versions


def test_r2scan_entries_missing_or_unparseable_version(si_tasks):
    tasks, _ = _with_r2scan_tasks(si_tasks, ["6.4.0"])
    entries = MaterialsDoc.from_tasks(tasks).entries
    assert entries.R2SCAN is None and entries.R2SCAN_PBE_64 is not None

    tasks, _ = _with_r2scan_tasks(si_tasks, [None, "not-a-version"])
    entries = MaterialsDoc.from_tasks(tasks).entries
    assert entries.R2SCAN is not None and entries.R2SCAN_PBE_64 is None


def test_schema():
    MaterialsDoc.schema()


@pytest.mark.skipif(
    not ARROW_COMPATIBLE, reason="pyarrow must be installed to run this test."
)
def test_arrow(si_tasks):
    doc = MaterialsDoc.from_tasks(si_tasks)
    arrow_struct = pa.scalar(
        doc.model_dump(context={"format": "arrow"}), type=arrowize(MaterialsDoc)
    )
    test_arrow_doc = MaterialsDoc(**arrow_struct.as_py(maps_as_pydicts="strict"))

    assert doc == test_arrow_doc
