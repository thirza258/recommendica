"""Shared view helpers: project scoping, pagination and error envelopes."""

from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import ProjectMembership, ResearchProject
from ..services.permissions import can_view, get_project_for_role, get_visible_project


class PlatformPagination(PageNumberPagination):
    """Page-number pagination that accepts an explicit, bounded page size."""

    page_size_query_param = "page_size"
    max_page_size = 200


class AuthenticatedView(APIView):
    permission_classes = [IsAuthenticated]


def error(message, status_code=status.HTTP_400_BAD_REQUEST, code="invalid_request"):
    return Response({"error": message, "code": code}, status=status_code)


def accessible_project_ids(user):
    """Projects the user owns or actively collaborates on."""
    if not user or not user.is_authenticated:
        return []
    return list(
        ResearchProject.objects.filter(
            Q(owner=user)
            | Q(memberships__user=user, memberships__status=ProjectMembership.STATUS_ACTIVE)
        )
        .values_list("id", flat=True)
        .distinct()
    )


def project_for(request, project_id, minimum=ProjectMembership.ROLE_VIEWER):
    return get_project_for_role(request.user, project_id, minimum)


def visible_project(request, project_id):
    return get_visible_project(request.user, project_id)


def paginated(request, queryset, serializer_class, *, context=None, page_size=None):
    paginator = PlatformPagination()
    if page_size:
        paginator.page_size = int(page_size)
    page = paginator.paginate_queryset(queryset, request)
    serializer = serializer_class(
        page, many=True, context=context or {"request": request}
    )
    return paginator.get_paginated_response(serializer.data)


def serializer_error(serializer):
    first = "Invalid request."
    for field, messages in serializer.errors.items():
        message = messages[0] if isinstance(messages, list) and messages else messages
        first = f"{field}: {message}"
        break
    return Response(
        {"error": first, "code": "validation_error", "fields": serializer.errors},
        status=status.HTTP_400_BAD_REQUEST,
    )