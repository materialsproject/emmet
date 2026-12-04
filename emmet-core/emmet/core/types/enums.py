"""Define enums with custom de-/serialization behavior.

Note that only the base classes for enums and enums
that are used widely across the code base should be
put here.

For example, `ValueEnum` is defined here, with custom
pydantic serialization features.

Similarly, `TaskState` is used across many sub-modules
in `emmet-core` and therefore is defined here.

Enums which only have one purpose / exist only within
one module, can and should remain in that module.
"""

from __future__ import annotations

from enum import Enum
from itertools import product
from functools import total_ordering
from typing import TYPE_CHECKING

from pydantic_core import CoreSchema, core_schema
from emmet.core.io.pymatgen import Element

if TYPE_CHECKING:
    from typing import Any, Self

    from pydantic import GetCoreSchemaHandler, GetJsonSchemaHandler


@total_ordering
class ValueEnum(Enum):
    """
    Enum that serializes to string as the value.

    While this method has an `as_dict` method, this
    returns a `str`. This is to ensure deserialization
    to a `str` when functions like `monty.json.jsanitize`
    are called on a ValueEnum with `strict = True` and
    `enum_values = False` (occurs often in jobflow).
    """

    def __str__(self) -> str:
        return str(self.value)

    def _comparison_key(self, other: object) -> str | None:
        """Return the string to compare against, or None if unsupported."""
        if isinstance(other, self.__class__):
            return str(other)
        if isinstance(other, str):
            return other
        return None

    def __eq__(self, other: object) -> bool:
        """Special equals to enable comparing members to their string values."""
        key = self._comparison_key(other)
        if key is None:
            return NotImplemented
        return str(self) == key

    def __lt__(self, other: object) -> bool:
        key = self._comparison_key(other)
        if key is None:
            return NotImplemented
        return str(self) < key

    def __hash__(self) -> int:
        """Hash consistently with string equality."""
        return hash(str(self))

    @classmethod
    def __get_pydantic_core_schema__(
        cls, _source_type: Any, _handler: GetCoreSchemaHandler
    ) -> core_schema.CoreSchema:
        """Ensure pydantic (de)serialization."""

        from_str_schema = core_schema.chain_schema(
            [
                core_schema.str_schema(),
                core_schema.with_info_plain_validator_function(cls.validate),
            ]
        )
        return core_schema.json_or_python_schema(
            json_schema=from_str_schema,
            python_schema=from_str_schema,
            serialization=core_schema.plain_serializer_function_ser_schema(
                lambda instance: instance.value
            ),
        )

    @classmethod
    def __get_pydantic_json_schema__(
        cls, _core_schema: CoreSchema, handler: GetJsonSchemaHandler
    ) -> dict[str, Any]:
        json_schema = handler(core_schema.str_schema())
        json_schema = handler.resolve_ref_schema(json_schema)
        return json_schema

    @classmethod
    def validate(cls, __input_value: Any, _: core_schema.ValidationInfo) -> Self:
        """Define pydantic validator for emmet enums."""
        if isinstance(__input_value, str):
            return (
                cls[__input_value]
                if __input_value in cls.__members__
                else cls(__input_value)
            )
        elif isinstance(__input_value, ValueEnum):
            return __input_value  # type: ignore[return-value]
        raise ValueError(f"Invalid {cls.__name__}: {__input_value}")


class DocEnum(ValueEnum):
    """
    Enum with docstrings support
    from: https://stackoverflow.com/a/50473952
    """

    def __new__(cls, value, doc=None):
        """add docstring to the member of Enum if exists

        Args:
            value: Enum member value
            doc: Enum member docstring, None if not exists
        """
        self = object.__new__(cls)  # calling super().__new__(value) here would fail
        self._value_ = value
        if doc is not None:
            self.__doc__ = doc
        return self


class IgnoreCaseEnum(ValueEnum):
    """Enum that permits case-insensitve lookup.

    Reference issue:
    https://github.com/materialsproject/api/issues/869
    """

    @classmethod
    def _missing_(cls, value):
        for member in cls:
            if member.value.upper() == value.upper():
                return member

    def _comparison_key(self, other: object) -> str | None:
        """Normalize strings through case-insensitive member lookup.

        Members compare equal to their value regardless of case
        (e.g. `RunType.r2SCAN == "R2SCAN"`). Strings that are not
        members fall back to a plain string comparison.
        """
        if isinstance(other, str):
            try:
                return str(self.__class__(other))
            except ValueError:
                return other
        return super()._comparison_key(other)


class VaspObject(ValueEnum):
    """Types of VASP data objects."""

    BANDSTRUCTURE = "bandstructure"
    DOS = "dos"
    CHGCAR = "chgcar"
    AECCAR0 = "aeccar0"
    AECCAR1 = "aeccar1"
    AECCAR2 = "aeccar2"
    TRAJECTORY = "trajectory"
    ELFCAR = "elfcar"
    WAVECAR = "wavecar"
    LOCPOT = "locpot"
    OPTIC = "optic"
    PROCAR = "procar"


class StoreTrajectoryOption(ValueEnum):
    FULL = "full"
    PARTIAL = "partial"
    NO = "no"


class TaskState(ValueEnum):
    """
    VASP Calculation State
    """

    SUCCESS = "successful"
    FAILED = "failed"
    ERROR = "error"

    @classmethod
    def _missing_(cls, value):
        if isinstance(value, bool):
            return cls.SUCCESS if value else cls.FAILED
        super()._missing_(value)


class DeprecationMessage(DocEnum):
    MANUAL = "M", "Manual deprecation"
    SYMMETRY = (
        "S001",
        "Could not determine crystalline space group, needed for input set check.",
    )
    KPTS = "C001", "Too few KPoints"
    KSPACING = "C002", "KSpacing not high enough"
    ENCUT = "C002", "ENCUT too low"
    FORCES = "C003", "Forces too large"
    MAG = "C004", "At least one site magnetization is too large"
    POTCAR = (
        "C005",
        "At least one POTCAR used does not agree with the pymatgen input set",
    )
    CONVERGENCE = "E001", "Calculation did not converge"
    MAX_SCF = "E002", "Max SCF gradient too large"
    LDAU = "I001", "LDAU Parameters don't match the inputset"
    SET = ("I002", "Cannot validate due to missing or problematic input set")
    UNKNOWN = "U001", "Cannot validate due to unknown calc type"


class BatteryType(str, ValueEnum):  # type: ignore[misc]  # str comparisons win at runtime
    """
    Enum for battery type
    """

    insertion = "insertion"
    conversion = "conversion"


class ThermoType(IgnoreCaseEnum):
    """Thermodynamic hull types used in the database."""

    GGA_GGA_U = "GGA_GGA+U"
    GGA_GGA_U_R2SCAN = "GGA_GGA+U_R2SCAN"
    R2SCAN = "R2SCAN"
    R2SCAN_PBE_64 = "R2SCAN_PBE_64"
    UNKNOWN = "UNKNOWN"


class EntryType(IgnoreCaseEnum):
    """Kind of a blessed entry in a materials document.

    Members are named, and valued, after the fields of
    `emmet.core.vasp.material.BlessedCalcs` (the keys of
    `MaterialsDoc.entries`). This is distinct from the functional stored
    in `entry.parameters["run_type"]`: the functional is what pymatgen's
    compatibility schemes read, while the entry type also carries
    distinctions the functional does not, e.g. `R2SCAN_PBE_64`.

    Lookup is case-insensitive and also accepts the `RunType` spelling of
    a member (see `ENTRY_TYPE_ALIASES`), e.g. `EntryType("GGA+U")`.
    """

    GGA = "GGA"
    GGA_U = "GGA_U"
    PBESol = "PBESol"
    SCAN = "SCAN"
    R2SCAN = "R2SCAN"
    R2SCAN_PBE_64 = "R2SCAN_PBE_64"
    HSE = "HSE"

    @classmethod
    def _missing_(cls, value):
        if not isinstance(value, str):
            return None
        if (member := super()._missing_(value)) is not None:
            return member
        for member in cls:
            if (alias := ENTRY_TYPE_ALIASES.get(member.name)) and (
                alias.upper() == value.upper()
            ):
                return member
        return None

    @classmethod
    def from_run_type(cls, run_type: Any) -> EntryType | None:
        """Entry type for a functional (`RunType` or its string), if any."""
        if run_type is None:
            return None
        try:
            return cls(str(run_type))
        except (ValueError, TypeError):
            return None


ENTRY_TYPE_ALIASES: dict[str, str] = {
    "GGA_U": "GGA+U",
    "PBESol": "PBEsol",
    "R2SCAN": "r2SCAN",
    "HSE": "HSE06",
}
"""`RunType` spelling of `EntryType` members whose name differs from it."""


class XasEdge(ValueEnum):
    """
    The interaction edge for XAS
    There are 2n-1 sub-components to each edge where
    K: n=1
    L: n=2
    M: n=3
    N: n=4
    """

    K = "K"
    L2 = "L2"
    L3 = "L3"
    L2_3 = "L2,3"


class XasType(ValueEnum):
    """
    The type of XAS Spectrum
    XANES - Just the near-edge region
    EXAFS - Just the extended region
    XAFS - Fully stitched XANES + EXAFS
    """

    XANES = "XANES"
    EXAFS = "EXAFS"
    XAFS = "XAFS"


XasLabel = ValueEnum(  # type: ignore[call-arg]
    "XasLabel",
    {
        "_".join(x.value for x in v): "-".join(x.value for x in v)
        for v in product(XasType, Element, XasEdge)
    },
)
"""High combinatorial label for XAS data."""
