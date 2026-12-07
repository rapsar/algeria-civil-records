"""Conservative HTTPS acquisition with verified caching and validator-based resume."""
import re
import time
from pathlib import Path
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import requests
from PIL import Image
from .utils import digest, read_json, write_json
from .image_quality import validate_scan, repeated_images, ImageRejected
from .acquisition_health import check_network, log_failure,ServiceUnavailable

class AccessBlocked(RuntimeError):
    pass

class Client:
    _check_network = staticmethod(check_network)
    _log_failure = staticmethod(log_failure)

    def __init__(self, delay=5, session=None, allowed_hosts=None, data=None, local_only=False):
        self.delay = max(5, delay)
        self.session = session or requests.Session()
        self.session.headers.update({'User-Agent': 'algeria-civil-records/0.1 (small archival research pilot)'})
        # Also respect spacing across successive stage-specific Client instances.
        self.last = time.monotonic()
        self.robots = {}
        self.data = Path(data) if data else None
        self.local_only = local_only
        self.seen_images = []
        self.allowed_hosts = set(allowed_hosts or ['recherche-bases-anom.culture.gouv.fr', 'archives.rediffusion.anom.ligeo-archives.com'])

    def request(self, url, **kwargs):
        parsed = urlparse(url)
        if parsed.scheme != 'https' or parsed.hostname not in self.allowed_hosts or parsed.username:
            raise AccessBlocked(f'URL outside approved HTTPS source hosts: {url}')
        iiif = '/iiif/' in parsed.path
        if self.local_only or (iiif and self.data):
            self._check_network(self.data or '.', self.local_only)
        time.sleep(max(0, self.delay - (time.monotonic() - self.last)))
        self.last = time.monotonic()
        try:
            response = self.session.get(url, timeout=(15, 90), allow_redirects=False, **kwargs)
        except requests.RequestException as exc:
            if iiif and self.data:self._log_failure(self.data,url,exc)
            raise
        if response.status_code in (401, 403, 429) or 300 <= response.status_code < 400:
            if iiif and self.data:
                self._log_failure(self.data,url,AccessBlocked(f'HTTP {response.status_code}'),{'http_status':response.status_code,'headers':dict(response.headers)})
            response.close()
            raise AccessBlocked(f'Stopped on access restriction/redirect HTTP {response.status_code}: {url}')
        try:
            response.raise_for_status()
        except requests.HTTPError as exc:
            if iiif and self.data:self._log_failure(self.data,url,exc,{'headers':dict(response.headers)})
            response.close()
            raise
        return response

    def check_robots(self, url):
        parsed = urlparse(url)
        origin = f'{parsed.scheme}://{parsed.netloc}'
        if origin not in self.robots:
            with self.request(origin + '/robots.txt') as response:
                robot = RobotFileParser()
                robot.parse(response.text.splitlines())
            self.robots[origin] = robot
            self.delay = max(self.delay, robot.crawl_delay('*') or 0)
        if not self.robots[origin].can_fetch('*', url):
            raise AccessBlocked(f'robots.txt excludes {url}')

    def json(self, url, cache):
        cache = Path(cache)
        if cache.exists():
            return read_json(cache)
        self.check_robots(url)
        with self.request(url) as response:
            result = response.json()
        write_json(cache, result)
        return result

    def image(self, url, target, expected=None):
        try:
            return self._image(url,target,expected)
        except Exception as exc:
            if self.data:
                self._log_failure(self.data,url,exc,{'target':str(target)},open_circuit=not self.local_only and not isinstance(exc,ServiceUnavailable))
            # Keep suspect bytes as evidence, never promote them or overwrite a valid scan.
            part=Path(target).with_suffix(Path(target).suffix+'.part')
            if isinstance(exc,ImageRejected) and part.exists():
                rejected=part.with_name(part.name+f'.rejected-{time.time_ns()}')
                part.replace(rejected)
                write_json(rejected.with_suffix(rejected.suffix+'.json'),{'source_url':url,'report':exc.report})
            raise

    def _checked(self,url,path,expected):
        report=validate_scan(path,expected,review_file=self.data/'image-reviews.json' if self.data else None)
        row={'source_url':url,'image_validation':report}
        duplicates=repeated_images(self.seen_images+[row])
        if duplicates:
            report['issues'].append('unexpected_repeated_image');report['duplicates']=duplicates
            report['status']='rejected';raise ImageRejected(report)
        self.seen_images.append(row)
        return report

    def _image(self, url, target, expected=None):
        target = Path(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        receipt = target.with_suffix(target.suffix + '.json')
        if target.exists() and receipt.exists():
            metadata = read_json(receipt)
            if metadata['source_url'] == url and digest(target) == metadata['sha256']:
                validation=self._checked(url,target,expected)
                metadata.update(image_validation=validation)
                write_json(receipt,metadata)
                return dict(metadata, cached=True)
            raise ValueError(f'Cache checksum/source mismatch: {target}; inspect before replacing')
        if target.exists():
            raise ValueError(f'Existing image has no receipt; preserved for inspection: {target}')
        if self.data or self.local_only:self._check_network(self.data or '.',self.local_only)
        self.check_robots(url)
        part = target.with_suffix(target.suffix + '.part')
        validator_path = part.with_suffix('.validator.json')
        headers = {}
        offset = part.stat().st_size if part.exists() else 0
        saved = read_json(validator_path) if validator_path.exists() else {}
        if offset and saved.get('source_url') == url and saved.get('validator'):
            headers = {'Range': f'bytes={offset}-', 'If-Range': saved['validator']}
        else:
            offset = 0
        with self.request(url, headers=headers, stream=True) as response:
            append = offset > 0 and response.status_code == 206
            expected_bytes = None
            if response.status_code == 206:
                match = re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)', response.headers.get('Content-Range', ''))
                if not append or not match or int(match[1]) != offset:
                    raise ValueError('Invalid Content-Range; refusing unsafe resume')
                expected_bytes = int(match[3])
            elif response.status_code != 200:
                raise ValueError(f'Unexpected image response: {response.status_code}')
            validator = response.headers.get('ETag') or response.headers.get('Last-Modified')
            if validator and validator.startswith('W/'):
                validator = response.headers.get('Last-Modified')
            write_json(validator_path, {'source_url': url, 'validator': validator})
            with part.open('ab' if append else 'wb') as stream:
                for block in response.iter_content(1024 * 256):
                    if block:
                        stream.write(block)
            if expected_bytes is not None and part.stat().st_size != expected_bytes:
                raise ValueError('Incomplete resumed image')
            if not append and response.headers.get('Content-Length') and not response.headers.get('Content-Encoding'):
                if part.stat().st_size != int(response.headers['Content-Length']):
                    raise ValueError('Incomplete image')
        validation = self._checked(url,part,expected)
        metadata = {k:validation[k] for k in ('width','height','format')}
        metadata['image_validation']=validation
        metadata.update(source_url=url, sha256=digest(part), bytes=part.stat().st_size, cached=False, resumed=append)
        part.replace(target)
        write_json(receipt, metadata)
        validator_path.unlink(missing_ok=True)
        return metadata

def validate_image(path):
    return validate_scan(path)
