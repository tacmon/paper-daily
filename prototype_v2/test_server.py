"""Regression checks for browser preconnections and slow local search."""
import http.client
import json
import socket
import subprocess
import threading
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

import server


class WorkbenchConcurrencyTests(unittest.TestCase):
    def setUp(self):
        self.accepted = threading.Event()
        accepted = self.accepted

        class ObservedHandler(server.Handler):
            def handle(self):
                accepted.set()
                return super().handle()

        self.server = server.WorkbenchServer(('127.0.0.1', 0), ObservedHandler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(2)

    def request(self, path, data=None, headers=None):
        connection = http.client.HTTPConnection(*self.server.server_address, timeout=2)
        try:
            connection.request('POST' if data is not None else 'GET', path,
                               json.dumps(data) if data is not None else None,
                               headers or ({'Content-Type': 'application/json'} if data is not None else {}))
            response = connection.getresponse()
            return response.status, response.read()
        finally:
            connection.close()

    def test_idle_browser_connection_does_not_block_health_or_journal(self):
        with socket.create_connection(self.server.server_address, timeout=2):
            self.assertTrue(self.accepted.wait(2))
            status, body = self.request('/health')
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body)['service'], 'paper-daily-workbench')
            self.assertEqual(self.request('/reading-log')[0], 200)

    def test_idle_connection_expires(self):
        self.server.connection_timeout = .1
        with socket.create_connection(self.server.server_address, timeout=2) as idle:
            self.assertEqual(idle.recv(1), b'')

    def test_slow_search_keeps_ui_responsive_without_parallel_search(self):
        started, release = threading.Event(), threading.Event()
        completed = []

        def slow_search(*args, **kwargs):
            started.set()
            if not release.wait(5):
                raise RuntimeError('test did not release search')
            return subprocess.CompletedProcess(args[0], 0, '{"results": []}', '')

        with patch.object(server.subprocess, 'run', side_effect=slow_search) as run:
            worker = threading.Thread(target=lambda: completed.append(
                self.request('/api/search', {'query': 'test', 'mode': 'keyword'})))
            worker.start()
            try:
                self.assertTrue(started.wait(2))
                self.assertEqual(self.request('/health')[0], 200)
                self.assertEqual(self.request('/reading-log')[0], 200)
                self.assertEqual(self.request('/api/search', {'query': 'other'})[0], 503)
                self.assertEqual(run.call_count, 1)
            finally:
                release.set()
                worker.join(3)
            self.assertEqual(completed[0][0], 200)

    def test_interest_api_preserves_words_and_conflicts_on_stale_edits(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(server, 'HERE', Path(folder)/'prototype_v2'):
            words = '<script>untrusted</script> 也许？'
            status, body = self.request('/api/interests/create', {'original':words})
            self.assertEqual(status,200)
            item=json.loads(body)
            self.assertEqual(item['original'],words)
            self.assertIsNone(item['analysis'])
            update={'id':item['id'],'revision':item['revision'],'changes':{'selection':'parked'}}
            self.assertEqual(self.request('/api/interests/update',update)[0],200)
            self.assertEqual(self.request('/api/interests/update',update)[0],409)
            entries=json.loads(self.request('/api/interests')[1])['entries']
            self.assertEqual(entries[0]['selection'],'parked')
            self.assertEqual(entries[0]['original'],words)
            self.assertEqual(self.request('/api/interests/create', {'original':'foreign'},
                {'Origin':'https://example.com','Content-Type':'application/json'})[0],403)

    def test_foreign_origin_remains_rejected(self):
        self.assertEqual(self.request('/health', headers={'Origin': 'https://example.com'})[0], 403)


if __name__ == '__main__':
    unittest.main()
