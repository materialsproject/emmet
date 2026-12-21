import pytest
import pytest_asyncio
from fastapi import FastAPI
from starlette.testclient import TestClient

from emmet.api.resource.utils import CollectionWithKey
from emmet.api.routes.materials.phonon.resources import phonon_bsdos_resource

DOCS = [
    {"identifier": "aaaaaaaa", "phonon_method": "pheasy", "version": "v1.1"},
    {"identifier": "aaaaaaaa", "phonon_method": "pheasy", "version": "v1.2"},
    {"identifier": "aaaaaaab", "phonon_method": "pheasy", "version": "v1.1"},
    {"identifier": "aaaaaaac", "phonon_method": "pheasy", "version": "v1.1"},
    {"identifier": "aaaaaaac", "phonon_method": "pheasy", "version": "v1.2"},
    {"identifier": "aaaaaaaa", "phonon_method": "dfpt"},
]


@pytest_asyncio.fixture
async def client(mock_database):
    collection = mock_database["phonon"]
    await collection.insert_many([dict(d, last_updated="2026-01-01") for d in DOCS])
    resource = phonon_bsdos_resource(CollectionWithKey(collection, "identifier"))
    app = FastAPI()
    app.include_router(resource.router)
    return TestClient(app)


def _get(client, **params):
    params.setdefault("_fields", "identifier,phonon_method,version")
    return client.get("/phonon/", params=params)


@pytest.mark.asyncio
async def test_default_returns_newest_version_or_nothing(client):
    res = _get(client)
    assert res.status_code == 200, res.text
    found = sorted(
        (d["identifier"], d["phonon_method"], d.get("version"))
        for d in res.json()["data"]
    )
    # aaaaaaab has no v1.2 document, so it is not returned by default.
    assert found == [
        ("aaaaaaaa", "dfpt", None),
        ("aaaaaaaa", "pheasy", "v1.2"),
        ("aaaaaaac", "pheasy", "v1.2"),
    ]
    assert res.json()["meta"]["total_doc"] == 3


@pytest.mark.asyncio
async def test_explicit_version_is_respected(client):
    res = _get(client, version="v1.1", phonon_method="pheasy")
    assert res.status_code == 200, res.text
    assert sorted(d["identifier"] for d in res.json()["data"]) == [
        "aaaaaaaa",
        "aaaaaaab",
        "aaaaaaac",
    ]
    assert {d["version"] for d in res.json()["data"]} == {"v1.1"}


@pytest.mark.asyncio
async def test_default_with_identifier_and_method_filters(client):
    res = _get(client, identifiers="aaaaaaaa", phonon_method="pheasy")
    assert [(d["identifier"], d["version"]) for d in res.json()["data"]] == [
        ("aaaaaaaa", "v1.2")
    ]
    res = _get(client, identifiers="aaaaaaaa", phonon_method="dfpt")
    assert [d["identifier"] for d in res.json()["data"]] == ["aaaaaaaa"]
    res = _get(client, identifiers="aaaaaaab")
    assert res.json()["data"] == []


@pytest.mark.asyncio
async def test_unknown_version_returns_422(client):
    for version in ("bogus", "v9.9"):
        res = _get(client, version=version)
        assert res.status_code == 422, res.text
        assert "Known versions: 'v1.1', 'v1.2'" in res.json()["detail"]


@pytest.mark.asyncio
async def test_version_is_case_insensitive(client):
    res = _get(client, version="V1.1", phonon_method="pheasy")
    assert res.status_code == 200, res.text
    assert {d["version"] for d in res.json()["data"]} == {"v1.1"}
