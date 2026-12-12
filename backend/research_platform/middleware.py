"""Correlation ids for HTTP requests.

The id is echoed in every response and stored on audit events and research
runs, so a client-visible failure can be traced through structured logs and
background jobs.
"""

import uuid

from django.utils.deprecation import MiddlewareMixin


class RequestIDMiddleware(MiddlewareMixin):
    HEADER = "HTTP_X_REQUEST_ID"
    RESPONSE_HEADER = "X-Request-ID"

    def process_request(self, request):
        supplied = request.META.get(self.HEADER, "")
        # Only accept a conservative token: a log-injection payload must not
        # become a correlation id.
        if supplied and len(supplied) <= 64 and supplied.replace("-", "").isalnum():
            request.request_id = supplied
        else:
            request.request_id = uuid.uuid4().hex
        return None

    def process_response(self, request, response):
        request_id = getattr(request, "request_id", "")
        if request_id:
            response[self.RESPONSE_HEADER] = request_id
        return response