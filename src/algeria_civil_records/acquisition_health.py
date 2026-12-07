"""Persistent IIIF circuit breaker and append-only failure evidence; never retries."""
import time
from pathlib import Path
from .utils import read_json,write_json

COOLDOWN_SECONDS=24*60*60


class ServiceUnavailable(RuntimeError):pass


def health_path(data):return Path(data)/'acquisition-health.json'


def check_network(data, local_only=False):
    if local_only:raise ServiceUnavailable('Local-only mode: scan is not available locally; no network request made')
    path=health_path(data)
    health=read_json(path) if path.exists() else {}
    if health.get('retry_not_before_epoch',0)>time.time():
        raise ServiceUnavailable('ANOM IIIF circuit is open; cached validated scans remain usable. See '+str(path))


def log_failure(data,url,error,context=None,open_circuit=True):
    now=time.time()
    record={'timestamp_epoch':now,'source_url':url,'error':str(error),'error_type':type(error).__name__,
            'http_status':getattr(getattr(error,'response',None),'status_code',None),
            'retry_not_before_epoch':now+COOLDOWN_SECONDS if open_circuit else None,
            'automatic_retries':0,'context':context or {}}
    report=getattr(error,'report',None)
    if report:record['image_validation']=report
    write_json(Path(data)/'acquisition-failures'/f'{time.time_ns()}.json',record)
    if open_circuit:write_json(health_path(data),dict(record,status='service_degraded'))
    return record


def clear_network_hold(data):
    path=health_path(data)
    if path.exists():
        old=read_json(path)
        write_json(Path(data)/'acquisition-failures'/f'{time.time_ns()}-hold-cleared.json',old)
    write_json(path,{'status':'probe_authorized_after_recovery_check','retry_not_before_epoch':0,'updated_epoch':time.time()})
