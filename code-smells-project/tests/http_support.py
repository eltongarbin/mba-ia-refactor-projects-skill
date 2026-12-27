"""Real loopback HTTP for the integration suites; all databases are disposable."""
import json
import threading
from types import SimpleNamespace
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from werkzeug.serving import make_server, WSGIRequestHandler


class QuietHandler(WSGIRequestHandler):
    def log_request(self, *args, **kwargs): pass


class HttpClient:
    def __init__(self, app):
        self.server = make_server('127.0.0.1', 0, app, request_handler=QuietHandler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f'http://127.0.0.1:{self.server.server_port}'
        self.calls = []
        self.default_headers = {}

    def open(self, path, method='GET', json=None, headers=None, data=None, content_type=None):
        import json as codec
        request_headers = dict(self.default_headers if headers is None else headers)
        if json is not None:
            data = codec.dumps(json).encode()
            request_headers['Content-Type'] = 'application/json'
        if isinstance(data, str): data = data.encode()
        if content_type: request_headers['Content-Type'] = content_type
        request = Request(self.url + path, data=data, method=method, headers=request_headers)
        try: response = urlopen(request, timeout=10)
        except HTTPError as error: response = error
        with response:
            raw = response.read()
            try: value = codec.loads(raw)
            except ValueError: value = None
            self.calls.append({'method': method, 'path': path, 'status': response.status})
            return SimpleNamespace(status_code=response.status, json=value, data=raw, get_json=lambda: value)

    def get(self, path, **kwargs): return self.open(path, **kwargs)
    def post(self, path, **kwargs): return self.open(path, method='POST', **kwargs)
    def put(self, path, **kwargs): return self.open(path, method='PUT', **kwargs)
    def delete(self, path, **kwargs): return self.open(path, method='DELETE', **kwargs)
    def close(self):
        self.server.shutdown()
        self.thread.join(timeout=5)
        self.server.server_close()


def save_calls(path, calls):
    from pathlib import Path
    Path(path).write_text(json.dumps(calls, ensure_ascii=False, indent=2) + '\n')
