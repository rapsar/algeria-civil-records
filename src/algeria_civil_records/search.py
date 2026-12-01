"""SQLite FTS5 search. Occurrences stay distinct; variants expand queries only."""
import argparse
import difflib
import json
import re
import sqlite3
from pathlib import Path
from .utils import normalize, settings, read_jsonl, write_jsonl

VARIANTS = [
    ['Sarfati','Serfati','Sarfaty'], ['Courchia','Corchia','Korachia'],
    ['Chouraqui','Souraki','Chouraki'], ['Roubas','Roubach','Arrobas'],
    ['Aknin','Aknine','Ouaknin'], ['Ben Soussan','Bensoussan']]

def build_database(cfg):
    data = Path(cfg['data'])
    acts, people = [], []
    for folder in sorted(Path(cfg.get('records', data/'registers')).iterdir()):
        if (folder / 'acts.jsonl').exists() and (folder / 'people.jsonl').exists():
            acts.extend(read_jsonl(folder / 'acts.jsonl'))
            people.extend(read_jsonl(folder / 'people.jsonl'))
    # A single transaction makes replacements idempotent, including deletion of stale occurrences.
    with sqlite3.connect(data / 'archives.sqlite') as db:
        db.executescript('''
        CREATE TABLE IF NOT EXISTS acts(act_id TEXT PRIMARY KEY, register_id TEXT, date TEXT, payload TEXT);
        CREATE TABLE IF NOT EXISTS people(occurrence_id TEXT PRIMARY KEY, act_id TEXT, name TEXT,
          role TEXT, birthplace TEXT, residence TEXT, occupation TEXT, payload TEXT);
        CREATE VIRTUAL TABLE IF NOT EXISTS acts_fts USING fts5(act_id UNINDEXED, text,
          tokenize='unicode61 remove_diacritics 2');
        CREATE VIRTUAL TABLE IF NOT EXISTS people_fts USING fts5(occurrence_id UNINDEXED, name,
          tokenize='unicode61 remove_diacritics 2');
        ''')
        db.execute('BEGIN')
        for table in ('people_fts','acts_fts','people','acts'):
            db.execute(f'DELETE FROM {table}')
        for act in acts:
            date = act.get('event_date') or act.get('registration_date')
            db.execute('INSERT INTO acts VALUES(?,?,?,?)',
                       (act['act_id'], act['register_id'], date['value'] if date else None, json.dumps(act,ensure_ascii=False)))
            db.execute('INSERT INTO acts_fts VALUES(?,?)', (act['act_id'],act['transcription']))
        for person in people:
            db.execute('INSERT INTO people VALUES(?,?,?,?,?,?,?,?)',
                       (person['occurrence_id'],person['act_id'],normalize(person['original_name']),person['role'],
                        normalize(person.get('birthplace') or ''),normalize(person.get('residence') or ''),
                        normalize(person.get('occupation') or ''),json.dumps(person,ensure_ascii=False)))
            db.execute('INSERT INTO people_fts VALUES(?,?)', (person['occurrence_id'],person['original_name']))
    write_jsonl(data / 'acts.jsonl', acts)
    write_jsonl(data / 'people.jsonl', people)
    return len(acts), len(people)

def query_database(path, query='', fuzzy=False, role=None, birthplace=None, residence=None,
                   occupation=None, date_from=None, date_to=None, exact=False, fts=False):
    with sqlite3.connect(path) as db:
        db.row_factory = sqlite3.Row
        clauses, params = [], []
        for field, value in (('role',role),('birthplace',birthplace),('residence',residence),('occupation',occupation)):
            if value:
                clauses.append(f'p.{field} LIKE ?')
                params.append('%'+normalize(value)+'%')
        for op, value in (('>=',date_from),('<=',date_to)):
            if value:
                clauses.append(f'a.date {op} ?')
                params.append(value)
        variants = [normalize(query)]
        for group in VARIANTS:
            normalized = [normalize(v) for v in group]
            for spelling in normalized:
                if spelling and spelling in variants[0]:
                    variants.extend(variants[0].replace(spelling, other) for other in normalized)
                    break
        if query and not fuzzy:
            if exact:
                clauses.append('p.name = ?')
                params.append(normalize(query))
            else:
                expression = query if fts else ' OR '.join('"' + v.replace('"','""') + '"' for v in dict.fromkeys(variants))
                clauses.append('(p.name LIKE ? OR p.occurrence_id IN (SELECT occurrence_id FROM people_fts WHERE people_fts MATCH ?) OR a.act_id IN (SELECT act_id FROM acts_fts WHERE acts_fts MATCH ?))')
                params.append('%'+normalize(query)+'%')
                params.extend([expression,expression])
        sql = '''SELECT a.payload AS act, p.payload AS person, p.name FROM acts a
                 LEFT JOIN people p ON a.act_id=p.act_id'''
        if clauses:
            sql += ' WHERE '+' AND '.join(clauses)
        sql += ' ORDER BY a.act_id,p.occurrence_id'
        results = []
        for row in db.execute(sql, params):
            person = json.loads(row['person']) if row['person'] else None
            if fuzzy and query:
                if not person:
                    continue
                name = normalize(person.get('surname') or person['original_name'])
                candidates = [name] + name.split()
                if max(difflib.SequenceMatcher(None, v, word).ratio() for v in variants for word in candidates) < .72:
                    continue
            act = json.loads(row['act'])
            results.append({'act_id':act['act_id'], 'person':person,
                            'transcription':act['transcription'], 'source_reference':act['source_images'],
                            'verification_status':act['verification_status']})
        return results

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('query', nargs='?', default='')
    parser.add_argument('--config')
    parser.add_argument('--fuzzy', action='store_true')
    parser.add_argument('--exact', action='store_true')
    parser.add_argument('--fts', action='store_true', help='Accept an explicit FTS5 expression')
    for field in ('role','birthplace','residence','occupation','date-from','date-to'):
        parser.add_argument('--'+field)
    args = parser.parse_args()
    cfg = settings(args.config)
    kwargs = vars(args)
    kwargs.pop('config')
    print(json.dumps(query_database(Path(cfg['data'])/'archives.sqlite', **kwargs), ensure_ascii=False, indent=2))
