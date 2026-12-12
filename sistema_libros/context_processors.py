from django.conf import settings


def demo_notice(request):
    return {"folio_ephemeral_demo": settings.FOLIO_EPHEMERAL_DEMO}
