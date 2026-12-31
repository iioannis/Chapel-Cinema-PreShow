"""Home Assistant transport. Never send a service request twice."""
import json,urllib.request,urllib.error,urllib.parse,time

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args):return None

class Home:
    def __init__(self,config,bindings,token=''):
        self.url=config['home_assistant_url'].rstrip('/')
        self.hook=config['webhook_id']
        self.bindings=bindings
        self.token=token.strip()

    def request(self,path,payload=None):
        headers={'Content-Type':'application/json'}
        if self.token:headers['Authorization']='Bearer '+self.token
        req=urllib.request.Request(self.url+'/api/'+path,headers=headers,
            data=None if payload is None else json.dumps(payload).encode())
        try:
            with urllib.request.build_opener(NoRedirect).open(req,timeout=8) as response:
                raw=response.read(8388608)
                if response.headers.get_content_type()=='text/html':
                    raise ValueError('Home Assistant returned HTML. Check home_assistant_url.')
                if self.token:return json.loads(raw)
        except urllib.error.HTTPError as ex:
            raise ValueError('Home Assistant HTTP '+str(ex.code)+' for '+(path if self.token else 'webhook')) from None
        except (OSError,ValueError):
            raise ValueError('No valid response from Home Assistant. Check URL, network and automation.') from None

    def mappings(self):
        for section in ['lights','hue_sync','trinnov','xbox']:
            for key,items in self.bindings.get(section,{}).items():
                for entity in items if isinstance(items,list) else [items]:
                    yield section+' / '+key,entity

    def check(self):
        if self.token:
            states={r['entity_id']:r['state'] for r in self.request('states')}
            lines=['Direct API connected. Current states from Home Assistant:']
        else:
            lines=['Webhook mode. Mappings only, delivery unverified. Replace the automation with the generated Home-Assistant-Sequencer.yaml.']
        for label,e in self.mappings():
            status='unmapped' if not e else e+(' = '+states.get(e,'MISSING') if self.token else '')
            lines.append(label+' → '+status)
        return '\n'.join(lines)

    def send(self,b,current):
        if not self.token:
            if current():self.request('webhook/'+self.hook,b)
            return
        def state(e):
            row=self.request('states/'+e)
            if row.get('state') in ('unknown','unavailable'):raise ValueError(e+' is '+row['state'])
            return row
        def call(service,e,**kw):
            if not current():raise ValueError('Cancelled')
            self.request('services/'+service,dict(entity_id=e,**kw))
        kind=b['type']
        if kind=='script':
            e=b['script']
            if e not in [v for k in ('trinnov','xbox') for v in self.bindings[k].values() if v]:raise ValueError('Unmapped script')
            state(e);call('script/turn_on',e)
        elif kind=='hue_sync':
            h=self.bindings['hue_sync']
            e=h['light_sync_switch']
            state(e)
            start=b['mode']=='start'
            options=[]
            if start:
                for key,bind in [('sync_mode','light_sync_mode'),('intensity','light_sync_intensity')]:
                    want=b.get(key,'keep')
                    if want=='keep':continue
                    entity=h[bind]
                    values=state(entity)['attributes'].get('options',[])
                    option=next((x for x in values if x.casefold()==want.casefold()),None)
                    if not option:raise ValueError(entity+' does not offer '+want)
                    options.append((entity,option))
            for entity,option in options:call('select/select_option',entity,option=option)
            target='on' if start else 'off'
            call('switch/turn_'+target,e)
            for _ in range(10):
                if not current() or state(e)['state']==target:return
                time.sleep(.5)
            raise ValueError(e+' did not report '+target+'. Check active HDMI input and Hue Bridge.')
        elif kind=='lights':
            groups=self.bindings['lights']
            es=groups['sconces']+groups['riser'] if b['target']=='both' else groups[b['target']]
            for entity in es:state(entity)
            kw=dict(transition=b['fade'])
            if not b['brightness']:call('light/turn_off',es,**kw);return
            if b['colour']=='white':kw.update(color_temp_kelvin=int(b['kelvin']))
            elif b['colour']=='yellow':kw.update(hs_color=[45,100])
            elif b['colour']=='custom':kw.update(hs_color=[b['hue'],b['saturation']])
            call('light/turn_on',es,brightness_pct=max(1,round(b['brightness'])),**kw)
        else:raise ValueError('Unknown Home Assistant cue')
