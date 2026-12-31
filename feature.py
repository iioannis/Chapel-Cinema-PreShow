import artwork
"""Verified handoff to an operator-configured cinema player."""
from fractions import Fraction
import json
from pathlib import Path
import mpc
import time
import urllib.error
import urllib.request
import display_modes as win
import film_index

BASE = Path(__file__).resolve().parent
SETTINGS = BASE/'feature-settings.json'


def settings():
    path = SETTINGS if SETTINGS.exists() else BASE/'feature-settings.example.json'
    return json.loads(path.read_text(encoding='utf-8-sig'))


class Library:
    def __init__(self, cfg):
        self.art=artwork.Artwork()
        self.cfg=cfg
        self.token=''
        self.scan=film_index.Scan(cfg)
        self.entries=[]
        self.until=0

    def unlock(self,pin):
        token=self.post('unlock',pin=pin)['token']
        if not token:raise ValueError('Set a Studio parent PIN first.')
        self.token=token
        self.until=time.monotonic()+3590

    def lock(self):
        self.scan.clear()
        with self.art.lock:self.art.items.clear()
        self.token=''
        self.until=0
        self.entries=[]

    def adult(self):
        if not self.token or time.monotonic()>=self.until:
            self.lock()
            raise ValueError('Run Unlock-Features.cmd on the cinema PC for adult access.')


    def post(self, action, **body):
        endpoint='viewer' if action!='unlock' else 'unlock'
        if endpoint=='viewer':
            body.update(action=action,device='Titan')
            body.setdefault('profile','Ioannis' if self.token else 'Genevieve')
        url=f"http://127.0.0.1:{int(self.cfg.get('studio_port',8766))}/api/{endpoint}"
        req=urllib.request.Request(url,json.dumps(body).encode(),
              {'Content-Type':'application/json','X-Cinema':self.token})
        try:
            with urllib.request.urlopen(req,timeout=4) as response:
                if action=='poster':
                    if response.headers.get_content_type()!='image/jpeg':raise ValueError('No artwork')
                    return response.read(12582913)
                return json.load(response)
        except urllib.error.HTTPError as err:
            try: message=json.load(err).get('error')
            except ValueError: message=None
            raise ValueError(message or 'Studio refused the request') from None
        except OSError:
            raise ValueError('Start Cinema Mastering Studio v1.8.0 on this PC.') from None

    def scanned(self):
        self.adult()
        req=urllib.request.Request(f"http://127.0.0.1:{int(self.cfg.get('studio_port',8766))}/api/movies",
                                    headers={'X-Cinema':self.token})
        try:
            with urllib.request.urlopen(req,timeout=12) as res:
                return list(film_index.candidates(json.load(res)['movies'],self.scan.root))
        except OSError:
            raise ValueError('Cannot read Studio scan. Check Studio and unlock again.') from None

    def list(self,audience='auto',poll=False):
        if self.token and time.monotonic()>=self.until:self.lock()
        if audience=='auto':audience='adult' if self.token else 'kids'
        if audience not in ('adult','kids'):raise ValueError('Choose an audience')
        adult=audience=='adult'
        if adult:self.adult()
        who='Ioannis' if adult else 'Genevieve'
        try:
            rows=[film_index.row(r) for r in self.post('list',profile=who)['editions']]
            if adult:
                if not poll:self.entries=self.scanned()
                rows.extend(self.scan.rows(self.entries))
                self.adult()
        except ValueError:
            if adult:self.lock()
            raise
        self.art.register(audience,artwork.studio(self.cfg,rows,self.entries if adult else []))
        return dict(tmdbReady=bool(artwork.token()),viewer=who,unlocked=bool(self.token),expires=max(0,int(self.until-time.monotonic())),editions=rows)

    def artwork(self,body):
        mode=body['audience']
        eid=body['id']
        if mode=='adult':self.adult()
        elif mode!='kids':raise ValueError('Unknown audience')
        if mode=='kids' and not any(e['id']==eid for e in self.post('list',profile='Genevieve')['editions']):
            raise ValueError('Unavailable')
        data=self.art.action(mode,eid,body,lambda:self.poster(eid,mode))
        if mode=='adult':self.adult()
        return data

    def poster(self,eid,audience):
        if not isinstance(eid,str):raise ValueError('Missing edition')
        adult=audience=='adult'
        if adult:self.adult()
        if eid.startswith('scan-'):
            if not adult:raise ValueError('Unavailable')
            entry=next((x for x in self.entries if x['id']==eid),None)
            if not entry:raise ValueError('Refresh films')
            movie=Path(entry['path'])
            folder=movie.parent.parent if entry['kind']=='Mastered' else movie.parent
            data=b''
            posters=Path(self.cfg.get('poster_directory',r'K:\Posters')).resolve()
            candidates=[folder/'poster.jpg',folder/'folder.jpg',movie.with_suffix('.jpg')]
            for label in (entry['title'],folder.name,movie.stem):
                if label and Path(label).name==label and ':' not in label:candidates.append(posters/(label+'.jpg'))
            for p in candidates:
                if p.is_file() and not p.is_symlink() and (p.resolve().is_relative_to(self.scan.root) or p.resolve().parent==posters) and p.stat().st_size<=12582912:
                    data=p.read_bytes()
                    break
        else:
            data=self.post('poster',id=eid,profile='Ioannis' if adult else 'Genevieve')
        if adult:self.adult()
        if len(data)>12582912 or not data.startswith(b'\xff\xd8'):raise ValueError('No JPEG artwork')
        return data

    def output_file(self,doc):
        identity=[doc['editionId'],doc.get('sha256'),doc.get('file'),doc['video']['signal'],self.cfg.get('player')]
        return self.art.base.parent/'PlayerOutputs'/(artwork.digest(json.dumps(identity))+'.json')

    def remember_sbs(self,eid,value):
        self.adult()
        doc,_=self._lookup(eid)
        if not block_order(doc) or type(value) is not bool:raise ValueError('Select a block stereo edition first.')
        target=self.output_file(doc)
        self.adult()
        if value:
            target.parent.mkdir(exist_ok=True,parents=True)
            self.art.write(target,b'{"output":"sbs"}')
        else:target.unlink(missing_ok=True)

    def lookup(self,eid):
        doc,path=self._lookup(eid)
        if block_order(doc):
            target=self.output_file(doc)
            if target.is_file() and target.read_bytes()==b'{"output":"sbs"}':
                doc=dict(doc,confirmedOutput='sbs',stereo=dict(doc['stereo'],enabled=True))
        return doc,path

    def _lookup(self,eid):
        if not isinstance(eid,str):raise ValueError('Select a movie')
        if self.token and time.monotonic()>=self.until:self.lock()
        if eid.startswith('scan-'):
            entry=next((e for e in self.scanned() if e['id']==eid),None)
            if not entry:raise ValueError('Movie changed or unavailable. Refresh films.')
            result=self.scan.document(entry)
            self.adult()
            return result
        doc=self.post('preshow',id=eid)
        if (doc.get('schema')!='chapel-cinema.playback' or doc.get('schemaVersion')!=1
                or doc.get('editionId')!=eid):
            raise ValueError('Unknown PreShow document or wrong edition')
        root=Path(self.cfg['library_root']).resolve()
        path=root/doc['relativeFile']
        if (path.is_symlink() or path.resolve().parent.parent!=root or path.name!=doc['file']
                or path.suffix.lower()!='.mkv' or not path.is_file()):
            raise ValueError('Check the local _CinemaLibrary path and selected edition.')
        side=path.with_suffix('.playback.json')
        if side.is_symlink() or not side.is_file():
            raise ValueError('In Studio use Family & library → Create missing PreShow files.')
        disk=json.loads(side.read_text(encoding='utf-8-sig'))
        if any(disk.get(k)!=doc.get(k) for k in ('schema','schemaVersion','movieId','editionId','sha256','file','video','stereo','playback')):
            raise ValueError('Playback file differs from the live Studio catalogue.')
        return doc,path


def block_order(doc):
    return {'block_lr':'left eye first','block_rl':'right eye first'}.get(str((doc.get('video') or {}).get('signal','')).lower())

def mode_warning(doc):
    if block_order(doc):
        return f"{doc['file']} · block stereo ({block_order(doc)}). MPC-BE handles decoding. Select Side by Side on the Titan only if two views appear side by side."

    layout=doc['stereo'].get('layout','unknown')
    signal=doc['video'].get('signal') or 'unspecified'
    reason={'mvc':'MVC needs a compatible decoder. For Titan 3D select a verified Half-SBS edition.',
            'sequential':'Sequential frames are not HDMI frame packing. Select a verified Half-SBS edition for Titan 3D.'}.get(layout,'Studio could not identify a supported projector mode.')
    return f"{doc.get('file') or doc.get('title')} · layout {layout} · stereo signal {signal}. {reason}"

def description(doc):
    if doc.get('confirmedOutput')=='sbs':
        return f"{doc['file']} · block stereo ({block_order(doc)}) · MPC-BE Side by Side confirmed by operator · Keep current display · Titan Side by Side · Glasses on"
    if doc.get('nativePlayback'):return mode_warning(doc)+' Using the current Windows display mode.'
    p=doc['playback']
    display=p['display']
    player=p['player']
    mode=p['projector']['mode'] or 'Manual review required'
    if block_order(doc):return mode_warning(doc)
    prompt=[doc['title'],p['preferredProfile'] or 'Unknown layout',
            f"{display['width']} × {display['height']} @ {float(Fraction(display['refreshHz'])):.3f} Hz",
            'Titan '+mode, 'MPC '+player['scaling']+' / '+player['aspectRatio'],
            doc['video']['colour']+' → '+p['projector']['output']]
    if p['requiresGlasses']:prompt.append('Glasses on')
    if p['hue']=='disable':prompt.append('Stop Hue Sync')
    prompt.extend(p.get('review',[]))
    return ' · '.join(prompt)


def signal_ok(actual,target):
    return actual[1:3]==target[:2] and abs(actual[3]-target[2])<0.01


def find_mode(device,target):
    w,h,hz=target
    choices=list(win.available(device).values())
    for rate in dict.fromkeys((int(hz),round(hz))):
        for dm in choices:
            if win.dimensions(dm)==(w,h,rate):
                return dm
    raise ValueError('No matching Windows mode. Create and test it on the cinema PC first.')


class Feature:
    def __init__(self, library, hide, clock=time.monotonic):
        self.library,self.hide,self.clock=library,hide,clock
        self.cfg=library.cfg
        self.proc=self.previous=self.pending=None
        self.started=0

    def inspect(self,eid,manual=False):
        doc,path=self.library.lookup(eid)
        p=doc['playback']
        key=p['preferredProfile']
        if doc.get('confirmedOutput')=='sbs' or not key or not p['projector']['mode']:
            doc=dict(doc,nativePlayback=True)
            device,before=mpc.choose(self.cfg)
            return doc,path,mpc.executable(self.cfg),before[1:],device,before,None
        overrides=self.cfg.get('profiles',{}).get(key,{})
        player=mpc.executable(self.cfg,overrides.get('player'))
        d=p['display']
        w,h=d['width'],d['height']
        if not d['exactRaster'] and overrides.get('size'):
            w,h=overrides['size']
        target=(w,h,float(Fraction(d['refreshHz'])))
        device,before=mpc.choose(self.cfg)
        if not self.cfg.get('switch_display') and not doc['stereo']['enabled'] and not d['exactRaster']:
            target=before[1:]
        dm=None
        if not signal_ok(before,target):
            if not self.cfg.get('switch_display',False):
                raise ValueError(f'Set {w} × {h} @ {target[2]:.3f} Hz first or enable display switching.')
            dm=find_mode(device,target)
            win.switch(device,dm,2)
        return doc,path,player,target,device,before,dm

    def prepare(self,eid,manual=False):
        doc,path,player,target,device,before,dm=self.inspect(eid,manual)
        self.hide()
        if dm is not None:
            self.previous=(device,win.mode(device),before)
            win.switch(device,dm,4)
            time.sleep(1.4)
        active=win.displays().get(device)
        if not active or active[0]!=before[0] or not signal_ok(active,target):
            raise ValueError('Windows active signal differs from requested timing.')
        self.pending=(doc,path,player,target,device,active[0])
        self.deadline=self.clock()+45
        if doc.get('confirmedOutput')=='sbs':
            return f"{active[0]} {active[1]} × {active[2]} @ {active[3]:.3f} Hz · "+description(doc)
        if not doc['playback']['preferredProfile'] or not doc['playback']['projector']['mode']:
            return (mode_warning(doc)+f" Current display · {active[0]} {active[1]} × {active[2]} @ {active[3]:.3f} Hz. "
                    "MPC-BE will play the file as-is. Projector 3D mode is manual.")
        return f"{active[0]} {active[1]} × {active[2]} @ {active[3]:.3f} Hz · {player.name} · "+description(doc)

    def launch(self):
        doc,path,player,target,device,name=self.pending
        current,source=self.library.lookup(doc['editionId'])
        signal=win.displays().get(device)
        if (self.clock()>=self.deadline or not signal or signal[0]!=name or not signal_ok(signal,target)
                or current.get('confirmedOutput')!=doc.get('confirmedOutput') or current['sha256']!=doc['sha256'] or source!=path):
            raise ValueError('Confirmation expired or signal changed. Repeat the check.')
        self.proc=mpc.Session(player,path,device,name)
        self.started=self.clock()
        self.pending=None

    def close(self):
        if self.proc is not None and self.proc.proc.poll() is None:
            self.proc.terminate()
            self.proc.wait(timeout=4)
        self.proc=self.pending=None
        if self.previous:
            device,old,before=self.previous
            win.switch(device,old,4)
            time.sleep(1.4)
            active=win.displays().get(device)
            if not active or active[0]!=before[0] or not signal_ok(active,before[1:]):
                raise ValueError('Check Windows display restoration before continuing.')
            self.previous=None


if __name__ == '__main__':
    import getpass
    config=json.loads((BASE/'config.json').read_text(encoding='utf-8-sig'))
    url=f"http://127.0.0.1:{int(config['port'])}/api/feature-unlock"
    req=urllib.request.Request(url,json.dumps({'pin':getpass.getpass('Studio parent PIN: ')}).encode(),
            {'X-Cinema-Token':config['control_token'],'Content-Type':'application/json'})
    try:
        with urllib.request.urlopen(req,timeout=7):
            print('Studio session unlocked for trusted PreShow controllers. Click Adults.')
    except urllib.error.HTTPError as err:
        print(json.load(err).get('error','Unlock failed'))
