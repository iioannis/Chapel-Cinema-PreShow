from pathlib import Path
from unittest import TestCase
from unittest.mock import patch,Mock
from tempfile import TemporaryDirectory
import mpc
from sequencer import Engine

def video(name):return dict(type='video',file=name)

class Playlists(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.exe=self.root/'mpc-be64.exe'
        self.exe.touch()
        self.bg=Mock()
        self.player=mpc.Player(dict(display='Altitude',player=str(self.exe)),self.bg)
        self.engine=Engine(self.player,lambda f:self.root/f,Mock(),{})
        self.addCleanup(self.player.stop)
        for obj,name,val in [(mpc.win,'displays',{'B':('Altitude',3840,2160,60)}),(mpc.subprocess,'Popen',None)]:
            p=patch.object(obj,name,return_value=val)
            mock=p.start()
            self.addCleanup(p.stop)
        self.launch=mock
        self.proc=Mock()
        self.proc.poll.return_value=0
        self.launch.return_value=self.proc
        self.steps=[video('Ελλάδα, 1.mp4'),video('Second.mkv'),video('Second.mkv')]
    def start(self,tail=()):
        self.engine.start(self.steps+list(tail))
        self.engine.tick()
        self.assertEqual(self.engine.phase,'playing',self.engine.message)
        return Path(self.launch.call_args.args[0][1])
    def test_native_playlist(self):
        file=self.start()
        self.assertEqual(file.suffix,'.mpcpl')
        self.assertEqual(self.launch.call_count,1)
        self.bg.assert_called_once_with('B')
        self.assertEqual(file.read_text('utf-8-sig').splitlines()[0],'MPCPLAYLIST')
        self.assertEqual([x.split(',',2)[2] for x in file.read_text('utf-8-sig').splitlines() if ',filename,' in x],[str(self.root/x['file']) for x in self.steps])
        self.player.session.ready=True
        self.engine.tick();self.engine.tick()
        self.assertEqual(self.engine.phase,'finished')
        self.assertFalse(file.exists())
        self.launch.assert_called_once()
    def test_boundary(self):
        file=self.start([dict(type='wait',seconds=3),video('D.mp4'),video('E.mp4')])
        self.assertNotIn('D.mp4',file.read_text('utf-8-sig'))
        self.player.session.ready=True
        self.engine.tick();self.engine.tick()
        self.assertEqual(self.engine.phase,'waiting')
        self.engine.skip();self.engine.tick()
        self.assertEqual(self.launch.call_count,2)
        second=Path(self.launch.call_args.args[0][1])
        self.assertIn('D.mp4',second.read_text('utf-8-sig'))
        self.engine.stop()
        self.assertFalse(second.exists())
    def test_end_playlist(self):
        file=self.start([dict(type='manual',message='Glasses')])
        self.engine.end_playlist();self.engine.tick()
        self.assertEqual(self.engine.phase,'manual')
        self.assertFalse(file.exists())
    def test_skip(self):
        self.start()
        with patch.object(self.player,'next_preview') as nxt,patch.object(self.player,'status',return_value='playing'),patch.object(self.player,'playlist_position',return_value=2):
            self.engine.skip();nxt.assert_called_once()
            self.engine.tick()
            self.assertEqual(self.engine.index,2)
            self.engine.skip();self.engine.tick()
            self.assertEqual(self.engine.phase,'finished')
    def test_launch_failure(self):
        self.launch.side_effect=OSError('unavailable')
        self.engine.start(self.steps);self.engine.tick()
        self.assertEqual(self.engine.phase,'error')
        self.assertIsNone(self.player.temp)
        self.assertIsNone(self.engine.reel)
    def test_opt_out(self):
        self.player.cfg['preview_playlists']=False
        self.assertEqual(self.start(),self.root/self.steps[0]['file'])
    def test_titles(self):
        files=['a.mp4','B.mkv','B.mkv']
        self.assertEqual(mpc.caption_index('Chapel #3 - B.mkv',files),2)
        self.assertEqual(mpc.caption_index('a.mp4 - MPC-BE x64',files),0)
        self.assertIsNone(mpc.caption_index('B.mkv',files))
        self.assertIsNone(mpc.caption_index('MPC-BE',files))
    def test_invalid_path(self):
        with self.assertRaises(ValueError):mpc.write_playlist(self.root/'x',[self.root/'bad\nname'])
