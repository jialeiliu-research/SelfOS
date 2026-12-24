"""Authenticated schedule settings; status/configuration never prepare sources."""
import json

from selfos.app.schedule_runner import scheduler_for


class ScheduleRoutes:
    def _schedule_get(self):
        try: return self._send_json(200,scheduler_for(self.runtime).status())
        except (ValueError,TypeError,KeyError): return self._send_json(400,{'code':'schedule_invalid'})
        except (OSError,RuntimeError): return self._send_json(503,{'code':'schedule_unavailable'})

    def _schedule_post(self):
        try:
            lengths=self.headers.get_all('Content-Length',[])
            if len(lengths)!=1 or self.headers.get_all('Transfer-Encoding') or not 0<int(lengths[0])<=16384:
                raise ValueError('Invalid schedule request framing')
            body=json.loads(self._read_body())
            return self._send_json(200,scheduler_for(self.runtime).configure(body))
        except (ValueError,TypeError,KeyError): return self._send_json(400,{'code':'schedule_invalid'})
        except (OSError,RuntimeError): return self._send_json(503,{'code':'schedule_unavailable'})
