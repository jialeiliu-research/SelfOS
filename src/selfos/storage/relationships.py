"""Contained, bounded relationship action metadata; transactions own writes."""
import json
from pathlib import Path

from selfos.knowledge.relationships import validate_ledger

NAME='.knowledge_relationships.json'
MAX_BYTES=2*1024*1024


def relationship_path(vault):
    root=Path(vault).resolve();path=root/NAME
    if not path.resolve().is_relative_to(root):raise ValueError('Relationship metadata escapes vault')
    return path


def encode_relationships(ledger):
    validate_ledger(ledger)
    raw=json.dumps(ledger,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')
    if len(raw)>MAX_BYTES:raise ValueError('Relationship metadata exceeds its byte limit')
    return raw


def load_relationships(vault):
    path=relationship_path(vault)
    if not path.exists():return dict(version=1,actions=[],receipts={})
    with path.open('rb') as stream:raw=stream.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:raise ValueError('Relationship metadata exceeds its byte limit')
    try:return validate_ledger(json.loads(raw))
    except (ValueError,TypeError,UnicodeError) as error:raise ValueError('Invalid relationship metadata') from error
