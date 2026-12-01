"""Offline scan checks. Passing heuristics is not proof of archival correctness."""
import hashlib
import re
import shutil
import subprocess
from pathlib import Path
from PIL import Image, ImageChops, ImageStat
from .utils import digest,read_json

VALIDATION_VERSION = 1
ERROR_TEXT = re.compile(r"can[’']?t\s+create|cannot\s+(?:create|open)|unable\s+to\s+(?:create|open)|(?:iipsrv|image\s+server)\s+error|no\s+such\s+file\s+or\s+directory", re.I)


class ImageRejected(ValueError):
    def __init__(self, report):
        self.report = report
        super().__init__('Rejected scan: ' + ', '.join(report['issues']))


def text_error(text):
    # Error text in a transcription is evidence for review, not grounds to delete it.
    return bool(ERROR_TEXT.search(text or ''))


def quick_ocr(path):
    """Use an installed lightweight OCR tool; absence/failure is explicitly reported."""
    binary = shutil.which('tesseract')
    command = [binary, str(path), 'stdout', '--psm', '11'] if binary else None
    if not command:
        return {'status':'unavailable', 'text':''}
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=30, check=True)
        text = result.stdout
        return {'status':'checked', 'text':text[:20000]}
    except (OSError, subprocess.SubprocessError, ValueError, KeyError) as exc:
        return {'status':'unavailable', 'error':str(exc)[:300], 'text':''}


def inspect_image(path, expected=None, min_dimension=1000, use_ocr=True,review_file=None):
    report = {'validation_version':VALIDATION_VERSION, 'issues':[], 'path':str(path)}
    try:
        report['sha256'] = digest(path)
        with Image.open(path) as image:
            image.verify()
        with Image.open(path) as image:
            image.load()
            width,height = image.size
            report.update(width=width, height=height, format=image.format)
            gray = image.convert('L').resize((256,256))
            histogram = gray.histogram()
            # Difference from the most common background catches both dark and light error cards.
            background = max(range(256), key=histogram.__getitem__)
            difference = ImageChops.difference(gray, Image.new('L',gray.size,background))
            mask = difference.point(lambda x:255 if x>35 else 0)
            bbox = mask.getbbox()
            fraction = ImageStat.Stat(mask).mean[0]/255
            report.update(ink_fraction=round(fraction,6), ink_bbox=list(bbox) if bbox else None,
                          pixel_sha256=hashlib.sha256(image.convert('RGB').tobytes()).hexdigest(),
                          visual_hash=hashlib.sha256(gray.tobytes()).hexdigest())
            if min(width,height)<min_dimension:report['issues'].append('suspiciously_small_dimensions')
            if fraction<.002 or (bbox and ((bbox[3]-bbox[1])<40 or (bbox[2]-bbox[0])<40)):
                report['issues'].append('sparse_or_error_card_layout')
            if expected:
                ew,eh=expected
                if ew and eh and (abs(width/ew-1)>.05 or abs(height/eh-1)>.05):
                    report['issues'].append('unexpected_dimensions')
        ocr = quick_ocr(path) if use_ocr else {'status':'not_run', 'text':''}
        report['error_text_check'] = ocr
        if text_error(ocr['text']):report['issues'].append('server_error_text')
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        report['issues'].append('invalid_image')
        report['error'] = str(exc)
    if review_file and Path(review_file).is_file():
        reviews=read_json(review_file).get('reviews',[])
        review=next((r for r in reviews if r.get('sha256')==report.get('sha256') and r.get('disposition')=='reviewed_nontext'),None)
        if review:
            # A visual review may waive sparsity only, never corruption, size,
            # metadata disagreement or recognized server-error text.
            waived=[i for i in report['issues'] if i=='sparse_or_error_card_layout']
            report['issues']=[i for i in report['issues'] if i not in waived]
            report.update(review=review,warnings=waived,reviewed_nontext=not report['issues'])
    report['status'] = 'rejected' if report['issues'] else 'passed_heuristics'
    return report


def validate_scan(path, expected=None, min_dimension=1000, use_ocr=True,review_file=None):
    report = inspect_image(path, expected, min_dimension, use_ocr,review_file)
    if report['issues']:raise ImageRejected(report)
    return report


def repeated_images(rows):
    """Different image services returning identical encoded or decoded pixels are suspect."""
    seen={};duplicates=[]
    for row in rows:
        identity=row.get('service_url') or row.get('source_url') or row.get('image_id')
        quality=row.get('image_validation',row)
        for key in ('sha256','pixel_sha256','visual_hash'):
            value=quality.get(key) or row.get(key)
            if not value:continue
            token=(key,value)
            if token in seen and seen[token][0]!=identity:
                duplicates.append({'image_id':row.get('image_id'),'other_image_id':seen[token][1],
                                   'reason':'repeated_'+key, 'source_url':row.get('source_url')})
                break
            seen[token]=(identity,row.get('image_id'))
    return duplicates
