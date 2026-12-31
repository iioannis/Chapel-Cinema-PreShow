"""Read Studio's scan without making a second library copy."""
from pathlib import Path
import hashlib, json, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor

def range_name(t):
    colour=t.get('colour')
    if colour=='DV':return 'Dolby Vision'
    if colour=='HDR PQ':
        if t.get('primaries')=='bt2020' and any(x in (t.get('pixelFormat') or '') for x in ('10','p010')):
            return 'HDR10'
        return 'HDR (PQ)'
    return colour if colour in ('SDR','HLG','HDR','HDR10','Dolby Vision') else 'Unknown'

def row(e,kind='Published',status=''):
    t=e.get('technical') or {}
    layout=t.get('layout') or 'Unknown'
    w,h=t.get('width') or 0,t.get('height') or 0
    key=layout.lower().replace('-',' ')
    if key=="full sbs":w//=2
    if key=='full tb':h//=2
    if key.startswith('raster'):h=1080 if w==1920 else 2160
    size=('8K' if w>=7680 or h>=4320 else '4K' if w>=3840 or h>=2160 else
          '1080p' if w>=1920 or h>=1080 else '720p' if w>=1280 or h>=720 else 'SD' if w and h else 'Unknown')
    dim='2D' if key in ('mono','flat','2d') else 'Unknown' if key in ('unknown','3d (filename)') else '3D'
    tracks=[dict(format=a.get('format') or a.get('codec',''),channels=a.get('layout',''),language=a.get('language','und')) for a in t.get('audio',[])]
    return dict(id=e['id'],title=e['title'],year=e.get('year'),plot=e.get('plot'),rating=e.get('rating'),poster=e.get('poster',kind!='Published'),cut=e.get('cut'),edition=e.get('edition'),kind=kind,
        layout=layout,dimension=dim,colour=range_name(t),size=size,width=t.get('width'),height=t.get('height'),
        audio=tracks,file=e['file'],preferred=e.get('preferred'),status=status)

def source_tech(m):
    transfer=m.get('colour_transfer')
    colour='DV' if m.get('dolby_vision_detected') else {'smpte2084':'HDR PQ','arib-std-b67':'HLG','bt709':'SDR','smpte170m':'SDR'}.get(transfer,'HDR' if m.get('hdr_detected') else 'Unknown')
    return dict(width=m.get('width'),height=m.get('height'),layout=m.get('stereo') or ('2D' if m.get('width') else 'Unknown'),
                colour=colour,primaries=m.get('colour_primaries'),pixelFormat=m.get('pix_fmt'),audio=m.get('audio',[]))

def candidates(movies,root):
    for m in movies:
        for output in [None,*m.get('outputs',[])]:
            if output is not None and (not output.get('verified') or any(output.get(k) for k in ('sample','is_stereo_eye','video_only'))):continue
            item=output or m
            p=Path(item['path'])
            try:
                if p.is_symlink() or not p.is_file() or not p.resolve().is_relative_to(root):continue
                if output and p.parent.name.lower()!='_cinemaoutput':continue
                stat=p.stat()
            except OSError:continue
            kind='Mastered' if output else 'Original'
            sig=[stat.st_size,stat.st_mtime_ns]
            key=hashlib.sha256(json.dumps([kind,str(p.resolve()),sig,item.get('stereo'),item.get('swap')]).encode()).hexdigest()
            yield dict(id='scan-'+key,movie=m['id'],title=m['title'],kind=kind,file=p.name,path=str(p),sig=sig,
                       technical={} if output else source_tech(m.get('meta') or {}),
                       extra={k:item[k] for k in ('swap','hdrOrigin') if item.get(k) is not None} | ({'layout':item['stereo']} if item.get('stereo') else {}))

class Scan:
    def __init__(self,cfg):
        self.studio=Path(cfg.get('studio_directory',r'C:\Video Editing Utils\CinemaMasteringPipeline'))
        self.root=Path(cfg['library_root']).resolve().parent
        self.pool=ThreadPoolExecutor(max_workers=2)
        self.jobs={}
        self.lock=threading.Lock()

    def probe(self,e):
        if not (self.studio/'catalogue.py').is_file():raise ValueError('Check studio_directory in feature-settings.json')
        result=subprocess.run([sys.executable,'-I',str(Path(__file__).resolve()),str(self.studio.resolve())],
             input=json.dumps(e),text=True,encoding='utf8',capture_output=True,timeout=100,
             creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if result.returncode:raise ValueError('Studio inspection failed for '+e['file']+'. Check the file and Studio tools.')
        return json.loads(result.stdout)

    def request(self,e):
        with self.lock:
            if e['id'] not in self.jobs:self.jobs[e['id']]=self.pool.submit(self.probe,e)
            return self.jobs[e['id']]

    def clear(self):
        with self.lock:
            for job in self.jobs.values():job.cancel()
            self.jobs.clear()

    def rows(self,entries):
        for e in entries:
            status=''
            if not e['technical'].get('width'):
                future=self.request(e)
                if future.done():
                    try:e=dict(e,technical=future.result()['technical'])
                    except Exception:status='Inspection failed'
                else:status='Inspecting'
            yield row(e,e['kind'],status)

    def document(self,e):
        future=self.jobs.get(e['id'])
        try:
            if future and future.done():doc=future.result()['doc']
            else:doc=self.probe(e)['doc']
        except subprocess.TimeoutExpired:
            raise ValueError('Inspection timed out. Check Studio tools.') from None
        doc['sha256']=None
        doc['scanIdentity']=e['id']
        return doc,Path(e['path'])

if __name__=='__main__':
    # Isolate Studio's preshow.py from the controller with the same module name.
    import contextlib
    sys.path.insert(0,sys.argv[1])
    e=json.load(sys.stdin)
    with contextlib.redirect_stdout(sys.stderr):
        import catalogue as cat, cinema as cm, preshow
        path=Path(e['path'])
        cfg=cm.config(Path(sys.argv[1])/'config.json')
        t=cat.describe(cfg,path,e['extra'])
        if list(cat.signature(path))!=e['sig']:raise ValueError('Changed file')
        hint=e['technical'].get('layout')
        if hint and hint not in ('2D','Unknown') and t['layout'] in ('2D','mono'):t['layout']=hint
        doc=preshow.document(dict(e,technical=t,sha256=None))
    print(json.dumps(dict(technical=t,doc=doc)))
