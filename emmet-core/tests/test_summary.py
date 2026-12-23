from pymatgen.core import Lattice, Structure

from emmet.core.phonon import PhononStabilityClass
from emmet.core.summary import HasProps, MaterialsSummary, PhononSummary, SummaryDoc


def test_phonon_summary():
    structure = Structure(Lattice.cubic(3.0), ["Fe"], [[0, 0, 0]])
    materials_summary = MaterialsSummary.from_structure(
        meta_structure=structure,
        material_id="mp-1",
        deprecated=False,
        origins=[],
    )
    phonon = {
        "phonon_stability_class": "real_frequencies",
        "min_frequency": -0.01,
        "phonon_debye_temperature": 420.0,
        "phonon_version": "v1.2",
    }

    doc = SummaryDoc.from_docs([materials_summary, PhononSummary(**phonon)], [])
    assert doc.phonon_stability_class is PhononStabilityClass.REAL_FREQUENCIES
    assert doc.min_frequency == -0.01
    assert doc.phonon_debye_temperature == 420.0
    assert doc.phonon_version == "v1.2"
    assert doc.has_props[HasProps.phonon] is True

    doc = SummaryDoc.from_docs([materials_summary, PhononSummary()], [])
    assert doc.phonon_stability_class is None
    assert doc.has_props[HasProps.phonon] is False
