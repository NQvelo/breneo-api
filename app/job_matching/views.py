from __future__ import annotations

import re

from rest_framework import permissions, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication

from .accounts import is_candidate
from .aggregator import AggregatorError, fetch_job_match, fetch_job_match_search, fetch_job_matches, record_impressions, record_job_view
from .snapshot import build_user_snapshot

SCOPES = ("georgia", "worldwide")
DEFAULT_LIMIT = 9
MAX_LIMIT = 300
REQUEST_TIMEOUT_SECONDS = 10
SEARCH_TIMEOUT_SECONDS = 25
_DIGITS = re.compile(r"^[0-9]+$")


def _unavailable():
    return Response({"error": "Job matches are temporarily unavailable."}, status=status.HTTP_502_BAD_GATEWAY)


def _parse_limit(raw, default=DEFAULT_LIMIT):
    if raw is None:
        return default
    if not _DIGITS.match(raw):
        return None
    value = int(raw)
    return value if 1 <= value <= MAX_LIMIT else None


class _JobMatchView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [permissions.IsAuthenticated]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not is_candidate(request.user):
            raise PermissionDenied("Job matches are available to candidate accounts only.")

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response["Cache-Control"] = "no-store"
        return response


class MeJobMatchListView(_JobMatchView):
    """GET /api/me/job-matches/?scope=georgia|worldwide&limit=9.

    The aggregator omits jobs this user has already applied to (snapshot userId).
    """

    def get(self, request):
        scope = request.query_params.get("scope")
        if scope not in SCOPES:
            return Response({"error": 'scope must be "georgia" or "worldwide".'}, status=status.HTTP_400_BAD_REQUEST)
        limit = _parse_limit(request.query_params.get("limit"))
        if limit is None:
            return Response(
                {"error": f"limit must be an integer from 1 to {MAX_LIMIT}."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        snapshot = build_user_snapshot(request.user.pk)
        try:
            result = fetch_job_matches(snapshot, scope, limit, REQUEST_TIMEOUT_SECONDS)
        except AggregatorError:
            return _unavailable()
        if result.status_code != 200 or not isinstance(result.data, list):
            return _unavailable()
        return Response(result.data)


def _csv(raw):
    if raw is None:
        return []
    return [part.strip() for part in str(raw).split(",") if part.strip()]


class MeJobMatchSearchView(_JobMatchView):
    """GET /api/me/job-matches/search/ — ranked matches for the current search.

    0% matches and jobs the user already applied to are omitted.
    """

    def get(self, request):
        limit = _parse_limit(request.query_params.get("limit"), default=100)
        if limit is None:
            return Response(
                {"error": f"limit must be an integer from 1 to {MAX_LIMIT}."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        date_posted = (request.query_params.get("date_posted") or "all").strip().lower()
        filters = {
            "query": (request.query_params.get("query") or "").strip(),
            "title": _csv(request.query_params.get("title")),
            "city": _csv(request.query_params.get("city")),
            "locationCountry": _csv(request.query_params.get("location_country")),
            "workMode": _csv(request.query_params.get("work_mode")),
            "jobSeniority": _csv(request.query_params.get("job_seniority")),
            "roleCategory": _csv(request.query_params.get("role_category")),
            "companyNames": _csv(request.query_params.get("company")),
            "datePosted": date_posted or "all",
        }
        snapshot = build_user_snapshot(request.user.pk)
        try:
            result = fetch_job_match_search(snapshot, filters, limit, SEARCH_TIMEOUT_SECONDS)
        except AggregatorError:
            return _unavailable()
        if result.status_code != 200 or not isinstance(result.data, list):
            return _unavailable()
        return Response(result.data)


class MeJobMatchDetailView(_JobMatchView):
    """GET /api/me/job-matches/<job_id>/"""

    def get(self, request, job_id: int):
        snapshot = build_user_snapshot(request.user.pk)
        try:
            result = fetch_job_match(snapshot, job_id, REQUEST_TIMEOUT_SECONDS)
        except AggregatorError:
            return _unavailable()
        if result.status_code == 404 and isinstance(result.data, dict):
            return Response(result.data, status=status.HTTP_404_NOT_FOUND)
        if result.status_code != 200 or not isinstance(result.data, dict):
            return _unavailable()
        return Response(result.data)


class MeJobViewEvent(_JobMatchView):
    """An explicit detail-page visit. Derive identity solely from the candidate session."""

    def post(self, request, job_id: int):
        if not 0 < job_id < 2**63:
            return Response({"error": "Invalid job id."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            result = record_job_view(request.user.pk, job_id, timeout=3)
        except AggregatorError:
            return _unavailable()
        if result.status_code == 404:
            return Response({"error": "Job not found."}, status=status.HTTP_404_NOT_FOUND)
        if result.status_code != 200 or not isinstance(result.data, dict):
            return _unavailable()
        return Response({"recorded": result.data.get("recorded") is True})


class MeMatchImpressions(_JobMatchView):
    """Forward only server-issued card tokens for the authenticated candidate."""

    def post(self, request):
        tokens = request.data.get("tokens") if isinstance(request.data, dict) else None
        if (not isinstance(tokens, list) or not 1 <= len(tokens) <= 30
                or any(not isinstance(item, str) or not 1 <= len(item) <= 512 for item in tokens)):
            return Response({"error": "Invalid cards."}, status=400)
        try:
            result = record_impressions(request.user.pk, list(dict.fromkeys(tokens)))
        except AggregatorError:
            return _unavailable()
        if result.status_code == 400:
            return Response({"error": "Invalid or expired cards."}, status=400)
        if result.status_code != 200 or not isinstance(result.data, dict):
            return _unavailable()
        return Response({"accepted": result.data.get("accepted") is True})
