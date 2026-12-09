from typing import Annotated, Any, TypeVar, NotRequired, TypedDict

import orjson
from pydantic import (
    BaseModel,
    BeforeValidator,
    Field,
    TypeAdapter,
    WrapSerializer,
    model_validator,
)
from emmet.core.io.pymatgen import ComputedEntry, ComputedStructureEntry

from emmet.core.types.enums import ThermoType
from emmet.core.types.pymatgen_types.element_adapter import ElementType
from emmet.core.types.pymatgen_types.structure_adapter import (
    StructureType,
    pop_empty_structure_keys,
)
from emmet.core.types.typing import (
    IdDisplayFormat,
    MaterialIdentifierType,
    TaskIdentifierType,
    format_compound_identifier,
    format_identifier,
)
from emmet.core.utils import type_override
from emmet.core.vasp.calc_types.enums import RunType
from emmet.core.vasp.calculation import PotcarSpec


DATASET_SEPARATOR = ":"


@type_override({"suffix": ThermoType})
class EntryID(BaseModel):
    identifier: MaterialIdentifierType
    suffix: RunType | ThermoType
    separator: str = Field(default="-")
    dataset: str | None = Field(
        default=None,
        description="Dataset the entry belongs to, rendered as `:<dataset>` after the suffix.",
    )

    @model_validator(mode="before")
    def validate_string(cls, data: Any) -> Any:
        if isinstance(data, str):
            sep = cls.model_fields["separator"].default
            data, _, dataset = data.partition(DATASET_SEPARATOR)
            parts = data.rsplit(sep, 1)
            return {
                "identifier": parts[0],
                "suffix": parts[1],
                "dataset": dataset or None,
            }

        return data

    def __repr__(self) -> str:
        return f"EntryID(identifier={repr(self.identifier)}, suffix={repr(self.suffix)}, separator='{self.separator}', dataset={repr(self.dataset)})"

    def __str__(self) -> str:
        entry_id = self.separator.join([self.identifier.string, self.suffix.value])
        if self.dataset:
            return f"{entry_id}{DATASET_SEPARATOR}{self.dataset}"
        return entry_id

    def __eq__(self, other) -> bool:
        if other is None:
            return False

        if isinstance(other, EntryID):
            return (
                self.identifier == other.identifier
                and self.suffix == other.suffix
                and self.separator == other.separator
                and self.dataset == other.dataset
            )

        if isinstance(other, str):
            return str(self) == other

        raise NotImplementedError(f"Cannot compare EntryID with {type(other)}")

    def __hash__(self):
        return hash(str(self))


def format_entry_id(value: Any, *, legacy: bool) -> Any:
    """Render the identifier of an entry id in either the legacy or AlphaID form.

    Entry ids are stored as the dumped `EntryID` model,
    `{"identifier": "mp-aaaaaaft", "suffix": "GGA", "separator": "-"}`, but may
    also be held as a string, `"mp-aaaaaaft-GGA"`, e.g. by entries which were
    built in memory. Only the identifier is reformatted, the suffix and
    separator are kept as they are.

    Args:
        value: The entry id, in either of its forms.
        legacy: See `emmet.core.types.typing.format_identifier`.

    Returns:
        The same kind of value as `value`. A dict is copied, not modified.
        Values of any other kind are returned unchanged.
    """
    if isinstance(value, dict):
        if not value.get("identifier"):
            return value
        return {**value, "identifier": format_identifier(value["identifier"], legacy)}
    if isinstance(value, str):
        return format_compound_identifier(value, legacy)
    return value


EntryIDType = Annotated[EntryID, IdDisplayFormat(format_entry_id)]
"""An `EntryID`, which documents hold as `{identifier, suffix, separator, dataset}`."""


class TypedCEDataDict(TypedDict):
    oxide_type: NotRequired[str | None]
    aspherical: NotRequired[bool | None]
    last_updated: NotRequired[str | None]
    task_id: NotRequired[TaskIdentifierType | None]
    material_id: NotRequired[MaterialIdentifierType | None]
    # Element keys become str, so pymatgen's Entry.as_dict can dump them
    oxidation_states: NotRequired[
        dict[Annotated[str, BeforeValidator(str)], float] | None
    ]
    license: NotRequired[str | None]
    # `EntryType` value of the entry; see `emmet.core.entry_quality.entry_type_of`.
    # The functional is in `parameters["run_type"]`.
    run_type: NotRequired[str | None]


class TypedCEParameterDict(TypedDict):
    potcar_spec: NotRequired[list[PotcarSpec] | None]
    run_type: NotRequired[str | None]
    is_hubbard: NotRequired[bool | None]
    hubbards: NotRequired[dict[str, float] | None]  # type: ignore[type-arg]


# TypedEnergyAdjustmentDict = TypedDict(
#     "TypedEnergyAdjustmentDict",
#     {
#         "@module": str,
#         "@class": str,
#         "@version": str,
#         "value": float,
#         "uncertainty": float,
#         "name": str,
#         "cls": MaterialsProject2020Compatibility | MaterialsProjectDFTMixingScheme,
#         "description": str,
#     },
# )

# TypedCompositionEnergyAdjustmentDict = TypedDict(
#     "TypedCompositionEnergyAdjustmentDict",
#     {
#         "@module": str,
#         "@class": str,
#         "@version": str,
#         "adj_per_atom": float,
#         "n_atoms": int,
#         "uncertainty_per_atom": float,
#         "name": str,
#         "cls": MaterialsProject2020Compatibility | MaterialsProjectDFTMixingScheme,
#         "description": str,
#     },
# )

# TypedTemperatureEnergyAdjustmentDict = TypedDict(
#     "TypedTemperatureEnergyAdjustmentDict",
#     {
#         "@module": str,
#         "@class": str,
#         "@version": str,
#         "adj_per_deg": float,
#         "temp": float,
#         "n_atoms": int,
#         "uncertainty_per_deg": float,
#         "name": str,
#         "cls": MaterialsProject2020Compatibility | MaterialsProjectDFTMixingScheme,
#         "description": str,
#     },
# )


# Used for running deserialization not dependent on
# type of energy_adjustments
_TypedComputedEntryDict = TypedDict(  # type: ignore[name-match]
    "_TypedComputedEntryDict",
    {
        "@module": str,
        "@class": str,
        "energy": float,
        "composition": dict[ElementType, float],
        "entry_id": NotRequired[EntryIDType | None],
        "correction": NotRequired[float | None],
        "parameters": NotRequired[TypedCEParameterDict | None],
        "data": NotRequired[TypedCEDataDict | None],
    },
)


class TypedComputedEntryDict(_TypedComputedEntryDict):
    # energy_adjustments: list[
    #     TypedCompositionEnergyAdjustmentDict
    #     | TypedEnergyAdjustmentDict
    #     | TypedTemperatureEnergyAdjustmentDict
    # ]
    energy_adjustments: NotRequired[str | None]


class TypedComputedStructureEntryDict(TypedComputedEntryDict):
    structure: StructureType


ComputedEntryTypeVar = TypeVar(
    "ComputedEntryTypeVar",
    ComputedEntry,
    TypedComputedEntryDict,
)


ComputedStructureEntryTypeVar = TypeVar(
    "ComputedStructureEntryTypeVar",
    ComputedStructureEntry,
    TypedComputedStructureEntryDict,
)


def entry_serializer(entry, nxt, info) -> dict[str, Any]:
    # need to beat pmg serialization to get correct (material/task/entry)_id serialization
    entry.data = TypeAdapter(TypedCEDataDict).dump_python(entry.data)

    default_serialized_object = nxt(entry.as_dict())

    format = info.context.get("format") if info.context else None
    if format == "arrow":
        default_serialized_object["energy_adjustments"] = orjson.dumps(
            default_serialized_object["energy_adjustments"]
        )

    return default_serialized_object


def pop_cse_empty_keys(cse: dict) -> dict[str, Any]:
    if cse.get("structure"):
        cse["structure"] = pop_empty_structure_keys(cse["structure"])
    cse["data"] = {k: v for k, v in cse["data"].items() if v is not None}  # type: ignore[typeddict-item]
    cse["parameters"] = {k: v for k, v in cse["parameters"].items() if v}  # type: ignore[typeddict-item]

    return cse


def entry_deserializer(entry: dict[str, Any] | ComputedEntry | ComputedStructureEntry):
    if isinstance(entry, dict):
        entry_dict: dict[str, Any] = TypeAdapter(  # type: ignore[assignment]
            _TypedComputedEntryDict
        ).validate_python(entry, extra="allow")

        entry_cls: type[ComputedEntry | ComputedStructureEntry]
        entry_type: type[TypedComputedEntryDict | TypedComputedStructureEntryDict]

        match entry_dict["@class"]:
            case "ComputedEntry":
                entry_cls = ComputedEntry
                entry_type = TypedComputedEntryDict
            case "ComputedStructureEntry":
                entry_cls = ComputedStructureEntry
                entry_type = TypedComputedStructureEntryDict
                entry_dict = pop_cse_empty_keys(entry_dict)

        if "energy_adjustments" in entry_dict and any(
            [
                isinstance(entry_dict["energy_adjustments"], _type)
                for _type in (str, bytes)
            ]
        ):
            validated_entry: dict[str, Any] = dict(
                TypeAdapter(entry_type).validate_python(entry_dict)
            )
            validated_entry["energy_adjustments"] = orjson.loads(
                validated_entry["energy_adjustments"]
            )
            entry_dict = validated_entry

        return entry_cls.from_dict(entry_dict)

    return entry


ComputedEntryType = Annotated[
    ComputedEntryTypeVar,
    BeforeValidator(entry_deserializer),
    WrapSerializer(entry_serializer, return_type=dict[str, Any]),
]


ComputedStructureEntryType = Annotated[
    ComputedStructureEntryTypeVar,
    BeforeValidator(entry_deserializer),
    WrapSerializer(entry_serializer, return_type=dict[str, Any]),
]
