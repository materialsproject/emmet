from emmet.api.routes.materials.phonon.query_operators import PhononMethodQuery


def test_phonon_method_query():
    op = PhononMethodQuery()

    assert op.query(phonon_method="pheasy") == {"criteria": {"phonon_method": "pheasy"}}
    assert op.query(phonon_method="PHEASY") == {"criteria": {"phonon_method": "pheasy"}}
    assert op.query(phonon_method="foo") == {"criteria": {}}
    assert op.query(phonon_method=None) == {"criteria": {}}
