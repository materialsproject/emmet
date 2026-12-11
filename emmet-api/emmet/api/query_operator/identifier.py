from abc import abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from dataclasses import field as dataclass_field
from fastapi import HTTPException, Query
from inspect import Parameter, Signature

from emmet.api.query_operator import QueryOperator
from emmet.api.utils import split_csv
from emmet.core.types.typing import CompoundIDType


@dataclass
class CompoundIDQuery(QueryOperator):
    """Query an identifier field that is a composition of multiple document fields.

    Supports querying one or multiple suffixed IDs.

    Will assume that the name of the input query is
    `field_name`s.

    See emmet.api.routes.materials.thermo.query_operators.MultiThermoIDQuery
    for a concrete implementation.

    Args:
    field_name (str) : Name of the compound identifier field
    identifier_fields (tuple of str) : Names of the fields which
        compose the compound identifier. The first field is
        assumed to be AlphaID-like. The second and any ensuing fields
        are assumened to be Enum-like.
    replacement (str) : Description of the query parameters to use instead of
        this one. When set, the parameter description states that this
        parameter is planned for deprecation.
    pre_processor (callable) : Splits the query value into identifier strings.
        Empty strings are ignored.
    """

    field_name: str = "identifier"
    identifier_fields: tuple[str, ...] = ("material_id",)
    replacement: str = ""
    pre_processor: Callable[[str], list[str]] = dataclass_field(default=split_csv)

    @staticmethod
    @abstractmethod
    def validate_identifer(idx: str) -> CompoundIDType:
        """Validate a compound ID consistent with a parent schema."""

    @property
    def num_suffixes(self) -> int:
        return len(self.identifier_fields) - 1

    def __post_init__(self) -> None:

        field = f"{self.field_name}s"
        description = f"Comma-separated list of {self.field_name} values to query on."
        if self.replacement:
            description += (
                " Planned for deprecation in a future release."
                f" Query with {self.replacement} instead."
            )
        params = [
            Parameter(
                field,
                Parameter.KEYWORD_ONLY,
                default=Query(
                    default=None,
                    description=description,
                ),
                annotation=str,
            )
        ]

        def _query(**kwargs):

            identifiers = dict.fromkeys(
                v for v in self.pre_processor(kwargs.get(field) or "") if v
            )
            if len(identifiers) == 0:
                return {"criteria": {}}

            identifiers_as_components = []
            invalid = []
            for idx in identifiers:
                try:
                    identifiers_as_components.append(self.validate_identifer(idx))
                except ValueError:
                    invalid.append(idx)
            if invalid:
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid {self.field_name} value(s): "
                    f"{', '.join(map(repr, invalid))}",
                )

            components = {
                self.identifier_fields[0]: {
                    str(component["identifier"])
                    for component in identifiers_as_components
                },
                **{
                    suffix: {
                        component["suffix"][i].value
                        for component in identifiers_as_components
                    }
                    for i, suffix in enumerate(self.identifier_fields[1:])
                },
            }

            return {"criteria": {k: {"$in": sorted(v)} for k, v in components.items()}}

        self.query = _query  # type: ignore
        self.query.__signature__ = Signature(params)  # type: ignore

    def query(self):
        """Stub query function for abstract class."""
