from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial
from typing import Any

from fastapi import Query

from emmet.api.query_operator import BoolQuery, InQuery, QueryOperator
from emmet.api.utils import STORE_PARAMS, match_case, process_identifiers, split_csv
from emmet.core.phonon import (
    NoNacReason,
    PheasyFitRoute,
    PhononMethod,
    PhononStabilityClass,
    phonon_version_key,
)
from emmet.core.types.enums import ValueEnum

logger = logging.getLogger(__name__)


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


_STABILITY_CLASSES = ", ".join(c.value for c in PhononStabilityClass)
_PHEASY_FIT_ROUTES = ", ".join(r.value for r in PheasyFitRoute)
_NO_NAC_REASONS = ", ".join(r.value for r in NoNacReason)


def _parse_enum_values(enum_cls: type[ValueEnum], values: str) -> list[str]:
    return match_case(split_csv(values), [m.value for m in enum_cls])


@dataclass
class PhononStabilityClassQuery(InQuery):
    """Generate a query for phonon stability classes."""

    field_name: str = "phonon_stability_class"
    pre_processor: Callable[[str], list[str]] = field(
        default=partial(_parse_enum_values, PhononStabilityClass)
    )

    def query(
        self,
        phonon_stability_class: str | None = Query(
            None,
            description=(
                "Comma-separated list of phonon stability classes to query on "
                f"({_STABILITY_CLASSES})."
            ),
        ),
    ) -> STORE_PARAMS:
        return self._prepare_query(phonon_stability_class)


@dataclass
class EnlargedSupercellQuery(BoolQuery):
    """Generate a query on whether an enlarged supercell was used."""

    field_name: str = "enlarged_supercell_used"

    def query(
        self,
        enlarged_supercell_used: bool | None = Query(
            None,
            description=(
                "Whether an enlarged supercell was used. False matches only "
                "documents with an explicit False value."
            ),
        ),
    ) -> STORE_PARAMS:
        return self._prepare_query(enlarged_supercell_used)


@dataclass
class PheasyFitRouteQuery(InQuery):
    """Generate a query for Pheasy invariance fit routes."""

    field_name: str = "pheasy_fit_route"
    pre_processor: Callable[[str], list[str]] = field(
        default=partial(_parse_enum_values, PheasyFitRoute)
    )

    def query(
        self,
        pheasy_fit_route: str | None = Query(
            None,
            description=(
                "Comma-separated list of Pheasy invariance fit routes to query on "
                f"({_PHEASY_FIT_ROUTES})."
            ),
        ),
    ) -> STORE_PARAMS:
        return self._prepare_query(pheasy_fit_route)


@dataclass
class HasNacQuery(BoolQuery):
    """Generate a query on whether non-analytical correction (NAC) was applied."""

    field_name: str = "has_nac"

    def query(
        self,
        has_nac: bool | None = Query(
            None,
            description=(
                "Whether non-analytical correction (NAC) was applied. False matches "
                "only documents with an explicit False value."
            ),
        ),
    ) -> STORE_PARAMS:
        return self._prepare_query(has_nac)


@dataclass
class NoNacReasonQuery(InQuery):
    """Generate a query for reasons non-analytical correction was not applied."""

    field_name: str = "no_nac_reason"
    pre_processor: Callable[[str], list[str]] = field(
        default=partial(_parse_enum_values, NoNacReason)
    )

    def query(
        self,
        no_nac_reason: str | None = Query(
            None,
            description=(
                "Comma-separated list of no-NAC reasons to query on "
                f"({_NO_NAC_REASONS})."
            ),
        ),
    ) -> STORE_PARAMS:
        return self._prepare_query(no_nac_reason)


@dataclass
class PhononVersionQuery(InQuery):
    """Generate a query for release versions of Materials Project's Harmonic Phonon Database.

    Without `version`, and with `collection` set, only documents of the newest
    version are matched, plus documents without a version (e.g., dfpt).
    Documents of older versions are not returned. Versions that are not of the
    form "v<major>.<minor>" are ignored when finding the newest.
    """

    field_name: str = "version"
    collection: Any = None

    async def latest_version(self) -> str | None:
        """The newest version stored in `collection`, None if no document has one."""
        valid = []
        for version in await self.collection.distinct(self.field_name):
            if not isinstance(version, str):
                continue
            try:
                phonon_version_key(version)
            except ValueError:
                logger.warning(f"Ignoring invalid phonon database version {version!r}")
                continue
            valid.append(version)
        return max(valid, key=phonon_version_key) if valid else None

    async def query(  # type: ignore[override]
        self,
        version: str | None = Query(
            None,
            description=(
                "Comma-separated list of release versions of Materials Project's Harmonic "
                "Phonon Database to query on (e.g., 'v1.1' or 'v1.2'). Defaults to the "
                "latest release. Data without a release version, such as dfpt, is only "
                "returned by queries that do not set this parameter."
            ),
        ),
    ) -> STORE_PARAMS:
        if version:
            return self._prepare_query(version)
        if self.collection is not None and (latest := await self.latest_version()):
            return {"criteria": {self.field_name: {"$in": [latest, None]}}}
        return {"criteria": {}}
