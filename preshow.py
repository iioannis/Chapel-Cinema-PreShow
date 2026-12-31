"""Windows show sequencer: VLC/Tk on the UI thread, HTTP on worker threads."""
import copy
import json
import os
import queue
import secrets
import threading
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from feature import Feature, Library, settings, description
from sequencer import Engine, ACTIVE, validate
from ha_setup import load_bindings, generate

BASE = Path(__file__).resolve().parent
EXTENSIONS = {'.mp4', '.mkv', '.mov', '.m4v', '.avi', '.webm', '.ts'}


def resolve_video(folder, name):
    if not isinstance(name, str) or not name:
        raise ValueError('Select a video')
    folder = Path(folder).resolve()
    path = (folder / name).resolve()
    if not path.is_relative_to(folder) or not path.is_file() or path.suffix.lower() not in EXTENSIONS:
        raise ValueError('Video missing or outside preview folder: ' + name)
    return path


def main():
    import tkinter as tk
    config_path = BASE / 'config.json'
    if not config_path.exists():
        raise RuntimeError('Install this upgrade in your existing Chapel-Cinema-PreShow folder; keep its config.json.')
    config = json.loads(config_path.read_text(encoding='utf-8-sig'))
    bindings = load_bindings(BASE)
    generate(BASE, config, bindings)
    folder = Path(config['preview_folder'])
    vlc_dir = Path(config['vlc_directory'])
    os.environ['PATH'] = str(vlc_dir) + os.pathsep + os.environ.get('PATH', '')
    os.environ['VLC_PLUGIN_PATH'] = str(vlc_dir / 'plugins')
    dll_handle = os.add_dll_directory(str(vlc_dir)) if os.name == 'nt' else None
    import vlc
    root = tk.Tk()
    root.title('Chapel Cinema — Escape stops sequence')
    root.configure(bg='black')
    root.attributes('-fullscreen', True)
    canvas = tk.Frame(root, bg='black', cursor='none')
    canvas.pack(fill='both', expand=True)
    root.update()
    root.withdraw()
    instance = vlc.Instance('--no-video-title-show', '--no-osd')
    media_player = instance.media_player_new()
    media_player.set_hwnd(canvas.winfo_id())
    media_player.video_set_mouse_input(False)
    media_player.video_set_key_input(False)

    class Player:
        def play(self, path):
            self.stop()
            media = instance.media_new_path(path)
            media_player.set_media(media)
            media.release()
            root.deiconify()
            root.attributes('-fullscreen', True)
            root.lift()
            if media_player.play() == -1:
                raise RuntimeError('VLC could not play this file')
        def stop(self):
            media_player.stop()
        def pause(self, paused):
            media_player.set_pause(int(paused))
        def status(self):
            return {vlc.State.Ended: 'ended', vlc.State.Error: 'error',
                    vlc.State.Stopped: 'stopped', vlc.State.Opening: 'opening',
                    vlc.State.NothingSpecial: 'idle'}.get(media_player.get_state(), 'playing')
        def elapsed(self):
            return max(0, media_player.get_time() // 1000)
        def duration(self):
            return max(0, media_player.get_length() // 1000)

    commands, jobs, events = queue.Queue(), queue.Queue(), queue.Queue()
    library = Library(settings())
    feature = Feature(library,root.withdraw)
    engine = Engine(Player(), lambda name: resolve_video(folder, name),
                    lambda gen, req, body: jobs.put((gen, req, body)), bindings,feature=feature)
    snapshot = engine.snapshot()
    token = config['control_token']
    preset_path = BASE / 'running-orders.json'
    presets = json.loads(preset_path.read_text(encoding='utf-8')) if preset_path.exists() else {}
    if not isinstance(presets, dict):
        raise ValueError('running-orders.json must contain an object')

    def worker():
        while True:
            gen, req, body = jobs.get()
            if gen != engine.generation:
                continue
            try:
                url = config['home_assistant_url'].rstrip('/') + '/api/webhook/' + config['webhook_id']
                request = urllib.request.Request(url, data=json.dumps(body).encode(),
                                                 headers={'Content-Type': 'application/json'})
                with urllib.request.urlopen(request, timeout=8) as response:
                    response.read()
                events.put((gen, req, None))
            except Exception as error:
                events.put((gen, req, str(error)))
    threading.Thread(target=worker, daemon=True).start()

    def handle(command, body):
        if command == 'start':
            engine.start(body.get('steps'))
        elif command == 'pause':
            engine.pause()
        elif command == 'continue':
            engine.continue_step()
        elif command == 'skip':
            engine.skip()
        elif command in {'stop', 'cancel'}:
            engine.stop()
            root.withdraw()
        elif command == 'dismiss':
            if engine.phase in ACTIVE:
                raise ValueError('Stop the sequence before dismissing the screen')
            root.withdraw()
        elif command == 'save':
            if engine.phase in ACTIVE:
                raise ValueError('Stop before saving')
            name = body.get('name', '').strip()
            if not 1 <= len(name) <= 80:
                raise ValueError('Enter a name (1–80 characters)')
            steps = validate(body.get('steps'), engine.resolve, bindings)
            updated = dict(presets, **{name: steps})
            temporary = preset_path.with_suffix('.tmp')
            temporary.write_text(json.dumps(updated, indent=2), encoding='utf-8')
            temporary.replace(preset_path)
            presets.clear()
            presets.update(updated)
        else:
            raise ValueError('Unknown command')

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass
        def reply(self, payload, status=200, mime='application/json'):
            data = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
            self.send_response(status)
            self.send_header('Content-Type', mime)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.end_headers()
            self.wfile.write(data)
        def authorized(self):
            return secrets.compare_digest(self.headers.get('X-Cinema-Token', ''), token)
        def do_GET(self):
            path = urlsplit(self.path).path
            if path == '/':
                return self.reply((BASE / 'index.html').read_bytes(), mime='text/html; charset=utf-8')
            if not self.authorized():
                return self.reply({'error': 'Use the private link in Control-Link.txt.'}, 403)
            if path == '/api/state':
                return self.reply(dict(snapshot,adultUnlocked=bool(library.token)))
            if path == '/api/catalog':
                videos = sorted(str(p.relative_to(folder)).replace('\\', '/') for p in folder.rglob('*')
                                if p.is_file() and p.suffix.lower() in EXTENSIONS and p.resolve().is_relative_to(folder.resolve())) if folder.is_dir() else []
                return self.reply({'videos': videos, 'bindings': bindings,
                                   'warning': '' if folder.is_dir() else 'Preview folder unavailable: ' + str(folder)})
            if path == '/api/presets':
                return self.reply(copy.deepcopy(presets))
            return self.reply({'error': 'Not found'}, 404)
        def do_POST(self):
            if not self.authorized():
                return self.reply({'error': 'Not authorized'}, 403)
            origin = self.headers.get('Origin')
            if origin and urlsplit(origin).netloc != self.headers.get('Host'):
                return self.reply({'error': 'Origin rejected'}, 403)
            try:
                length = int(self.headers.get('Content-Length', 0))
                if not 0 < length <= 262144:
                    raise ValueError('Invalid request size')
                body = json.loads(self.rfile.read(length))
                if not isinstance(body, dict):
                    raise ValueError('Invalid request')
                path = urlsplit(self.path).path
                if not path.startswith('/api/'):
                    raise ValueError('Invalid command')
                if path=='/api/feature-unlock':
                    if self.client_address[0]!='127.0.0.1':
                        return self.reply({'error':'Unlock on cinema PC'},403)
                    library.unlock(body['pin'])
                    return self.reply({'ok':True})
                if path=='/api/features':
                    return self.reply(library.list(body.get('audience','auto'),body.get('poll') is True))
                if path=='/api/feature-lock':
                    library.lock()
                    return self.reply({'ok':True})
                if path=='/api/feature-check':
                    doc,_=library.lookup(body.get('id'))
                    summary=description(doc)
                    try:
                        feature.inspect(doc['editionId'])
                        check='Ready for operator confirmation'
                    except (ValueError,RuntimeError,OSError) as e:
                        check=str(e)
                    return self.reply(dict(summary=summary,check=check,fallbacks=doc.get('fallbacks',[])))
                result = queue.Queue(maxsize=1)
                commands.put((path[5:], body, result))
                error = result.get(timeout=15)
                self.reply({'error': error} if error else {'ok': True}, 400 if error else 200)
            except queue.Empty:
                self.reply({'error': 'Controller busy; check status before retrying.'}, 503)
            except (ValueError, TypeError, KeyError, OSError, RuntimeError) as error:
                self.reply({'error': str(error)}, 400)

    server = ThreadingHTTPServer((config['listen'], config['port']), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def tick():
        nonlocal snapshot
        for _ in range(20):
            try:
                command, body, result = commands.get_nowait()
            except queue.Empty:
                break
            try:
                handle(command, body)
                result.put(None)
            except Exception as error:
                result.put(str(error))
        while not events.empty():
            engine.complete_request(*events.get_nowait())
        engine.tick()
        snapshot = engine.snapshot()
        root.after(100, tick)

    def stop():
        engine.stop()
        root.withdraw()
    root.bind('<Escape>', lambda event: stop())
    root.protocol('WM_DELETE_WINDOW', stop)
    link = f"http://{config['pc_ip']}:{config['port']}/#token={token}"
    (BASE / 'Control-Link.txt').write_text(link + '\n', encoding='utf-8')
    print('\nCinema sequencer: ' + link)
    print('IMPORTANT: replace the old pre-show automation with Home-Assistant-Sequencer.yaml.')
    print('Existing config.json preserved. No automatic start/finish/cancel lighting cues.\n')
    if config['listen'] in ('0.0.0.0','','127.0.0.1','localhost'):
        webbrowser.open(f"http://127.0.0.1:{config['port']}/#token={token}")
    else:
        webbrowser.open(link)
    tick()
    try:
        root.mainloop()
    finally:
        feature.close()


if __name__ == '__main__':
    main()
