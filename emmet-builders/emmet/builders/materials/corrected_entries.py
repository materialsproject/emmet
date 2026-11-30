import copy
import logging
import warnings
from itertools import filterfalse

from pydantic import BaseModel, Field
from emmet.core.io.pymatgen import Compatibility

from emmet.builders.utils import HiddenPrints
from emmet.core.corrected_entries import CorrectedEntriesDoc
from emmet.core.types.enums import ThermoType
from emmet.core.types.pymatgen_types.computed_entries_adapter import (
    ComputedStructureEntryType,
)

logger = logging.getLogger(__name__)


class CorrectedEntriesBuilderInput(BaseModel):
    entries: list[ComputedStructureEntryType] = Field(
        ...,
        description="""
        List of computed structure entries to apply corrections to.
        Entries MUST belong to a single chemical system (chemsys).
        """,
    )


def build_corrected_entries_doc(
    input: CorrectedEntriesBuilderInput,
    compatibilities: list[Compatibility | None] = [None],
) -> CorrectedEntriesDoc:
    """
    Process computed structure entries using corrections defined in pymatgen
    compatibility classes. Ensures compatibility of energies for entries for
    different thermodynamic hulls.

    Input entries must all belong to the same chemical system. Caller is
    responsible for constructing CorrectedEntriesBuilderInput instances within
    their data pipeline context.

    Args:
        input: CorrectedEntriesBuilderInput with an aggregated list of computed
            structure entries for a single chemical system.
        compatibilities: List of pymatgen compatibility classes to apply to
            input entries.

    Returns:
        CorrectedEntriesDoc: if no Compatibility class(es) are provided, and all
            entries have the same functional, no corrections will be applied and
            entries will simply be passed through to CorrectedEntriesDoc constructor.
    """
    # assumes some form of run_type/thermo_type has been copied into each
    # entries `data` struct (`entry.data`)
    #
    # entry run types can be `emmet.core.vasp.materials.BlessedCalcs` keys or
    # `emmet.core.vasp.calc_types.enums.RunType`, both are case-insensitive
    # and narrow to the same where it matters:
    #    (GGA_U, GGA+U) ->  GGA+U
    #    (r2SCAN , R2SCAN) -> r2SCAN
    #
    # exceptions are HSE and R2SCAN_PBE_64 in the keys of BlessedCalcs,
    # R2SCAN_PBE_64 is the only case with special handling here

    all_entry_types = {e.data["run_type"] for e in input.entries}

    elements = sorted(
        set([el.symbol for e in input.entries for el in e.composition.elements])
    )
    chemsys = "-".join(elements)

    corrected_entries = {}

    R2SCAN = ThermoType.R2SCAN
    PBE_64 = ThermoType.R2SCAN_PBE_64

    for compatibility in compatibilities:
        if compatibility is not None:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                with HiddenPrints():
                    if getattr(compatibility, "name", None) == "MP DFT mixing scheme":
                        # mixing corrections aren't proven for PBE_64 entries,
                        # they get their own bin
                        if PBE_64 in all_entry_types:
                            corrected_entries[str(PBE_64)] = list(
                                filter(
                                    lambda x: x.data["run_type"] == PBE_64,
                                    input.entries,
                                )
                            )

                            input.entries = list(
                                filterfalse(
                                    lambda x: x.data["run_type"] == PBE_64,
                                    input.entries,
                                )
                            )

                        thermo_type = ThermoType.GGA_GGA_U_R2SCAN
                        if R2SCAN in all_entry_types:
                            corrected_entries[str(R2SCAN)] = list(
                                filter(
                                    lambda x: x.data["run_type"] == R2SCAN,
                                    input.entries,
                                )
                            )

                            pd_entries = compatibility.process_entries(
                                copy.deepcopy(input.entries),
                                verbose=False,
                            )

                        else:
                            corrected_entries["R2SCAN"] = []
                            pd_entries = []

                    elif getattr(compatibility, "name", None) == "MP2020":
                        thermo_type = ThermoType.GGA_GGA_U
                        pd_entries = compatibility.process_entries(
                            copy.deepcopy(input.entries), verbose=False
                        )
                    else:
                        thermo_type = ThermoType.UNKNOWN
                        pd_entries = compatibility.process_entries(
                            copy.deepcopy(input.entries), verbose=False
                        )

                    corrected_entries[str(thermo_type)] = pd_entries

        else:
            if len(all_entry_types) > 1:
                raise ValueError(
                    f"More than one functional type has been provided without a mixing scheme for chemsys: {chemsys}"
                )
            else:
                thermo_type = all_entry_types.pop()

            corrected_entries[thermo_type] = copy.deepcopy(input.entries)

    return CorrectedEntriesDoc(chemsys=chemsys, entries=corrected_entries)  # type: ignore[call-arg]
