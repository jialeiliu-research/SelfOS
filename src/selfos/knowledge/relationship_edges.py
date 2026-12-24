"""Strict relationship edge types and provenance."""
import copy
import re
from selfos.knowledge.identity import digest
from selfos.knowledge.relationship_identity import validate_endpoint

TYPES=('shared_source','project_association','related_to','derived_from','applies_to')
ORIGINS=('structural','user','model')
SYMMETRIC=('shared_source','project_association','related_to')



def edge_key(kind,first,second):
    values=[first,second]
    if kind in SYMMETRIC:values.sort(key=digest)
    return digest([kind,*values])


def make_edge(kind,first,second,*,origin='user',note='',source_ids=None):
    edge=dict(id=edge_key(kind,first,second),type=kind,origin=origin,**{'from':copy.deepcopy(first),'to':copy.deepcopy(second)},note=note,source_ids=sorted(set(source_ids or [])))
    return validate_edge(edge)


def validate_edge(edge):
    keys={'id','type','origin','from','to','note','source_ids'}
    if not isinstance(edge,dict) or set(edge)!=keys:raise ValueError('Invalid relationship edge')
    validate_endpoint(edge['from']);validate_endpoint(edge['to'])
    if (edge['type'] not in TYPES or edge['origin'] not in ORIGINS or edge['id']!=edge_key(edge['type'],edge['from'],edge['to'])
            or edge['from']['version']==edge['to']['version'] or not isinstance(edge['note'],str) or len(edge['note'])>400
            or edge['origin']=='model' and not edge['note'].strip()
            or not isinstance(edge['source_ids'],list) or len(edge['source_ids'])>256
            or any(not isinstance(value,str) or not re.fullmatch('[A-Za-z0-9_-]{1,128}',value) for value in edge['source_ids'])
            or len(set(edge['source_ids']))!=len(edge['source_ids'])):
        raise ValueError('Invalid relationship edge')
    if edge['origin']!='structural' and edge['type'] in ('shared_source','project_association'):
        raise ValueError('Structural relationships cannot be asserted as user or model evidence')
    return edge

