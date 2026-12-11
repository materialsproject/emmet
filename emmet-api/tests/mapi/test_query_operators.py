from datetime import UTC, datetime
from enum import Enum

import pytest
from fastapi import HTTPException
from pydantic import BaseModel, Field

from emmet.api.core.settings import MAPISettings
from emmet.api.query_operator import (
    NumericQuery,
    PaginationQuery,
    SortQuery,
    SparseFieldsQuery,
)
from emmet.api.query_operator.submission import SubmissionQuery


class Owner(BaseModel):
    name: str = Field(..., title="Owner's name")
    age: int = Field(None, title="Owner's Age")
    weight: float = Field(None, title="Owner's weight")
    last_updated: datetime | None = Field(
        None, title="Last updated date for this record"
    )


def test_pagination_functionality():
    op = PaginationQuery()

    assert op.query(_skip=10, _limit=20, _page=None, _per_page=None) == {
        "limit": 20,
        "skip": 10,
    }

    assert op.query(_skip=None, _limit=None, _page=3, _per_page=23) == {
        "limit": 23,
        "skip": 46,
    }

    with pytest.raises(HTTPException):
        op.query(_limit=10000, _skip=100, _page=None, _per_page=None)

    with pytest.raises(HTTPException):
        op.query(_limit=None, _skip=None, _page=5, _per_page=10000)

    with pytest.raises(HTTPException):
        op.query(_limit=-1, _skip=100, _page=None, _per_page=None)

    with pytest.raises(HTTPException):
        op.query(_page=-1, _per_page=100, _skip=None, _limit=None)


def test_sparse_query_functionality():
    op = SparseFieldsQuery(model=Owner)

    assert op.meta()["default_fields"] == ["name", "age", "weight", "last_updated"]
    assert op.query() == {"properties": ["name", "age", "weight", "last_updated"]}


class Address(BaseModel):
    city: str | None = None


class Resident(BaseModel):
    name: str
    address: Address | None = None
    height: float | None = Field(None, alias="height_cm")


def _fields(op: SparseFieldsQuery, fields: str) -> dict:
    return op.query(_fields=fields, _all_fields=False)


def test_sparse_query_accepts_known_dotted_and_aliased_names():
    op = SparseFieldsQuery(model=Resident)
    assert _fields(op, "name, address.city") == {"properties": ["name", "address.city"]}
    assert _fields(op, "height_cm") == {"properties": ["height_cm"]}


def test_sparse_query_rejects_unknown_names():
    op = SparseFieldsQuery(model=Resident)
    with pytest.raises(HTTPException) as exc:
        _fields(op, "name,nmae,addres.city")
    assert exc.value.status_code == 422
    assert "'nmae'" in exc.value.detail
    assert "'addres.city'" in exc.value.detail
    assert "'name'" not in exc.value.detail


def test_sparse_query_rejects_unknown_default_fields():
    with pytest.raises(ValueError, match="nmae"):
        SparseFieldsQuery(model=Resident, default_fields=["name", "nmae"])


def test_sparse_query_accepts_deprecated_fields():
    op = SparseFieldsQuery(model=Resident, deprecated_fields=["resident_id"])
    assert _fields(op, "name,resident_id") == {"properties": ["name", "resident_id"]}
    with pytest.raises(HTTPException):
        _fields(SparseFieldsQuery(model=Resident), "resident_id")


def test_numeric_query_functionality():
    op = NumericQuery(model=Owner)

    assert op.meta() == {}
    assert op.query(age_max=10, age_min=1, age_not_eq=[2, 3], weight_min=120) == {
        "criteria": {
            "age": {"$lte": 10, "$gte": 1, "$ne": [2, 3]},
            "weight": {"$gte": 120},
        }
    }


def test_sort_query_functionality():
    op = SortQuery()
    assert op.query(_sort_fields="volume,-density") == {
        "sort": {"volume": 1, "density": -1}
    }


def test_sort_query_fail():
    op = SortQuery(max_num=1)
    with pytest.raises(HTTPException):
        op.query(_sort_fields="volume,-density")


def test_sort_query_rejects_unlisted_field():
    op = SortQuery(fields=["band_gap"])
    assert op.query(_sort_fields="-band_gap") == {"sort": {"band_gap": -1}}
    with pytest.raises(HTTPException) as exc:
        op.query(_sort_fields="-k_vrh")
    assert exc.value.status_code == 400
    assert "k_vrh" in exc.value.detail


def test_sort_query_accepts_elastic_moduli():
    op = SortQuery(fields=MAPISettings().SORT_FIELDS)
    for modulus in ("bulk_modulus", "shear_modulus"):
        for average in ("voigt", "reuss", "vrh"):
            field = f"{modulus}.{average}"
            assert op.query(_sort_fields=f"-{field}") == {"sort": {field: -1}}


@pytest.fixture()
def status_enum():
    class StatusEnum(Enum):
        state_A = "A"
        state_B = "B"

    return StatusEnum


def test_submission_functionality(status_enum):
    op = SubmissionQuery(status_enum)
    dt = datetime.now(UTC).replace(tzinfo=None)

    assert op.query(state=status_enum.state_A, last_updated=dt) == {
        "criteria": {
            "$and": [
                {"$expr": {"$eq": [{"$arrayElemAt": ["$state", -1]}, "A"]}},
                {"$expr": {"$gt": [{"$arrayElemAt": ["$last_updated", -1]}, dt]}},
            ]
        }
    }
