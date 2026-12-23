"""Generate a replacement automation using the installed webhook and device mappings."""
import json
import re
from pathlib import Path

DEFAULT_BINDINGS = {
    'lights': {
        'sconces': ['light.hue_color_lamp_' + str(i) for i in [6, 7, 9, 8, 11, 10, 12]],
        'riser': ['light.hue_lightstrip_1']
    },
    'hue_sync': {'light_sync_switch': '', 'light_sync_mode': '', 'light_sync_intensity': ''},
    'trinnov': {'Cinema PC': '', 'Xbox': ''},
    'xbox': {'Power on': '', 'Open Netflix': '', 'Open Blu-ray player': ''}
}


def load_bindings(base):
    path = base / 'action-bindings.json'
    if not path.exists():
        path.write_text(json.dumps(DEFAULT_BINDINGS, indent=2), encoding='utf-8')
    bindings = json.loads(path.read_text(encoding='utf-8'))
    if 'hue_sync' not in bindings:
        bindings['hue_sync'] = {'light_sync_switch': ''}
        path.write_text(json.dumps(bindings, indent=2), encoding='utf-8')
    sync_entity = bindings['hue_sync'].get('light_sync_switch', '')
    if not isinstance(sync_entity, str) or (sync_entity and not re.fullmatch(r'switch\.[a-z0-9_]+', sync_entity)):
        raise ValueError('Hue Sync requires a switch.entity_id or an empty string')
    for key in ('light_sync_mode', 'light_sync_intensity'):
        entity = bindings['hue_sync'].get(key, '')
        if not isinstance(entity, str) or (entity and not re.fullmatch(r'select\.[a-z0-9_]+', entity)):
            raise ValueError('Hue Sync ' + key + ' must be a select.entity_id or empty')
    for group in ('sconces', 'riser'):
        if not isinstance(bindings['lights'][group], list) or not bindings['lights'][group]:
            raise ValueError('Lighting groups must be nonempty lists')
        for entity in bindings['lights'][group]:
            if not re.fullmatch(r'light\.[a-z0-9_]+', entity):
                raise ValueError('Invalid light entity')
    for kind in ('trinnov', 'xbox'):
        if not isinstance(bindings[kind], dict) or not bindings[kind]:
            raise ValueError(kind + ' must contain named choices')
        for name, script in bindings[kind].items():
            if not name or not isinstance(script, str) or (script and not re.fullmatch(r'script\.[a-z0-9_]+', script)):
                raise ValueError('Use a script.entity_id or an empty string for manual operation')
    return bindings


def generate(base, config, bindings):
    groups = dict(bindings['lights'])
    groups['both'] = groups['sconces'] + groups['riser']
    scripts = sorted(set(s for k in ('trinnov', 'xbox') for s in bindings[k].values() if s))
    # JSON is a YAML subset and is accepted by Home Assistant's YAML editor.
    # Generate ordinary YAML using a small serializer with JSON-quoted scalars.
    common = {'brightness_pct': '{{ trigger.json.brightness | float }}',
              'transition': '{{ trigger.json.fade | float }}'}
    light_on = {'choose': [
        {'conditions': "{{ trigger.json.colour == 'white' }}", 'sequence': [
            {'action': 'light.turn_on', 'target': {'entity_id': '{{ light_targets }}'},
             'data': dict(common, color_temp_kelvin='{{ trigger.json.kelvin | int }}')}]},
        {'conditions': "{{ trigger.json.colour in ['yellow', 'custom'] }}", 'sequence': [
            {'action': 'light.turn_on', 'target': {'entity_id': '{{ light_targets }}'},
             'data': dict(common, hs_color="{{ [45, 100] if trigger.json.colour == 'yellow' else [trigger.json.hue | float, trigger.json.saturation | float] }}")}]}],
        'default': [{'action': 'light.turn_on', 'target': {'entity_id': '{{ light_targets }}'}, 'data': common}]}
    light_action = {'choose': [{'conditions': '{{ trigger.json.brightness | float == 0 }}',
         'sequence': [{'action': 'light.turn_off', 'target': {'entity_id': '{{ light_targets }}'},
                       'data': {'transition': '{{ trigger.json.fade | float }}'}}]}], 'default': [light_on]}
    automation = {
        'alias': 'Cinema - Configurable sequence actions',
        'description': 'Replacement for the original pre-show lighting webhook. Only explicit sequence steps run.',
        'triggers': [{'trigger': 'webhook', 'webhook_id': config['webhook_id'],
                      'allowed_methods': ['POST'], 'local_only': True}],
        'conditions': [],
        'actions': [{'choose': [
            {'conditions': "{{ trigger.json.get('type') == 'lights' and trigger.json.get('target') in " + repr(list(groups)) + " and 0 <= (trigger.json.get('brightness', -1) | float(-1)) <= 100 and 0 <= (trigger.json.get('fade', -1) | float(-1)) <= 300 }}",
             'sequence': [{'variables': {'light_groups': groups}},
                          {'variables': {'light_targets': '{{ light_groups[trigger.json.target] }}'}}, light_action]},
            {'conditions': "{{ trigger.json.get('type') == 'script' and trigger.json.get('script') in " + repr(scripts) + " }}",
             'sequence': [{'action': 'script.turn_on', 'target': {'entity_id': '{{ trigger.json.script }}'}}]}
        ]}], 'mode': 'queued', 'max': 100
    }
    sync_entity = bindings.get('hue_sync', {}).get('light_sync_switch')
    if sync_entity:
        for mode, service in [('start', 'switch.turn_on'), ('stop', 'switch.turn_off')]:
            sequence = []
            if mode == 'start':
                # Mode first: intensity is applied to the selected mode.
                for key, binding, allowed in [
                    ('sync_mode', 'light_sync_mode', ['video', 'music', 'game']),
                    ('intensity', 'light_sync_intensity', ['subtle', 'moderate', 'high', 'intense'])
                ]:
                    entity = bindings['hue_sync'].get(binding)
                    if entity:
                        option = (
                            "{% set wanted = trigger.json.get('" + key + "', 'keep') | lower %}"
                            "{% set ns = namespace(value=wanted) %}"
                            "{% for item in state_attr('" + entity + "', 'options') or [] %}"
                            "{% if item | lower == wanted %}{% set ns.value = item %}{% endif %}"
                            "{% endfor %}{{ ns.value }}"
                        )
                        sequence.append({'choose': [{
                            'conditions': "{{ trigger.json.get('" + key + "', 'keep') in " + repr(allowed) + " }}",
                            'sequence': [{'action': 'select.select_option',
                                          'target': {'entity_id': entity}, 'data': {'option': option}}]
                        }]})
            sequence.append({'action': service, 'target': {'entity_id': sync_entity}})
            automation['actions'][0]['choose'].append({
                'conditions': "{{ trigger.json.get('type') == 'hue_sync' and trigger.json.get('mode') == '" + mode + "' }}",
                'sequence': sequence
            })
    (base / 'Home-Assistant-Sequencer.yaml').write_text(yaml(automation), encoding='utf-8')


def yaml(value, indent=0):
    space = ' ' * indent
    if isinstance(value, dict):
        out = ''
        for key, item in value.items():
            if isinstance(item, (list, dict)) and item:
                out += space + key + ':\n' + yaml(item, indent+2)
            else:
                out += space + key + ': ' + json.dumps(item) + '\n'
        return out
    if isinstance(value, list):
        out = ''
        for item in value:
            if isinstance(item, (list, dict)) and item:
                nested = yaml(item, indent+2)
                out += space + '- ' + nested[indent+2:]
            else:
                out += space + '- ' + json.dumps(item) + '\n'
        return out
    return space + json.dumps(value) + '\n'
