from unittest import TestCase
from unittest.mock import patch,Mock
from pathlib import Path
import tempfile
from feature import Library
from sequencer import Engine,validate
import mpc

class Routing(TestCase):
    def setUp(self):
        self.screens={'A':('Samsung',3440,1440,60),'B':('TNV Altitude',3840,2160,59.94),'C':('Samsung',2560,1440,60)}
        self.cfg={'display':'Altitude'}
    def test_select(self):
        self.assertEqual(mpc.choose(self.cfg,self.screens)[0],'B')
        with self.assertRaises(ValueError):mpc.choose(dict(display='Samsung'),self.screens)
        with patch.object(mpc.win,'displays',return_value=self.screens):
            mpc.select(self.cfg,'C','Samsung')
            self.assertEqual(mpc.choose(self.cfg)[0],'C')
            self.screens['C']=('Wrong target',1920,1080,60)
            with self.assertRaises(ValueError):mpc.choose(self.cfg)
    def test_route_steps(self):
        player=mpc.Player(self.cfg);f=Mock();f.prepare.return_value='Ready'
        f.pending=({'stereo':{'enabled':True}},)
        engine=Engine(player,str,Mock(),{},feature=f)
        with patch.object(mpc.win,'displays',return_value=self.screens):
            engine.start([dict(type='screen',device='A',name='Samsung'),dict(type='feature',id='one')])
            self.assertEqual(self.cfg['display'],'Altitude')
            engine.tick()
            self.assertEqual(self.cfg['display'],'A')
            engine.tick()
            self.assertEqual(engine.phase,'confirm_feature')
        with self.assertRaises(ValueError):validate([dict(type='screen')],str,{})
    def test_direct(self):
        for stereo in [True,False]:
            f=Mock();f.pending=({'stereo':{'enabled':stereo}},)
            f.prepare.return_value='Mode'
            engine=Engine(Mock(),str,Mock(),{},feature=f)
            engine.start([dict(type='feature',id='one')],direct=True)
            engine.tick()
            self.assertEqual(engine.phase,'confirm_feature' if stereo else 'feature')
            if stereo:f.launch.assert_not_called();engine.continue_step()
            f.launch.assert_called_once()
            f.clock.return_value=60;f.started=1;f.proc.poll.return_value=0
            engine.tick()
            self.assertEqual(engine.phase,'finished')
    def test_mpc(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ['vlc.exe','mpc-hc64.exe','mpc-be64.exe']:
                p=Path(d)/name;p.touch()
                if name.startswith('mpc-be'):self.assertEqual(mpc.executable(dict(player=str(p))),p)
                else:
                    with self.assertRaises(ValueError):mpc.executable(dict(player=str(p)))
    def test_window(self):
        target=(-3840,0,0,2160)
        with patch.object(mpc.subprocess,'Popen') as launch,patch.object(mpc,'window',return_value=(3,target)),patch.object(mpc,'rectangle',return_value=target),patch.object(mpc.win,'displays',return_value=self.screens):
            launch.return_value.poll.return_value=None
            s=mpc.Session('mpc-be64.exe','video.mkv','B','TNV Altitude')
            self.assertIsNone(s.poll());self.assertTrue(s.ready)
            self.assertIn('/fullscreen',launch.call_args.args[0])
            self.screens.pop('B');s.check_at=0
            with self.assertRaises(RuntimeError):s.poll()
    def test_posters(self):
        with tempfile.TemporaryDirectory() as d:
            l=Library(dict(library_root=str(Path(d)/'_CinemaLibrary')))
            l.post=Mock(return_value=b'\xff\xd8jpeg')
            self.assertTrue(l.poster('approved','kids'))
            l.post.assert_called_once_with('poster',id='approved',profile='Genevieve')
            with self.assertRaises(ValueError):l.poster('scan-1','kids')
            with self.assertRaises(ValueError):l.poster('scan-1','adult')
