"""Core definition of a Materials Document"""

from typing import Self, cast, Any, Literal
from collections.abc import Mapping
from itertools import groupby
from functools import partial

from pydantic import BaseModel, Field
from emmet.core.io.pymatgen import SpacegroupAnalyzer, oxide_type, StructureMatcher

from emmet.core.base import EmmetMeta
from emmet.core.material import MaterialsDoc as CoreMaterialsDoc
from emmet.core.material import PropertyOrigin
from emmet.core.mpid import AlphaID
from emmet.core.settings import EmmetSettings
from emmet.core.tasks import ValidationTaskDoc
from emmet.core.types.enums import ENTRY_TYPE_ALIASES, EntryType
from emmet.core.types.pymatgen_types.computed_entries_adapter import (
    ComputedStructureEntryType,
)
from emmet.core.types.typing import TaskIdentifierType
from emmet.core.utils import utcnow
from emmet.core.vasp.calc_types import CalcType, RunType, TaskType

SETTINGS = EmmetSettings()

R2SCAN_PBE_64 = "R2SCAN_PBE_64"
R2SCAN_PBE_64_MIN_VASP = (6, 4)


def _vasp_major_minor(vasp_version: str | None) -> tuple[int, ...]:
    """(major, minor) from a VASP version string; (0,) if missing or unparseable."""
    if not vasp_version:
        return (0,)
    try:
        return tuple(int(i) for i in vasp_version.split(".")[:2])
    except ValueError:
        return (0,)


class BlessedCalcs(BaseModel, populate_by_name=True):
    GGA: ComputedStructureEntryType | None = Field(None)
    GGA_U: ComputedStructureEntryType | None = Field(None, alias="GGA+U")
    PBESol: ComputedStructureEntryType | None = Field(None, alias="PBEsol")
    SCAN: ComputedStructureEntryType | None = Field(None)
    R2SCAN: ComputedStructureEntryType | None = Field(None, alias="r2SCAN")
    R2SCAN_PBE_64: ComputedStructureEntryType | None = Field(None)
    HSE: ComputedStructureEntryType | None = Field(None, alias="HSE06")


def _check_blessed_calcs_matches_entry_type() -> None:
    # BlessedCalcs fields must match EntryType members and ENTRY_TYPE_ALIASES
    fields = {name: field.alias for name, field in BlessedCalcs.model_fields.items()}
    expected = {
        member.name: ENTRY_TYPE_ALIASES.get(member.name) for member in EntryType
    }
    if fields != expected:
        raise RuntimeError(
            f"BlessedCalcs fields {fields} are out of sync with EntryType {expected}"
        )


_check_blessed_calcs_matches_entry_type()


class MaterialsDoc(CoreMaterialsDoc):
    calc_types: Mapping[TaskIdentifierType, CalcType] | None = Field(  # type: ignore
        None,
        description="Calculation types for all the calculations that make up this material",
    )
    task_types: Mapping[TaskIdentifierType, TaskType] | None = Field(
        None,
        description="Task types for all the calculations that make up this material",
    )
    run_types: Mapping[TaskIdentifierType, RunType] | None = Field(
        None,
        description="Run types for all the calculations that make up this material",
    )
    origins: list[PropertyOrigin] | None = Field(
        None, description="Struct array for tracking the provenance of properties"
    )
    entries: BlessedCalcs | None = Field(
        None, description="Dictionary for tracking entries for VASP calculations"
    )

    @classmethod
    def from_tasks(
        cls,
        task_group: list[ValidationTaskDoc],
        structure_quality_scores: dict[
            str, int
        ] = SETTINGS.VASP_STRUCTURE_QUALITY_SCORES,
        use_statics: bool = SETTINGS.VASP_USE_STATICS,
        commercial_license: bool = True,
        *,
        builder_meta: EmmetMeta | None = None,
        source_licenses: Mapping[str, Literal["BY-C", "BY-NC"]] | None = None,
        **kwargs,
    ) -> Self:
        """
        Converts a group of tasks into one material

        Args:
            task_group: List of task document
            structure_quality_scores: quality scores for various calculation types
            use_statics: Use statics to define a material
            commercial_license: Whether to use BY-C when `builder_meta` is omitted.
            builder_meta: Metadata for the output material.
            source_licenses: License by string task ID. Must cover every selected
                entry. If omitted, entries use the output material's license.
            **kwargs: Additional fields passed through to `MaterialsDoc.from_structure`.
                Unknown keys are ignored. The following are computed by this method
                and must not be supplied (raises TypeError): task_group, meta_structure,
                structure, material_id, last_updated, created_at, task_ids, calc_types,
                run_types, task_types, initial_structures, deprecated, deprecated_tasks,
                origins, entries.
        """
        if len(task_group) == 0:
            raise Exception("Must have more than one task in the group.")
        for task in task_group:
            assert task.task_id is not None
            assert task.completed_at is not None
            assert task.input is not None
            assert task.output is not None
            assert task.output.structure is not None
            assert task.run_type is not None
            assert task.task_type is not None
            assert task.calc_type is not None

        # Metadata
        last_updated = max(task.last_updated for task in task_group)
        created_at = min(
            task.completed_at for task in task_group if task.completed_at is not None
        )
        task_ids = list({task.task_id for task in task_group})

        deprecated_tasks = {task.task_id for task in task_group if not task.is_valid}
        run_types = {task.task_id: task.run_type for task in task_group}
        task_types = {task.task_id: task.task_type for task in task_group}
        calc_types = {task.task_id: task.calc_type for task in task_group}

        structure_optimizations = [
            task
            for task in task_group
            if task.task_type == TaskType.Structure_Optimization  # type: ignore
        ]
        statics = [task for task in task_group if task.task_type == TaskType.Static]  # type: ignore
        structure_calcs = (
            structure_optimizations + statics
            if use_statics
            else structure_optimizations
        )

        valid_docs = [doc for doc in structure_calcs if doc.is_valid]
        if not valid_docs:
            raise ValueError("Group must contain at least one valid task")

        # Material ID
        possible_mat_ids = [task.task_id for task in structure_optimizations]

        if use_statics:
            possible_mat_ids += [task.task_id for task in statics]

        material_id = AlphaID(min(cast(list[str], possible_mat_ids)), prefix="mp")

        # Always prefer a static over a structure opt
        structure_task_quality_scores = {"Structure Optimization": 1, "Static": 2}
        _SPECIAL_TAGS = ["LASPH", "ISPIN"]

        def _eval(task: ValidationTaskDoc, entry_eval: bool = False):
            """
            Helper function to order structures optimization and statics calcs by
            - Functional Type (optional, skip when evaluating entries
                               since entries are grouped by functional)
            - Spin polarization
            - Special Tags
            - Energy
            """

            assert task.input is not None and task.output is not None
            assert task.run_type is not None and task.task_type is not None
            task_run_type = task.run_type
            special_tags = sum(
                (
                    task.input.parameters.get(tag, False)
                    if task.input.parameters
                    else False
                )
                for tag in _SPECIAL_TAGS
            )

            struct_score = -1 * structure_quality_scores.get(task_run_type.value, 0)
            task_score = -1 * structure_task_quality_scores.get(task.task_type.value, 0)
            tag_score = -1 * special_tags
            energy_score = task.output.energy_per_atom

            return (
                (task_score, tag_score, energy_score)
                if entry_eval
                else (struct_score, task_score, tag_score, energy_score)
            )

        structure_calcs.sort(key=_eval)
        best_structure_calc = structure_calcs[0]
        assert best_structure_calc.output is not None
        structure = best_structure_calc.output.structure
        assert structure is not None

        # Initial Structures
        initial_structures = [
            task.input.structure for task in task_group if task.input is not None
        ]
        sm = StructureMatcher(
            ltol=0.1, stol=0.1, angle_tol=0.1, scale=False, attempt_supercell=False
        )
        initial_structures = [
            group[0] for group in sm.group_structures(initial_structures)
        ]

        # Deprecated
        deprecated = all(task.task_id in deprecated_tasks for task in structure_calcs)
        deprecated = deprecated or best_structure_calc.task_id in deprecated_tasks

        # Origins
        origins = [
            PropertyOrigin(
                name="structure",
                task_id=best_structure_calc.task_id,
                last_updated=best_structure_calc.last_updated,
            )
        ]

        if builder_meta is None:
            builder_meta = EmmetMeta(license="BY-C" if commercial_license else "BY-NC")  # type: ignore[call-arg]
        output_license = builder_meta.license

        # Entries
        def _entry(task_doc: ValidationTaskDoc, entry_type: RunType | str):
            assert task_doc.input is not None
            assert task_doc.output is not None
            assert task_doc.output.structure is not None
            # `EntryType` of the entry; the functional is in `parameters["run_type"]`
            blessed = EntryType.from_run_type(entry_type)
            return {
                "@class": "ComputedStructureEntry",
                "@module": "pymatgen.entries.computed_entries",
                "composition": task_doc.output.structure.composition,
                "correction": 0.0,
                "data": {
                    "aspherical": (task_doc.input.parameters or {}).get("LASPH", False),
                    "last_updated": str(utcnow()),
                    "oxide_type": oxide_type(task_doc.output.structure),
                    "material_id": material_id,
                    "task_id": task_doc.task_id,
                    "license": (
                        output_license
                        if source_licenses is None
                        else source_licenses[str(task_doc.task_id)]
                    ),
                    **({"run_type": str(blessed)} if blessed else {}),
                },
                "energy": task_doc.output.energy,
                "entry_id": f"{material_id}-{entry_type}",
                "parameters": {
                    "hubbards": task_doc.input.hubbards,
                    "is_hubbard": task_doc.input.is_hubbard,
                    "potcar_spec": (
                        [dict(d) for d in task_doc.input.potcar_spec]
                        if task_doc.input.potcar_spec
                        else []
                    ),
                    "run_type": str(task_doc.run_type),
                },
                "structure": task_doc.output.structure,
            }

        entries: dict[RunType | str, dict[str, Any]] = {}
        valid_docs.sort(key=lambda x: cast(RunType, x.run_type))
        for run_type, group in groupby(
            valid_docs, key=lambda x: cast(RunType, x.run_type)
        ):
            relevant_calcs = list(group)
            if not relevant_calcs:
                continue

            if run_type == RunType.r2SCAN:
                # split by VASP epoch without modifying the input tasks
                pbe_64, legacy = [], []
                for calc in relevant_calcs:
                    if _vasp_major_minor(calc.vasp_version) >= R2SCAN_PBE_64_MIN_VASP:
                        pbe_64.append(calc)
                    else:
                        legacy.append(calc)

                for key, calcs in ((RunType.r2SCAN, legacy), (R2SCAN_PBE_64, pbe_64)):
                    if calcs:
                        entries[key] = _entry(
                            min(calcs, key=partial(_eval, entry_eval=True)), key
                        )
            else:
                entries[run_type] = _entry(
                    min(relevant_calcs, key=partial(_eval, entry_eval=True)), run_type
                )

        if not any(
            run_type in entries
            for run_type in (
                RunType.GGA,
                RunType.GGA_U,
                RunType.r2SCAN,
                R2SCAN_PBE_64,
            )
        ):
            raise ValueError(
                "Individual material entry must contain at least one GGA, GGA+U, or r2SCAN calculation"
            )

        return cls.from_structure(
            meta_structure=structure,
            material_id=material_id,
            last_updated=last_updated,
            created_at=created_at,
            task_ids=task_ids,
            calc_types=calc_types,
            run_types=run_types,
            task_types=task_types,
            initial_structures=initial_structures,
            deprecated=deprecated,
            deprecated_tasks=deprecated_tasks,
            origins=origins,
            entries=entries,
            builder_meta=builder_meta,
            **kwargs,
        )

    @classmethod
    def construct_deprecated_material(
        cls,
        task_group: list[ValidationTaskDoc],
        commercial_license: bool = True,
        *,
        builder_meta: EmmetMeta | None = None,
        **kwargs,
    ) -> "MaterialsDoc":
        """
        Converts a group of tasks into a deprecated material

        Args:
            task_group: List of task document
            commercial_license: Whether to use BY-C when `builder_meta` is omitted.
            builder_meta: Metadata for the output material.
            **kwargs: Additional fields passed through to `MaterialsDoc.from_structure`.
                Unknown keys are ignored. The following are computed by this method
                and must not be supplied (raises TypeError): task_group, meta_structure,
                structure, material_id, last_updated, created_at, task_ids, calc_types,
                run_types, task_types, deprecated, deprecated_tasks, origins.
        """
        if len(task_group) == 0:
            raise Exception("Must have more than one task in the group.")
        for task in task_group:
            assert task.task_id is not None
            assert task.completed_at is not None
            assert task.output is not None
            assert task.output.structure is not None

        # Metadata
        last_updated = max(task.last_updated for task in task_group)
        created_at = min(
            task.completed_at for task in task_group if task.completed_at is not None
        )
        task_ids = list({task.task_id for task in task_group})

        deprecated_tasks = {task.task_id for task in task_group}
        run_types = {task.task_id: task.run_type for task in task_group}
        task_types = {task.task_id: task.task_type for task in task_group}
        calc_types = {task.task_id: task.calc_type for task in task_group}

        # Material ID
        material_id = min(cast(list[str], [task.task_id for task in task_group]))

        # Choose any random structure for metadata
        structure = SpacegroupAnalyzer(
            task_group[0].output.structure,  # type: ignore[union-attr]
            symprec=0.1,
        ).get_conventional_standard_structure()

        origins = [
            PropertyOrigin(
                name="structure",
                task_id=task_group[0].task_id,
                last_updated=task_group[0].last_updated,
            )
        ]

        # Deprecated
        deprecated = True

        if builder_meta is None:
            builder_meta = EmmetMeta(license="BY-C" if commercial_license else "BY-NC")  # type: ignore[call-arg]

        return cls.from_structure(
            meta_structure=structure,
            material_id=material_id,
            last_updated=last_updated,
            created_at=created_at,
            task_ids=task_ids,
            calc_types=calc_types,
            run_types=run_types,
            task_types=task_types,
            deprecated=deprecated,
            deprecated_tasks=deprecated_tasks,
            builder_meta=builder_meta,
            origins=origins,
            **kwargs,
        )
