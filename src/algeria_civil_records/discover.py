"""Validate archive metadata before using any scan URLs."""
from .utils import stable_id

def manifest_images(manifest, register):
    """Read Presentation 2 canvases, keeping a strict death-register scope check."""
    metadata = {item['label']: item['value'] for item in manifest.get('metadata', [])}
    expected = {'Commune': register['municipality'].upper(), 'Date du registre': str(register['register_year']), "Type d'acte": {'death':'Décès','birth':'Naissance','marriage':'Mariage'}[register['record_type']], 'Territoire': 'ALGERIE'}
    if any(metadata.get(key) != value for key, value in expected.items()):
        raise ValueError(f'Manifest outside requested register: {metadata}')
    for canvas in manifest['sequences'][0]['canvases']:
        service = canvas['images'][0]['resource']['service']['@id']
        yield {'image_id': stable_id(service), 'service_url': service,
               'canvas_id': canvas['@id'], 'manifest_url': manifest['@id'],
               'archival_metadata': metadata, 'declared_width': canvas['width'],
               'declared_height': canvas['height']}
