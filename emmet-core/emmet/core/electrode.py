from __future__ import annotations

import re
from collections import defaultdict
from typing import TYPE_CHECKING, Annotated, overload

from pydantic import BaseModel, Field, model_validator

from emmet.core.base import EmmetBaseModel
from emmet.core.io.pymatgen import (
    AbstractElectrode,
    Composition,
    ComputedEntry,
    ComputedStructureEntry,
    ConversionElectrode,
    DummySpecies,
    Element,
    InsertionElectrode,
    PhaseDiagram,
    Species,
)
from emmet.core.mpid import AlphaID, MPID
from emmet.core.types.enums import BatteryType
from emmet.core.types.pymatgen_types.balanced_reaction_adapter import (
    BalancedReactionType,
)
from emmet.core.types.pymatgen_types.composition_adapter import CompositionType
from emmet.core.types.pymatgen_types.electrode_adapter import (
    ConversionElectrodeType,
    InsertionElectrodeType,
)
from emmet.core.types.pymatgen_types.element_adapter import ElementType
from emmet.core.types.pymatgen_types.structure_adapter import StructureType
from emmet.core.types.typing import (
    DateTimeType,
    IdDisplayFormat,
    MaterialIdentifierType,
    format_compound_identifier,
    validate_compound_identifier,
)
from emmet.core.utils import type_override, utcnow

if TYPE_CHECKING:
    from collections.abc import Sequence
    from typing import Literal, Self

    from emmet.core.types.typing import CompoundIDType


@overload
def validate_battery_id(
    idx: str, as_components: Literal[True] = True
) -> CompoundIDType: ...


@overload
def validate_battery_id(idx: str, as_components: Literal[False] = False) -> str: ...


def validate_battery_id(idx: str, as_components: bool = False) -> str | CompoundIDType:
    """Validate an insertion electode battery ID."""
    return validate_compound_identifier(  # type: ignore[call-overload]
        idx,
        suffixes=(Element,),
        separator="_",
        use_prefix=True,
        as_components=as_components,
    )


def compute_battery_id(
    material_ids: Sequence[str | MPID | AlphaID],
    working_ion: str | Element,
) -> str:
    """Compute canonical ``battery_id`` from ``material_ids`` and ``working_ion``."""
    if not material_ids or not working_ion:
        raise ValueError("No battery identifier could be determined.")
    alpha_ids = [AlphaID(idx) for idx in material_ids]
    non_mvc_ids = [idx for idx in alpha_ids if not idx.string.startswith("mvc")]
    if not non_mvc_ids:
        raise ValueError("No battery identifier could be determined.")
    min_mpid = min(non_mvc_ids)
    return validate_battery_id(f"{min_mpid}_{working_ion}", as_components=False)


class VoltagePairDoc(BaseModel):
    """
    Data for individual voltage steps.
    Note: Each voltage step is represented as a sub_electrode (ConversionElectrode/InsertionElectrode)
        object to gain access to some basic statistics about the voltage step
    """

    formula_charge: str | None = Field(
        None, description="The chemical formula of the charged material."
    )

    formula_discharge: str | None = Field(
        None, description="The chemical formula of the discharged material."
    )

    max_delta_volume: float | None = Field(
        None,
        description="Volume changes in % for a particular voltage step using: "
        "max(charge, discharge) / min(charge, discharge) - 1.",
    )

    average_voltage: float | None = Field(
        None, description="The average voltage in V for a particular voltage step."
    )

    capacity_grav: float | None = Field(
        None, description="Gravimetric capacity in mAh/g."
    )

    capacity_vol: float | None = Field(
        None, description="Volumetric capacity in mAh/cc."
    )

    energy_grav: float | None = Field(
        None, description="Gravimetric energy (Specific energy) in Wh/kg."
    )

    energy_vol: float | None = Field(
        None, description="Volumetric energy (Energy Density) in Wh/l."
    )

    fracA_charge: float | None = Field(
        None, description="Atomic fraction of the working ion in the charged state."
    )

    fracA_discharge: float | None = Field(
        None, description="Atomic fraction of the working ion in the discharged state."
    )

    @classmethod
    def from_sub_electrode(cls, sub_electrode: AbstractElectrode, **kwargs):
        """
        Convert a pymatgen electrode object to a document
        """
        return cls(**sub_electrode.get_summary_dict(), **kwargs)


@type_override(
    {"id_charge": MaterialIdentifierType, "id_discharge": MaterialIdentifierType}
)
class InsertionVoltagePairDoc(VoltagePairDoc):
    """
    Features specific to insertion electrode
    """

    stability_charge: float | None = Field(
        None, description="The energy above hull of the charged material in eV/atom."
    )

    stability_discharge: float | None = Field(
        None, description="The energy above hull of the discharged material in eV/atom."
    )

    id_charge: MaterialIdentifierType | int | None = Field(
        None, description="The Materials Project ID of the charged structure."
    )

    id_discharge: MaterialIdentifierType | int | None = Field(
        None, description="The Materials Project ID of the discharged structure."
    )


class ConversionVoltagePairDoc(VoltagePairDoc):
    """
    Features specific to conversion electrode
    """

    reaction: BalancedReactionType | None = Field(
        None,
        description="The reaction that characterizes that particular voltage step.",
    )


@type_override({"all_elements": list[ElementType]})
class EntriesCompositionSummary(BaseModel):
    """
    Composition summary data for all material entries associated with this electrode.
    Included to enable better searching via the API.
    """

    all_formulas: list[str] | None = Field(
        None,
        description="Reduced formulas for material entries across all voltage pairs.",
    )

    all_chemsys: list[str] | None = Field(
        None,
        description="Chemical systems for material entries across all voltage pairs.",
    )

    all_formula_anonymous: list[str] | None = Field(
        None,
        description="Anonymous formulas for material entries across all voltage pairs.",
    )

    all_elements: list[ElementType | Species | DummySpecies] | None = Field(
        None,
        description="Elements in material entries across all voltage pairs.",
    )

    all_composition_reduced: dict[str, list[float]] | None = Field(
        None,
        description="Composition reduced data for entries across all voltage pairs.",
    )

    @classmethod
    def from_compositions(cls, compositions: list[Composition]):
        all_formulas = list({comp.reduced_formula for comp in compositions})
        all_chemsys = list({comp.chemical_system for comp in compositions})
        all_formula_anonymous = list({comp.anonymized_formula for comp in compositions})
        all_elements = sorted(compositions)[-1].elements

        all_composition_reduced = defaultdict(set)

        for comp in compositions:
            comp_red = comp.get_reduced_composition_and_factor()[0].as_dict()

            for ele, num in comp_red.items():
                all_composition_reduced[ele].add(num)

        return cls(
            all_formulas=all_formulas,
            all_chemsys=all_chemsys,
            all_formula_anonymous=all_formula_anonymous,
            all_elements=all_elements,
            all_composition_reduced={
                k: sorted(list(v)) for k, v in all_composition_reduced.items()
            },
        )


class BaseElectrode(EmmetBaseModel):
    battery_type: BatteryType | None = Field(
        None, description="The type of battery (insertion or conversion)."
    )

    material_ids: list[MaterialIdentifierType] | None = Field(
        None,
        description="The ids of all structures that matched to the present host lattice, regardless of stability. "
        "The stable entries can be found in the adjacent pairs.",
    )

    thermo_type: str | None = Field(
        None,
        description="The functional type used to compute the thermodynamics of this electrode document.",
    )

    battery_formula: str | None = Field(
        None,
        description="Reduced formula with working ion range produced by combining the charge and discharge formulas.",
    )

    working_ion: ElementType | None = Field(
        None, description="The working ion as an Element object."
    )

    num_steps: int | None = Field(
        None,
        description="The number of distinct voltage steps in from fully charge to "
        "discharge based on the stable intermediate states.",
    )

    max_voltage_step: float | None = Field(
        None, description="Maximum absolute difference in adjacent voltage steps."
    )

    last_updated: DateTimeType = Field(
        description="Timestamp for the most recent calculation for this Material document.",
    )

    framework: CompositionType | None = Field(
        None, description="The chemical compositions of the host framework."
    )

    framework_formula: str | None = Field(
        None, description="The id for this battery document."
    )

    elements: list[ElementType] | None = Field(
        None,
        description="The atomic species contained in this electrode (not including the working ion).",
    )

    nelements: int | None = Field(
        None,
        description="The number of elements in the material (not including the working ion).",
    )

    chemsys: str | None = Field(
        None,
        description="The chemical system this electrode belongs to (not including the working ion).",
    )

    formula_anonymous: str | None = Field(
        None,
        title="Anonymous Formula",
        description="Anonymized representation of the formula (not including the working ion).",
    )

    warnings: list[str] | None = Field(
        None, description="Any warnings related to this electrode data."
    )

    battery_id: Annotated[str, IdDisplayFormat(format_compound_identifier)] | None = (
        Field(
            None,
            description="The id for this battery document is the numerically smallest "
            "material_id followed by the working ion.",
        )
    )

    @model_validator(mode="after")
    def _set_battery_id(self) -> Self:
        """Populate ``battery_id`` from ``material_ids`` and ``working_ion`` when omitted."""
        if self.battery_id is None and self.material_ids and self.working_ion:
            try:
                self.battery_id = compute_battery_id(
                    self.material_ids, self.working_ion
                )
            except ValueError:
                pass
        return self


class InsertionElectrodeDoc(InsertionVoltagePairDoc, BaseElectrode):
    """
    Insertion electrode
    """

    host_structure: StructureType | None = Field(
        None, description="Host structure (structure without the working ion)."
    )

    adj_pairs: list[InsertionVoltagePairDoc] | None = Field(
        None, description="Returns all of the voltage steps material pairs."
    )

    entries_composition_summary: EntriesCompositionSummary | None = Field(
        None,
        description="Composition summary data for all material in entries across all voltage pairs.",
    )

    electrode_object: InsertionElectrodeType | None = Field(
        None,
        description="The Pymatgen electrode object.",
    )

    @classmethod
    def from_entries(
        cls,
        grouped_entries: list[ComputedStructureEntry],
        working_ion_entry: ComputedEntry,
        strip_structures: bool = False,
    ) -> InsertionElectrodeDoc | None:
        try:
            ie = InsertionElectrode.from_entries(
                entries=grouped_entries,
                working_ion_entry=working_ion_entry,
                strip_structures=strip_structures,
            )
        except IndexError:
            return None

        d = cls.get_elec_doc(ie)
        d["last_updated"] = utcnow()

        stripped_host = ie.fully_charged_entry.structure.copy()
        stripped_host.remove_species([d["working_ion"]])
        elements = stripped_host.composition.elements
        chemsys = stripped_host.composition.chemical_system
        framework = Composition(d["framework_formula"])
        dchg_comp = Composition(d["formula_discharge"])
        battery_formula = get_battery_formula(
            Composition(d["formula_charge"]),
            dchg_comp,
            ie.working_ion,
        )

        compositions = []
        for doc in d["adj_pairs"]:
            compositions.append(Composition(doc["formula_charge"]))
            compositions.append(Composition(doc["formula_discharge"]))

        entries_composition_summary = EntriesCompositionSummary.from_compositions(
            compositions
        )

        # Check if more than one working ion per transition metal and warn
        warnings = []
        if any([element.is_transition_metal for element in dchg_comp]):
            transition_metal_fraction = sum(
                [
                    dchg_comp.get_atomic_fraction(elem)
                    for elem in dchg_comp
                    if elem.is_transition_metal
                ]
            )
            if (
                dchg_comp.get_atomic_fraction(ie.working_ion)
                / transition_metal_fraction
                > 1.0
            ):
                warnings.append("More than one working ion per transition metal")
        else:
            warnings.append("Transition metal not found")

        return cls(
            battery_type="insertion",  # type: ignore
            host_structure=stripped_host.as_dict(),
            framework=framework,
            battery_formula=battery_formula,
            electrode_object=ie,
            elements=elements,
            nelements=len(elements),
            chemsys=chemsys,
            formula_anonymous=framework.anonymized_formula,
            entries_composition_summary=entries_composition_summary,
            warnings=warnings,
            **d,
        )

    @staticmethod
    def get_elec_doc(ie: InsertionElectrode) -> dict:
        """
        Gets a summary doc for an InsertionElectrode object.
        Similar to InsertionElectrode.get_summary_dict() with modifications specific
        to the Materials Project.
        Args:
            ie (pymatgen InsertionElectrode): electrode_object
        Returns:
            summary doc
        """
        entries = ie.get_all_entries()

        def get_dict_from_elec(ie):
            d = {
                "average_voltage": ie.get_average_voltage(),
                "max_voltage": ie.max_voltage,
                "min_voltage": ie.min_voltage,
                "max_delta_volume": ie.max_delta_volume,
                "max_voltage_step": ie.max_voltage_step,
                "capacity_grav": ie.get_capacity_grav(),
                "capacity_vol": ie.get_capacity_vol(),
                "energy_grav": ie.get_specific_energy(),
                "energy_vol": ie.get_energy_density(),
                "working_ion": ie.working_ion.symbol,
                "num_steps": ie.num_steps,
                "fracA_charge": ie.voltage_pairs[0].frac_charge,
                "fracA_discharge": ie.voltage_pairs[-1].frac_discharge,
                "framework_formula": ie.framework_formula,
                "id_charge": ie.fully_charged_entry.data["material_id"],
                "formula_charge": ie.fully_charged_entry.composition.reduced_formula,
                "id_discharge": ie.fully_discharged_entry.data["material_id"],
                "formula_discharge": ie.fully_discharged_entry.composition.reduced_formula,
                "max_instability": ie.get_max_instability(),
                "min_instability": ie.get_min_instability(),
                "material_ids": [itr_ent.data["material_id"] for itr_ent in entries],
                "stable_material_ids": [
                    itr_ent.data["material_id"] for itr_ent in ie.get_stable_entries()
                ],
                "unstable_material_ids": [
                    itr_ent.data["material_id"] for itr_ent in ie.get_unstable_entries()
                ],
            }

            if all("decomposition_energy" in e.data for e in entries):
                thermo_data = {
                    "stability_charge": ie.fully_charged_entry.data[
                        "decomposition_energy"
                    ],
                    "stability_discharge": ie.fully_discharged_entry.data[
                        "decomposition_energy"
                    ],
                    "stability_data": {
                        e.entry_id: e.data["decomposition_energy"] for e in entries
                    },
                }
            else:
                thermo_data = {
                    "stability_charge": None,
                    "stability_discharge": None,
                    "stability_data": {},
                }
            d.update(thermo_data)

            return d

        d = get_dict_from_elec(ie)

        d["adj_pairs"] = list(
            map(get_dict_from_elec, ie.get_sub_electrodes(adjacent_only=True))
        )

        return d


class ConversionElectrodeDoc(ConversionVoltagePairDoc, BaseElectrode):
    """
    Conversion electrode
    """

    initial_comp_formula: str | None = Field(
        None,
        description="The starting composition for the ConversionElectrode represented as a string/formula.",
    )

    adj_pairs: list[ConversionVoltagePairDoc] | None = Field(
        None, description="Returns all of the voltage steps material pairs."
    )

    electrode_object: ConversionElectrodeType | None = Field(
        None, description="The Pymatgen conversion electrode object."
    )

    @classmethod
    def from_composition_and_entries(
        cls,
        composition: Composition,
        entries: list[ComputedEntry],
        working_ion_symbol: str,
        battery_id: str,
        thermo_type: str,
    ):
        ce = ConversionElectrode.from_composition_and_entries(
            comp=composition,
            entries_in_chemsys=entries,
            working_ion_symbol=working_ion_symbol,
        )
        d = cls.get_conversion_elec_doc(ce)  # type: ignore[arg-type]
        return cls(battery_id=battery_id, thermo_type=thermo_type, **d)

    @classmethod
    def from_composition_and_pd(
        cls,
        comp: Composition,
        pd: PhaseDiagram,
        working_ion_symbol: str,
        battery_id: str,
        thermo_type: str,
    ):
        ce = ConversionElectrode.from_composition_and_pd(
            comp=comp, pd=pd, working_ion_symbol=working_ion_symbol
        )
        d = cls.get_conversion_elec_doc(ce)  # type: ignore[arg-type]
        return cls(battery_id=battery_id, thermo_type=thermo_type, **d)

    @staticmethod
    def get_conversion_elec_doc(ce: ConversionElectrode) -> dict:
        """
        Gets a summary doc for a ConversionElectrode object.
        Args:
            ie (pymatgen ConversionElectrode): electrode_object
        Returns:
            summary doc
        """

        def get_dict_from_conversion_elec(ce):
            fracA_charge = ce.voltage_pairs[0].frac_charge
            fracA_discharge = ce.voltage_pairs[-1].frac_discharge
            x_charge = fracA_charge * ce.framework.num_atoms / (1 - fracA_charge)
            x_discharge = (
                fracA_discharge * ce.framework.num_atoms / (1 - fracA_discharge)
            )
            comp_charge = ce.framework + {ce.working_ion.symbol: x_charge}
            comp_discharge = ce.framework + {ce.working_ion.symbol: x_discharge}

            battery_formula = get_battery_formula(
                comp_charge,
                comp_discharge,
                ce.working_ion,
            )

            d = {
                "battery_type": "conversion",
                "battery_formula": battery_formula,
                "framework": ce.framework,
                "framework_formula": ce.framework_formula,
                "initial_comp_formula": ce.initial_comp_formula,
                "chemsys": ce.framework.chemical_system,
                "elements": ce.framework.elements,
                "nelements": len(ce.framework.elements),
                "formula_anonymous": ce.framework.anonymized_formula,
                "electrode_object": ce.as_dict(),
                "average_voltage": ce.get_average_voltage(),
                "max_voltage": ce.max_voltage,
                "min_voltage": ce.min_voltage,
                "max_delta_volume": ce.max_delta_volume,
                "max_voltage_step": ce.max_voltage_step,
                "capacity_grav": ce.get_capacity_grav(),
                "capacity_vol": ce.get_capacity_vol(),
                "energy_grav": ce.get_specific_energy(),
                "energy_vol": ce.get_energy_density(),
                "working_ion": ce.working_ion.symbol,
                "num_steps": ce.num_steps,
                "fracA_charge": fracA_charge,
                "fracA_discharge": fracA_discharge,
                "formula_charge": comp_charge.reduced_formula,
                "formula_discharge": comp_discharge.reduced_formula,
                "reaction": ce.voltage_pairs[0].rxn.as_dict(),
                "last_updated": utcnow(),
            }
            return d

        d = get_dict_from_conversion_elec(ce)

        d["adj_pairs"] = list(
            map(
                get_dict_from_conversion_elec, ce.get_sub_electrodes(adjacent_only=True)
            )
        )

        return d


def get_battery_formula(
    charge_comp: Composition, discharge_comp: Composition, working_ion: Element
):
    working_ion_subscripts = []

    for comp in [charge_comp, discharge_comp]:
        comp_dict = comp.get_el_amt_dict()

        working_ion_num = (
            comp_dict.pop(working_ion.value) if working_ion.value in comp_dict else 0
        )
        temp_comp = Composition.from_dict(comp_dict)

        (temp_reduced, n) = temp_comp.get_reduced_composition_and_factor()

        new_subscript = re.sub(".00$", "", "{:.2f}".format(working_ion_num / n))
        if new_subscript != "0":
            new_subscript = new_subscript.rstrip("0")

        working_ion_subscripts.append(new_subscript)

    return (
        working_ion.value
        + "-".join(working_ion_subscripts)
        + temp_reduced.reduced_formula
    )
