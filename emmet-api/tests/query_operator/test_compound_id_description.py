from inspect import signature

import pytest
from fastapi import HTTPException

from emmet.api.query_operator.identifier import CompoundIDQuery
from emmet.api.routes.materials.insertion_electrodes.query_operators import (
    MultiBatteryIDQuery,
)
from emmet.api.routes.materials.thermo.query_operators import MultiThermoIDQuery
from emmet.api.routes.materials.xas.query_operators import XASIDQuery


def _description(op: CompoundIDQuery) -> str:
    (param,) = signature(op.query).parameters.values()
    return param.default.description


@pytest.mark.parametrize(
    "op, replacements",
    [
        (MultiBatteryIDQuery(), ["`material_ids`", "`working_ion`"]),
        (MultiThermoIDQuery(), ["`material_ids`", "`thermo_types`"]),
        (
            XASIDQuery(),
            ["`task_ids`", "`spectrum_type`", "`absorbing_element`", "`edge`"],
        ),
    ],
)
def test_compound_id_description_names_replacement(op, replacements):
    description = _description(op)
    assert "planned for deprecation" in description.lower()
    for name in replacements:
        assert name in description


def test_compound_id_description_without_replacement_has_no_notice():
    class PlainIDQuery(CompoundIDQuery):
        @staticmethod
        def validate_identifer(idx):
            raise NotImplementedError

    assert "deprecation" not in _description(PlainIDQuery(field_name="plain_id"))


@pytest.mark.parametrize(
    "op, bad, good",
    [
        (MultiBatteryIDQuery(), "mp-149", "mp-149_Li"),
        (MultiThermoIDQuery(), "mp-149-NOPE", "mp-149_GGA"),
        (XASIDQuery(), "mp-149-XRD-Fe-K", "mp-149-XANES-Fe-K"),
    ],
)
def test_compound_id_query_names_invalid_ids_in_400(op, bad, good):
    param = f"{op.field_name}s"
    with pytest.raises(HTTPException) as exc:
        op.query(**{param: f"{good}, {bad}"})
    assert exc.value.status_code == 400
    assert repr(bad) in exc.value.detail
    assert repr(good) not in exc.value.detail
    assert op.field_name in exc.value.detail


@pytest.mark.parametrize(
    "op, idx",
    [
        (MultiBatteryIDQuery(), "mp-149_Li"),
        (MultiThermoIDQuery(), "mp-149_GGA"),
        (XASIDQuery(), "mp-149-XANES-Fe-K"),
    ],
)
def test_compound_id_query_ignores_empty_values(op, idx):
    param = f"{op.field_name}s"
    expected = op.query(**{param: idx})
    assert expected["criteria"]
    assert op.query(**{param: f"{idx},, ,"}) == expected
    assert op.query(**{param: " , "}) == {"criteria": {}}
