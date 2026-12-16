"""Local simulator API. Spring can proxy it and durably store experiment results."""

from dataclasses import asdict
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from mimetypes import guess_type
import os
from pathlib import Path
from threading import BoundedSemaphore
from urllib.parse import parse_qs, urlsplit

from .experiment import LABEL, chart, compare, csv_results
from .model import HORIZON, RECOVERY_START, SHORTAGE_START, Twin

WEB_ROOT = (Path(__file__).resolve().parent.parent / 'web' / 'dist').resolve()
EVIDENCE_ROOT = Path(__file__).resolve().parent.parent / 'public-evidence'
EVIDENCE_FILES = {
    '/evidence/SANGAM-hosted-demo-walkthrough.mp4': ('SANGAM-hosted-demo-walkthrough.mp4', 'video/mp4'),
    '/evidence/jnpa-d186fd99873b956c.zip': ('jnpa-d186fd99873b956c.zip', 'application/zip'),
}
SIMULATION_SLOT = BoundedSemaphore(1)


def snapshot(twin):
    def describe(move):
        c = twin.containers[move.container]
        return dict(asdict(move), rail=move.rail,
                    destination='Inland ICD' if c.rail_eligible else f'CFS {c.cfs + 1}',
                    handling='Rail handling' if move.rail else 'Road gate',
                    release_tick=None if move.rail else move.tick)

    return dict(label=LABEL, tick=twin.tick, horizon=HORIZON, policy=twin.policy, severity=twin.severity,
                available_crews=6 - twin.severity if SHORTAGE_START <= twin.tick < 26 else 6,
                history=twin.history, metrics=twin.metrics(), solver_status=twin.solver_status,
                plan=[describe(m) for m in twin.last_plan],
                executed=[describe(m) for m in twin.executed.values()],
                containers=[dict(asdict(c), state='evacuated' if c.id in twin.executed else
                                 'awaiting arrival' if c.arrival >= twin.tick else
                                 'in holding area' if c.id in twin.holding else
                                 'ready' if c.ready <= twin.tick else 'awaiting release') for c in twin.containers])


@lru_cache(maxsize=16)
def evidence(seed, size, severity):
    return compare((seed, seed + 1, seed + 2), size, severity)


class Handler(BaseHTTPRequestHandler):
    def respond(self, data, content_type='application/json; charset=utf-8', status=200, filename=None):
        payload = data if isinstance(data, bytes) else (
            json.dumps(data) if content_type.startswith('application/json') else data
        ).encode()
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(payload)))
        if filename is not None:
            self.send_header('Content-Disposition', f'attachment; filename="{filename}"')
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(payload)

    def do_HEAD(self):
        if urlsplit(self.path).path in EVIDENCE_FILES:
            self.do_GET()
        else:
            self.send_error(405)

    def do_GET(self):
        target = urlsplit(self.path)
        args = parse_qs(target.query)
        if target.path in EVIDENCE_FILES:
            filename, content_type = EVIDENCE_FILES[target.path]
            try:
                payload = (EVIDENCE_ROOT / filename).read_bytes()
            except FileNotFoundError:
                self.respond({'error': 'Evidence file unavailable'}, status=404)
            else:
                self.respond(payload, content_type, filename=filename if content_type == 'application/zip' else None)
            return
        if target.path == '/' or target.path.startswith('/assets/'):
            asset = (WEB_ROOT / ('index.html' if target.path == '/' else target.path[1:])).resolve()
            if asset.is_relative_to(WEB_ROOT) and asset.is_file():
                self.respond(asset.read_text(encoding='utf-8'), guess_type(asset.name)[0] or 'text/plain')
            else:
                self.respond('Dashboard unavailable. Run npm.cmd run build --prefix web first.', 'text/plain', 404)
            return
        if target.path == '/api/health':
            self.respond({'status': 'ok'})
            return
        if target.path not in ('/api/results', '/api/results.csv', '/api/comparison.html', '/api/scenario'):
            self.respond({'error': 'Unknown route'}, status=404)
            return
        if not SIMULATION_SLOT.acquire(blocking=False):
            self.respond({'error': 'Another simulation is running. Please retry in a moment.'}, status=503)
            return
        try:
            seed = int(args.get('seed', ['1444'])[0])
            size = int(args.get('size', ['40'])[0])
            severity = int(args.get('severity', ['4'])[0])
            if target.path in ('/api/results', '/api/results.csv', '/api/comparison.html'):
                results = evidence(seed, size, severity)
                expected = args.get('run_id', [None])[0]
                if expected and expected != results['run_id']:
                    self.respond({'error': 'This result expired. Rerun the comparison to export its new run ID.'}, status=409)
                elif target.path.endswith('.csv'):
                    self.respond(csv_results(results), 'text/csv; charset=utf-8')
                elif target.path.endswith('.html'):
                    self.respond(chart(results), 'text/html; charset=utf-8')
                else:
                    self.respond(results)
            else:
                phase = args.get('phase', ['start'])[0]
                stops = {'start': SHORTAGE_START, 'shortage': RECOVERY_START, 'plan': RECOVERY_START, 'execute': HORIZON}
                if phase not in stops:
                    raise ValueError('Unknown scenario phase')
                twin = Twin(seed, size, 0 if phase == 'start' else severity)
                while twin.tick < stops[phase]:
                    if phase == 'execute' and twin.tick >= RECOVERY_START:
                        twin.policy = 'C'
                    twin.advance()
                if phase == 'plan':
                    twin.policy = 'C'
                    twin.plan()
                result = snapshot(twin)
                result['phase'] = phase
                self.respond(result)
        except ValueError as error:
            self.respond({'error': str(error)}, status=400)
        finally:
            SIMULATION_SLOT.release()


if __name__ == '__main__':
    address = os.environ.get('SIM_BIND', '127.0.0.1')
    port = int(os.environ.get('PORT', os.environ.get('SIM_PORT', '8000')))
    print(f'SANGAM simulation API at http://{address}:{port}', flush=True)
    ThreadingHTTPServer((address, port), Handler).serve_forever()
