import pytest
from fastapi import FastAPI, HTTPException
from starlette.testclient import TestClient

from emmet.api.query_operator import MultiTaskIDQuery
from emmet.api.resource.utils import CollectionWithKey
from emmet.api.routes.materials.xas.query_operators import (
    SPECTRUM_ID_DEPRECATION,
    XASIDQuery,
    XASQuery,
)
from emmet.api.routes.materials.xas.resources import xas_resource


def test_xas_operator():
    op = XASQuery()

    assert op.query(edge="K", spectrum_type="XANES", absorbing_element="Cu") == {
        "criteria": {
            "edge": {"$in": ["K"]},
            "absorbing_element": {"$in": ["Cu"]},
            "spectrum_type": {"$in": ["XANES"]},
        }
    }
    assert op.query(edge=None, spectrum_type=None, absorbing_element=None) == {}


def test_xas_operator_accepts_lists_in_any_case():
    op = XASQuery()

    assert op.query(
        edge="k, L3", spectrum_type="xanes,EXAFS", absorbing_element="pd, Cu"
    ) == {
        "criteria": {
            "edge": {"$in": ["K", "L3"]},
            "absorbing_element": {"$in": ["Cu", "Pd"]},
            "spectrum_type": {"$in": ["EXAFS", "XANES"]},
        }
    }


@pytest.mark.parametrize(
    "edge, expected",
    [("L2,3", ["L2,3"]), ("k,l2,3", ["K", "L2,3"]), ("L2,L2,3", ["L2", "L2,3"])],
)
def test_xas_operator_keeps_l2_3_edge_intact(edge, expected):
    criteria = XASQuery().query(edge=edge, spectrum_type=None, absorbing_element=None)
    assert criteria == {"criteria": {"edge": {"$in": sorted(expected)}}}


@pytest.mark.parametrize(
    "param, value, unknown",
    [
        ("edge", "K,M9", "M9"),
        ("spectrum_type", "XANES,XRD", "XRD"),
        ("absorbing_element", "Fe,Xx", "Xx"),
        ("edge", "3", "3"),
    ],
)
def test_xas_operator_rejects_unknown_values(param, value, unknown):
    kwargs = {"edge": None, "spectrum_type": None, "absorbing_element": None}
    kwargs[param] = value
    with pytest.raises(HTTPException) as exc:
        XASQuery().query(**kwargs)
    assert exc.value.status_code == 422
    assert repr(unknown) in exc.value.detail


def test_xas_operator_matches_multi_spectrum_ids():
    spectrum_ids = "mp-149-XANES-Pd-K, mp-13-EXAFS-Cu-L3"
    by_id = XASIDQuery().query(spectrum_ids=spectrum_ids)["criteria"]
    by_components = {
        **MultiTaskIDQuery().query(task_ids="mp-149, mp-13")["criteria"],
        **XASQuery().query(
            edge="K,L3", spectrum_type="XANES,EXAFS", absorbing_element="Pd,Cu"
        )["criteria"],
    }
    assert {k: sorted(v["$in"]) for k, v in by_components.items()} == {
        k: sorted(v["$in"]) for k, v in by_id.items()
    }


def test_xas_single_id():
    op = XASIDQuery()

    assert op.query(spectrum_ids="mp-149-XANES-Pd-K") == {
        "criteria": {
            "task_id": {"$in": ["aaaaaaft"]},
            "spectrum_type": {"$in": ["XANES"]},
            "absorbing_element": {"$in": ["Pd"]},
            "edge": {"$in": ["K"]},
        }
    }


def test_xas_multi_id():
    op = XASIDQuery()

    assert op.query(
        spectrum_ids="mp-149-XANES-Pd-K, mp-8951-XANES-Pd-K, mp-bmm-XANES-Pd-K"
    ) == {
        "criteria": {
            "task_id": {
                "$in": [
                    "aaaaaaft",
                    "aaaaabmm",
                    "aaaaangh",
                ]
            },
            "spectrum_type": {"$in": ["XANES"]},
            "absorbing_element": {"$in": ["Pd"]},
            "edge": {"$in": ["K"]},
        }
    }


@pytest.mark.asyncio
async def test_xas_spectrum_id_is_returned_with_deprecation_warning(mock_database):
    collection = mock_database["xas"]
    await collection.insert_one(
        {
            "task_id": "aaaaaaft",
            "spectrum_type": "XANES",
            "absorbing_element": "Pd",
            "edge": "K",
        }
    )
    app = FastAPI()
    app.include_router(xas_resource(CollectionWithKey(collection, "task_id")).router)
    client = TestClient(app)

    fields = "task_id,spectrum_type,absorbing_element,edge,spectrum_id"
    res = client.get("/xas/", params={"_fields": fields})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["data"][0]["spectrum_id"] == "aaaaaaft-XANES-Pd-K"
    assert body["meta"]["warnings"] == [SPECTRUM_ID_DEPRECATION]

    res = client.get("/xas/", params={"_fields": "task_id,spectrum_ids"})
    assert res.status_code == 422
    assert "spectrum_ids" in res.json()["detail"]

    res = client.get("/xas/", params={"_sort_fields": "spectrum_id"})
    assert res.status_code == 400


def test_xas_id_query_keeps_l2_3_edge_intact():
    op = XASIDQuery()

    assert op.query(spectrum_ids="mp-149-XANES-Fe-L2,3")["criteria"] == {
        "task_id": {"$in": ["aaaaaaft"]},
        "spectrum_type": {"$in": ["XANES"]},
        "absorbing_element": {"$in": ["Fe"]},
        "edge": {"$in": ["L2,3"]},
    }
    assert op.query(spectrum_ids="mp-149-XANES-Fe-L2,3, mp-13-EXAFS-Cu-K")["criteria"][
        "edge"
    ] == {"$in": ["K", "L2,3"]}


def test_xas_id_query_does_not_merge_separate_edges():
    criteria = XASIDQuery().query(spectrum_ids="mp-149-XANES-Fe-L2, mp-13-XANES-Fe-L3")[
        "criteria"
    ]
    assert criteria["edge"] == {"$in": ["L2", "L3"]}


@pytest.mark.asyncio
async def test_xas_spectrum_ids_endpoint(mock_database):
    collection = mock_database["xas"]
    await collection.insert_one(
        {
            "task_id": "aaaaaaft",
            "spectrum_type": "XANES",
            "absorbing_element": "Fe",
            "edge": "L2,3",
        }
    )
    app = FastAPI()
    app.include_router(xas_resource(CollectionWithKey(collection, "task_id")).router)
    client = TestClient(app)

    res = client.get("/xas/", params={"spectrum_ids": "mp-149-XANES-Fe-L2,3"})
    assert res.status_code == 200, res.text
    assert [d["edge"] for d in res.json()["data"]] == ["L2,3"]

    res = client.get(
        "/xas/", params={"spectrum_ids": "mp-149-XANES-Fe-L2,3, mp-149-XRD-Fe-K"}
    )
    assert res.status_code == 400
    assert "mp-149-XRD-Fe-K" in res.json()["detail"]
