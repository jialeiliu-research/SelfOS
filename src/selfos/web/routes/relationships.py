"""Authenticated local relationship queries and strict bounded user writes."""
import json
from urllib.parse import parse_qs


class RelationshipRoutes:
    def _relationship_origin(self):
        origin=self.headers.get('Origin');host=self.headers.get('Host','')
        return not ((origin and origin!='http://'+host) or self.headers.get('Sec-Fetch-Site')=='cross-site')

    def _relationships_get(self,parsed):
        if not self._relationship_origin():return self._send_json(403,{'code':'relationships_forbidden'})
        from selfos.app.relationships import related_records,relationship_candidates
        try:
            if len(parsed.query)>1024:raise ValueError('Invalid query size')
            fields=parse_qs(parsed.query,keep_blank_values=True,strict_parsing=True)
            candidate=fields.get('mode')==['candidates']
            allowed={'record','offset','limit','mode','query'} if candidate else {'record','offset','limit'}
            if set(fields)-allowed or 'record' not in fields or any(len(value)!=1 for value in fields.values()):
                raise ValueError('Invalid relationship query fields')
            if candidate:
                result=relationship_candidates(self.runtime.VAULT,fields['record'][0],fields.get('query',[''])[0],
                    offset=int(fields.get('offset',['0'])[0]),limit=int(fields.get('limit',['20'])[0]))
            else:result=related_records(self.runtime.VAULT,fields['record'][0],offset=int(fields.get('offset',['0'])[0]),limit=int(fields.get('limit',['20'])[0]))
            return self._send_json(200,result)
        except (ValueError,TypeError,KeyError):return self._send_json(400,{'code':'relationships_invalid'})
        except RuntimeError as error:
            return self._send_json(503,{'code':'relationships_busy' if str(error)=='A knowledge import or restore is already running.' else 'relationships_unavailable'})
        except OSError:return self._send_json(503,{'code':'relationships_unavailable'})

    def _relationships_post(self):
        if not self._relationship_origin():return self._send_json(403,{'code':'relationships_forbidden'})
        from selfos.app.relationships import change_relationship,validate_request,suggest_relationships
        with self.runtime.KNOWLEDGE_RUN_LOCK:
            if self.runtime.KNOWLEDGE_RUN['stop_file'] is not None:
                return self._send_json(409,{'code':'relationships_import_active'})
            try:
                lengths=self.headers.get_all('Content-Length',[])
                if len(lengths)!=1 or self.headers.get_all('Transfer-Encoding'):raise ValueError('Invalid framing')
                if not 0<int(lengths[0])<=65536:raise ValueError('Invalid body size')
                payload=validate_request(json.loads(self._read_body()))
            except (ValueError,TypeError,KeyError):return self._send_json(400,{'code':'relationships_invalid'})
            try:
                if payload['operation']=='suggest':
                    result=suggest_relationships(self.runtime.VAULT,self.runtime.ROOT,payload['record'],payload['request_id'],
                        cancel=lambda:not self._session_alive(),expected_revision=payload['revision'])
                else:result=change_relationship(self.runtime.VAULT,payload)
                return self._send_json(200,result)
            except (ValueError,TypeError,KeyError):return self._send_json(409,{'code':'relationships_changed'})
            except RuntimeError as error:
                return self._send_json(503,{'code':'relationships_busy' if str(error)=='A knowledge import or restore is already running.' else 'relationships_unavailable'})
            except OSError:return self._send_json(503,{'code':'relationships_unavailable'})
