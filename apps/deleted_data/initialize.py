import datetime

from elasticsearch.exceptions import NotFoundError, ConflictError

from django.conf import settings

from rest_framework import serializers
from rest_framework import exceptions
from rest_framework.response import Response
from rest_framework import mixins
from rest_framework import viewsets
from rest_framework.decorators import detail_route

from utils.es import es
from utils import c_permissions
from . import views


def add_viewset(table):
    data_index = table.name
    record_data_index = "{}.".format(table.name)
    deleted_data_index = "{}..".format(table.name)

    def list(self, request, *args, **kwargs):
        page = int(request.query_params.get("page", 1))
        page_size = int(request.query_params.get("page_size", 10))
        try:
            res = es.search(index=deleted_data_index, doc_type="deleted-data", size=page_size, from_=(page-1)*page_size)
        except NotFoundError as exc:
            return Response({
                "total": 0,
                "max_score": None,
                "hits": []
            })
        except Exception as exc:
            raise exceptions.APIException("内部错误，错误类型： {}".format(type(exc)))
        return Response(res["hits"])

    def retrieve(self, request, *args, **kwargs):
        try:
            res = es.get(index=deleted_data_index, doc_type="deleted-data", id=kwargs["pk"])
        except NotFoundError as exc:
            raise exceptions.NotFound("Document {} was not found in Type {} of Index {}".format(kwargs["pk"], "deleted-data", deleted_data_index))
        return Response(res)

    @detail_route(methods=['post'], url_path='restore')
    def restore(self, request, *args, **kwargs):
        try:
            doc = es.get(index=deleted_data_index, doc_type="deleted-data", id=kwargs["pk"])
        except NotFoundError as exc:
            raise exceptions.NotFound("Document {} was not found in Type {} of Index {}".format(kwargs["pk"], "deleted-data", deleted_data_index))
        
        data = doc["_source"]
        data.pop("S-delete-time", None)
        data.pop("S-delete-people", None)
        data["S-last-modified"] = request.user.username
        
        try:
            es.create(index=data_index, doc_type="data", id=kwargs["pk"], body=data)
        except ConflictError as exc:
            raise exceptions.ParseError("Document {} already exists in Type data of Index {}".format(kwargs["pk"], data_index))
        
        try:
            es.delete(index=deleted_data_index, doc_type="deleted-data", id=kwargs["pk"])
        except NotFoundError:
            pass
        
        return Response({"detail": "Document restored successfully"})

    viewset = type(table.name, (mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet),
                   dict(permission_classes=(c_permissions.TableLevelPermission, ), 
                        list=list, retrieve=retrieve, restore=restore))
    setattr(views, table.name, viewset)
    return viewset
