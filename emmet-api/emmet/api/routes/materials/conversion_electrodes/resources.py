from emmet.api.core.global_header import GlobalHeaderProcessor
from emmet.api.core.settings import MAPISettings
from emmet.api.query_operator import IdFormatQuery, PaginationQuery, SparseFieldsQuery
from emmet.api.query_operator.dynamic import NumericQuery
from emmet.api.resource import ReadOnlyResource
from emmet.api.routes.materials.insertion_electrodes.query_operators import (
    ElectrodeMaterialIDQuery,
    MultiBatteryIDQuery,
    WorkingIonQuery,
)
from emmet.core.electrode import ConversionElectrodeDoc


def conversion_electrodes_resource(conversion_electrodes_store):
    resource = ReadOnlyResource(
        conversion_electrodes_store,
        ConversionElectrodeDoc,
        query_operators=[
            MultiBatteryIDQuery(),
            ElectrodeMaterialIDQuery(),
            WorkingIonQuery(),
            NumericQuery(model=ConversionElectrodeDoc),
            PaginationQuery(),
            SparseFieldsQuery(
                ConversionElectrodeDoc,
                default_fields=["material_ids", "working_ion", "last_updated"],
            ),
            IdFormatQuery(model=ConversionElectrodeDoc),
        ],
        header_processor=GlobalHeaderProcessor(),
        tags=["Materials Electrodes"],
        sub_path="/conversion_electrodes/",
        disable_validation=True,
        timeout=MAPISettings().TIMEOUT,
    )

    return resource
