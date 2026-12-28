import pytest
from fastapi import FastAPI
from starlette.testclient import TestClient

from emmet.api.resource.utils import CollectionWithKey
from emmet.api.routes.materials.summary.resources import summary_resource

DOCS = [
    {
        "material_id": "mp-aaaaaaft",
        "phonon_stability_class": "real_frequencies",
        "min_frequency": -0.01,
        "phonon_debye_temperature": 640.0,
    },
    {
        "material_id": "mp-aaaaaaan",
        "phonon_stability_class": "imag_optical",
        "min_frequency": -2.0,
    },
    {"material_id": "mp-aaaaaaab"},
]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"phonon_stability_class": "real_frequencies"}, "mp-aaaaaaft"),
        ({"min_frequency_max": -0.1}, "mp-aaaaaaan"),
        ({"phonon_debye_temperature_min": 600}, "mp-aaaaaaft"),
    ],
)
async def test_phonon_filters(mock_database, params, expected):
    collection = mock_database["summary"]
    await collection.insert_many(
        [dict(d, deprecated=False, builder_meta={"license": "BY-C"}) for d in DOCS]
    )
    app = FastAPI()
    app.include_router(summary_resource(CollectionWithKey(collection)).router)
    res = TestClient(app).get("/summary/", params={**params, "_fields": "material_id"})
    assert res.status_code == 200, res.text
    assert [d["material_id"] for d in res.json()["data"]] == [expected]
