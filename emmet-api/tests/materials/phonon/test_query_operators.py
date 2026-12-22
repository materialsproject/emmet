import pytest
from fastapi import HTTPException

from emmet.api.query_operator import NumericQuery
from emmet.api.routes.materials.phonon.query_operators import (
    EnlargedSupercellQuery,
    HasNacQuery,
    IsHubbardQuery,
    IsSpinPolarizedQuery,
    MinFrequencyQpointTypeQuery,
    NoNacReasonQuery,
    PheasyFitRouteQuery,
    PhononMethodQuery,
    PhononStabilityClassQuery,
    PhononVersionQuery,
)
from emmet.core.phonon import PhononBSDOSTask


def test_phonon_method_query():
    op = PhononMethodQuery()

    assert op.query(phonon_method="pheasy") == {"criteria": {"phonon_method": "pheasy"}}
    assert op.query(phonon_method="PHEASY") == {"criteria": {"phonon_method": "pheasy"}}
    assert op.query(phonon_method="dfpt") == {"criteria": {"phonon_method": "dfpt"}}
    # pheasy unless another method is given
    assert op.query(phonon_method=None) == {"criteria": {"phonon_method": "pheasy"}}

    with pytest.raises(HTTPException) as exc:
        op.query(phonon_method="foo")
    assert exc.value.status_code == 422


def test_phonon_stability_class_query():
    op = PhononStabilityClassQuery()

    assert op.query(phonon_stability_class=None) == {"criteria": {}}
    assert op.query(phonon_stability_class="") == {"criteria": {}}
    assert op.query(phonon_stability_class="real_frequencies") == {
        "criteria": {"phonon_stability_class": {"$in": ["real_frequencies"]}}
    }
    assert op.query(phonon_stability_class="REAL_FREQUENCIES, Gamma_Artifact") == {
        "criteria": {
            "phonon_stability_class": {"$in": ["real_frequencies", "gamma_artifact"]}
        }
    }

    for bad in ("invalid", "   ", "real_frequencies,"):
        with pytest.raises(HTTPException) as exc_info:
            op.query(phonon_stability_class=bad)
        assert exc_info.value.status_code == 422


def test_enlarged_supercell_query():
    op = EnlargedSupercellQuery()

    assert op.query(enlarged_supercell_used=None) == {"criteria": {}}
    assert op.query(enlarged_supercell_used=True) == {
        "criteria": {"enlarged_supercell_used": True}
    }
    assert op.query(enlarged_supercell_used=False) == {
        "criteria": {"enlarged_supercell_used": False}
    }


def test_phonon_numeric_query_fields():
    op = NumericQuery(model=PhononBSDOSTask, excluded_fields=["composition"])
    for field_name in (
        "min_frequency",
        "max_frequency",
        "debye_temperature",
        "pheasy_fit_rmse",
        "pheasy_fit_relative_error",
        "imaginary_dos_fraction",
        "mean_phonon_frequency",
        "min_element_mean_phonon_frequency",
        "lowest_optical_frequency_gamma",
        "nsites_supercell",
        "zero_point_energy",
        "entropy_300K",
        "heat_capacity_300K",
        "free_energy_300K",
    ):
        assert f"{field_name}_min" in op.mapping
        assert f"{field_name}_max" in op.mapping

    assert op.query(min_frequency_min=-0.1, debye_temperature_max=500.0) == {
        "criteria": {
            "min_frequency": {"$gte": -0.1},
            "debye_temperature": {"$lte": 500.0},
        }
    }


def test_pheasy_fit_route_query():
    op = PheasyFitRouteQuery()

    assert op.query(pheasy_fit_route=None) == {"criteria": {}}
    assert op.query(pheasy_fit_route="") == {"criteria": {}}
    assert op.query(pheasy_fit_route="ASR + BH(dipole) + H(dipole)") == {
        "criteria": {"pheasy_fit_route": {"$in": ["ASR + BH(dipole) + H(dipole)"]}}
    }
    assert op.query(pheasy_fit_route="asr, asr + bh + h") == {
        "criteria": {"pheasy_fit_route": {"$in": ["ASR", "ASR + BH + H"]}}
    }

    for bad in ("invalid", "   ", "ASR,"):
        with pytest.raises(HTTPException) as exc_info:
            op.query(pheasy_fit_route=bad)
        assert exc_info.value.status_code == 422


def test_has_nac_query():
    op = HasNacQuery()

    assert op.query(has_nac=None) == {"criteria": {}}
    assert op.query(has_nac=True) == {"criteria": {"has_nac": True}}
    assert op.query(has_nac=False) == {"criteria": {"has_nac": False}}


def test_min_frequency_qpoint_type_query():
    op = MinFrequencyQpointTypeQuery()

    assert op.query(min_frequency_qpoint_type=None) == {"criteria": {}}
    assert op.query(min_frequency_qpoint_type="GAMMA, high_symmetry") == {
        "criteria": {"min_frequency_qpoint_type": {"$in": ["gamma", "high_symmetry"]}}
    }
    with pytest.raises(HTTPException) as exc_info:
        op.query(min_frequency_qpoint_type="zone_boundary")
    assert exc_info.value.status_code == 422


def test_hubbard_and_spin_queries():
    assert IsHubbardQuery().query(is_hubbard=True) == {"criteria": {"is_hubbard": True}}
    assert IsSpinPolarizedQuery().query(is_spin_polarized=None) == {"criteria": {}}


def test_no_nac_reason_query():
    op = NoNacReasonQuery()

    assert op.query(no_nac_reason=None) == {"criteria": {}}
    assert op.query(no_nac_reason="") == {"criteria": {}}
    assert op.query(no_nac_reason="no_dielectric_run") == {
        "criteria": {"no_nac_reason": {"$in": ["no_dielectric_run"]}}
    }
    assert op.query(no_nac_reason="NO_DIELECTRIC_RUN, Identity_Dielectric_Tensor") == {
        "criteria": {
            "no_nac_reason": {
                "$in": ["no_dielectric_run", "identity_dielectric_tensor"]
            }
        }
    }

    for bad in ("invalid", "   ", "no_dielectric_run,"):
        with pytest.raises(HTTPException) as exc_info:
            op.query(no_nac_reason=bad)
        assert exc_info.value.status_code == 422


@pytest.mark.asyncio
async def test_phonon_version_query():
    op = PhononVersionQuery()

    assert await op.query(version=None) == {"criteria": {}}
    assert await op.query(version="") == {"criteria": {}}
    assert await op.query(version="v1.2") == {
        "criteria": {"version": {"$in": ["v1.2"]}}
    }
    assert await op.query(version="v1.1, v1.2") == {
        "criteria": {"version": {"$in": ["v1.1", "v1.2"]}}
    }


class _FakeCollection:
    def __init__(self, versions):
        self.versions = versions
        self.calls = 0

    async def distinct(self, key):
        assert key == "version"
        self.calls += 1
        return self.versions


@pytest.mark.asyncio
async def test_latest_version_orders_numerically_and_ignores_invalid_stored_versions():
    coll = _FakeCollection(["v1.2", "v1.10", "v1.9", "bogus", None, 3])
    assert await PhononVersionQuery(collection=coll).latest_version() == "v1.10"
    op = PhononVersionQuery(collection=_FakeCollection([]))
    assert await op.latest_version() is None
    op = PhononVersionQuery(collection=_FakeCollection(["bogus"]))
    assert await op.latest_version() is None


@pytest.mark.asyncio
async def test_phonon_version_query_defaults_to_latest():
    coll = _FakeCollection(["v1.1", "v1.2"])
    op = PhononVersionQuery(collection=coll)

    # No version: newest release, plus documents without a version.
    assert await op.query(version=None) == {
        "criteria": {"version": {"$in": ["v1.2", None]}}
    }
    assert await op.query(version="") == {
        "criteria": {"version": {"$in": ["v1.2", None]}}
    }
    # An explicit version is used instead of the default.
    assert await op.query(version="v1.1") == {
        "criteria": {"version": {"$in": ["v1.1"]}}
    }

    # A release added later is used on the next request.
    coll.versions = ["v1.1", "v1.2", "v1.3"]
    assert await op.query(version=None) == {
        "criteria": {"version": {"$in": ["v1.3", None]}}
    }

    # Nothing is versioned yet: no restriction.
    op = PhononVersionQuery(collection=_FakeCollection([]))
    assert await op.query(version=None) == {"criteria": {}}


@pytest.mark.asyncio
async def test_phonon_version_query_matches_stored_versions_ignoring_case():
    op = PhononVersionQuery(collection=_FakeCollection(["v1.1", "v1.2", "bogus"]))

    expected = {"criteria": {"version": {"$in": ["v1.2"]}}}
    for requested in ("v1.2", "V1.2", "1.2", " v1.2 "):
        assert await op.query(version=requested) == expected
    assert await op.query(version="V1.2, 1.1") == {
        "criteria": {"version": {"$in": ["v1.2", "v1.1"]}}
    }


@pytest.mark.asyncio
async def test_phonon_version_query_rejects_unknown_versions():
    op = PhononVersionQuery(collection=_FakeCollection(["v1.1", "v1.2"]))

    for requested in ("bogus", "v9.9", "v1.1, bogus"):
        with pytest.raises(HTTPException) as exc_info:
            await op.query(version=requested)
        assert exc_info.value.status_code == 422

    with pytest.raises(HTTPException) as exc_info:
        await op.query(version="bogus, v9.9")
    assert exc_info.value.detail == (
        "Unknown value(s): 'bogus', 'v9.9'. Known versions: 'v1.1', 'v1.2'"
    )


@pytest.mark.asyncio
async def test_phonon_version_query_without_collection_checks_format_only():
    op = PhononVersionQuery()

    assert await op.query(version="v9.9") == {
        "criteria": {"version": {"$in": ["v9.9"]}}
    }
    with pytest.raises(HTTPException) as exc_info:
        await op.query(version="bogus")
    assert exc_info.value.status_code == 422
