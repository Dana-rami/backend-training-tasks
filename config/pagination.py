from rest_framework.pagination import PageNumberPagination


class OptionalPageNumberPagination(PageNumberPagination):
    """
    Page number pagination that only turns on when the client asks for it.

    - GET /api/employees/                  -> a plain list (same as before)
    - GET /api/employees/?page=2           -> {"count", "next", "previous", "results"}
    - GET /api/employees/?page=1&page_size=5

    Returning None from paginate_queryset tells DRF "do not paginate".
    """

    page_size = 10
    page_size_query_param = 'page_size'
    max_page_size = 100

    def paginate_queryset(self, queryset, request, view=None):
        params = request.query_params
        if 'page' not in params and 'page_size' not in params:
            return None
        return super().paginate_queryset(queryset, request, view)
