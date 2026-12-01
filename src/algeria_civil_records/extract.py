from .utils import register_folder
"""Publish explicitly delimited acts and evidence-backed people from a review file.

The pilot deliberately requires act boundaries to be supplied by a reviewer.
Page OCR is not relabelled as a complete act; no heuristic invents relationships.
"""
import argparse
import datetime
from pathlib import Path
from .utils import settings, read_json, read_jsonl, stable_id, safe_id, write_jsonl, atomic_text, normalize

PERSON_FIELDS = ('given_name', 'surname', 'age', 'birth_date', 'birthplace', 'death_date',
                 'occupation', 'residence', 'address', 'uncertainty')

def extract(cfg, review_path):
    folder = register_folder(cfg)
    pages = {p['page_id']: p for p in read_jsonl(folder / 'pages.jsonl')}
    review = read_json(review_path)
    acts, people = [], []
    seen = set()
    for item in review['acts']:
        key = safe_id(item['local_id'])
        if key in seen:
            raise ValueError('Duplicate act local_id')
        seen.add(key)
        act_id = cfg['register']['register_id'] + ':' + key
        sources, segments, raw, inference_metadata = [], [], {}, []
        for fragment in item['fragments']:
            page = pages[fragment['page_id']]
            path = Path(fragment['transcription_file']).resolve()
            if not path.is_relative_to((folder / 'transcriptions').resolve()):
                raise ValueError('Transcription must belong to this register')
            result = read_json(path)
            if result['page_id'] != page['page_id'] or result['image_sha256'] != page['crop_sha256']:
                raise ValueError('Stale transcription source')
            start, end = fragment['start'], fragment['end']
            if not (0 <= start < end <= len(result['text'])):
                raise ValueError('Invalid fragment character offsets')
            segments.append(result['text'][start:end])
            raw[str(path)] = result['text']
            inference_metadata.append({k: result[k] for k in ('model_id','revision','prompt','max_tokens','temperature','run_id')})
            sources.append({k: page[k] for k in ('image_id','page_id','manifest_url','canvas_id','source_url','sha256','crop_box','coordinate_system')})
        text = '\n'.join(segments)
        if not text.strip() or item.get('complete') is not True:
            raise ValueError('Only explicitly complete, nonempty acts may be published')
        status = item.get('verification_status', 'unverified')
        if status not in ('unverified','verified'):
            raise ValueError('Unknown verification status')
        act = {k: cfg['register'][k] for k in ('archive','register_id','municipality','register_year','record_type')}
        act.update(act_id=act_id, act_number=item.get('act_number'), registration_date=item.get('registration_date'),
                   event_date=item.get('event_date'), source_images=sources, transcription=text,
                   model_transcriptions=raw, inference_metadata=inference_metadata,
                   people=[], relationships=item.get('relationships', []), places=item.get('places', []),
                   addresses=item.get('addresses', []), occupations=item.get('occupations', []),
                   uncertainties=item.get('uncertainties', []), verification_status=status)
        for date_key in ('registration_date','event_date'):
            value = act[date_key]
            if value is not None:
                if not isinstance(value, dict) or value.get('basis') not in ('recorded','calculated','estimated'):
                    raise ValueError('Dates need {value, basis, supporting_text}')
                datetime.date.fromisoformat(value['value'])
                if not value.get('supporting_text') or value['supporting_text'] not in text:
                    raise ValueError('Date evidence missing from transcription')
        for i, person in enumerate(item.get('people', [])):
            if not person.get('supporting_text') or person['supporting_text'] not in text:
                raise ValueError('Person supporting_text must be an exact transcription excerpt')
            if not person.get('original_name') or person['original_name'] not in person['supporting_text'] or not person.get('role'):
                raise ValueError('Person needs original_name and role supported by the excerpt')
            entry = {k: person.get(k) for k in PERSON_FIELDS}
            entry.update(occurrence_id=f'{act_id}:person-{i+1}', act_id=act_id,
                         original_name=person['original_name'], normalized_name=normalize(person['original_name']),
                         role=person['role'], supporting_text=person['supporting_text'],
                         related_people=person.get('related_people', []), source_reference=sources,
                         verification_status=status)
            people.append(entry)
            act['people'].append(entry['occurrence_id'])
        occurrences = set(act['people'])
        for rel in act['relationships']:
            if rel.get('from') not in occurrences or rel.get('to') not in occurrences or not rel.get('supporting_text') or rel['supporting_text'] not in text:
                raise ValueError('Relationship needs valid occurrence IDs and exact textual evidence')
        acts.append(act)
    if not acts:
        raise ValueError('No reviewed act boundaries yet; review.txt contains page readings for manual review')
    # All validation above completes before publishing any outputs.
    write_jsonl(folder / 'acts.jsonl', acts)
    write_jsonl(folder / 'people.jsonl', people)
    atomic_text(folder / 'acts.txt', '\n\n'.join(a['act_id']+'\n'+a['transcription'] for a in acts)+'\n')
    return acts, people

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--config')
    parser.add_argument('review')
    args = parser.parse_args()
    extract(settings(args.config), args.review)
