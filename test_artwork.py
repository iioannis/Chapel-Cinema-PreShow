import json,sqlite3,tempfile,unittest
from pathlib import Path
from unittest.mock import patch,Mock
import artwork
from feature import Library

class Posters(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.cfg=dict(studio_directory=tmp.name,library_root=str(self.root/'_CinemaLibrary'))
        self.a=artwork.Artwork(tmp.name)
        self.addCleanup(self.a.pool.shutdown)
        p=patch('artwork.token',return_value='')
        self.t=p.start()
        self.addCleanup(p.stop)
        self.entries=[dict(id='scan-A',kind='Original',movie='m',sig=[456,999],path=str(self.root/'Yogi Bear_t00.mkv')),dict(id='scan-B',kind='Mastered',movie='m')]
        self.rows=[dict(id=x['id'],kind=x['kind'],title='Yogi Bear_t00') for x in self.entries]
        self.data=dict(id=9,title='Yogi Bear',poster='/a.jpg',choices=['/a.jpg','/b.jpg'],fanart='/bg.jpg')
        self.a.image=Mock(return_value=b'jpeg')
    def register(self):
        self.a.register('adult',artwork.studio(self.cfg,self.rows,self.entries))
        return self.a.items['adult','scan-A']
    def test_shared_id(self):
        p=self.root/'dashboard-data'
        p.mkdir()
        c=sqlite3.connect(p/'catalogue.sqlite3')
        c.execute('create table records(k text,v text)')
        c.execute('insert into records values(?,?)',('edition:P',json.dumps(dict(mid='m',tmdb=9))))
        c.commit();c.close()
        self.rows.append(dict(id='P',kind='Published',title='Yogi Bear'))
        self.assertEqual(self.register()['mid'],'9')
        self.assertEqual({r['group'] for r in self.rows},{'tmdb-9'})
    def test_ambiguous(self):
        s=self.register()
        self.assertEqual(s['title'],'Yogi Bear')
        self.a.search=Mock(return_value=[dict(title='Yogi Bear',id=i) for i in [3,9]])
        self.a.build(s)
        self.assertNotIn('id',self.a.read(s['key']))
        self.assertEqual(len(self.a.read(s['key'])['matches']),2)
    def test_rename_manual(self):
        self.register()
        self.a.metadata=Mock(return_value=self.data)
        self.a.action('adult','scan-A',dict(op='match',mid=9),None)
        self.a.action('adult','scan-B',dict(op='choose',index=1),None)
        self.entries[0].update(movie='renamed',path=str(self.root/'Yogi Bear.mkv'))
        self.assertEqual(self.a.read(self.register()['key'])['poster'],'/b.jpg')
    def test_background(self):
        self.t.return_value='configured'
        self.a.search=Mock(return_value=[dict(title='Yogi Bear',id=9)])
        self.a.metadata=Mock(return_value=self.data)
        self.register()
        self.a.pool.shutdown()
        self.a.metadata.assert_called_once_with(9)
        self.assertEqual(self.a.action('adult','scan-B',dict(op='details'),None)['id'],9)
    def test_children(self):
        l=Library(self.cfg)
        l.post=Mock(return_value={'editions':[]})
        with self.assertRaises(ValueError):l.artwork(dict(id='P',audience='kids',op='poster'))
        with self.assertRaises(ValueError):l.artwork(dict(id='scan-A',audience='adult',op='details'))
        self.assertFalse(artwork.valid('/../bad.jpg'))
    def test_details(self):
        self.a.get=Mock(return_value=dict(id=9,title='Yogi Bear',runtime=80,credits={'cast':[{'name':'Actor'}]},release_dates={'results':[dict(iso_3166_1='GB',release_dates=[{'certification':'PG'}])]}))
        d=self.a.metadata(9)
        self.assertEqual((d['cert'],d['cast'],d['runtime']),('PG',['Actor'],80))
    def test_no_token(self):
        self.register()
        self.assertIn('TMDB_READ_TOKEN',self.a.action('adult','scan-A',dict(op='details'),None)['message'])
        self.assertEqual(self.a.action('adult','scan-A',dict(op='poster'),lambda:b'local'),b'local')
