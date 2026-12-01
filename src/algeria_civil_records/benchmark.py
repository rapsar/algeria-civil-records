"""Reference-based accuracy only; absent reference metrics remain null."""
import argparse
import json
from .utils import read_json

def distance(a,b):
    previous = list(range(len(b)+1))
    for i,x in enumerate(a,1):
        current = [i]
        for j,y in enumerate(b,1):
            current.append(min(current[-1]+1, previous[j]+1, previous[j-1]+(x != y)))
        previous = current
    return previous[-1]

def metrics(text, reference):
    gold = reference.get('text')
    result = {'character_error_rate': distance(gold,text)/len(gold) if gold else None}
    # Exact, case-sensitive evidence checks. They measure supplied strings, not extraction quality.
    for field in ('names','dates','relationships'):
        values = reference.get(field, [])
        result[field+'_exact_string_recall'] = sum(value in text for value in values)/len(values) if values else None
    result['reference_characters'] = len(gold) if gold else 0
    result['completeness'] = None  # Requires a reviewer-defined inventory of expected content.
    return result

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('transcription', help='One raw model JSON output')
    parser.add_argument('reference', help='Manually verified JSON: text, names, dates, relationships')
    args = parser.parse_args()
    result = read_json(args.transcription)
    print(json.dumps(dict(metrics(result['text'],read_json(args.reference)),
                          elapsed_seconds=result['elapsed_seconds'], peak_mlx_bytes=result['peak_mlx_bytes']),indent=2))
