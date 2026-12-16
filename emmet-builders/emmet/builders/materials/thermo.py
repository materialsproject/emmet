import logging
import warnings
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, Field, model_validator
from emmet.core.io.pymatgen import (
    PhaseDiagram,
    PhaseDiagramError,
    ComputedEntry,
    ComputedStructureEntry,
)

from emmet.builders.utils import HiddenPrints
from emmet.core.base import EmmetMeta
from emmet.core.thermo import PhaseDiagramDoc, ThermoDoc
from emmet.core.types.enums import ThermoType
from emmet.core.types.pymatgen_types.computed_entries_adapter import (
    ComputedStructureEntryType,
)

logger = logging.getLogger(__name__)


def missing_endpoints(chemsys: str, entries: Sequence[ComputedEntry]) -> list[str]:
    """Elements of `chemsys` without an elemental entry in `entries`."""
    present = {
        entry.composition.chemical_system
        for entry in entries
        if entry.composition.is_element
    }
    return sorted(set(chemsys.split("-")) - present)


def outside_elements(chemsys: str, entries: Sequence[ComputedEntry]) -> list[str]:
    """Elements of `entries` not in `chemsys`."""
    elements = {el.symbol for entry in entries for el in entry.composition.elements}
    return sorted(elements - set(chemsys.split("-")))


def is_complete(chemsys: str, entries: Sequence[ComputedEntry]) -> bool:
    """`entries` has an elemental entry for each element of `chemsys` and no others."""
    return not (
        missing_endpoints(chemsys, entries) or outside_elements(chemsys, entries)
    )


class ThermoBuilderInput(BaseModel):
    """
    Minimum inputs required to build ThermoDocs and PhaseDiagramDocs
    for a chemical system.
    """

    chemsys: str = Field(
        ...,
        description="Dash-delimited string of elements in the material.",
    )

    entries: dict[ThermoType, list[ComputedStructureEntryType]] = Field(
        ...,
        description="""
        List of all computed entries for 'chemsys' that are valid for the specified thermo type.
        Entries for elemental endpoints of 'chemsys' are required.
        """,
    )

    @model_validator(mode="after")
    def check_complete(self) -> "ThermoBuilderInput":
        """Raise if an entry list is not `is_complete` for `chemsys`."""
        for thermo_type, entries in self.entries.items():
            problems = []
            if missing := missing_endpoints(self.chemsys, entries):
                problems.append(f"missing endpoints {missing}")
            if outside := outside_elements(self.chemsys, entries):
                problems.append(f"elements outside the system {outside}")
            if problems:
                raise ValueError(
                    f"{thermo_type.value} entries for {self.chemsys}: "
                    + "; ".join(problems)
                )
        return self


class ThermoBuilderOutput(BaseModel):
    """Output of build_thermo_docs_and_phase_diagram_docs function"""

    chemsys: str
    thermo_docs: dict[ThermoType, list[ThermoDoc] | None]
    phase_diagram_docs: dict[ThermoType, PhaseDiagramDoc | None]

    model_config = ConfigDict(revalidate_instances="never")


ThermoPDPair = tuple[list[ThermoDoc] | None, PhaseDiagramDoc | None]


def build_thermo_docs_and_phase_diagram_docs(
    thermo_input: ThermoBuilderInput,
    *,
    builder_meta: EmmetMeta | None = None,
) -> ThermoBuilderOutput:
    """Build thermo and phase-diagram docs. Apply `builder_meta` only to thermo docs."""
    chemsys = thermo_input.chemsys

    thermo_docs = dict()
    phase_diagram_docs = dict()
    for thermo_type, entry_list in thermo_input.entries.items():
        logger.debug(
            f"Processing {len(entry_list)} entries for: {chemsys} and thermo type: {thermo_type}"
        )

        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            with HiddenPrints():
                _thermo_docs, _phase_diagram_doc = _produce_pair(
                    entry_list, thermo_type, chemsys, builder_meta=builder_meta
                )
                thermo_docs[thermo_type] = _thermo_docs
                phase_diagram_docs[thermo_type] = _phase_diagram_doc

    return ThermoBuilderOutput(
        chemsys=chemsys,
        thermo_docs=thermo_docs,
        phase_diagram_docs=phase_diagram_docs,
    )


def _produce_pair(
    computed_structure_entries: list[ComputedStructureEntry],
    thermo_type: ThermoType,
    chemsys: str,
    *,
    builder_meta: EmmetMeta | None = None,
) -> ThermoPDPair:
    phase_diagram_doc = None
    try:
        phase_diagram: PhaseDiagram = ThermoDoc.construct_phase_diagram(
            computed_structure_entries
        )
        thermo_docs: list[ThermoDoc] = ThermoDoc.from_entries(
            computed_structure_entries,
            thermo_type,
            phase_diagram,
            use_max_chemsys=True,
            builder_meta=builder_meta,
            deprecated=False,
        )

        if phase_diagram:
            phase_diagram_id = f"{chemsys}_{thermo_type.value}"
            phase_diagram_doc = PhaseDiagramDoc(  # type: ignore[call-arg]
                phase_diagram_id=phase_diagram_id,
                chemsys=chemsys,
                phase_diagram=phase_diagram,
                thermo_type=thermo_type,
            )

        if not thermo_docs:
            return None, phase_diagram_doc

        return thermo_docs, phase_diagram_doc

    except PhaseDiagramError as p:
        elsyms = []
        for entry in computed_structure_entries:
            elsyms.extend([el.symbol for el in entry.composition.elements])

        logger.error(
            f"Phase diagram error in chemsys {'-'.join(sorted(set(elsyms)))}: {p}"
        )

        return None, None
