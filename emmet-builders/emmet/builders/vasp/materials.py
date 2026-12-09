import logging
from typing import Literal
from itertools import groupby, chain
from collections.abc import Iterator

from emmet.core.base import EmmetMeta
from emmet.core.io.pymatgen import Structure

from emmet.builders.settings import EmmetBuildSettings
from emmet.builders.utils import filter_map
from emmet.core.tasks import ValidationTaskDoc
from emmet.core.utils import group_structures, undeform_structure
from emmet.core.vasp.calc_types import TaskType
from emmet.core.vasp.material import MaterialsDoc

logger = logging.getLogger(__name__)


def build_material_docs(
    input_documents: list[ValidationTaskDoc],
    settings: EmmetBuildSettings = EmmetBuildSettings(),
    *,
    builder_meta: EmmetMeta | None = None,
    **kwargs,
) -> Iterator[MaterialsDoc]:
    """
    Aggregate ValidationTaskDocs into MaterialsDocs by chemical formula.
    Caller is responsible for creating ValidationTaskDoc instances within
    their data pipeline context.

    Groups input documents by formula_pretty, performs structure matching
    on each formula group, and constructs a MaterialsDoc for each group of
    task documents with matching structures within each formula group.

    Args:
        input_documents: List of ValidationTaskDoc objects to process. Must contain
            ALL documents for each unique formula_pretty value to avoid incorrect
            material splitting. Documents for the same formula should not be split
            across multiple function calls.
        settings: Builder configuration settings, defaults defined in EmmetBuildSettings.
            Relevant settings: VASP_STRUCTURE_QUALITY_SCORES, VASP_USE_STATICS,
            VASP_ALLOWED_VASP_TYPES, LTOL, STOL, ANGLE_TOL, SYMPREC, and
            NON_COMMERCIAL_TAGS.
        builder_meta: Output dataset metadata. If omitted, `commercial_license`
            controls the license and defaults to BY-C.
        **kwargs: Forwarded to `MaterialsDoc.from_tasks` (and to
            `MaterialsDoc.construct_deprecated_material` on failure), overriding
            the corresponding `settings` values (structure_quality_scores,
            use_statics). Also accepts `filter_map` options: `log_extra`,
            `_safe`, `_default`. Entry source licenses are set by the builder.

    Raises:
        ValueError: A BY-NC build has a task without a batch ID, or a task
            matches `NON_COMMERCIAL_TAGS` in a build that is not BY-NC.

    Returns:
        Iterator[MaterialsDoc]
    """
    output_license: Literal["BY-C", "BY-NC"] | None
    if builder_meta is None:
        output_license = "BY-C" if kwargs.get("commercial_license", True) else "BY-NC"
    else:
        output_license = builder_meta.license
    non_commercial_batches = set(settings.NON_COMMERCIAL_TAGS)
    source_licenses: dict[str, Literal["BY-C", "BY-NC"]] = {}
    for task in input_documents:
        if output_license == "BY-NC" and not task.batch_id:
            raise ValueError(f"Task {task.task_id} has no batch_id for a BY-NC build.")
        is_non_commercial = task.batch_id in non_commercial_batches
        if is_non_commercial and output_license != "BY-NC":
            raise ValueError(
                f"Task {task.task_id} has non-commercial batch_id {task.batch_id!r}; "
                "the dataset must be BY-NC."
            )
        source_licenses[str(task.task_id)] = "BY-NC" if is_non_commercial else "BY-C"

    def _build(
        formula_group: list[ValidationTaskDoc], settings: EmmetBuildSettings, **kwargs
    ) -> list[MaterialsDoc]:
        materials = []
        task_transformations = [task.transformations for task in formula_group]
        for task_group in filter_and_group_tasks(
            formula_group, task_transformations, settings
        ):
            try:
                doc = MaterialsDoc.from_tasks(
                    task_group,
                    **{
                        "structure_quality_scores": settings.VASP_STRUCTURE_QUALITY_SCORES,
                        "use_statics": settings.VASP_USE_STATICS,
                        **kwargs,
                        "source_licenses": source_licenses,
                    },
                )
            except Exception as e:
                doc = MaterialsDoc.construct_deprecated_material(task_group, **kwargs)
                doc.warnings.append(str(e))
                logger.warning(
                    "Failed making material for %s. Inserted as deprecated material: %s",
                    [t.task_id for t in task_group],
                    doc.material_id,
                    extra={
                        "task_ids": [str(t.task_id) for t in task_group],
                        "material_id": str(doc.material_id),
                    },
                )

            materials.append(doc)

        return materials

    input_documents.sort(key=lambda x: x.formula_pretty or "")
    formula_groups = [
        list(group)
        for _, group in groupby(input_documents, key=lambda x: x.formula_pretty)
    ]

    yield from chain.from_iterable(
        filter_map(
            _build,
            formula_groups,
            settings=settings,
            builder_meta=builder_meta,
            **kwargs,
        )
    )


def _get_structure(
    task: ValidationTaskDoc,
    transformations: dict | None,
) -> Structure | None:
    if task.task_type == TaskType.Deformation:
        if transformations is None:
            return None
        if task.input is None or task.input.structure is None:
            return None
        return undeform_structure(task.input.structure, transformations)
    else:
        if task.output is None or task.output.structure is None:
            return None
        return task.output.structure


def filter_and_group_tasks(
    tasks: list[ValidationTaskDoc],
    task_transformations: list[dict | None],
    settings: EmmetBuildSettings,
) -> Iterator[list[ValidationTaskDoc]]:
    """Groups tasks by structure matching"""

    filtered_tasks = []
    filtered_transformations = []
    for task, transformations in zip(tasks, task_transformations):
        if any(
            allowed_type == task.task_type
            for allowed_type in settings.VASP_ALLOWED_VASP_TYPES
        ):
            filtered_tasks.append(task)
            filtered_transformations.append(transformations)

    structures = []
    for idx, (task, transformations) in enumerate(
        zip(filtered_tasks, filtered_transformations)
    ):
        if (s := _get_structure(task, transformations)) is not None:
            s.index = idx  # type: ignore[assignment, method-assign]
            structures.append(s)

    grouped_structures = group_structures(
        structures,
        ltol=settings.LTOL,
        stol=settings.STOL,
        angle_tol=settings.ANGLE_TOL,
        symprec=settings.SYMPREC,
    )
    for group in grouped_structures:
        grouped_tasks = [filtered_tasks[struct.index] for struct in group]  # type: ignore[call-overload]
        yield grouped_tasks
