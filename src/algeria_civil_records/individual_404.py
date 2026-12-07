"""Keep missing IIIF resources local to their URL, without disabling validation.

Only the quick-pass launchers import this policy. Original project files and
historical incident reports are left intact.
"""
from types import SimpleNamespace
from urllib.parse import urlparse
from . import download
from .acquisition_health import (
    check_network as original_check_network,
    log_failure as original_log_failure,
    health_path, ServiceUnavailable,
)
from .utils import read_json

_missing_urls = set()

def http_status(error):
    return getattr(getattr(error, 'response', None), 'status_code', None)


def check_network(data, local_only=False):
    if not local_only:
        path = health_path(data)
        health = read_json(path) if path.exists() else {}
        # A legacy global hold caused solely by a 404 is no longer applicable.
        # Preserve its file as evidence; do not clear unrelated holds.
        if health.get('http_status') == 404:
            return
    return original_check_network(data, local_only)


def log_failure(data, url, error, context=None, open_circuit=True):
    if http_status(error) == 404:
        context = dict(context or {}, scope='individual_resource',
                       retry='No automatic retry in this run; retry on a later manual resume')
        open_circuit = False
    return original_log_failure(data, url, error, context, open_circuit)


class MissingImage(ServiceUnavailable):
    def __init__(self, url):
        super().__init__('Missing IIIF resource (404); skipped for this run: ' + url)
        self.response = SimpleNamespace(status_code=404)


class Client(download.Client):
    _check_network = staticmethod(check_network)
    _log_failure = staticmethod(log_failure)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.missing_urls = _missing_urls

    def request(self, url, **kwargs):
        if url in self.missing_urls:
            raise MissingImage(url)
        try:
            return super().request(url, **kwargs)
        except Exception as exc:
            if '/iiif/' in urlparse(url).path and http_status(exc) == 404:
                self.missing_urls.add(url)
                raise MissingImage(url) from exc
            raise
