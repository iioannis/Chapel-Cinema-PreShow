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
        self.f.pending=({"stereo":{"enabled":True}},)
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

class ManualDisplay(TestCase):
    def setUp(self):
        from feature import Feature
        self.lib=Mock()
        self.lib.cfg=dict(display='Altitude',switch_display=True)
        self.doc=dict(file='film.mkv',stereo=dict(layout='mvc',enabled=True),video=dict(signal=''),playback=dict(preferredProfile=None,projector=dict(mode=None)))
        self.lib.lookup.return_value=self.doc,Path('film.mkv')
        self.f=Feature(self.lib,Mock())
    def test_native_mvc(self):
        with patch('feature.mpc.executable',return_value='mpc-be64.exe'),patch('feature.win.displays',return_value={'B':('Altitude',3840,2160,60)}),patch('feature.win.switch') as switch:
            doc,path,player,target,screen,signal,mode=self.f.inspect('movie')
            self.assertTrue(doc['nativePlayback'])
            self.assertEqual(target,(3840,2160,60))
            self.assertIsNone(mode)
            switch.assert_not_called()
    def test_failed_checks_never_complete(self):
        self.lib.lookup.side_effect=ValueError("Movie unavailable")
        send=Mock()
        e=Engine(Mock(),Mock(),send,{},feature=self.f)
        e.begin_check(lambda:self.f.inspect('movie'),Mock())
        with self.assertRaises(ValueError):e.check.result(2)
        e.tick();e.skip();e.tick()
        self.assertEqual(e.phase,'preflight_failed')
        self.assertIn('No cues sent',e.message)
        send.assert_not_called()
    def test_opt_in_and_confirm(self):
        screens={'B':('Altitude',3840,2160,60)}
        with patch('feature.mpc.executable',return_value='mpc-be64.exe'),patch('feature.win.displays',return_value=screens),patch('feature.win.switch') as switch,patch('feature.mpc.Session') as launch:
            e=Engine(Mock(spec=[]),Mock(),Mock(),{},feature=self.f)
            e.start([dict(type='feature',id='movie',manualDisplay=True)],direct=True)
            e.tick()
            self.assertEqual(e.phase,'confirm_feature')
            self.assertIn('as-is',e.message)
            switch.assert_not_called()
            launch.assert_not_called()
    def test_permission_still_required(self):
        self.lib.lookup.side_effect=ValueError('Unlock first')
        with self.assertRaisesRegex(ValueError,'Unlock first'):self.f.inspect('movie',manual=True)

class BlockStereo(TestCase):
    def setUp(self):
        import time
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.doc=dict(file='Gnomeo and Juliet 3D.mkv',editionId='scan-one',sha256=None,video=dict(signal='block_lr'),stereo=dict(enabled=True,layout='unknown'),playback=dict(preferredProfile=None,projector=dict(mode=None)))
        self.lib=Library(dict(library_root=self.tmp.name,player='mpc-be64.exe'))
        self.lib.art.base=Path(self.tmp.name)/'Artwork'
        self.lib.token='test'
        self.lib.until=time.monotonic()+300
        self.lib._lookup=Mock(return_value=(self.doc,Path(self.doc['file'])))
    def test_scope_and_reset(self):
        self.lib.remember_sbs('scan-one',True)
        lib=Library(self.lib.cfg)
        lib.art.base=self.lib.art.base
        lib._lookup=self.lib._lookup
        self.assertEqual(lib.lookup('scan-one')[0]['confirmedOutput'],'sbs')
        self.assertNotIn('confirmedOutput',self.doc)
        self.doc['editionId']='scan-two'
        self.assertNotIn('confirmedOutput',lib.lookup('scan-two')[0])
        self.doc['editionId']='scan-one'
        self.lib.remember_sbs('scan-one',False)
        self.assertNotIn('confirmedOutput',lib.lookup('scan-one')[0])
    def test_locked(self):
        self.lib.lock()
        with self.assertRaises(ValueError):self.lib.remember_sbs('scan-one',True)
    def test_block_signal(self):
        from feature import block_order,Feature
        self.doc['video']['signal']='block_rl'
        self.assertEqual(block_order(self.doc),'right eye first')
        f=Feature(self.lib,Mock())
        from feature import mode_warning
        self.assertIn('right eye first',mode_warning(self.doc))
        self.lib.remember_sbs('scan-one',True)
        with patch('feature.mpc.executable',return_value='mpc-be64.exe'),patch('feature.win.displays',return_value={'B':('Altitude',3840,2160,60)}),patch('feature.win.switch') as switch,patch('feature.mpc.Session') as launch:
            e=Engine(Mock(spec=[]),Mock(),Mock(),{},feature=f)
            e.start([dict(type='feature',id='scan-one')],direct=True)
            e.tick()
            self.assertEqual(e.phase,'feature')
            self.assertIn('Titan Side by Side',' '.join(e.log))
            switch.assert_not_called()
            launch.assert_called_once()
    def test_no_setup_needed_for_block_lr(self):
        from feature import Feature
        screens={'B':('Altitude',3840,2160,60)}
        with patch('feature.mpc.executable',return_value='mpc-be64.exe'),patch('feature.win.displays',return_value=screens),patch('feature.win.switch') as switch,patch('feature.mpc.Session') as launch:
            for direct in (True,False):
                send=Mock()
                e=Engine(Mock(spec=['stop']),str,send,{'hue_sync':{'light_sync_switch':'switch.sync'}},feature=Feature(self.lib,Mock()))
                steps=[dict(type='feature',id='scan-one')]
                if not direct:steps.insert(0,dict(type='hue_sync',mode='start',settle=0))
                e.start(steps,direct=direct)
                e.tick()
                if not direct:
                    send.assert_called_once()
                    e.complete_request(*send.call_args.args[:2],None)
                    e.tick();e.tick()
                self.assertEqual(e.phase,'feature',e.message)
                launch.assert_called_once_with('mpc-be64.exe',Path(self.doc['file']),'B','Altitude')
                launch.reset_mock()
                switch.assert_not_called()
