#!/usr/bin/env python3
"""oldphone-deck: turn any old phone's browser into a desk panel for your computer.

PC stats, live Claude Code / Codex sessions and touch buttons, served over Wi-Fi from one Python file.
No app to install on the phone, no dependencies, no account. Buttons only run actions written in deck.json on the PC.
"""
import argparse, ctypes, hmac, json, os, platform, secrets, shutil, socket, subprocess, sys, threading, time, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

WIN = os.name == 'nt'
MEDIA = {'play_pause': 0xB3, 'next': 0xB0, 'prev': 0xB1, 'vol_up': 0xAF, 'vol_down': 0xAE, 'mute': 0xAD}
LINUX_MEDIA = {'play_pause': ['playerctl', 'play-pause'], 'next': ['playerctl', 'next'], 'prev': ['playerctl', 'previous'],
               'vol_up': ['pactl', 'set-sink-volume', '@DEFAULT_SINK@', '+5%'], 'vol_down': ['pactl', 'set-sink-volume', '@DEFAULT_SINK@', '-5%'],
               'mute': ['pactl', 'set-sink-mute', '@DEFAULT_SINK@', 'toggle']}
DEFAULT_BUTTONS = [
    {'id': 'prev', 'label': 'Prev', 'keys': 'prev'}, {'id': 'play', 'label': 'Play / Pause', 'keys': 'play_pause'},
    {'id': 'next', 'label': 'Next', 'keys': 'next'}, {'id': 'vdown', 'label': 'Vol -', 'keys': 'vol_down'},
    {'id': 'mute', 'label': 'Mute', 'keys': 'mute'}, {'id': 'vup', 'label': 'Vol +', 'keys': 'vol_up'},
    {'id': 'github', 'label': 'GitHub', 'open': 'https://github.com'},
    {'id': 'claude', 'label': 'Claude', 'open': 'https://claude.ai'},
    {'id': 'term', 'label': 'Terminal', 'run': ['wt'] if WIN else ['x-terminal-emulator']},
]


# ---------------------------------------------------------------- stats (stdlib only)
class _FT(ctypes.Structure):
    _fields_ = [('lo', ctypes.c_uint32), ('hi', ctypes.c_uint32)]


class _MEM(ctypes.Structure):
    _fields_ = [('len', ctypes.c_uint32), ('load', ctypes.c_uint32)] + [(n, ctypes.c_uint64) for n in
                ('total', 'avail', 'pagetotal', 'pageavail', 'virttotal', 'virtavail', 'extavail')]


def cpu_times():
    """(idle, total) since boot, in arbitrary ticks."""
    if WIN:
        i, k, u = _FT(), _FT(), _FT()
        ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(i), ctypes.byref(k), ctypes.byref(u))
        v = lambda f: f.hi << 32 | f.lo
        return v(i), v(k) + v(u)  # kernel time includes idle time
    f = Path('/proc/stat')
    if f.exists():
        n = [int(x) for x in f.read_text().split('\n')[0].split()[1:]]
        return n[3] + (n[4] if len(n) > 4 else 0), sum(n)
    return 0, 0


class Stats:
    def __init__(self):
        self.last, self.lock = cpu_times(), threading.Lock()

    def cpu(self):
        with self.lock:
            now = cpu_times()
            (i0, t0), (i1, t1) = self.last, now
            if t1 == t0:
                return None
            self.last = now
            return round(100 * (1 - (i1 - i0) / (t1 - t0)), 1)

    def snapshot(self, sessions_root=None, name=None):
        disk = shutil.disk_usage(Path.home().anchor or '/')
        return {'host': name or socket.gethostname(), 'os': platform.system(), 'cpu': self.cpu(), 'ram': ram_percent(),
                'disk': round(100 * disk.used / disk.total, 1), 'disk_free_gb': round(disk.free / 1e9, 1),
                'uptime_h': uptime_hours(), 'time': time.strftime('%H:%M'), 'sessions': agent_sessions(sessions_root)}


def ram_percent():
    if WIN:
        m = _MEM()
        m.len = ctypes.sizeof(_MEM)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return float(m.load)
    f = Path('/proc/meminfo')
    if f.exists():
        info = {l.split(':')[0]: int(l.split()[1]) for l in f.read_text().splitlines() if l.split()[1:2]}
        return round(100 * (1 - info.get('MemAvailable', info['MemFree']) / info['MemTotal']), 1)
    return None


def uptime_hours():
    if WIN:
        return round(ctypes.windll.kernel32.GetTickCount64() / 3.6e6, 1)
    f = Path('/proc/uptime')
    return round(float(f.read_text().split()[0]) / 3600, 1) if f.exists() else None


def agent_sessions(roots=None, within_min=120, limit=6):
    """Claude Code and Codex sessions touched in the last `within_min` minutes: project, agent, minutes idle.
    Only file names and times are read, never the conversation."""
    home = Path.home()
    roots = roots or [('Claude Code', home / '.claude' / 'projects', '*/*.jsonl'),   # projects/<project>/<session>.jsonl
                      ('Codex', home / '.codex' / 'sessions', '*/*/*/*.jsonl')]       # sessions/YYYY/MM/DD/rollout-*.jsonl
    now, found = time.time(), []
    for agent, root, pattern in roots:
        for f in (Path(root).glob(pattern) if Path(root).is_dir() else []):
            try:
                age = (now - f.stat().st_mtime) / 60
            except OSError:  # gone since the listing
                continue
            if age <= within_min:
                name = f.parent.name[-24:].lstrip('-') if agent == 'Claude Code' else f.stem.replace('rollout-', '')[:19]
                found.append({'agent': agent, 'project': name or f.parent.name, 'idle_min': int(age)})
    return sorted(found, key=lambda s: s['idle_min'])[:limit]


# ---------------------------------------------------------------- actions
def _reap(proc):
    """Wait for a button's process in the background, so it is never left as a zombie (or a ResourceWarning)."""
    threading.Thread(target=proc.wait, daemon=True).start()


def press(button):
    """Run one button from deck.json. Only these three kinds exist; the phone can never send a command."""
    if 'keys' in button:
        key = button['keys']
        if WIN and key in MEDIA:
            for flag in (0, 2):  # key down, key up
                ctypes.windll.user32.keybd_event(MEDIA[key], 0, flag, 0)
        elif key in LINUX_MEDIA and shutil.which(LINUX_MEDIA[key][0]):
            _reap(subprocess.Popen(LINUX_MEDIA[key]))
        else:
            return False
    elif 'open' in button:
        webbrowser.open(button['open'])
    elif 'run' in button:
        _reap(subprocess.Popen(button['run'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    else:
        return False
    return True


# ---------------------------------------------------------------- web
PAGE = r'''<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,user-scalable=no">
<meta name="mobile-web-app-capable" content="yes"><title>Desk</title><style>
*{box-sizing:border-box;min-width:0}html,body{overflow-x:hidden}body{margin:0;background:#0b0d10;color:#e8eaed;font:15px system-ui,sans-serif;padding:12px}
.top{display:flex;justify-content:space-between;align-items:baseline}#clock{font-size:44px;font-weight:700}
.g{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;margin:10px 0}.c{background:#161a20;border-radius:14px;padding:10px}
.c b{display:block;font-size:22px;white-space:nowrap}.c small{color:#8a93a0}.bar{height:6px;background:#262c35;border-radius:3px;margin-top:6px}
.bar i{display:block;height:6px;border-radius:3px;background:#4f9cff}
#btns{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}button{height:74px;border:0;border-radius:16px;background:#1f2630;
color:#fff;font:600 17px system-ui}button:active{background:#4f9cff}#ses div{display:flex;justify-content:space-between;padding:6px 0;
border-top:1px solid #222}.live{color:#5fd38d}h3{margin:14px 0 4px;font-size:13px;color:#8a93a0;text-transform:uppercase}
</style></head><body><div class="top"><div id="clock">--:--</div><div id="host"></div></div>
<div class="g" id="g"></div><h3>Agent sessions</h3><div id="ses"><small>none in the last 2 hours</small></div>
<h3>Controls</h3><div id="btns"></div><script>
const T=new URLSearchParams(location.search).get('t')||'';const q=p=>fetch(p+(p.includes('?')?'&':'?')+'t='+encodeURIComponent(T));
function card(n,v,u,p){const d=document.createElement('div');d.className='c';const b=document.createElement('b');b.textContent=v==null?'-':v+u;
const s=document.createElement('small');s.textContent=n;d.append(b,s);if(p!=null){const r=document.createElement('div');r.className='bar';
const i=document.createElement('i');i.style.width=Math.min(100,p)+'%';r.append(i);d.append(r)}return d}
async function tick(){try{const s=await (await q('/api/stats')).json();clock.textContent=s.time;host.textContent=s.host;
g.replaceChildren(card('CPU',s.cpu,'%',s.cpu),card('RAM',s.ram,'%',s.ram),card('Disk',s.disk,'%',s.disk),card('Up',s.uptime_h,'h'));
if(s.sessions.length){ses.replaceChildren(...s.sessions.map(x=>{const d=document.createElement('div');const a=document.createElement('span');
a.textContent=x.agent+' / '+x.project;const b=document.createElement('span');b.className=x.idle_min<3?'live':'';
b.textContent=x.idle_min<3?'working':x.idle_min+' min idle';d.append(a,b);return d}))}}catch(e){clock.textContent='offline'}}
async function load(){const d=await (await q('/api/buttons')).json();btns.replaceChildren(...d.map(x=>{const b=document.createElement('button');
b.textContent=x.label;b.onclick=()=>{q('/api/press?id='+encodeURIComponent(x.id));navigator.vibrate&&navigator.vibrate(30)};return b}))}
load();tick();setInterval(tick,2000);navigator.wakeLock&&navigator.wakeLock.request('screen').catch(()=>{});
</script></body></html>'''


def make_server(config, host='0.0.0.0', port=8787, sessions_root=None):
    stats, buttons = Stats(), {b['id']: b for b in config['buttons']}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, code, body, kind='application/json'):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code)
            self.send_header('Content-Type', kind + '; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            u = urlparse(self.path)
            qs = parse_qs(u.query)
            if not hmac.compare_digest(qs.get('t', [''])[0], config['token']):
                return self.send(403, {'error': 'open the link printed on the computer (it has the token)'})
            if u.path == '/':
                return self.send(200, PAGE.encode(), 'text/html')
            if u.path == '/api/stats':
                return self.send(200, stats.snapshot(sessions_root, config.get('name')))
            if u.path == '/api/buttons':
                return self.send(200, [{'id': b['id'], 'label': b['label']} for b in config['buttons']])
            if u.path == '/api/press':
                b = buttons.get(qs.get('id', [''])[0])
                if not b:
                    return self.send(404, {'error': 'no such button'})
                return self.send(200, {'ok': press(b)})
            self.send(404, {'error': 'not found'})

    return ThreadingHTTPServer((host, port), H)


def load_config(path):
    path = Path(path)
    if not path.exists():
        path.write_text(json.dumps({'token': secrets.token_urlsafe(9), 'buttons': DEFAULT_BUTTONS}, indent=1), encoding='utf-8')
    cfg = json.loads(path.read_text(encoding='utf-8'))
    ids = [b.get('id') for b in cfg.get('buttons', [])]
    if not cfg.get('token') or len(set(ids)) != len(ids) or None in ids:
        raise SystemExit(f'{path}: needs a "token" and buttons with unique "id"s')
    return cfg


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('192.0.2.1', 9))  # no packet is sent; this only picks the outgoing interface
        return s.getsockname()[0]
    except OSError:
        return '127.0.0.1'
    finally:
        s.close()


def demo():
    """Start on a free local port, read the page and stats like a phone would, press a button that writes a file."""
    from urllib.request import urlopen
    import tempfile
    work = Path(tempfile.mkdtemp(prefix='oldphone-deck-'))
    marker = work / 'pressed.txt'
    fake = work / 'projects' / 'C--code-my-app'
    fake.mkdir(parents=True)
    (fake / 'session.jsonl').write_text('{}', encoding='utf-8')
    cfg = {'token': 'demo-token', 'name': 'my-pc', 'buttons': [{'id': 'hello', 'label': 'Hello', 'run': [sys.executable, '-c',
           f'open({str(marker)!r}, "w").write("pressed")']}]}
    t = time.perf_counter()
    srv = make_server(cfg, '127.0.0.1', 0, [('Claude Code', work / 'projects', '*/*.jsonl')])
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f'http://127.0.0.1:{srv.server_address[1]}'
    print(f'Server up in {1000 * (time.perf_counter() - t):.0f} ms at {base}/?t=demo-token')
    page = urlopen(base + '/?t=demo-token').read()
    print(f'Page: {len(page)} bytes of HTML, no app needed on the phone')
    time.sleep(0.3)
    s = json.loads(urlopen(base + '/api/stats?t=demo-token').read())
    print(f'Stats: CPU {s["cpu"]}%  RAM {s["ram"]}%  Disk {s["disk"]}%  up {s["uptime_h"]} h  on {s["host"]}')
    print(f'Agent sessions in the last 2 h: {len(s["sessions"])}' + ''.join(f'\n  {x["agent"]} / {x["project"]}: {x["idle_min"]} min idle' for x in s['sessions'][:3]))
    print('Press "Hello":', json.loads(urlopen(base + '/api/press?id=hello&t=demo-token').read()))
    for _ in range(50):
        if marker.exists():
            break
        time.sleep(0.1)
    print('Button ran on the PC:', marker.exists())
    try:
        urlopen(base + '/api/stats?t=wrong')
    except Exception as e:
        print('Wrong token refused:', getattr(e, 'code', e))
    srv.shutdown()
    return 0 if marker.exists() else 1


def main(argv=None):
    p = argparse.ArgumentParser(prog='oldphone_deck', description='Serve a desk panel for your phone over Wi-Fi.')
    p.add_argument('--config', default='deck.json', help='buttons and token (created on first run)')
    p.add_argument('--port', type=int, default=8787)
    p.add_argument('--host', default='0.0.0.0', help='0.0.0.0 = reachable from your Wi-Fi; 127.0.0.1 = this PC only')
    p.add_argument('--demo', action='store_true', help='self-test on localhost and exit')
    a = p.parse_args(argv)
    if a.demo:
        return demo()
    cfg = load_config(a.config)
    srv = make_server(cfg, a.host, a.port)
    print(f'On your phone (same Wi-Fi), open:\n  http://{lan_ip()}:{a.port}/?t={cfg["token"]}\n'
          f'Then "Add to Home screen" for a full-screen panel. Buttons: {a.config}. Ctrl+C to stop.')
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == '__main__':
    sys.exit(main())
