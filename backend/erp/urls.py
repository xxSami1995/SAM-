from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import api, reports

router = DefaultRouter(trailing_slash=True)
for name, vs in api.build_viewsets().items():
    router.register(f"r/{name}", vs, basename=name)

urlpatterns = [
    path("auth/login/", api.login),
    path("auth/logout/", api.logout),
    path("schema/", api.schema),
    path("search/", api.global_search),
    path("lookup/<str:res>/", api.lookup),
    path("item-info/", api.item_info),
    path("van/stock/", api.van_stock),
    path("van/sale/", api.van_sale),
    path("print/<str:res>/<int:pk>/", api.print_doc),
    path("backup/", api.backup),
    path("restore/", api.restore),
    path("dashboard/", reports.dashboard),
    path("reports/", reports.report_meta),
    path("reports/<str:key>/", reports.run_report),
    path("", include(router.urls)),
]
