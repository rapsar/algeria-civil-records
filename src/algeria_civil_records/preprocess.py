from .utils import register_folder
"""Lossless page crops, EXIF correction, and reversible coordinate provenance."""
from pathlib import Path
from PIL import Image, ImageOps, ImageEnhance
from .utils import read_jsonl, write_jsonl, digest, stable_id
from .image_quality import validate_scan, repeated_images, ImageRejected

def preprocess(cfg, whole_scans=False, rows=None, manifest_name='pages.jsonl'):
    folder = register_folder(cfg)
    pages = []
    checked = []
    for row in (read_jsonl(folder / 'acquired.jsonl') if rows is None else rows):
        if digest(row['path']) != row['sha256']:
            raise ValueError(f'Original checksum changed: {row["path"]}')
        validation=validate_scan(row['path'],(row.get('declared_width'),row.get('declared_height')),review_file=Path(cfg['data'])/'image-reviews.json')
        row=dict(row,image_validation=validation)
        checked.append(row)
        if repeated_images(checked):
            raise ValueError('Different scan URLs have repeated image content; originals preserved')
        with Image.open(row['path']) as original:
            orientation = original.getexif().get(274, 1)
            image = ImageOps.exif_transpose(original).convert('RGB')
        width, height = image.size
        opts = cfg['preprocess']
        boxes = [('scan', (0, 0, width, height))]
        if opts['split_pages'] and not whole_scans and width > height:
            middle = int(width * opts['split_ratio'])
            overlap = opts['overlap_pixels']
            boxes = [('left', (0, 0, min(width, middle + overlap), height)),
                     ('right', (max(0, middle - overlap), 0, width, height))]
        for side, box in boxes:
            page_id = stable_id(row['image_id'], row['sha256'], box, opts, orientation)
            target = Path(cfg['data']) / 'temporary' / 'crops' / cfg['register']['register_id'] / f'{page_id}.png'
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                crop = ImageEnhance.Contrast(image.crop(box)).enhance(opts['contrast'])
                crop.save(target, format='PNG')
            pages.append(dict(row, page_id=page_id, side=side, crop_box=list(box),
                              coordinate_system='pixels after EXIF transpose', exif_orientation=orientation,
                              original_path=row['path'], path=str(target), crop_sha256=digest(target)))
    write_jsonl(folder / manifest_name, pages)
    print(f'Prepared {len(pages)} pages; originals retained', flush=True)
    return pages
