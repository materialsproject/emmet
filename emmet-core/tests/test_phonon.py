"""Test phonon document models."""

from copy import deepcopy
from tempfile import NamedTemporaryFile

import numpy as np
import pytest
from monty.serialization import loadfn
from emmet.core.io.pymatgen import (
    Structure,
    CompletePhononDos,
    PhononDos as PmgPhononDos,
)

from emmet.core import ARROW_COMPATIBLE
from emmet.core.phonon import (
    NoNacReason,
    PheasyFitRoute,
    PhononBSDOSDoc,
    PhononDOS,
    PhononQpointType,
    PhononStabilityClass,
    PhononThermoGrid,
    phonon_version_key,
    phonopy_thermal_properties,
)
from emmet.core.testing_utils import assert_schemas_equal

if ARROW_COMPATIBLE:
    import pyarrow as pa

    from emmet.core.arrow import arrowize


@pytest.fixture(scope="module")
def legacy_ph_task(test_dir):
    return loadfn(test_dir / "mp-23302_phonon.json.gz", cls=None)


def test_legacy_migration(legacy_ph_task):
    # ensure that legacy phonon data can be migrated to current schema

    assert all(legacy_ph_task.get(k) for k in ("ph_bs", "ph_dos"))

    # deepcopy needed because migration changes input objects
    ph_doc = PhononBSDOSDoc.migrate_fields(**deepcopy(legacy_ph_task))
    assert_schemas_equal(ph_doc, PhononBSDOSDoc.model_config)

    # check remap of phonon DOS
    for k in ("densities", "frequencies"):
        assert np.all(
            np.abs(
                np.array(getattr(ph_doc.phonon_dos, k, []))
                - np.array(legacy_ph_task["ph_dos"].get(k, []))
            )
            < 1e-6
        )

    # check remap of phonon bandstructure
    assert np.all(
        np.abs(
            np.array(getattr(ph_doc.phonon_bandstructure, "frequencies", []))
            - np.array(legacy_ph_task["ph_bs"].get("bands", []))
        )
        < 1e-6
    )

    # check that Phonon DOS converts to CompletePhononDOS object
    assert isinstance(ph_doc.phonon_dos.to_pmg, CompletePhononDos)
    # when structure or projected DOS fields are missing, `to_pmg` returns a PhononDos object
    for k in (
        "structure",
        "projected_densities",
    ):
        model_config = deepcopy(ph_doc.model_dump())
        model_config["phonon_dos"].pop(k)
        new_task = PhononBSDOSDoc.migrate_fields(**model_config)
        assert isinstance(new_task.phonon_dos.to_pmg, PmgPhononDos)

    temps = [5, 100, 300, 500, 800]
    ref_data = {
        "entropy": [
            0.10690825310989084,
            64.92923008995054,
            118.49759120562243,
            143.87894281334866,
            167.29013558233882,
        ],
        "heat_capacity": [
            0.3096320518171239,
            47.157121712113714,
            49.56965404227773,
            49.77072796011147,
            49.8399369784691,
        ],
        "internal_energy": [
            1988.2321308731728,
            5269.03083181402,
            15060.035206972329,
            24999.080865250606,
            39943.07283219206,
        ],
        "free_energy": [
            1987.697589607624,
            -1223.8921771810346,
            -20489.242154714408,
            -46940.39054142372,
            -93889.03563367906,
        ],
    }
    tprops = ph_doc.compute_thermo_quantities(temps)
    assert all(
        t == pytest.approx(tprops["temperature"][i]) for i, t in enumerate(temps)
    )
    for k, ref_vals in ref_data.items():
        assert all(
            tprops[k][i] == pytest.approx(ref_val) for i, ref_val in enumerate(ref_vals)
        )

    # check population of structure metadata fields
    assert ph_doc.composition == ph_doc.structure.composition
    assert ph_doc.volume == ph_doc.structure.volume
    assert ph_doc.nelements == len(ph_doc.structure.composition.elements)
    assert sorted(ph_doc.elements) == sorted(ph_doc.structure.composition.elements)

    # check that crystal toolkit convenience function works
    assert ph_doc.phonon_bandstructure._to_pmg_es_bs.get_vbm()
    assert ph_doc.phonon_bandstructure._to_pmg_es_bs.get_cbm()


def test_thermal_displacement_data(legacy_ph_task):
    structure = PhononBSDOSDoc.migrate_fields(**deepcopy(legacy_ph_task)).structure
    ph_doc = PhononBSDOSDoc.migrate_fields(
        **deepcopy(legacy_ph_task),
        thermal_displacement_data={
            "imaginary_modes": "absolute",
            "primitive_structure": structure,
        },
    )
    data = PhononBSDOSDoc(**ph_doc.model_dump()).thermal_displacement_data
    assert data.imaginary_modes == "absolute"
    assert data.primitive_structure == structure


@pytest.mark.skipif(
    not ARROW_COMPATIBLE, reason="pyarrow must be installed to run this test."
)
def test_arrow(tmp_dir, legacy_ph_task):
    ph_doc = PhononBSDOSDoc.migrate_fields(
        **legacy_ph_task,
        phonon_stability_class="gamma_artifact",
        min_frequency=-0.5,
        max_frequency=15.2,
        debye_temperature=412.3,
        pheasy_fit_rmse=1e-3,
        pheasy_fit_relative_error=0.02,
        pheasy_fit_route="ASR + BH + H",
        has_nac=False,
        no_nac_reason="no_dielectric_run",
        enlarged_supercell_used=True,
        version="v1.2",
        min_frequency_qpoint_type="gamma",
        is_hubbard=True,
        thermo_grid=PhononThermoGrid(
            temperatures=[0.0, 50.0],
            entropy=[0.0, 1.0],
            heat_capacity=[0.0, 2.0],
            free_energy=[5.0, 4.0],
        ),
    )
    arrow_struct = pa.scalar(
        ph_doc.model_dump(context={"format": "arrow"}), type=arrowize(PhononBSDOSDoc)
    )
    test_arrow_doc = PhononBSDOSDoc(**arrow_struct.as_py(maps_as_pydicts="strict"))
    assert test_arrow_doc

    assert ph_doc.phonon_bandstructure == test_arrow_doc.phonon_bandstructure
    assert test_arrow_doc.phonon_stability_class is PhononStabilityClass.GAMMA_ARTIFACT
    assert test_arrow_doc.min_frequency == pytest.approx(-0.5)
    assert test_arrow_doc.max_frequency == pytest.approx(15.2)
    assert test_arrow_doc.debye_temperature == pytest.approx(412.3)
    assert test_arrow_doc.pheasy_fit_rmse == ph_doc.pheasy_fit_rmse
    assert test_arrow_doc.pheasy_fit_relative_error == pytest.approx(0.02)
    assert test_arrow_doc.pheasy_fit_route is PheasyFitRoute.ASR_BH_H
    assert test_arrow_doc.has_nac is False
    assert test_arrow_doc.no_nac_reason is NoNacReason.NO_DIELECTRIC_RUN
    assert test_arrow_doc.enlarged_supercell_used is True
    assert test_arrow_doc.version == "v1.2"
    assert test_arrow_doc.min_frequency_qpoint_type is PhononQpointType.GAMMA
    assert test_arrow_doc.is_hubbard is True
    assert test_arrow_doc.thermo_grid == ph_doc.thermo_grid

    # test primitive structure caching
    assert test_arrow_doc.phonon_bandstructure._primitive_structure is None
    assert isinstance(
        test_arrow_doc.phonon_bandstructure.primitive_structure, Structure
    )
    assert (
        test_arrow_doc.phonon_bandstructure._primitive_structure
        == test_arrow_doc.phonon_bandstructure.primitive_structure
    )


def test_phonopy_dos_integration(tmp_dir):
    """Test phonopy dat-file parsing."""

    temp = 0.063253
    ph_data = np.random.random((20, 2))
    ph_str = f"# Sigma = {temp}\n\t" + "\n\t".join(
        "\t".join(f"{x}" for x in row) for row in ph_data
    )

    temp_file = NamedTemporaryFile(suffix="dat", mode="w")
    temp_file.write(ph_str)
    temp_file.seek(0)
    ph_dos = PhononDOS.from_phonopy(temp_file.name)
    temp_file.close()

    for idx, attr in enumerate(["frequencies", "densities"]):
        assert np.all(np.abs(ph_data[:, idx] - np.array(getattr(ph_dos, attr))) < 1e-6)


def test_acoustic_sum_rule_per_atom_row_sum():
    """Test for the acoustic_sum_rule formula."""

    rng = np.random.default_rng(seed=0)
    n_atoms = 4

    # ASR-correct: zero out each row's mean so sum_j Phi_ij = 0 for every i.
    fcs = rng.standard_normal((n_atoms, n_atoms, 3, 3))
    fcs -= fcs.mean(axis=1, keepdims=True)
    doc = PhononBSDOSDoc(force_constants=fcs.tolist())
    max_dev = np.abs(doc.acoustic_sum_rule).max()
    assert max_dev < 1e-12
    assert max_dev == doc.check_sum_rule_deviations.asr

    # Violation: all-ones FCs --> every row sum is n_atoms.
    fcs_bad = np.ones((n_atoms, n_atoms, 3, 3))
    doc_bad = PhononBSDOSDoc(force_constants=fcs_bad.tolist())
    assert doc_bad.check_sum_rule_deviations.asr == float(n_atoms)


def test_phonon_version_key_orders_numerically():
    versions = ["v1.10", "v1.2", "v1.1", "v2.0", "v1.2.1", "1.3"]
    assert sorted(versions, key=phonon_version_key) == [
        "v1.1",
        "v1.2",
        "v1.2.1",
        "1.3",
        "v1.10",
        "v2.0",
    ]
    assert phonon_version_key(" v1.2 ") == (1, 2)
    assert phonon_version_key("V1.2") == (1, 2)


@pytest.mark.parametrize("bad", ["", "latest", "v1.", "v1.x", "1.2-rc1", "vv1"])
def test_phonon_version_key_rejects_malformed(bad):
    with pytest.raises(ValueError):
        phonon_version_key(bad)


def _thermal_properties_file(directory, nsites=2, t_max=1000) -> str:
    """Thermal properties per mole of cells with `nsites` sites, every 10 K up to `t_max`."""
    import gzip
    import json
    from pathlib import Path

    entries = [
        {
            "temperature": float(t),
            "free_energy": nsites * (5 - t / 100),
            "entropy": 10 * nsites * t / 1000,
            "heat_capacity": 2 * nsites * t / 1000,
        }
        for t in range(0, t_max + 1, 10)
    ]
    path = Path(directory) / f"thermal_properties_{t_max}.yaml.gz"
    with gzip.open(path, "wt") as f:
        json.dump({"thermal_properties": entries}, f)  # JSON is YAML
    return str(path)


def test_phonopy_thermal_properties(tmp_path):
    path = _thermal_properties_file(tmp_path)

    props = phonopy_thermal_properties(path, 2, "real_frequencies")
    # values are per atom of the 2-atom cell
    assert props["entropy_300K"] == pytest.approx(10 * 300 / 1000)
    assert props["heat_capacity_300K"] == pytest.approx(2 * 300 / 1000)
    assert props["free_energy_300K"] == pytest.approx(5 - 3.0)
    assert props["zero_point_energy"] == pytest.approx(5.0)
    assert len(props["thermo_grid"].temperatures) == 21
    assert props["thermo_grid"].free_energy[0] == props["zero_point_energy"]

    assert all(
        v is None for v in phonopy_thermal_properties(path, 2, "imag_optical").values()
    )
    with pytest.raises(ValueError, match="not in"):
        phonopy_thermal_properties(
            _thermal_properties_file(tmp_path, t_max=200), 2, "real_frequencies"
        )


def test_from_phonopy_pheasy_files_reads_incar_and_thermal(tmp_path, legacy_ph_task):
    structure = PhononBSDOSDoc.migrate_fields(**deepcopy(legacy_ph_task)).structure
    structure.to(filename=str(tmp_path / "POSCAR"), fmt="poscar")
    (tmp_path / "INCAR").write_text("ISPIN = 2\nLDAU = True\n")

    doc = PhononBSDOSDoc.from_phonopy_pheasy_files(
        structure_file=tmp_path / "POSCAR",
        incar_file=tmp_path / "INCAR",
        thermal_properties_file=_thermal_properties_file(
            tmp_path, nsites=len(structure)
        ),
        phonon_stability_class="real_frequencies",
    )
    assert doc.is_hubbard is True and doc.is_spin_polarized is True
    assert doc.entropy_300K == pytest.approx(10 * 300 / 1000)
