from collections.abc import Sequence

from fastapi import Query
from pydantic import BaseModel

from emmet.api.query_operator import QueryOperator
from emmet.api.utils import STORE_PARAMS
from emmet.core.utils import dynamic_import


class SparseFieldsQuery(QueryOperator):
    def __init__(
        self,
        model: type[BaseModel],
        default_fields: list[str] | None = None,
        synthetic_fields: dict[str, Sequence[str]] | None = None,
    ):
        """
        Args:
            model: PyDantic Model that represents the underlying data source
            default_fields: default fields to return in the API response if no fields are explicitly requested.
            synthetic_fields: mapping of synthesized response field names to the stored DB
                component fields required to compute them when projected.
        """
        self.model = model

        model_name = self.model.__name__  # type: ignore
        model_fields = list(self.model.__fields__.keys())  # type: ignore

        self.default_fields = (
            model_fields if default_fields is None else list(default_fields)
        )
        self.synthetic_fields = (
            {k: tuple(v) for k, v in synthetic_fields.items()}
            if synthetic_fields
            else None
        )

        def query(
            _fields: str = Query(
                None,
                description=f"Fields to project from {model_name!s} as a list of comma separated strings.\
                    Fields include: `{'` `'.join(model_fields)}`",
            ),
            _all_fields: bool = Query(False, description="Include all fields."),
        ) -> STORE_PARAMS:
            """
            Pagination parameters for the API Endpoint.
            """
            properties = (
                [f.strip() for f in _fields.split(",")]
                if isinstance(_fields, str)
                else list(self.default_fields)
            )
            if _all_fields:
                properties = list(model_fields)

            if self.synthetic_fields:
                extra_properties: list[str] = []
                for synth_field, dep_fields in self.synthetic_fields.items():
                    if synth_field in properties:
                        for dep in dep_fields:
                            if dep not in properties and dep not in extra_properties:
                                extra_properties.append(dep)
                if extra_properties:
                    return {
                        "properties": [*properties, *extra_properties],
                        "unrequested_properties": extra_properties,
                    }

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
