import pyarrow as pa
import pytest
from pydantic import TypeAdapter

from emmet.core.arrow import arrowize
from emmet.core.io.pymatgen import Element
from emmet.core.types.pymatgen_types.computed_entries_adapter import (
    ComputedEntryType,
    EntryID,
)


@pytest.mark.parametrize("fe, o", [("Fe", "O"), (Element.Fe, Element.O)])
def test_validated_entry_as_dict_with_oxidation_states(fe, o):
    entry = TypeAdapter(ComputedEntryType).validate_python(
        {
            "@module": "pymatgen.entries.computed_entries",
            "@class": "ComputedEntry",
            "composition": {"Fe": 2.0, "O": 3.0},
            "energy": -38.0,
            "correction": 0.0,
            "data": {"oxidation_states": {fe: 3.0, o: -2.0}},
        }
    )
    assert entry.as_dict()["data"]["oxidation_states"] == {"Fe": 3.0, "O": -2.0}


@pytest.mark.parametrize(
    "entry_id, dataset",
    [("mp-149-GGA", None), ("mp-149-GGA:gnome", "gnome"), ("mp-149-GGA:", None)],
)
def test_entry_id_parses_optional_dataset(entry_id, dataset):
    parsed = EntryID.model_validate(entry_id)
    assert (parsed.identifier.string, str(parsed.suffix), parsed.dataset) == (
        "mp-149",
        "GGA",
        dataset,
    )
    assert str(parsed) == (f"mp-149-GGA:{dataset}" if dataset else "mp-149-GGA")


def test_entry_id_dataset_distinguishes_otherwise_equal_ids():
    core = EntryID.model_validate("mp-149-GGA")
    gnome = EntryID.model_validate("mp-149-GGA:gnome")
    assert core != gnome
    assert core == "mp-149-GGA" and gnome == "mp-149-GGA:gnome"
    assert len({core, gnome}) == 2


def test_entry_id_dataset_round_trips_through_dict_and_arrow():
    gnome = EntryID.model_validate("mp-149-GGA:gnome")
    assert EntryID.model_validate(gnome.model_dump()) == gnome
    schema = pa.schema(arrowize(EntryID))
    assert "dataset" in schema.names
    for entry_id in (gnome, EntryID.model_validate("mp-149-GGA")):
        row = pa.Table.from_pylist([entry_id.model_dump()], schema=schema)
        assert EntryID.model_validate(row.to_pylist()[0]) == entry_id
