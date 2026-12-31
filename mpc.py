"""One private MPC-BE process per uninterrupted preview playlist or feature. Never move or close other players."""
import ctypes as ct
from ctypes import wintypes as wt
import tempfile,re,json, struct, subprocess, time
from pathlib import Path
import display_modes as win

def executable(cfg, override=None):
    p=Path(override or cfg.get('player',''))
    if p.name.lower() not in ('mpc-be.exe','mpc-be64.exe') or not p.is_absolute() or not p.is_file():
        raise ValueError('Set the installed MPC-BE executable in feature-settings.json (including any profile overrides).')
    return p

def choose(cfg, screens=None):
    screens=win.displays() if screens is None else screens
    key=cfg.get('display','Altitude').strip().casefold()
    expected=cfg.get('screen_name')
    matches=[(k,v) for k,v in screens.items() if key and (k.casefold()==key or key in v[0].casefold())
             and (expected is None or expected==v[0])]
    if len(matches)!=1:raise ValueError('Select a connected extended playback screen. Check Altitude and the HDMI connection.')
    return matches[0]

def select(cfg, device, name):
    v=win.displays().get(device)
    if not v or v[0]!=name:raise ValueError('Display changed. Refresh screens and select again.')
    cfg.update(display=device,screen_name=name)

def rectangle(device):
    mode=win.mode(device)
    x,y=struct.unpack_from('<ii',mode,76)
    w,h,_=win.dimensions(mode)
    return x,y,x+w,y+h

def window(pid):
    api=ct.windll.user32
    candidates=[]
    @ct.WINFUNCTYPE(wt.BOOL,wt.HWND,wt.LPARAM)
    def visit(hwnd,_):
        h=wt.HWND(hwnd)
        owner=wt.DWORD()
        api.GetWindowThreadProcessId(h,ct.byref(owner))
        if owner.value==pid and api.IsWindowVisible(h):
            rect=wt.RECT()
            cls=ct.create_unicode_buffer(256)
            api.GetClassNameW(h,cls,256)
            if cls.value!='#32770' and api.GetWindowRect(h,ct.byref(rect)):
                area=(rect.right-rect.left)*(rect.bottom-rect.top)
                if area>10000:candidates.append((area,hwnd,(rect.left,rect.top,rect.right,rect.bottom)))
        return True
    api.EnumWindows(visit,0)
    if candidates:
        _,handle,rect=max(candidates)
        return wt.HWND(handle),rect
    return None,None

def covers(actual,target):
    return actual is not None and all(abs(a-b)<=3 for a,b in zip(actual,target))

class Session:
    def __init__(self,player,path,device,name):
        self.device,self.name=device,name
        self.proc=subprocess.Popen([str(player),str(path),'/new','/fullscreen','/play','/close'])
        self.check_at=0
        self.ready=False
        self.deadline=time.monotonic()+15

    def poll(self):
        code=self.proc.poll()
        if code is not None:return code if self.ready else 1
        now=time.monotonic()
        if now<self.check_at:return None
        self.check_at=now+(.8 if self.ready else .15)
        signal=win.displays().get(self.device)
        if not signal or signal[0]!=self.name:raise RuntimeError('Playback screen disconnected or changed.')
        h,rect=window(self.proc.pid)
        target=rectangle(self.device)
        if covers(rect,target):
            self.ready=True
            self.deadline=now+4
        elif now>self.deadline:
            raise RuntimeError('Could not verify fullscreen MPC-BE on '+self.name+'. Check the MPC-BE fullscreen monitor setting.')
        elif h:
            x,y,r,b=target
            # SWP_NOZORDER | SWP_NOACTIVATE | SWP_ASYNCWINDOWPOS
            ct.windll.user32.SetWindowPos(h,None,x,y,r-x,b-y,0x4014)
        return None

    def pause(self,paused):
        h,_=window(self.proc.pid)
        if not h or not ct.windll.user32.PostMessageW(h,0x111,888 if paused else 887,0):
            raise RuntimeError('MPC-BE is still opening. Try again.')

    def terminate(self):
        if self.proc.poll() is not None:return
        h,_=window(self.proc.pid)
        if h:
            ct.windll.user32.PostMessageW(h,0x10,0,0)
            try:self.proc.wait(timeout=2)
            except subprocess.TimeoutExpired:self.proc.terminate()
        else:self.proc.terminate()

    def wait(self,timeout):return self.proc.wait(timeout=timeout)

def write_playlist(path,files):
    lines=['MPCPLAYLIST']
    for number,file in enumerate(files,1):
        name=str(file)
        if not Path(name).is_absolute() or any(char in name for char in ('\r','\n','\0')):
            raise ValueError('Unsafe playlist path')
        lines.extend([f'{number},type,0',f'{number},label,Chapel #{number} - {Path(file).name}',f'{number},filename,{name}'])
    path.write_bytes(('\r\n'.join(lines)+'\r\n').encode('utf-8-sig'))

def caption_index(caption,files):
    # The window title varies with MPC-BE settings. Never advance based on a timer.
    hit=re.match(r'^Chapel #(\d+) - ',caption)
    if hit and 1<=int(hit[1])<=len(files):return int(hit[1])-1
    title=caption.casefold().split(' - mpc-be')[0].strip()
    hits=[i for i,f in enumerate(files) if title in (str(f).casefold(),Path(f).name.casefold(),Path(f).stem.casefold())]
    return hits[0] if len(hits)==1 else None

class Player:
    def __init__(self,cfg,blackout=None):
        self.cfg=cfg
        self.blackout=blackout
        self.session=None
        self.temp=None
        self.files=[]
        self.length=0
        self.next_read=0
    def select(self,step):
        select(self.cfg,step['device'],step['name'])
    def preflight(self,steps,feature):
        saved=dict(self.cfg)
        try:
            for step in steps:
                if step['type']=='screen':self.select(step)
                if step['type']=='video':choose(self.cfg);executable(self.cfg)
                if step['type']=='feature' and any(x['type']=='screen' for x in steps):feature.inspect(step['id'],manual=step.get('manualDisplay',False))
        finally:
            self.cfg.update(saved)
            if 'screen_name' not in saved:self.cfg.pop('screen_name',None)
    def play(self,path):
        self.play_many([path])
    def play_many(self,paths):
        self.stop()
        self.files=list(paths)
        if not self.files:raise ValueError('Empty preview list')
        path=self.files[0]
        device,signal=choose(self.cfg)
        player=executable(self.cfg)
        self.length=0
        if len(self.files)==1:
            try:
                file=Path(self.cfg['studio_directory'])/'config.json'
                probe=json.loads(file.read_text(encoding='utf-8-sig'))['tools']['ffprobe']
                if Path(probe).name.lower()=='ffprobe.exe' and Path(probe).is_file():
                    self.length=int(float(subprocess.check_output([probe,'-v','error','-show_entries','format=duration','-of','csv=p=0',path],timeout=3)))
            except (KeyError,ValueError,TypeError,OSError,subprocess.SubprocessError):pass
        if self.blackout:self.blackout(device)
        try:
            if len(self.files)>1:
                self.temp=tempfile.TemporaryDirectory(prefix='Chapel-',ignore_cleanup_errors=True)
                path=Path(self.temp.name)/'Trailers.mpcpl'
                write_playlist(path,self.files)
            self.session=Session(player,path,device,signal[0])
        except Exception:
            self.stop()
            raise
        self.start=time.monotonic()
        self.paused=None
    def stop(self):
        if self.session:
            self.session.terminate()
            self.session.wait(timeout=4)
            self.session=None
        if self.temp:self.temp.cleanup()
        self.temp=None
        self.files=[]
        self.length=0
        self.next_read=0
    def playlist_position(self):
        if not self.session or not self.session.ready or time.monotonic()<self.next_read:return None
        self.next_read=time.monotonic()+.45
        h,_=window(self.session.proc.pid)
        if not h:return None
        title=ct.create_unicode_buffer(2048)
        ct.windll.user32.GetWindowTextW(h,title,len(title))
        return caption_index(title.value,self.files)
    def next_preview(self):
        if not self.session or not self.session.ready:raise ValueError('Wait for MPC-BE to open')
        h,_=window(self.session.proc.pid)
        if not h or not ct.windll.user32.PostMessageW(h,0x111,920,0):
            raise ValueError('MPC-BE could not receive Next File')
    def pause(self,paused):
        self.session.pause(paused)
        if paused:self.paused=time.monotonic()
        elif self.paused:self.start+=time.monotonic()-self.paused;self.paused=None
    def status(self):
        code=self.session.poll()
        if code is None:return 'playing' if self.session.ready else 'opening'
        return 'ended' if code==0 else 'error'
    def elapsed(self):return int((self.paused or time.monotonic())-self.start) if self.session else 0
    def duration(self):return self.length if self.session else 0
