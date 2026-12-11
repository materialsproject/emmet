import pytest
from fastapi import FastAPI
from starlette.testclient import TestClient

from emmet.core.io.pymatgen import Element

from emmet.api.resource.utils import CollectionWithKey
from emmet.api.routes.materials.xas.query_operators import (
    SPECTRUM_ID_DEPRECATION,
    XASIDQuery,
    XASQuery,
)
from emmet.api.routes.materials.xas.resources import xas_resource
from emmet.core.xas import XasEdge, XasType


def test_xas_operator():
    op = XASQuery()

    assert op.query(
        edge=XasEdge.K, spectrum_type=XasType.XANES, absorbing_element=Element("Cu")
    ) == {
        "criteria": {"edge": "K", "absorbing_element": "Cu", "spectrum_type": "XANES"}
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
