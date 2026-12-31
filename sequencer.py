import re
"""Validated, clock-driven show engine. No GUI or network dependencies."""
import copy
import math
import time

KINDS = {'screen', 'feature', 'video', 'lights', 'wait', 'manual', 'projector', 'trinnov', 'xbox', 'hue_sync'}
ACTIVE = {'checking','feature','confirm_feature', 'next', 'playing', 'paused', 'waiting', 'waiting_paused', 'manual', 'sending', 'error'}


def number(value, low, high, name):
    if isinstance(value, bool):
        raise ValueError(name + ' must be a number')
    try:
        result = float(value)
    except (ValueError, TypeError):
        raise ValueError(name + ' must be a number')
    if not math.isfinite(result) or not low <= result <= high:
        raise ValueError(f'{name} must be between {low} and {high}')
    return result


def validate(steps, resolve, bindings):
    if not isinstance(steps, list) or not 1 <= len(steps) <= 200:
        raise ValueError('Add between 1 and 200 steps.')
    result = copy.deepcopy(steps)
    seen_feature = False
    for step in result:
        if not isinstance(step, dict) or step.get('type') not in KINDS:
            raise ValueError('Unknown step type')
        kind = step['type']
        if kind=='screen':
            if not all(isinstance(step.get(k),str) and len(step[k])<=128 for k in ('device','name')) or not step['device']:
                raise ValueError('Choose a playback screen')
            device,name=step['device'],step['name']
            step.clear();step.update(type=kind,device=device,name=name)
        elif kind == 'feature':
            if seen_feature or not re.fullmatch('[a-zA-Z0-9_-]{1,96}', str(step.get('id',''))) or not isinstance(step.get('id'),str):
                raise ValueError('Choose one Studio edition')
            seen_feature = True
            eid, label = step['id'], str(step.get('label','Feature'))[:240]
            manual=step.get('manualDisplay') is True
            step.clear()
            step.update(type='feature', id=eid, label=label)
            if manual:step['manualDisplay']=True
        elif kind == 'video':
            resolve(step.get('file', ''))
        elif kind == 'lights':
            if step.get('target') not in {'sconces', 'riser', 'both'}:
                raise ValueError('Select a lighting target')
            step['brightness'] = number(step.get('brightness'), 0, 100, 'Brightness')
            step['fade'] = number(step.get('fade'), 0, 300, 'Fade')
            if type(step.get('wait')) is not bool:
                raise ValueError('Wait for fade must be yes or no')
            if step.get('colour') not in {'keep', 'white', 'yellow', 'custom'}:
                raise ValueError('Select a colour mode')
            if step['colour'] == 'white':
                step['kelvin'] = number(step.get('kelvin', 3000), 2000, 6500, 'Kelvin')
            elif step['colour'] == 'custom':
                step['hue'] = number(step.get('hue', 45), 0, 360, 'Hue')
                step['saturation'] = number(step.get('saturation', 100), 0, 100, 'Saturation')
        elif kind == 'hue_sync':
            if step.get('mode') not in {'start', 'stop'}:
                raise ValueError('Select Start sync or Stop sync')
            step['settle'] = number(step.get('settle', 0), 0, 300, 'Settle time')
            if step['mode'] == 'start':
                for key, binding, allowed in [
                    ('sync_mode', 'light_sync_mode', {'keep', 'video', 'music', 'game'}),
                    ('intensity', 'light_sync_intensity', {'keep', 'subtle', 'moderate', 'high', 'intense'})
                ]:
                    step[key] = step.get(key, 'keep')
                    if step[key] not in allowed:
                        raise ValueError('Invalid Hue Sync ' + key)
                    if step[key] != 'keep' and not bindings.get('hue_sync', {}).get(binding):
                        raise ValueError('Configure hue_sync.' + binding + ' or select Keep existing')
        elif kind == 'wait':
            step['seconds'] = number(step.get('seconds'), 0, 86400, 'Wait')
        elif kind == 'manual':
            if not isinstance(step.get('message'), str) or not step['message'].strip():
                raise ValueError('Enter a manual instruction')
        elif kind == 'projector':
            if not isinstance(step.get('profile'), str) or not step['profile'].strip():
                raise ValueError('Enter a projector profile name')
            if step.get('mode') not in {'unchanged', '2D', '3D'}:
                raise ValueError('Select a projector mode')
        else:
            if step.get('choice') not in bindings[kind]:
                raise ValueError('Select a configured ' + kind + ' choice')
            step['settle'] = number(step.get('settle', 0), 0, 300, 'Settle time')
    return result


class Engine:
    def __init__(self, player, resolve, send, bindings, clock=time.monotonic, feature=None):
        self.feature = feature
        self.player, self.resolve, self.send = player, resolve, send
        self.bindings, self.clock = bindings, clock
        self.steps, self.log = [], []
        self.phase, self.message, self.current = 'idle', 'Build a running order.', ''
        self.reel=None
        self.index, self.generation, self.request = -1, 0, 0
        self.due, self.remaining, self.started = 0, 0, 0

    def note(self, text):
        self.message = text
        self.log.append(text)
        self.log = self.log[-100:]

    def snapshot(self):
        return dict(playlist=bool(self.reel),phase=self.phase, message=self.message, current=self.current,
                    position=self.index + 1, count=len(self.steps), log=list(self.log),
                    remaining=max(0, round(self.due-self.clock(), 1)) if self.phase in ('waiting','confirm_feature') else self.remaining,
                    elapsed=self.player.elapsed(), duration=self.player.duration())

    def begin_check(self,run,probe):
        import threading
        from concurrent.futures import Future
        if self.phase in ACTIVE:raise ValueError('Stop the current show first.')
        self.generation+=1
        self.steps,self.index,self.current,self.log=[], -1,'',[]
        self.phase='checking'
        self.note('Checking playback screen, files and feature metadata… Stop cancels.')
        self.check=task=Future()
        def work():
            try:
                run()
                task.set_result(probe)
            except Exception as exc:task.set_exception(exc)
        threading.Thread(target=work,daemon=True).start()

    def start(self, steps, direct=False):
        if self.phase in ACTIVE:
            raise ValueError('Stop the current sequence first.')
        validated = validate(steps, self.resolve, self.bindings)
        self.generation += 1
        self.direct=direct
        if direct and (len(validated)!=1 or validated[0]['type']!='feature'):raise ValueError('Select one movie')
        for step in validated:
            if step['type']=='feature' and not self.feature:raise ValueError('Feature playback unavailable')
        if hasattr(self.player,'preflight'):
            self.player.preflight(validated,self.feature)
        if not any(step['type']=='screen' for step in validated):
            for step in validated:
                if step['type']=='feature':self.feature.inspect(step['id'],manual=step.get('manualDisplay',False))
        self.steps, self.index, self.log = validated, -1, []
        self.phase = 'next'
        self.note('Sequence started. Only listed steps will run.')

    def cleanup(self):
        if self.feature:
            try:
                self.feature.close()
            except Exception as error:
                self.phase='error'
                self.note(str(error))
                raise

    def stop(self):
        self.reel=None
        self.cleanup()
        self.generation += 1
        self.player.stop()
        self.phase, self.due, self.current = 'stopped', 0, ''
        self.note('Stopped. Lighting left unchanged; already sent device commands cannot be recalled.')

    def end_playlist(self):
        if not self.reel or self.phase not in ('playing','paused'):raise ValueError('No active playlist')
        self.advance()

    def advance(self):
        if self.reel:
            self.index=self.reel[1]
            self.reel=None
        self.cleanup()
        self.player.stop()
        self.phase, self.due = 'next', 0

    def pause(self):
        if self.phase=='feature':
            self.feature.proc.pause(not getattr(self.feature.proc,'paused',False))
            self.feature.proc.paused=not getattr(self.feature.proc,'paused',False)
        elif self.phase == 'playing':
            self.player.pause(True)
            self.phase = 'paused'
        elif self.phase == 'paused':
            self.player.pause(False)
            self.started = self.clock()
            self.phase = 'playing'
        elif self.phase == 'waiting':
            self.remaining = max(0, self.due-self.clock())
            self.phase = 'waiting_paused'
        elif self.phase == 'waiting_paused':
            self.due = self.clock() + self.remaining
            self.phase = 'waiting'

    def continue_step(self):
        if self.phase=='confirm_feature':
            try:
                self.feature.launch()
                self.phase='feature'
                self.note('Feature running. Use MPC for pause and resume.')
            except Exception as error:
                self.phase='error'
                self.note(str(error))
                self.cleanup()
            return
        if self.phase == 'manual':
            self.note('Manual step confirmed by operator.')
            self.advance()

    def skip(self):
        if self.phase in ('feature','confirm_feature'):
            raise ValueError('Use Stop to cancel the feature.')
        if self.phase in ('sending','checking'):
            raise ValueError('Wait for the current request to return, or Stop.')
        if self.reel and self.phase in ('playing','paused'):
            if self.index==self.reel[1]:
                self.advance()
            else:
                self.player.next_preview()
                if self.phase=='paused':self.pause()
                self.note('Requested Next File in MPC-BE.')
            return
        if self.phase in ACTIVE:
            self.note('Operator skipped: ' + self.current)
            self.advance()

    def wait(self, seconds):
        self.phase = 'waiting'
        self.due = self.clock() + seconds

    def complete_request(self, generation, request, error):
        if generation != self.generation or request != self.request or self.phase != 'sending':
            return
        if error:
            self.phase = 'error'
            self.note('Request failed: ' + error + '. Check device state, then Skip or Stop; no automatic retry.')
            return
        self.note('Request sent to Home Assistant (physical completion is not confirmed).')
        step = self.steps[self.index]
        delay = step['fade'] if step['type'] == 'lights' and step['wait'] else step.get('settle', 0)
        self.wait(delay)

    def run_step(self):
        step = self.steps[self.index]
        kind = step['type']
        self.current = step.get('file') or step.get('profile') or step.get('choice') or kind.title()
        self.note(f'Step {self.index+1}: {self.current}')
        if kind=='screen':
            self.player.select(step)
            self.note('Playback screen · '+step['name'])
            self.phase='next'
        elif kind == 'feature':
            self.current=step['label']
            confirm=step.get('manualDisplay',False)
            summary=self.feature.prepare(step['id'],manual=confirm)
            self.phase='confirm_feature'
            self.due=self.clock()+45
            doc=self.feature.pending[0]
            if not confirm and (doc.get('nativePlayback') is True or (self.direct and not doc['stereo']['enabled'])):
                self.note(summary)
                self.continue_step()
            else:
                self.note(summary+' · Confirm settings with Continue to play.')
        elif kind == 'video':
            end=self.index
            if hasattr(type(self.player),'play_many') and getattr(self.player,'cfg',{}).get('preview_playlists',True):
                while end+1<len(self.steps) and self.steps[end+1]['type']=='video':end+=1
            if end==self.index:
                self.player.play(str(self.resolve(step['file'])))
            else:
                paths=[str(self.resolve(s['file'])) for s in self.steps[self.index:end+1]]
                self.player.play_many(paths)
                self.reel=(self.index,end)
                self.current=f'Playlist · {len(paths)} previews · steps {self.index+1}–{end+1}'
                self.note(self.current)
            self.started, self.phase = self.clock(), 'playing'
        elif kind == 'wait':
            self.wait(step['seconds'])
        elif kind == 'manual':
            self.phase = 'manual'
            self.note(step['message'])
        elif kind == 'projector':
            self.note('SIMULATION ONLY — projector profile: ' + step['profile'] + '; mode: ' + step['mode'])
            self.phase = 'next'
        else:
            payload = dict(step)
            if kind == 'hue_sync':
                if not self.bindings.get('hue_sync', {}).get('light_sync_switch'):
                    self.phase = 'manual'
                    self.note('Hue Sync not connected: ' + step['mode'] + ' light sync manually, then Continue.')
                    return
                payload = {'type': 'hue_sync', 'mode': step['mode']}
                if step['mode'] == 'start':
                    payload.update(sync_mode=step.get('sync_mode', 'keep'), intensity=step.get('intensity', 'keep'))
            if kind in {'trinnov', 'xbox'}:
                script = self.bindings[kind][step['choice']]
                if not script:
                    self.phase = 'manual'
                    self.note(f'Not connected: {kind} / {step["choice"]}. Perform this manually, then Continue.')
                    return
                payload = {'type': 'script', 'script': script}
            self.phase = 'sending'
            self.request += 1
            self.send(self.generation, self.request, payload)

    def tick(self):
        try:
            if self.phase=='checking':
                if not self.check.done():return
                try:probe=self.check.result()
                except Exception as error:
                    self.phase='preflight_failed'
                    self.note('Show not started. No cues sent. '+str(error))
                    return
                self.steps,self.direct=probe.steps,probe.direct
                self.phase='next'
                self.note('Playback checks passed.')
            elif self.phase == 'next':
                self.index += 1
                if self.index >= len(self.steps):
                    self.index = len(self.steps)-1
                    self.phase, self.current = 'finished', ''
                    self.note('Sequence complete. No automatic lighting cue was sent.')
                else:
                    self.run_step()
            elif self.phase == 'waiting' and self.clock() >= self.due:
                self.advance()
            elif self.phase=='confirm_feature' and self.clock()>=self.due:
                raise ValueError('Feature confirmation expired')
            elif self.phase=='feature':
                code=self.feature.proc.poll()
                if code is not None:
                    self.cleanup()
                    if code or self.feature.clock()-self.feature.started<2:
                        raise ValueError('MPC exited unexpectedly')
                    if self.direct:
                        self.phase='finished'
                        self.note('Playback finished. Check projector 3D mode.')
                        return
                    self.phase='manual'
                    self.note('MPC closed. Disable 3D and confirm before remaining cues.')
            elif self.phase == 'playing':
                status = self.player.status()
                if self.reel and status=='playing':
                    offset=self.player.playlist_position()
                    if offset is not None and 0<=offset<=self.reel[1]-self.reel[0]:
                        self.index=self.reel[0]+offset
                        title=self.steps[self.index]['file']
                        if self.current!=title:
                            self.current=title
                            self.note(f'Preview {offset+1} of {self.reel[1]-self.reel[0]+1} · {title}')
                if status == 'ended':
                    self.advance()
                elif status in {'error', 'stopped'} or (status in {'opening', 'idle'} and self.clock()-self.started > 30):
                    raise RuntimeError('Video failed or stopped unexpectedly')
        except Exception as error:
            try:
                self.cleanup()
            except Exception:
                return
            self.player.stop()
            self.reel=None
            self.phase = 'error'
            self.note(str(error).rstrip('.') + '. Sequence paused; choose Skip or Stop.')
