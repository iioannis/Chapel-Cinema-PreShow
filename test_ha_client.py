import copy,threading,unittest
from unittest.mock import Mock,call
from ha_client import Home
from ha_setup import DEFAULT_BINDINGS
from sequencer import Engine

class Integration(unittest.TestCase):
    def setUp(self):
        bindings=copy.deepcopy(DEFAULT_BINDINGS)
        bindings['trinnov']['HDMI 3']='script.hdmi_3'
        bindings['hue_sync'].update(light_sync_switch='switch.sync',light_sync_mode='select.mode',light_sync_intensity='select.level')
        self.h=Home(dict(home_assistant_url='http://localhost',webhook_id='unit'),bindings,'fake')
        self.h.request=Mock(return_value={'state':'on','attributes':{'options':['Video','Subtle']}})
    def send(self,**kwargs):self.h.send(kwargs,lambda:True)
    def test_select_then_switch(self):
        self.send(type='hue_sync',mode='start',sync_mode='video',intensity='subtle')
        calls=[c for c in self.h.request.call_args_list if c.args[0].startswith('services/')]
        self.assertEqual(calls,[call('services/select/select_option',dict(entity_id='select.mode',option='Video')),call('services/select/select_option',dict(entity_id='select.level',option='Subtle')),call('services/switch/turn_on',dict(entity_id='switch.sync'))])
    def test_trinnov(self):
        self.send(type='script',script='script.hdmi_3')
        self.h.request.assert_called_with('services/script/turn_on',dict(entity_id='script.hdmi_3'))
        with self.assertRaises(ValueError):self.send(type='script',script='script.unmapped')
    def test_dimming(self):
        self.send(type='lights',target='riser',brightness=2,fade=1,colour='yellow')
        self.h.request.assert_called_with('services/light/turn_on',dict(entity_id=['light.hue_lightstrip_1'],brightness_pct=2,transition=1,hs_color=[45,100]))
    def test_unavailable(self):
        self.h.request.return_value={'state':'unavailable'}
        with self.assertRaisesRegex(ValueError,'unavailable'):self.send(type='hue_sync',mode='stop')
    def test_webhook(self):
        self.h.token=''
        self.send(type='hue_sync',mode='stop')
        self.h.request.assert_called_once_with('webhook/unit',dict(type='hue_sync',mode='stop'))
        self.assertIn('unverified',self.h.check())
    def test_cancel(self):
        gate=threading.Event()
        e=Engine(Mock(),None,Mock(),self.h.bindings)
        e.begin_check(lambda:gate.wait(2),Mock())
        e.tick();self.assertEqual(e.phase,'checking')
        e.stop();gate.set();e.check.result(2);e.tick()
        self.assertEqual(e.phase,'stopped')
        e.send.assert_not_called()
    def test_cue_after_check(self):
        e=Engine(Mock(),None,Mock(),self.h.bindings)
        p=Mock(steps=[dict(type='trinnov',choice='HDMI 3')],direct=False)
        e.begin_check(lambda:None,p);e.check.result(2);e.tick();e.tick()
        self.assertEqual(e.send.call_args.args[-1],dict(type='script',script='script.hdmi_3'))
