from fastapi import HTTPException, Query
from pydantic import BaseModel

from emmet.api.query_operator import QueryOperator
from emmet.api.utils import STORE_PARAMS, split_csv
from emmet.core.utils import dynamic_import


class SparseFieldsQuery(QueryOperator):
    def __init__(
        self,
        model: type[BaseModel],
        default_fields: list[str] | None = None,
        deprecated_fields: list[str] | None = None,
    ):
        """
        Args:
            model: PyDantic Model that represents the underlying data source
            default_fields: default fields to return in the API response if no fields are explicitly requested.
                Each must be a field of `model`, or start with one followed by `.`.
            deprecated_fields: names that are not fields of `model` but are still accepted in `_fields`.
                They are listed as planned for deprecation in the `_fields` description.
        """
        self.model = model

        model_name = self.model.__name__  # type: ignore
        model_fields = list(self.model.model_fields)
        known_fields = set(model_fields) | {
            info.alias for info in self.model.model_fields.values() if info.alias
        }

        def unknown_names(names: list[str]) -> list[str]:
            return [
                name
                for name in names
                if name.split(".", 1)[0] not in known_fields
                and name not in self.deprecated_fields
            ]

        self.deprecated_fields = (
            [] if deprecated_fields is None else list(deprecated_fields)
        )
        self.default_fields = (
            model_fields if default_fields is None else list(default_fields)
        )

        if unknown := unknown_names(self.default_fields):
            raise ValueError(
                f"default_fields are not fields of {model_name}: {', '.join(unknown)}"
            )

        deprecation_note = (
            f" Planned for deprecation: `{'` `'.join(self.deprecated_fields)}`."
            if self.deprecated_fields
            else ""
        )

        def query(
            _fields: str = Query(
                None,
                description=f"Fields to project from {model_name!s} as a list of comma separated strings.\
                    Fields include: `{'` `'.join(model_fields)}`.{deprecation_note}",
            ),
            _all_fields: bool = Query(False, description="Include all fields."),
        ) -> STORE_PARAMS:
            """
            Pagination parameters for the API Endpoint.

            Raises a 422 error that lists the requested fields that are unknown.
            """
            properties = (
                split_csv(_fields) if isinstance(_fields, str) else self.default_fields
            )
            if unknown := unknown_names(properties):
                raise HTTPException(
                    status_code=422,
                    detail=f"Unknown field(s): {', '.join(map(repr, unknown))}",
                )
            if _all_fields:
                properties = model_fields

            return {"properties": properties}

        self.query = query  # type: ignore

    def query(self):
        """Stub query function for abstract class."""

    def meta(self) -> dict:
        """
        Returns metadata for the Sparse field set.
        """
        return {"default_fields": self.default_fields}

    def as_dict(self) -> dict:
        """
        Special as_dict implemented to convert pydantic models into strings.
        """
        d = vars(self)
        d["model"] = f"{self.model.__module__}.{self.model.__name__}"
        return d

    @classmethod
    def from_dict(cls, d):
        """
        Special from_dict to autoload the pydantic model from the location string.
        """
        model = d.get("model")
        if isinstance(model, str):
            model = dynamic_import(model)

        assert issubclass(
            model, BaseModel
        ), "The resource model has to be a PyDantic Model"
        d["model"] = model

        return cls(**d)
