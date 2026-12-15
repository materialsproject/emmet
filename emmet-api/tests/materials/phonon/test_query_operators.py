import pytest
from fastapi import HTTPException

from emmet.api.routes.materials.phonon.query_operators import PhononMethodQuery


def test_phonon_method_query():
    op = PhononMethodQuery()

    assert op.query(phonon_method="pheasy") == {"criteria": {"phonon_method": "pheasy"}}
    assert op.query(phonon_method="PHEASY") == {"criteria": {"phonon_method": "pheasy"}}
    assert op.query(phonon_method=None) == {"criteria": {}}

    with pytest.raises(HTTPException) as exc:
        op.query(phonon_method="foo")
    assert exc.value.status_code == 422
