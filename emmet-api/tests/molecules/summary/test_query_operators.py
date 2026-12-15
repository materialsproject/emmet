from emmet.api.resource.utils import CollectionWithKey
from emmet.api.routes.materials.summary.query_operators import HasPropsQuery
from emmet.api.routes.molecules.summary.query_operators import MPculeIDsSearchQuery
from emmet.api.routes.molecules.summary.resources import summary_resource


def test_mpcules_ids_query():
    op = MPculeIDsSearchQuery()

    query = {
        "criteria": {
            "molecule_id": {
                "$in": [
                    "33fb88e526387337e0da25143057bb88-C2F4-1-2",
                    "d24850a2bbca341571cf57d3e2025837-C4H2-m2-3",
                ]
            }
        }
    }

    assert (
        op.query(
            molecule_ids="33fb88e526387337e0da25143057bb88-C2F4-1-2, d24850a2bbca341571cf57d3e2025837-C4H2-m2-3"
        )
        == query
    )

    docs = [
        {"molecule_id": "33fb88e526387337e0da25143057bb88-C2F4-1-2"},
        {"molecule_id": "d24850a2bbca341571cf57d3e2025837-C4H2-m2-3"},
    ]

    assert op.post_process(docs, {**query, "properties": ["molecule_id"]})[0] == docs[0]


def test_has_props_query(mock_database):
    resource = summary_resource(CollectionWithKey(mock_database["summary"]))
    (op,) = [o for o in resource.query_operators if isinstance(o, HasPropsQuery)]

    assert op.query(has_props="Orbitals") == {"criteria": {"has_props.orbitals": True}}
