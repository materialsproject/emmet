from inspect import signature
from typing import Any

from fastapi.encoders import jsonable_encoder
from fastapi import HTTPException, Request, Response
from pymongo.errors import NetworkTimeout, PyMongoError

from emmet.api.models import Meta
from emmet.api.query_operator import QueryOperator
from emmet.api.resource import CollectionResource
from emmet.api.resource.utils import (
    attach_query_ops,
    generate_atlas_search_pipeline,
)
from emmet.api.utils import STORE_PARAMS, merge_atlas_queries, serialization_helper
from emmet.core.utils import json_dumps


class SearchResource(CollectionResource):
    """
    Implements a REST Compatible Resource as a GET URL endpoint
    This class provides a number of convenience features
    including full pagination, field projection.
    """

    def __init__(
        self,
        *args,
        disable_validation: bool = False,
        enable_default_search: bool = True,
        query_to_configure_on_request: QueryOperator | None = None,
        **kwargs,
    ):
        """
        Args:
            disable_validation: Whether to skip response validation and provide a direct FastAPI response.
                Note this will disable auto JSON serialization and response validation with the
                provided model.
            enable_default_search: Enable default endpoint search behavior.
            query_to_configure_on_request: Query operator to configure on request
        """
        self.disable_validation = disable_validation
        self.enable_default_search = enable_default_search
        self.query_to_configure_on_request = query_to_configure_on_request

        super().__init__(*args, **kwargs)

    def prepare_endpoint(self):
        """
        Internal method to prepare the endpoint by setting up default handlers
        for routes.
        """
        if self.enable_default_search:
            self.build_dynamic_model_search()

    def build_dynamic_model_search(self):
        model_name = self.model.__name__

        async def search(**queries: dict[str, STORE_PARAMS]) -> dict | Response:

            request: Request = queries.pop("request")  # type: ignore
            temp_response: Response = queries.pop("temp_response")  # type: ignore

            if self.query_to_configure_on_request is not None:
                # give the key name "request", arbitrary choice, as only the value gets merged into the query
                queries["groups"] = self.header_processor.configure_query_on_request(  # type: ignore
                    request=request, query_operator=self.query_to_configure_on_request
                )
            # allowed query parameters
            query_params = [
                entry
                for _, i in enumerate(self.query_operators)
                for entry in signature(i.query).parameters
            ]
            # check for overlap between allowed query parameters and request query parameters
            overlap = [key for key in request.query_params if key not in query_params]
            if any(overlap):
                if "limit" in overlap or "skip" in overlap:
                    raise HTTPException(
                        status_code=400,
                        detail="'limit' and 'skip' parameters have been renamed. "
                        "Please update your API client to the newest version.",
                    )
                else:
                    raise HTTPException(
                        status_code=400,
                        detail="Request contains query parameters which cannot be used: {}".format(
                            ", ".join(overlap)
                        ),
                    )
            query: dict[Any, Any] = merge_atlas_queries(list(queries.values()))  # type: ignore

            try:
                pipeline = generate_atlas_search_pipeline(query)
                cursor = await self.collection.aggregate(pipeline)
                data = await cursor.to_list()
            except (NetworkTimeout, PyMongoError) as e:
                raise HTTPException(
                    status_code=504 if e.timeout else 500,
                    detail=f"Server error: {e}",
                )

            # results are returned reversed when paginating backwards so we need to fix that
            reverse = any(
                "$search" in p and "searchBefore" in p["$search"] for p in pipeline
            )
            if reverse:
                data = list(reversed(data))

            operator_meta = {}

            for operator in self.query_operators:
                data = operator.post_process(data, query)
                operator_meta.update(operator.meta())

            if data and "meta" in data[0] and data[0]["meta"]:
                meta = Meta(
                    total_doc=data[0]["meta"].get("count", {}).get("total", 1),
                    facet=data[0]["meta"].get("facet", {}),
                    pagination_token=data[-1].get("meta_pagination_token", ""),
                )
            else:
                meta = Meta(total_doc=0)

            response_payload = {
                "data": data if data else [],
                "meta": {**meta.model_dump(), **operator_meta},
            }

            if self.disable_validation:
                response = Response(
                    json_dumps(response_payload, default=serialization_helper)
                )

                if self.header_processor is not None:
                    self.header_processor.process_header(response, request)
                return response

            if self.header_processor is not None:
                self.header_processor.process_header(temp_response, request)

            return jsonable_encoder(response_payload)

        self.router.get(
            self.sub_path,
            tags=self.tags,
            summary=f"Get {model_name} documents",
            response_model=self.response_model,
            response_description=f"Search for a {model_name}",
            response_model_exclude_unset=True,
        )(attach_query_ops(search, self.query_operators))
