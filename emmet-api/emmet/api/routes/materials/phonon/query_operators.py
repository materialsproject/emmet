from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial
from typing import Any

from fastapi import HTTPException, Query

from emmet.api.query_operator import BoolQuery, InQuery, QueryOperator
from emmet.api.utils import STORE_PARAMS, match_case, process_identifiers, split_csv
from emmet.core.phonon import (
    NoNacReason,
    PheasyFitRoute,
    PhononMethod,
    PhononQpointType,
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


_PHONON_METHODS = ", ".join(m.value for m in PhononMethod)


class PhononMethodQuery(QueryOperator):
    """Query on the phonon method; pheasy unless another method is given."""

    def query(
        self,
        phonon_method: str | None = Query(
            PhononMethod.PHEASY.value,
            description="Phonon method to search for "
            f"({_PHONON_METHODS}). Defaults to pheasy.",
        ),
    ) -> STORE_PARAMS:
        allowed = [m.value for m in PhononMethod]
        method = match_case([phonon_method or PhononMethod.PHEASY.value], allowed)[0]
        return {"criteria": {"phonon_method": method}}


_STABILITY_CLASSES = ", ".join(c.value for c in PhononStabilityClass)
_PHEASY_FIT_ROUTES = ", ".join(r.value for r in PheasyFitRoute)
_NO_NAC_REASONS = ", ".join(r.value for r in NoNacReason)
_QPOINT_TYPES = ", ".join(t.value for t in PhononQpointType)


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
class MinFrequencyQpointTypeQuery(InQuery):
    """Generate a query for where the lowest phonon frequency lies."""

    field_name: str = "min_frequency_qpoint_type"
    pre_processor: Callable[[str], list[str]] = field(
        default=partial(_parse_enum_values, PhononQpointType)
    )

    def query(
        self,
        min_frequency_qpoint_type: str | None = Query(
            None,
            description=(
                "Comma-separated list of q-point types of the lowest phonon frequency "
                f"to query on ({_QPOINT_TYPES})."
            ),
        ),
    ) -> STORE_PARAMS:
        return self._prepare_query(min_frequency_qpoint_type)


@dataclass
class IsHubbardQuery(BoolQuery):
    """Generate a query on whether the calculations used DFT+U."""

    field_name: str = "is_hubbard"

    def query(
        self,
        is_hubbard: bool | None = Query(
            None,
            description=(
                "Whether the supercell calculations used DFT+U. False matches only "
                "documents with an explicit False value."
            ),
        ),
    ) -> STORE_PARAMS:
        return self._prepare_query(is_hubbard)


@dataclass
class IsSpinPolarizedQuery(BoolQuery):
    """Generate a query on whether the calculations were spin polarized."""

    field_name: str = "is_spin_polarized"

    def query(
        self,
        is_spin_polarized: bool | None = Query(
            None,
            description=(
                "Whether the supercell calculations were spin polarized. False matches "
                "only documents with an explicit False value."
            ),
        ),
    ) -> STORE_PARAMS:
        return self._prepare_query(is_spin_polarized)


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

    Requested versions match stored versions by number, ignoring case, whitespace
    and the leading "v" ("V1.2" and "1.2" match "v1.2"). With `collection` set,
    versions not stored in it return a 422 error. Without `collection`, only the
    format is checked.

    Without `version`, and with `collection` set, only documents of the newest
    version are matched, plus documents without a version (e.g., dfpt).
    Documents of older versions are not returned. Stored versions that are not
    of the form "v<major>[.<minor>...]" are ignored.
    """

    field_name: str = "version"
    collection: Any = None

    async def known_versions(self) -> dict[tuple[int, ...], str]:
        """Valid versions stored in `collection`, keyed by `phonon_version_key`."""
        known: dict[tuple[int, ...], str] = {}
        for version in await self.collection.distinct(self.field_name):
            if not isinstance(version, str):
                continue
            try:
                known.setdefault(phonon_version_key(version), version)
            except ValueError:
                logger.warning(f"Ignoring invalid phonon database version {version!r}")
        return known

    async def latest_version(self) -> str | None:
        """The newest version stored in `collection`, None if no document has one."""
        known = await self.known_versions()
        return known[max(known)] if known else None

    async def _resolve(self, version: str) -> list[str]:
        """Stored versions that match the comma-separated `version`.

        Raises a 422 error that lists the values with no match.
        """
        requested = split_csv(version)
        known = await self.known_versions() if self.collection is not None else None
        resolved: list[str] = []
        unknown: list[str] = []
        for item in requested:
            try:
                key = phonon_version_key(item)
            except ValueError:
                unknown.append(item)
                continue
            if known is None:
                resolved.append(item)
            elif key in known:
                resolved.append(known[key])
            else:
                unknown.append(item)

        if unknown:
            detail = f"Unknown value(s): {', '.join(map(repr, unknown))}"
            if known:
                detail += f". Known versions: {', '.join(map(repr, (known[k] for k in sorted(known))))}"
            raise HTTPException(status_code=422, detail=detail)
        return resolved

    async def query(  # type: ignore[override]
        self,
        version: str | None = Query(
            None,
            description=(
                "Comma-separated list of release versions of Materials Project's Harmonic "
                "Phonon Database to query on (e.g., 'v1.1' or 'v1.2'), matched "
                "case-insensitively. Unknown versions return an error. Only pheasy data "
                "has release versions. Defaults to the latest release. Data without a "
                "release version, such as dfpt (`phonon_method=dfpt`), is only returned "
                "by queries that do not set this parameter."
            ),
        ),
    ) -> STORE_PARAMS:
        if version:
            return {
                "criteria": {self.field_name: {"$in": await self._resolve(version)}}
            }
        if self.collection is not None and (latest := await self.latest_version()):
            return {"criteria": {self.field_name: {"$in": [latest, None]}}}
        return {"criteria": {}}
