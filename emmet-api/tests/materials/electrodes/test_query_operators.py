from emmet.api.query_operator import IdFormatQuery, SparseFieldsQuery
from emmet.api.routes.materials.insertion_electrodes.query_operators import (
    _BATTERY_ID_COMPONENT_FIELDS,
    BatteryIdSynthesisQuery,
    ElectrodeElementsQuery,
    ElectrodeFormulaQuery,
    ElectrodesChemsysQuery,
    MultiBatteryIDQuery,
    WorkingIonQuery,
)
from emmet.core.electrode import InsertionElectrodeDoc


def test_electrode_formula_query():
    op = ElectrodeFormulaQuery()

    assert op.query(formula="BiFeO3") == {
        "criteria": {
            "entries_composition_summary.all_composition_reduced.Bi": 1.0,
            "entries_composition_summary.all_composition_reduced.Fe": 1.0,
            "entries_composition_summary.all_composition_reduced.O": 3.0,
            "nelements": {"$in": [3, 2]},
        }
    }


def test_electrodes_chemsys_query():
    op = ElectrodesChemsysQuery()
    assert op.query("Si-O") == {
        "criteria": {"entries_composition_summary.all_chemsys": "O-Si"}
    }

    assert op.query("Si-*") == {
        "criteria": {
            "nelements": {"$in": [2, 1]},
            "entries_composition_summary.all_elements": {"$all": ["Si"]},
        }
    }


def test_electrodes_elements_query():
    eles = ["Si", "O"]
    neles = ["N", "P"]

    op = ElectrodeElementsQuery()
    assert op.query(elements=",".join(eles), exclude_elements=",".join(neles)) == {
        "criteria": {
            "entries_composition_summary.all_elements": {
                "$all": ["Si", "O"],
                "$nin": ["N", "P"],
            }
        }
    }


def test_insertion_electrode_query():
    op = WorkingIonQuery()

    q = op.query(
        working_ion="Li",
    )

    assert q == {"criteria": {"working_ion": {"$in": ["Li"]}}}


def test_multi_battery_id_query():
    op = MultiBatteryIDQuery()
    assert op.query(battery_ids="mp-149_Ca, mp-13_Li, mp-26_Ca,   mp-149_Li") == {
        "criteria": {
            "material_ids": {"$in": ["mp-aaaaaaan", "mp-aaaaaaba", "mp-aaaaaaft"]},
            "working_ion": {"$in": ["Ca", "Li"]},
        }
    }

    assert op.query(battery_ids="mp-149_Ca") == {
        "criteria": {
            "material_ids": {"$in": ["mp-aaaaaaft"]},
            "working_ion": {"$in": ["Ca"]},
        }
    }


def test_battery_id_synthesis_query():
    synth = BatteryIdSynthesisQuery()
    assert synth.query() == {"criteria": {}}

    # Picks numerically smallest non-mvc material_id (mp-13 < mp-149)
    docs = [
        {
            "material_ids": ["mvc-4", "mp-aaaaaaft", "mp-aaaaaaan"],
            "working_ion": "Li",
            "formula_charge": "FePO4",
        }
    ]
    synth.post_process(docs, {})
    assert docs[0]["battery_id"] == "mp-aaaaaaan_Li"

    # Strips unrequested synthesis dependencies projected by SparseFieldsQuery
    sparse = SparseFieldsQuery(
        InsertionElectrodeDoc,
        default_fields=["battery_id", "last_updated"],
        synthetic_fields={"battery_id": _BATTERY_ID_COMPONENT_FIELDS},
    )
    query = sparse.query(_fields="battery_id,formula_charge", _all_fields=False)
    assert query == {
        "properties": ["battery_id", "formula_charge", "material_ids", "working_ion"],
        "unrequested_properties": ["material_ids", "working_ion"],
    }
    projected_docs = [
        {
            "formula_charge": "FePO4",
            "material_ids": ["mp-aaaaaaft", "mp-aaaaaaan"],
            "working_ion": "Li",
        }
    ]
    synth.post_process(projected_docs, query)
    assert projected_docs == [
        {"formula_charge": "FePO4", "battery_id": "mp-aaaaaaan_Li"}
    ]

    # Reformats synthesized battery_id when IdFormatQuery runs afterward
    id_fmt = IdFormatQuery(model=InsertionElectrodeDoc)
    id_fmt.post_process(projected_docs, {"id_format": "legacy"})
    assert projected_docs[0]["battery_id"] == "mp-13_Li"

    # Does not inject battery_id when not requested in properties
    only_formula_query = sparse.query(
        _fields="material_ids,working_ion", _all_fields=False
    )
    raw_docs = [{"material_ids": ["mp-aaaaaaan"], "working_ion": "Li"}]
    synth.post_process(raw_docs, only_formula_query)
    assert "battery_id" not in raw_docs[0]
