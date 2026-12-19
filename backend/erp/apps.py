from django.apps import AppConfig


class ErpConfig(AppConfig):
    name = "erp"
    verbose_name = "SAM ERP"

    def ready(self):
        from . import signals  # noqa
