"""Define utilities for emmet-api."""

from __future__ import annotations

import base64
import inspect
from typing import TYPE_CHECKING, Any, Literal

from bson.objectid import ObjectId
from fastapi import HTTPException

from emmet.core.mpid import STRICT_ID_PREFIXES, AlphaID, check_strict_identifier
from emmet.core.types.typing import ID_PADLEN, ID_PREFIX

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable


QUERY_PARAMS = ["criteria", "properties", "skip", "limit"]
STORE_PARAMS = dict[
    Literal[
        "criteria",
        "properties",
        "sort",
        "skip",
        "limit",
        "request",
        "pipeline",
        "count_hint",
        "agg_hint",
        "update",
        "facets",
        "id_format",
        "forward",
        "pagination_token",
    ],
    Any,
]


def split_csv(x: str) -> list[str]:
    return [y.strip() for y in x.split(",")]


def match_case(values: list[str], allowed: Iterable[str]) -> list[str]:
    """Return the item of `allowed` that equals each of `values`, ignoring case.

    Raises a 422 error that lists the values with no match.
    """
    allowed_by_lower = {a.lower(): a for a in allowed}
    if unknown := [v for v in values if v.lower() not in allowed_by_lower]:
        raise HTTPException(
            status_code=422, detail=f"Unknown value(s): {', '.join(map(repr, unknown))}"
        )
    return [allowed_by_lower[v.lower()] for v in values]


def merge_queries(queries: list[STORE_PARAMS]) -> STORE_PARAMS:
    criteria: STORE_PARAMS = {}
    properties: list[str] = []
    for sub_query in queries:
        if "criteria" in sub_query:
            criteria.update(sub_query["criteria"])
        if "properties" in sub_query:
            properties.extend(sub_query["properties"])

    remainder: STORE_PARAMS = {
        k: v
        for query in queries
        for k, v in query.items()
        if k not in ["criteria", "properties"]
    }

    return {
        "criteria": criteria,
        "properties": properties if len(properties) > 0 else None,
        **remainder,
    }


def merge_atlas_queries(queries: list[STORE_PARAMS]) -> STORE_PARAMS:
    """Merge queries for atlas search, same keys, e.g. "equals", are merged into a list."""
    criteria: list[dict] = []
    properties: list[str] = []
    for sub_query in queries:
        if "criteria" in sub_query:
            criteria += [{k: v} for k, v in sub_query["criteria"].items()]
        if sub_query.get("properties", False):
            properties.extend(sub_query["properties"])

    remainder: STORE_PARAMS = {
        k: v
        for query in queries
        for k, v in query.items()
        if k not in ["criteria", "properties"]
    }

    return {
        "criteria": criteria,
        "properties": properties if len(properties) > 0 else None,
        **remainder,
    }


def attach_signature(function: Callable, defaults: dict, annotations: dict) -> None:
    """
    Attaches signature for defaults and annotations for parameters to function.

    Args:
        function: callable function to attach the signature to
        defaults: dictionary of parameters -> default values
        annotations: dictionary of type annotations for the parameters
    """
    required_params = [
        inspect.Parameter(
            param,
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
            default=defaults.get(param),
            annotation=annotations.get(param),
        )
        for param in annotations
        if param not in defaults
    ]

    optional_params = [
        inspect.Parameter(
            param,
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
            default=defaults.get(param),
            annotation=annotations.get(param),
        )
        for param in defaults
    ]

    function.__signature__ = inspect.Signature(required_params + optional_params)  # type: ignore[attr-defined]


def serialization_helper(obj):
    if isinstance(obj, ObjectId):
        return str(obj)
    elif isinstance(obj, bytes):
        return base64.b64encode(obj).decode("utf-8")
    raise TypeError


def process_identifiers(
    ids: str,
    use_prefix: bool = True,
    *,
    strict: bool = False,
    allowed_prefixes: Iterable[str] = STRICT_ID_PREFIXES,
) -> list[str]:
    """Process a comma-separated string of identifiers.

    This function ensures backwards compatibility of the API
    before and after the transition to AlphaIDs.

    Args:
        ids (str) : A comma-separated list of IDs, accepting
            either legacy MPID format, or new AlphaID format
        use_prefix (bool): Whether to use the prefix in the
            returned IDs.
        strict (bool): If False (default), each ID is coerced as leniently as
            possible: any prefix is discarded, so "fake-149" -> "mp-aaaaaaft".
            If True, each ID (after trimming surrounding whitespace) must be a
            bare ID ("149", "ft") or "<prefix>-<id>" with a prefix in
            `allowed_prefixes`; otherwise a ValueError listing every invalid ID
            is raised. See `emmet.core.mpid.check_strict_identifier`.
        allowed_prefixes (Iterable[str]): Prefixes permitted in strict mode.
            Ignored when `strict` is False.

    Returns:
        list of str

    Raises:
        ValueError: if `strict` is True and any ID is invalid.

    Example:
        ```py
        process_identifiers('mp-149, mp-aft,994')
        >>> ['mp-aaaaaaft', 'mp-aaaaaaft', 'mp-aaaaabmg']

        process_identifiers('mp-149, fake-149', strict=True)
        >>> ValueError: Invalid identifier 'fake-149': prefix 'fake' is not one of mp.
        ```
    """
    if not ids:
        return []

    if strict:
        errors: list[str] = []
        for idx in ids.split(","):
            try:
                check_strict_identifier(idx.strip(), allowed_prefixes=allowed_prefixes)
            except ValueError as exc:
                errors.append(str(exc))
        if errors:
            raise ValueError("; ".join(errors))

    return [
        str(
            AlphaID(
                idx.split("-", 1)[-1].strip(),
                prefix=ID_PREFIX if use_prefix else None,
                padlen=ID_PADLEN,
            )
        )
        for idx in ids.split(",")
    ]
