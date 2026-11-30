import io
import json
import unittest
from unittest.mock import patch
from frontend.server import Handler, jobs, process, process_index
from backend.modules.ingest import IngestionReport


class WebTests(unittest.TestCase):
    def test_index_request_is_deduplicated(self):
        with patch('frontend.server.index_job', None), patch('frontend.server.threading.Thread') as worker:
            first = self.handler('/api/index')
            first.do_POST()
            second = self.handler('/api/index')
            second.do_POST()
            self.assertEqual(first.code, 202)
            self.assertEqual(first.wfile.getvalue(), second.wfile.getvalue())
            worker.assert_called_once()
            jobs.pop(json.loads(first.wfile.getvalue())['id'])

    def test_index_report_and_failure(self):
        for errors, expected in [([], 'ready'), (['broken.pdf'], 'error')]:
            with patch('frontend.server.RAGBackend') as backend, patch('frontend.server.prepare') as prepare:
                backend.return_value.ingest.return_value = IngestionReport(errors=errors)
                process_index('index-test')
                prepare.assert_called_once()
                backend.return_value.ingest.assert_called_once()
                backend.return_value.shutdown.assert_called_once()
            self.assertEqual(jobs.pop('index-test')['status'], expected)

    def handler(self, path, body=b''):
        h = object.__new__(Handler)
        h.path = path
        h.headers = {'Content-Length': str(len(body)), 'Host': '127.0.0.1:8501'}
        h.rfile = io.BytesIO(body)
        h.wfile = io.BytesIO()
        h.send_response = lambda code: setattr(h, 'code', code)
        h.send_header = lambda *args: None
        h.end_headers = lambda: None
        return h

    def test_static_and_missing(self):
        for path in ('/', '/app.js', '/style.css'):
            h = self.handler(path)
            h.do_GET()
            self.assertEqual(h.code, 200)
            self.assertTrue(h.wfile.getvalue())
        h = self.handler('/../backend/config.py')
        h.do_GET()
        self.assertEqual(h.code, 404)

    def test_validation(self):
        for value in ({'question': ''}, {'question': 'test', 'check_date': '2025-02-30'}):
            h = self.handler('/api/ask', json.dumps(value).encode())
            h.do_POST()
            self.assertEqual(h.code, 400)

    def test_cross_origin_rejected(self):
        h = self.handler('/api/ask', b'{}')
        h.headers['Origin'] = 'https://example.com'
        h.do_POST()
        self.assertEqual(h.code, 403)

    def test_queue_and_poll(self):
        h = self.handler('/api/ask', b'{"question":"test"}')
        with patch('frontend.server.threading.Thread'):
            h.do_POST()
        self.assertEqual(h.code, 202)
        job = json.loads(h.wfile.getvalue())['id']
        poll = self.handler('/api/jobs/' + job)
        poll.do_GET()
        self.assertEqual(json.loads(poll.wfile.getvalue())['status'], 'processing')
        jobs.pop(job)

    def test_backend_failure_becomes_error(self):
        with patch('frontend.server.RAGBackend') as backend:
            backend.return_value.ask.side_effect = RuntimeError('Unavailable')
            process('test', {'question': 'test'})
            backend.return_value.shutdown.assert_called_once()
        self.assertEqual(jobs.pop('test')['status'], 'error')
