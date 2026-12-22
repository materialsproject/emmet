from typing import Any

from fastapi import HTTPException, Request, Response
from pymongo.errors import NetworkTimeout, PyMongoError

from emmet.api.models import Meta
from emmet.api.query_operator import QueryOperator
from emmet.api.resource import CollectionResource
from emmet.api.resource.utils import attach_query_ops
from emmet.api.utils import STORE_PARAMS, merge_queries, serialization_helper
from emmet.core.utils import json_dumps


class AggregationResource(CollectionResource):
    """
    Implements a REST Compatible Resource as a GET URL endpoint.
    """

    def __init__(
        self,
        *args,
        pipeline_query_operator: QueryOperator,
        query_operators: list[QueryOperator] | None = None,
        **kwargs,
    ):
        """
        Args:
            pipeline_query_operator: Operator for the aggregation pipeline
            query_operators: Optional additional operators, e.g. `IdFormatQuery`,
                which do not shape the pipeline. Their `query` is exposed as
                query parameters, and their `post_process` runs on the
                aggregation results after that of `pipeline_query_operator`.
        """
        self.pipeline_query_operator = pipeline_query_operator
        self.query_operators = query_operators or []

        super().__init__(*args, **kwargs)

    def prepare_endpoint(self):
        """
        Internal method to prepare the endpoint by setting up default handlers
        for routes.
        """
        self.build_dynamic_model_search()

    def build_dynamic_model_search(self):
        model_name = self.model.__name__

        async def search(**queries: dict[str, STORE_PARAMS]) -> Response:
            request: Request = queries.pop("request")  # type: ignore
            queries.pop("temp_response")  # type: ignore

            query: dict[Any, Any] = merge_queries(list(queries.values()))  # type: ignore

            try:
                cursor = await self.collection.aggregate(
                    query["pipeline"], maxTimeMS=self.timeout
                )
                data = await cursor.to_list()
            except (NetworkTimeout, PyMongoError) as e:
                if e.timeout:
                    raise HTTPException(
                        status_code=504,
                        detail="Server timed out trying to obtain data. Try again with a smaller request.",
                    )
                else:
                    raise HTTPException(
                        status_code=500,
                    )

            count = len(data)
            data = self.pipeline_query_operator.post_process(data, query)
            operator_meta = self.pipeline_query_operator.meta()
            for operator in self.query_operators:
                data = operator.post_process(data, query)
                operator_meta.update(operator.meta())

            meta = Meta(total_doc=count)
            response_payload = {
                "data": data,
                "meta": {**meta.model_dump(), **operator_meta},
            }
            response = Response(
                json_dumps(response_payload, default=serialization_helper),
                media_type="application/json",
            )

            if self.header_processor is not None:
                self.header_processor.process_header(response, request)

            return response

        self.router.get(
            self.sub_path,
            tags=self.tags,
            summary=f"Get {model_name} documents",
            response_model=None,
            response_description=f"Get {model_name} data",
            response_model_exclude_unset=True,
        )(
            attach_query_ops(
                search, [self.pipeline_query_operator, *self.query_operators]
            )
        )
