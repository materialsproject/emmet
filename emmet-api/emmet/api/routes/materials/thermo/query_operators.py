from collections.abc import Callable
from dataclasses import dataclass, field
from fastapi import Query

from emmet.api.query_operator import QueryOperator
from emmet.api.query_operator.core import InQuery
from emmet.api.query_operator.identifier import CompoundIDQuery
from emmet.api.utils import STORE_PARAMS, match_case, split_csv
from emmet.core.thermo import validate_thermo_id
from emmet.core.types.enums import ThermoType
from emmet.core.types.typing import CompoundIDType
from emmet.core.vasp.calc_types.enums import RunType


class IsStableQuery(QueryOperator):
    """
    Method to generate a query on whether a material is stable
    """

    def query(
        self,
        is_stable: bool | None = Query(
            None, description="Whether the material is stable."
        ),
    ):
        crit = {}

        if is_stable is not None:
            crit["is_stable"] = is_stable

        return {"criteria": crit}


@dataclass
class MultiThermoIDQuery(CompoundIDQuery):
    """
    Method to generate a query for different root-level thermo_id values
    """

    field_name: str = "thermo_id"
    identifier_fields: tuple[str, ...] = ("material_id", "thermo_type")

    @staticmethod
    def validate_identifer(idx: str) -> CompoundIDType:
        """Validate a thermo ID string."""
        tid = validate_thermo_id(idx, as_components=True)
        # TODO: temporary workaround because `thermo_type` is a union
        # of RunType and ThermoType, and thermo entries in blue
        # currently all have RunType.r2SCAN, not ThermoType.R2SCAN
        if tid["suffix"][0] == ThermoType.R2SCAN:
            tid["suffix"] = (RunType.r2SCAN,)
        return tid


def split_thermo_types(query_str: str) -> list[str]:
    """Split thermo types, match their case to the ThermoType and RunType values,
    and map R2SCAN to r2SCAN, the value r2SCAN thermo docs store (see MultiThermoIDQuery).
    """
    allowed = [t.value for t in ThermoType] + [r.value for r in RunType]
    thermo_types = [match_case(t, allowed) for t in split_csv(query_str)]
    return [
        RunType.r2SCAN.value if t == ThermoType.R2SCAN.value else t
        for t in thermo_types
    ]


@dataclass
class MultiThermoTypeQuery(InQuery):
    """
    Method to generate a query for different root-level thermo_type values
    """

    field_name: str = "thermo_type"
    pre_processor: Callable[[str], list[str]] = field(default=split_thermo_types)

    def query(
        self,
        thermo_types: str | None = Query(
            None, description="Comma-separated list of thermo_type values to query on"
        ),
    ) -> STORE_PARAMS:
        return self._prepare_query(thermo_types)


@dataclass
class MultiPhaseDiagramIDQuery(InQuery):
    """
    Method to generate a query for different root-level phase_diagram_id values
    """

    field_name: str = "phase_diagram_id"

    def query(
        self,
        phase_diagram_ids: str | None = Query(
            None,
            description="Comma-separated list of phase_diagram_id values to query on",
        ),
    ) -> STORE_PARAMS:
        return self._prepare_query(phase_diagram_ids)
