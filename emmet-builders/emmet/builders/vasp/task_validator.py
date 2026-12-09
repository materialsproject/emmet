from typing import Any

from emmet.builders.settings import EmmetBuildSettings
from emmet.builders.utils import filter_map, get_potcar_stats
from emmet.core.tasks import CoreTaskDoc, TaskDoc
from emmet.core.vasp.task_valid import TaskDocument
from emmet.core.vasp.validation_legacy import ValidationDoc


def build_validation_doc(
    input_documents: list[CoreTaskDoc | TaskDoc | TaskDocument],
    settings: EmmetBuildSettings = EmmetBuildSettings(),
    potcar_stats: dict[str, Any] = get_potcar_stats(method="stored"),
    **kwargs
) -> list[ValidationDoc]:
    """
    Build a ValidationDoc from a CoreTaskDoc by checking CoreTaskDoc
    parameters against reference values.

    Args:
        input: List of parsed task document to validate.
        settings: Reference values used in validation, defaults defined in EmmetBuildSettings.
            Relevant settings: VASP_KSPACING_TOLERANCE, VASP_DEFAULT_INPUT_SETS, VASP_CHECKED_LDAU_FIELDS,
            VASP_MAX_SCF_GRADIENT, and DEPRECATED_TAGS.
        potcar_stats: POTCAR stats used to validate POTCARs used for the source calculation
            for 'input'. Defaults to compiled values in 'emmet.builders.vasp.mp_potcar_stats.json.gz'
        **kwargs: Passed to `ValidationDoc.from_task_doc`, overriding the
            corresponding `settings` values, plus `filter_map` options
            (`log_extra`, `_safe`, `_default`).

    Returns:
        list[ValidationDoc]
    """
    return list(
        filter_map(
            ValidationDoc.from_task_doc,
            input_documents,
            **{
                "kspacing_tolerance": settings.VASP_KSPACING_TOLERANCE,
                "input_sets": settings.VASP_DEFAULT_INPUT_SETS,
                "LDAU_fields": settings.VASP_CHECKED_LDAU_FIELDS,
                "max_allowed_scf_gradient": settings.VASP_MAX_SCF_GRADIENT,
                "potcar_stats": potcar_stats,
                "bad_tags": settings.DEPRECATED_TAGS,
                **kwargs,
            },
        )
    )
