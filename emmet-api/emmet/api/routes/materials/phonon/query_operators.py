from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial

from fastapi import Query

from emmet.api.query_operator import InQuery, QueryOperator
from emmet.api.utils import STORE_PARAMS, match_case, process_identifiers
from emmet.core.phonon import PhononMethod


@dataclass
class MultiPhononIDQuery(InQuery):
    """Generate a query for different phonon ids."""

    field_name: str = "identifier"
    pre_processor: Callable[[str], list[str]] = field(
        default=partial(process_identifiers, use_prefix=False)
    )

    def query(
        self,
        identifiers: str | None = Query(
            None, description="Comma-separated list of phonon_ids to query on"
        ),
    ) -> STORE_PARAMS:
        return self._prepare_query(identifiers)


class PhononMethodQuery(QueryOperator):
    """
    Method to query phonon method
    """

    def query(
        self,
        phonon_method: str = Query(
            None,
            description="Phonon Method to search for",
        ),
    ) -> STORE_PARAMS:
        crit = {}
        if phonon_method:
            allowed = [m.value for m in PhononMethod]
            crit = {"phonon_method": match_case([phonon_method], allowed)[0]}

        return {"criteria": crit}
