import tempfile,unittest
from pathlib import Path
from unittest.mock import Mock
from feature import Library
from film_index import candidates,row,range_name,source_tech

class FilmIndexTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.original=self.root/'Cinema.mkv'
        self.original.touch()
        self.folder=self.root/'_CinemaOutput'
        self.folder.mkdir()
        self.out=self.folder/'master.mkv'
        self.out.touch()
        self.movie=dict(id='film',path=str(self.original),title='Cinema',meta={'width':1920},outputs=[
            dict(path=str(self.out),verified=True,stereo='Raster-4K')])
    def test_scoped(self):
        for flag in ['sample','video_only','is_stereo_eye']:
            self.movie['outputs'].append(dict(path=str(self.out),verified=True,**{flag:True}))
        self.movie['outputs'].append(dict(path=str(self.out),verified=False))
        items=list(candidates([self.movie],self.root))
        self.assertEqual([x['kind'] for x in items],['Original','Mastered'])
        self.out.write_bytes(b'changed')
        self.assertNotEqual(list(candidates([self.movie],self.root))[1]['id'],items[1]['id'])
        self.out.unlink()
        self.assertEqual(len(list(candidates([self.movie],self.root))),1)
    def test_access(self):
        lib=Library({'library_root':str(self.root/'_CinemaLibrary')})
        lib.post=Mock(return_value={'editions':[]})
        self.assertEqual(lib.list()['viewer'],'Genevieve')
        with self.assertRaises(ValueError):lib.list('adult')
        with self.assertRaises(ValueError):lib.lookup('scan-any')
        lib.post.return_value={'token':'test'}
        lib.unlock('test')
        lib.post.return_value={'editions':[]}
        lib.scanned=Mock(return_value=list(candidates([dict(self.movie,outputs=[])],self.root)))
        self.assertEqual(lib.list()['editions'][0]['kind'],'Original')
        self.assertFalse(lib.list('kids')['editions'])
        lib.lock()
        with self.assertRaises(ValueError):lib.list('adult')
    def test_colour(self):
        self.assertEqual(range_name(source_tech({'dolby_vision_detected':True})),'Dolby Vision')
        self.assertEqual(range_name({'colour':'HDR PQ'}),'HDR (PQ)')
        self.assertEqual(range_name(dict(colour='HDR PQ',primaries='bt2020',pixelFormat='yuv420p10le')),'HDR10')
        self.assertEqual(range_name({}),'Unknown')
    def test_stereo(self):
        for w,h,name,expected in [(3840,4410,'Raster-4K','4K'),(1920,2205,'Raster-1080p','1080p'),(7680,2160,'Full SBS','4K'),(3840,4320,'Full-TB','4K')]:
            result=row(dict(title='Test',file='a',id='a',technical=dict(width=w,height=h,layout=name)))
            self.assertEqual(result['size'],expected)
            self.assertEqual(result['dimension'],'3D')
