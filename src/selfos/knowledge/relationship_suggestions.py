"""Bounded retained-record candidates and strict unverified link proposals."""
import re

KINDS = ('related_to', 'derived_from', 'applies_to')

def select_candidates(rows, identity):
    if identity not in rows:
        raise ValueError('Relationship record unavailable')
    if len(rows) < 2:
        return [], {}
    focus = rows[identity]
    contexts = {value['id'] for value in focus.get('project_contexts', [])}
    terms = set(re.findall(r'[a-z0-9_]{3,}', (str(focus.get('title', ''))+' '+str(focus.get('summary', ''))).casefold()))
    def rank(row):
        shared = len(contexts & {value['id'] for value in row.get('project_contexts', [])})
        text = (str(row.get('title', ''))+' '+str(row.get('summary', ''))).casefold()
        overlap = sum(term in text for term in terms)
        return (-shared, -overlap, str(row['id']))
    ordered = [focus] + sorted((row for key,row in rows.items() if key != identity), key=rank)[:19]
    selected, mapping = [], {}
    for index, row in enumerate(ordered, 1):
        alias = 'r'+str(index)
        title = str(row.get('title', ''))[:200]
        summary = str(row.get('summary', ''))[:600-len(title)]
        selected.append(dict(id=alias, category=row['category'], title=title, summary=summary,
                             historical=row['category']=='history', conflict=row.get('conflict') is True,
                             user_corrected=row.get('user_corrected') is True))
        mapping[alias] = row['id']
    return selected, mapping

def validate_proposals(payload, mapping, identity):
    if not isinstance(payload, list) or len(payload) > 5:
        raise ValueError('Invalid relationship suggestions')
    result, seen = [], set()
    for item in payload:
        if (not isinstance(item, dict) or set(item) != {'from_id','to_id','type','reason'}
                or any(not isinstance(item[key], str) for key in item)
                or item['from_id'] not in mapping or item['to_id'] not in mapping
                or mapping[item['from_id']] != identity or item['from_id'] == item['to_id']
                or item['type'] not in KINDS or not item['reason'].strip() or len(item['reason']) > 400):
            raise ValueError('Invalid relationship suggestion reference or reason')
        pair = (mapping[item['from_id']], mapping[item['to_id']], item['type'])
        if pair in seen:
            raise ValueError('Duplicate relationship suggestion')
        seen.add(pair)
        result.append(dict(operation='add',from_id=pair[0],to_id=pair[1],type=pair[2],note=item['reason'].strip()))
    return result
