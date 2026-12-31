"""Read Studio metadata for authorised rows only. Keep artwork outside both repositories."""
import hashlib,json,os,re,sqlite3,threading,time,urllib.request,urllib.parse,urllib.error
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

def token():
    value=os.getenv('TMDB_READ_TOKEN','').strip()
    if not value and os.name=='nt':
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,'Environment') as key:
                value=winreg.QueryValueEx(key,'TMDB_READ_TOKEN')[0].strip()
        except OSError:pass
    return value

def clean(title):
    return re.sub(r'(?i)(?:[ _.-]+(?:t\d{2,3}|3d|4k|1080p|2160p|bluray|sbs|hdr10|sdr))+$','',title.strip()).replace('_',' ').strip()
def norm(t):return ' '.join(re.findall(r'[^\W_]+',t.casefold()))
def digest(s):return hashlib.sha256(s.encode()).hexdigest()
def valid(path):return isinstance(path,str) and re.fullmatch(r'/[A-Za-z0-9_-]+\.jpg',path)
def studio(cfg,rows,entries):
    db=Path(cfg.get('studio_directory',r'C:\Video Editing Utils\CinemaMasteringPipeline'))/'dashboard-data'/'catalogue.sqlite3'
    meta={};links={}
    try:
        if db.is_file():
            with closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True,timeout=.5)) as c:
                def get(key):
                    r=c.execute('SELECT v FROM records WHERE k=?',(key,)).fetchone()
                    return json.loads(r[0]) if r else {}
                for r in rows:
                    if r['kind']=='Published':
                        e=get('edition:'+r['id'])
                        meta[r['id']]=e
                        if e.get('mid'):links[e['mid']]=e
                for e in entries:
                    if e['kind']=='Original':
                        d=get('draft:'+e['movie'])
                        if d.get('_sig')==e['sig']:links[e['movie']]={**links.get(e['movie'],{}),**d}
    except (sqlite3.Error,OSError,ValueError):pass
    scanned={e['id']:e for e in entries}
    for r in rows:
        e=scanned.get(r['id'])
        m=links.get(e['movie'],{}) if e else meta.get(r['id'],{})
        title=clean(m.get('title') or r['title']) or r['title']
        year=str(m.get('year') or r.get('year') or '')
        hit=re.search(r'\s*\(((?:19|20)\d\d)\)$',title)
        if hit:year=year or hit[1];title=title[:hit.start()].strip()
        mid=str(m.get('tmdb') or '')
        key=('tmdb-'+mid if mid.isdigit() else 'source-'+str(m.get('mid') or (e and e['movie']) or m.get('movie') or r['id']))
        r.update(group=key,year=year,plot=r.get('plot') or m.get('plot'),rating=m.get('rating') or r.get('rating'))
        if e:r['title']=title
        if e and e['kind']=='Original':
            alias='file-'+digest(str(e['sig'])+str(Path(e['path']).parent))
        else:alias=''
        yield r,dict(key=key,title=title,year=year,mid=mid if mid.isdigit() else '',alias=alias,
                     poster=m.get('poster'),fanart=m.get('fanart'))

class Artwork:
    def __init__(self,folder=None):
        self.base=Path(folder or Path(os.getenv('LOCALAPPDATA') or Path.home())/'ChapelCinema'/'Artwork')
        self.base.mkdir(parents=True,exist_ok=True)
        self.pool=ThreadPoolExecutor(2)
        self.lock=threading.RLock()
        self.priority=ThreadPoolExecutor(2)
        self.pending={};self.attempt={};self.items={};self.cool=0
    def path(self,key):return self.base/(digest(key)+'.json')
    def read(self,key):
        try:return json.loads(self.path(key).read_text('utf8'))
        except (ValueError,OSError):return {}
    def write(self,path,data):
        with self.lock:
            tmp=path.with_suffix('.tmp')
            tmp.write_bytes(data);tmp.replace(path)
    def save(self,s,d):
        for k in [s['key'],s['alias']]:
            if k:self.write(self.path(k),json.dumps(d).encode())
    def register(self,mode,pairs):
        current={}
        pairs=list(pairs)
        with self.lock:
            self.items={k:v for k,v in self.items.items() if k[0]!=mode}
            for r,s in pairs:
                if s['alias']:current[s['key']]=s['alias']
            for r,s in pairs:
                s['alias']=current.get(s['key'],'')
                d=self.read(s['key'])
                if not d and s['alias'] and not s['mid']:
                    d=self.read(s['alias'])
                    if d:self.save(s,d)
                self.items[mode,r['id']]=s
                r['poster']=True
                if d.get('id'):
                    r['group']='tmdb-'+str(d['id'])
                    r['year']=r.get('year') or d.get('year')
                    if d.get('title'):r['title']=d['title']
                if not d and token():self.schedule(s)
    def schedule(self,s,visible=False):
        key=s['key']
        with self.lock:
            if visible and key in self.pending:
                queued=self.pending[key]
                if not queued.running() and queued.cancel():
                    self.attempt.pop(key,None)
            if key not in self.pending:
                if self.attempt.get(key,0)>time.monotonic():return None
                self.attempt[key]=time.monotonic()+60
                f=(self.priority if visible else self.pool).submit(self.build,s)
                self.pending[key]=f
                def done(_):
                    with self.lock:self.pending.pop(key,None)
                f.add_done_callback(done)
            return self.pending.get(key)
    def get(self,path,**args):
        t=token()
        if not t:raise ValueError('TMDB_READ_TOKEN unavailable. Restart PreShow after saving it in Windows.')
        if time.time()<self.cool:raise ValueError('TMDB temporarily unavailable. Retry in a minute.')
        req=urllib.request.Request('https://api.themoviedb.org/3/'+path+'?'+urllib.parse.urlencode(args),headers={'Authorization':'Bearer '+t})
        try:
            with urllib.request.urlopen(req,timeout=8) as res:return json.loads(res.read(5000000))
        except urllib.error.HTTPError as ex:
            if ex.code in (401,429):self.cool=time.time()+60
            raise ValueError('TMDB request failed (HTTP %s)'%ex.code) from None
        except OSError:raise ValueError('Cannot reach TMDB.') from None
    def search(self,title,year=''):
        hits=self.get('search/movie',query=title,include_adult='false',**({'year':year} if year else {}))
        return [dict(id=h['id'],title=h['title'],year=(h.get('release_date') or '')[:4]) for h in hits['results'] if not h.get('adult')][:15]
    def metadata(self,mid):
        j=self.get('movie/'+str(int(mid)),append_to_response='credits,release_dates,images',include_image_language='en,null')
        if j.get('adult'):raise ValueError('Adult-only result excluded.')
        cert=next((x['certification'] for reg in j.get('release_dates',{}).get('results',[]) if reg['iso_3166_1']=='GB' for x in reg['release_dates'] if x.get('certification')),'')
        choices=list(dict.fromkeys(p for p in [j.get('poster_path')]+[x.get('file_path') for x in j.get('images',{}).get('posters',[])] if valid(p)))[:16]
        return dict(id=j['id'],title=j['title'],year=(j.get('release_date') or '')[:4],plot=j.get('overview'),runtime=j.get('runtime'),cert=cert,
                    cast=[x['name'] for x in j.get('credits',{}).get('cast',[])[:6]],poster=next(iter(choices),None),choices=choices,fanart=j.get('backdrop_path'))
    def image(self,path,size):
        if not valid(path):raise ValueError('No artwork. Open film details to match it.')
        file=self.base/(digest(size+path)+'.jpg')
        if file.is_file():return file.read_bytes()
        with urllib.request.urlopen('https://image.tmdb.org/t/p/'+size+path,timeout=10) as res:data=res.read(12582913)
        if len(data)>12582912 or not data.startswith(b'\xff\xd8'):raise ValueError('Invalid JPEG')
        self.write(file,data)
        return data
    def build(self,s):
        mid=s['mid']
        try:
            if not mid:
                hits=self.search(s['title'],s['year'])
                exact=[h for h in hits if norm(h['title'])==norm(s['title']) and (not s['year'] or h['year']==s['year'])]
                if len(exact)!=1:
                    with self.lock:
                        if not self.read(s['key']).get('manual'):
                            self.save(s,dict(message='Choose a TMDB match',matches=hits))
                    return
                mid=exact[0]['id']
            d=self.metadata(mid)
            for k in ['poster','fanart']:
                if valid(s[k]):d[k]=s[k]
            with self.lock:
                if self.read(s['key']).get('manual'):return
                self.save(s,d)
            if valid(d['poster']):self.image(d['poster'],'w500')
        except (ValueError,OSError,KeyError,TypeError):return
    def action(self,mode,eid,body,local):
        s=self.items.get((mode,eid))
        if not s:raise ValueError('Refresh films')
        op=body.get('op','poster')
        key=s['key']
        d=self.read(key)
        if op=='poster' and not d.get('manual'):
            try:return local()
            except (ValueError,OSError,KeyError,TypeError):pass
        if op in ('poster','details','backdrop'):
            if not d and token():
                f=self.schedule(s,True)
                if f:
                    try:f.result(timeout=3)
                    except TimeoutError:raise ValueError('Artwork loading')
                d=self.read(key)
            if op=='details':
                if not d:return dict(message='TMDB unavailable. Check TMDB_READ_TOKEN and network.' if token() else 'TMDB_READ_TOKEN missing from Windows.')
                return d if mode=='adult' else {k:d[k] for k in ('runtime','cast','cert','plot','year','fanart') if k in d}
            k='poster' if op=='poster' else 'fanart'
            return self.image(d.get(k) or s[k],'w500' if op=='poster' else 'w1280')
        if mode!='adult':raise ValueError('Unlock first')
        if op=='search':
            q=str(body['title']).strip()[:120]
            if not q:raise ValueError('Enter a title')
            return {'matches':self.search(q)}
        if op=='match':
            d=self.metadata(int(body['mid']))
        elif op in ('thumb','choose'):
            i=int(body['index'])
            if not 0<=i<len(d.get('choices',[])):raise ValueError('Unknown poster')
            path=d['choices'][i]
            if op=='thumb':return self.image(path,'w185')
            d['poster']=path
        else:raise ValueError('Unknown artwork command')
        if valid(d.get('poster')):self.image(d['poster'],'w500')
        d['manual']=True
        self.save(s,d)
        return d
