class ResponseHeadersMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.path.startswith('/api/') or request.path in ['/', '/kiosk/']:
            response['Cache-Control'] = 'private, no-store'
        response['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; media-src 'self' blob:; connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
        response['Permissions-Policy'] = "camera=(self), microphone=()"
        return response

    def process_exception(self, request, exception):
        import logging
        from django.conf import settings
        if not settings.PRODUCTION: return None
        logging.getLogger(__name__).error('Unhandled application error',exc_info=(type(exception),exception,exception.__traceback__))
        from .operations import report_issue
        report_issue('application','Sistemde hata oluştu','Bir işlem tamamlanamadı. Teknik hata kaydını kontrol edin.')
        return None
