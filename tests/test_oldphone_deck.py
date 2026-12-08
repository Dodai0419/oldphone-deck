import json, os, sys, tempfile, threading, time, unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import oldphone_deck as od


class Server(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp())
        cls.marker = cls.dir / 'ran.txt'
        proj = cls.dir / 'projects' / 'C--code-my-app'
        proj.mkdir(parents=True)
        (proj / 'live.jsonl').write_text('{}')
        old = proj / 'old.jsonl'
        old.write_text('{}')
        os.utime(old, (time.time() - 5 * 3600,) * 2)
        cfg = {'token': 'tok-123', 'buttons': [
            {'id': 'w', 'label': '<b>Write</b>', 'run': [sys.executable, '-c', f'open({str(cls.marker)!r}, "w").write("x")']},
            {'id': 'bad', 'label': 'Bad', 'nothing': 1}]}
        cls.srv = od.make_server(cfg, '127.0.0.1', 0, [('Claude Code', cls.dir / 'projects', '*/*.jsonl')])
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = f'http://127.0.0.1:{cls.srv.server_address[1]}'

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def get(self, path):
        with urlopen(self.base + path) as r:
            return r.status, r.read()

    def test_every_route_needs_the_token(self):
        for path in ('/', '/api/stats', '/api/buttons', '/api/press?id=w', '/api/stats?t=tok-12', '/api/stats?t=tok-1234'):
            with self.assertRaises(HTTPError) as e:
                self.get(path)
            self.assertEqual(e.exception.code, 403, path)
        self.assertFalse(self.marker.exists())

    def test_page_and_buttons(self):
        code, page = self.get('/?t=tok-123')
        self.assertEqual(code, 200)
        self.assertIn(b'/api/stats', page)
        self.assertIn(b'textContent', page)  # labels are set as text, never as HTML
        self.assertNotIn(b'innerHTML', page)
        _, body = self.get('/api/buttons?t=tok-123')
        self.assertEqual(json.loads(body), [{'id': 'w', 'label': '<b>Write</b>'}, {'id': 'bad', 'label': 'Bad'}])

    def test_stats_shape(self):
        time.sleep(0.2)
        s = json.loads(self.get('/api/stats?t=tok-123')[1])
        for k in ('cpu', 'ram', 'disk'):
            if s[k] is not None:
                self.assertTrue(0 <= s[k] <= 100, (k, s[k]))
        self.assertEqual(s['sessions'], [{'agent': 'Claude Code', 'project': 'C--code-my-app'.lstrip('-'), 'idle_min': 0}])

    def test_press_runs_only_configured_buttons(self):
        self.assertEqual(json.loads(self.get('/api/press?id=w&t=tok-123')[1]), {'ok': True})
        for _ in range(50):
            if self.marker.exists():
                break
            time.sleep(0.1)
        self.assertTrue(self.marker.exists())
        self.assertEqual(json.loads(self.get('/api/press?id=bad&t=tok-123')[1]), {'ok': False})
        with self.assertRaises(HTTPError) as e:
            self.get('/api/press?id=rm%20-rf&t=tok-123')
        self.assertEqual(e.exception.code, 404)


class Config(unittest.TestCase):
    def test_first_run_writes_a_token_and_default_buttons(self):
        p = Path(tempfile.mkdtemp()) / 'deck.json'
        cfg = od.load_config(p)
        self.assertGreaterEqual(len(cfg['token']), 12)
        self.assertEqual(od.load_config(p)['token'], cfg['token'])
        self.assertIn('play', [b['id'] for b in cfg['buttons']])

    def test_duplicate_ids_refused(self):
        p = Path(tempfile.mkdtemp()) / 'deck.json'
        p.write_text(json.dumps({'token': 'x', 'buttons': [{'id': 'a', 'label': 'A'}, {'id': 'a', 'label': 'B'}]}))
        with self.assertRaises(SystemExit):
            od.load_config(p)

    def test_cpu_is_a_percentage_after_two_samples(self):
        st = od.Stats()
        time.sleep(0.3)
        v = st.cpu()
        if v is not None:
            self.assertTrue(0 <= v <= 100)


if __name__ == '__main__':
    unittest.main()
