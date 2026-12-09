from pathlib import Path

import pytest
from monty.serialization import dumpfn

from emmet.core.band_theory import BSPathType
from emmet.core.electronic_structure import DOSProjectionType
from emmet.core.grain_boundary import GBTypeEnum
from emmet.core.synthesis.core import SynthesisTypeEnum
from emmet.core.synthesis.operations import OperationTypeEnum
from emmet.core.types.enums import (
    DocEnum,
    ValueEnum,
    XasEdge,
    XasType,
)


def test_value_enum(tmp_path):
    class TempEnum(ValueEnum):
        A = "A"
        B = "B"

    assert str(TempEnum.A) == "A"
    assert str(TempEnum.B) == "B"

    dumpfn(TempEnum, tmp_path / "temp.json")
    assert Path(tmp_path, "temp.json").is_file()


def test_doc_enum():
    class TestEnum(DocEnum):
        A = "A", "Describes A"
        B = "B", "Might describe B"

    assert str(TestEnum.A) == "A"
    assert TestEnum.B.__doc__ == "Might describe B"


@pytest.mark.parametrize(
    "enum",
    [
        BSPathType,
        DOSProjectionType,
        GBTypeEnum,
        OperationTypeEnum,
        SynthesisTypeEnum,
        XasEdge,
        XasType,
    ],
)
def test_enum_ignores_case(enum):
    for member in enum:
        assert enum(member.value.upper()) is member
        assert enum(member.value.lower()) is member

    with pytest.raises(ValueError):
        enum("not-a-member")
