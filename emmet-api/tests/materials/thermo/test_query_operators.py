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
