import copy
import tempfile
import unittest
from pathlib import Path
from sequencer import Engine, validate
from ha_setup import DEFAULT_BINDINGS, generate


class Player:
    def __init__(self):
        self.state, self.paths = 'stopped', []
    def play(self, path):
        self.paths.append(path)
        self.state = 'playing'
    def stop(self): self.state = 'stopped'
    def pause(self, paused): self.state = 'paused' if paused else 'playing'
    def status(self): return self.state
    def elapsed(self): return 0
    def duration(self): return 120


class Tests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.player, self.sent = Player(), []
        self.bindings = copy.deepcopy(DEFAULT_BINDINGS)
        self.engine = Engine(self.player, lambda x: x, lambda *x: self.sent.append(x),
                             self.bindings, lambda: self.now)
    def light(self, wait=True):
        return dict(type='lights', target='both', brightness=70, fade=5,
                    wait=wait, colour='white', kelvin=3000)
    def test_actual_end_and_order(self):
        e = self.engine
        e.start([self.light(), {'type': 'video', 'file': 'A.mp4'},
                 {'type': 'video', 'file': 'B.mp4'}, {'type': 'wait', 'seconds': 3}])
        e.tick()
        self.assertEqual(e.phase, 'sending')
        gen, req, payload = self.sent[-1]
        self.assertEqual(payload['brightness'], 70)
        e.complete_request(gen, req, None)
        self.now = 4
        e.tick()
        self.assertEqual(self.player.paths, [])
        self.now = 5
        e.tick(); e.tick()
        self.assertEqual(self.player.paths, ['A.mp4'])
        self.now = 500
        e.tick()
        self.assertEqual(self.player.paths, ['A.mp4'])
        self.player.state = 'ended'
        e.tick(); e.tick()
        self.assertEqual(self.player.paths, ['A.mp4', 'B.mp4'])
        self.player.state = 'ended'
        e.tick(); e.tick()
        self.now = 503
        e.tick(); e.tick()
        self.assertEqual(e.phase, 'finished')
        self.assertEqual(len(self.sent), 1)  # No hidden final lighting cue.
    def test_nonblocking_fade(self):
        e = self.engine
        e.start([self.light(False), {'type': 'video', 'file': 'A'}]); e.tick()
        e.complete_request(*self.sent[0][:2], None)
        e.tick(); e.tick()
        self.assertEqual(self.player.paths, ['A'])
        self.assertEqual(self.now, 0)
    def test_stop_ignores_stale_callback(self):
        e = self.engine
        e.start([self.light()]); e.tick()
        gen, req, _ = self.sent[0]
        e.stop(); e.complete_request(gen, req, None)
        e.tick()
        self.assertEqual(e.phase, 'stopped')
        self.assertEqual(len(self.sent), 1)
        e.start([{'type': 'wait', 'seconds': 10}]); e.tick()
        e.complete_request(gen, req, None)
        self.assertEqual(e.phase, 'waiting')
    def test_failed_request_blocks_next_step(self):
        e = self.engine
        e.start([self.light(), {'type': 'video', 'file': 'A'}]); e.tick()
        e.complete_request(*self.sent[0][:2], 'timeout')
        e.tick()
        self.assertEqual(e.phase, 'error')
        self.assertEqual(self.player.paths, [])
        e.skip(); e.tick()
        self.assertEqual(self.player.paths, ['A'])
    def test_manual_and_simulated_actions(self):
        e = self.engine
        e.start([{'type': 'projector', 'profile': '3D movie', 'mode': '3D'},
                 {'type': 'trinnov', 'choice': 'Xbox', 'settle': 0},
                 {'type': 'xbox', 'choice': 'Open Netflix', 'settle': 0}])
        e.tick(); e.tick()
        self.assertEqual(e.phase, 'manual')
        self.assertEqual(len(self.sent), 0)
        e.tick()
        self.assertEqual(e.index, 1)
        e.continue_step(); e.tick()
        self.assertEqual(e.phase, 'manual')
        self.assertEqual(e.index, 2)
        self.assertTrue(any('SIMULATION' in line for line in e.log))
    def test_connected_script(self):
        self.bindings['trinnov']['Xbox'] = 'script.cinema_xbox'
        e = self.engine
        e.start([{'type': 'trinnov', 'choice': 'Xbox', 'settle': 7}]); e.tick()
        self.assertEqual(self.sent[0][2], {'type': 'script', 'script': 'script.cinema_xbox'})
        e.complete_request(*self.sent[0][:2], None)
        self.now = 6
        e.tick()
        self.assertEqual(e.phase, 'waiting')
        self.now = 7
        e.tick(); e.tick()
        self.assertEqual(e.phase, 'finished')
    def test_paused_wait_preserves_remaining_time(self):
        e = self.engine
        e.start([{'type': 'wait', 'seconds': 10}]); e.tick()
        self.now = 4
        e.pause()
        self.now = 100
        e.tick()
        self.assertEqual(e.phase, 'waiting_paused')
        e.pause()
        self.now = 105
        e.tick()
        self.assertEqual(e.phase, 'waiting')
        self.now = 106
        e.tick(); e.tick()
        self.assertEqual(e.phase, 'finished')
    def test_playback_error_does_not_advance(self):
        e = self.engine
        e.start([{'type': 'video', 'file': 'A'}, self.light()]); e.tick()
        self.player.state = 'error'
        e.tick(); e.tick()
        self.assertEqual(e.phase, 'error')
        self.assertEqual(self.sent, [])
    def test_validation_before_any_side_effect(self):
        e = self.engine
        for value in (-1, 101, float('nan'), float('inf'), True):
            bad = self.light(); bad['brightness'] = value
            with self.assertRaises(ValueError):
                e.start([bad])
        self.assertEqual(self.sent, [])
        e.start([{'type': 'wait', 'seconds': 0}])
        with self.assertRaises(ValueError):
            e.start([self.light()])
    def test_skip_inflight_is_rejected(self):
        e = self.engine
        e.start([self.light()]); e.tick()
        with self.assertRaises(ValueError): e.skip()
    def test_running_order_is_snapshot(self):
        steps = [{'type': 'video', 'file': 'A'}]
        self.engine.start(steps)
        steps[0]['file'] = 'B'
        self.engine.tick()
        self.assertEqual(self.player.paths, ['A'])
    def test_path_traversal_is_rejected(self):
        from preshow import resolve_video
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/'previews').mkdir()
            (root/'outside.mp4').touch()
            (root/'previews'/'inside.mp4').touch()
            self.assertEqual(resolve_video(root/'previews','inside.mp4').name, 'inside.mp4')
            with self.assertRaises(ValueError):
                resolve_video(root/'previews','../outside.mp4')
    def test_hue_sync_manual_without_entity(self):
        e = self.engine
        e.start([{'type': 'hue_sync', 'mode': 'start', 'settle': 2}]); e.tick()
        self.assertEqual(e.phase, 'manual')
        self.assertEqual(self.sent, [])

    def test_hue_sync_start_stop(self):
        self.bindings['hue_sync'] = {'light_sync_switch': 'switch.cinema_light_sync'}
        e = self.engine
        e.start([{'type': 'hue_sync', 'mode': 'start', 'settle': 2},
                 {'type': 'hue_sync', 'mode': 'stop', 'settle': 0}])
        e.tick()
        self.assertEqual(self.sent[-1][2], {'type': 'hue_sync', 'mode': 'start', 'sync_mode': 'keep', 'intensity': 'keep'})
        e.complete_request(*self.sent[-1][:2], None)
        self.now = 2
        e.tick(); e.tick()
        self.assertEqual(self.sent[-1][2], {'type': 'hue_sync', 'mode': 'stop'})
        e.complete_request(*self.sent[-1][:2], None)
        e.tick(); e.tick()
        self.assertEqual(e.phase, 'finished')

    def test_hue_sync_automation_mapping(self):
        import yaml
        from ha_setup import load_bindings
        with tempfile.TemporaryDirectory() as directory:
            self.bindings['hue_sync'] = {'light_sync_switch': 'switch.cinema_light_sync'}
            generate(Path(directory), {'webhook_id': 'test'}, self.bindings)
            doc = yaml.safe_load((Path(directory)/'Home-Assistant-Sequencer.yaml').read_text())
            choices = doc['actions'][0]['choose']
            self.assertEqual(choices[-2]['sequence'][0]['action'], 'switch.turn_on')
            self.assertEqual(choices[-1]['sequence'][0]['action'], 'switch.turn_off')
            self.assertEqual(choices[-1]['sequence'][0]['target']['entity_id'], 'switch.cinema_light_sync')
        with self.assertRaises(ValueError):
            validate([{'type': 'hue_sync', 'mode': 'toggle', 'settle': 0}], lambda x: x, self.bindings)

    def test_hue_mode_intensity_payload_and_validation(self):
        self.bindings['hue_sync'] = {
            'light_sync_switch': 'switch.sync', 'light_sync_mode': 'select.sync_mode',
            'light_sync_intensity': 'select.sync_intensity'}
        step = {'type': 'hue_sync', 'mode': 'start', 'settle': 2,
                'sync_mode': 'video', 'intensity': 'moderate'}
        self.engine.start([step]); self.engine.tick()
        self.assertEqual(self.sent[0][2]['sync_mode'], 'video')
        self.assertEqual(self.sent[0][2]['intensity'], 'moderate')
        for key in ('sync_mode', 'intensity'):
            bad = dict(step); bad[key] = 'invalid'
            with self.assertRaises(ValueError):
                validate([bad], lambda x: x, self.bindings)
        self.bindings['hue_sync']['light_sync_mode'] = ''
        with self.assertRaises(ValueError):
            validate([step], lambda x: x, self.bindings)
        # Stop must ignore prior saved options, even without select bindings.
        validate([dict(step, mode='stop')], lambda x: x, self.bindings)

    def test_hue_select_order_and_option_case(self):
        import yaml
        from jinja2 import Environment
        self.bindings['hue_sync'] = {
            'light_sync_switch': 'switch.sync', 'light_sync_mode': 'select.sync_mode',
            'light_sync_intensity': 'select.sync_intensity'}
        with tempfile.TemporaryDirectory() as directory:
            generate(Path(directory), {'webhook_id': 'test'}, self.bindings)
            doc = yaml.safe_load((Path(directory)/'Home-Assistant-Sequencer.yaml').read_text())
            choices = doc['actions'][0]['choose']
            start = choices[-2]['sequence']
            self.assertEqual(len(start), 3)
            mode = start[0]['choose'][0]['sequence'][0]
            intensity = start[1]['choose'][0]['sequence'][0]
            self.assertEqual(mode['target']['entity_id'], 'select.sync_mode')
            self.assertEqual(intensity['target']['entity_id'], 'select.sync_intensity')
            self.assertEqual(start[-1]['action'], 'switch.turn_on')
            self.assertEqual(len(choices[-1]['sequence']), 1)
            for options, expected in [(['Video', 'Music', 'Game'], 'Video'),
                                      (['video', 'music', 'game'], 'video')]:
                rendered = Environment().from_string(mode['data']['option']).render(
                    trigger={'json': {'sync_mode': 'video'}}, state_attr=lambda *args: options)
                self.assertEqual(rendered, expected)

    def test_automation_generation(self):
        import yaml
        with tempfile.TemporaryDirectory() as directory:
            self.bindings['xbox']['Open Netflix'] = 'script.netflix'
            generate(Path(directory), {'webhook_id': 'test-only'}, self.bindings)
            document = yaml.safe_load((Path(directory)/'Home-Assistant-Sequencer.yaml').read_text())
            self.assertEqual(document['triggers'][0]['webhook_id'], 'test-only')
            self.assertEqual(document['mode'], 'queued')
            self.assertIn('script.netflix', document['actions'][0]['choose'][1]['conditions'])
            self.assertNotIn('delay', (Path(directory)/'Home-Assistant-Sequencer.yaml').read_text())


if __name__ == '__main__':
    unittest.main()
