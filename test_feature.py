from unittest import TestCase
from unittest.mock import Mock,patch
from sequencer import Engine
from feature import signal_ok,Library
from pathlib import Path
import tempfile,json

class FeatureTests(TestCase):
    def setUp(self):
        self.f=Mock()
        self.f.prepare.return_value='Titan'
        self.now=0
        self.e=Engine(Mock(),Mock(),Mock(),{},clock=lambda:self.now,feature=self.f)
        self.steps=[dict(type='feature',id='one')]
    def test_confirm(self):
        self.e.start(self.steps)
        self.e.tick()
        self.assertEqual(self.e.phase,'confirm_feature')
        self.f.launch.assert_not_called()
        self.e.continue_step()
        self.f.launch.assert_called_once()
        self.f.proc.poll.return_value=0
        self.f.clock.return_value=10
        self.f.started=0
        self.e.tick()
        self.assertEqual(self.e.phase,'manual')
        self.f.close.assert_called()
    def test_timeout(self):
        self.e.start(self.steps)
        self.e.tick()
        self.now=46
        self.e.tick()
        self.assertEqual(self.e.phase,'error')
        self.f.close.assert_called()
        self.f.launch.assert_not_called()
    def test_missing(self):
        self.f.inspect.side_effect=ValueError('missing')
        with self.assertRaises(ValueError):self.e.start(self.steps)
        self.assertEqual(self.e.phase,'idle')
    def test_mode(self):
        self.assertFalse(signal_ok(('Titan',1920,2205,24),(1920,2205,24000/1001)))
    def test_sidecar(self):
        with tempfile.TemporaryDirectory() as d:
            lib=Library(dict(library_root=d))
            p=Path(d)/'film'/'a.mkv'
            p.parent.mkdir()
            p.touch()
            doc=dict(schema='chapel-cinema.playback',schemaVersion=1,editionId='one',file=p.name,relativeFile='film/a.mkv',sha256='abc')
            lib.post=Mock(return_value=doc)
            p.with_suffix('.playback.json').write_text(json.dumps(doc))
            self.assertEqual(lib.lookup('one')[1],p)
            doc['sha256']='def'
            with self.assertRaises(ValueError):lib.lookup('one')
