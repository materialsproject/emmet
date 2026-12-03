"""Entry types, entry quality and thermo type preference.

Helpers to determine the `EntryType` of a `ComputedEntry` or
`ComputedStructureEntry`, and to rank entries and thermo types.

An entry's functional is stored in `entry.parameters["run_type"]`. Its entry
type, which distinguishes entries that share a functional (e.g. `R2SCAN` and
`R2SCAN_PBE_64`), is stored in `entry.data["run_type"]`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from emmet.core.types.enums import EntryType, ThermoType
from emmet.core.types.pymatgen_types.computed_entries_adapter import EntryID

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from emmet.core.io.pymatgen import ComputedEntry, ComputedStructureEntry

ENTRY_QUALITY: Mapping[EntryType, int] = {
    EntryType.GGA: 1,
    EntryType.GGA_U: 2,
    EntryType.SCAN: 3,
    EntryType.R2SCAN: 4,
    EntryType.R2SCAN_PBE_64: 5,
}
"""Higher is better. Entry types not listed (PBESol, HSE) rank 0."""

THERMO_TYPE_PREFERENCE: tuple[ThermoType, ...] = (
    ThermoType.R2SCAN_PBE_64,
    ThermoType.GGA_GGA_U_R2SCAN,
    ThermoType.R2SCAN,
    ThermoType.GGA_GGA_U,
    ThermoType.UNKNOWN,
)
"""Thermo types, most preferred first."""


def _entry_id_suffix(entry_id: object) -> str | None:
    if entry_id is None:
        return None
    try:
        return str(EntryID.model_validate(entry_id).suffix)
    except Exception:
        return None


def entry_type_of(entry: ComputedEntry | ComputedStructureEntry) -> EntryType | None:
    """Kind of blessed entry that `entry` is, or None if it can't be told.

    Sources, in order:
        1. `entry.data["run_type"]`, as a `BlessedCalcs` field name or a
           `RunType` string, in any case
        2. the suffix of `entry.entry_id`
        3. the functional in `entry.parameters["run_type"]`
    """
    candidates = (
        (entry.data or {}).get("run_type"),
        _entry_id_suffix(entry.entry_id),
    )
    for candidate in candidates:
        if candidate is not None:
            try:
                return EntryType(str(candidate))
            except ValueError:
                pass
    return EntryType.from_run_type((entry.parameters or {}).get("run_type"))


def entry_quality(entry: ComputedEntry | ComputedStructureEntry) -> int:
    """Quality score of `entry`, higher is better. 0 if unknown."""
    entry_type = entry_type_of(entry)
    return ENTRY_QUALITY.get(entry_type, 0) if entry_type is not None else 0


def preferred_thermo_type(available: Iterable[str | ThermoType]) -> ThermoType | None:
    """Most preferred thermo type among `available`.

    Values are parsed case-insensitively (e.g. `"r2SCAN"` is
    `ThermoType.R2SCAN`); values that are not thermo types are skipped.

    Returns:
        The best thermo type per `THERMO_TYPE_PREFERENCE`, or None if
        `available` has no recognized thermo type.
    """
    parsed = set()
    for value in available:
        try:
            parsed.add(ThermoType(str(value)))
        except ValueError:
            continue
    return next((t for t in THERMO_TYPE_PREFERENCE if t in parsed), None)
