import pytest
from fastapi import HTTPException

from emmet.api.routes.materials.thermo.query_operators import (
    IsStableQuery,
    MultiThermoTypeQuery,
)


def test_is_stable_operator():
    op = IsStableQuery()

    assert op.query(is_stable=True) == {"criteria": {"is_stable": True}}


def test_thermo_type_operator_maps_r2scan():
    op = MultiThermoTypeQuery()

    assert op.query(thermo_types="GGA_GGA+U,R2SCAN") == {
        "criteria": {"thermo_type": {"$in": ["GGA_GGA+U", "r2SCAN"]}}
    }


def test_thermo_type_operator_ignores_case():
    op = MultiThermoTypeQuery()

    assert op.query(thermo_types="gga_gga+u, r2scan, gga") == {
        "criteria": {"thermo_type": {"$in": ["GGA_GGA+U", "r2SCAN", "GGA"]}}
    }


def test_thermo_type_operator_rejects_unknown_value():
    op = MultiThermoTypeQuery()

    with pytest.raises(HTTPException) as exc:
        op.query(thermo_types="GGA_GGA+U,foo")
    assert exc.value.status_code == 422
