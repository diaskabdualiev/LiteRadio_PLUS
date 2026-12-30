"""LiteRadio -> Cetus Pro dashboard: http://127.0.0.1:8765 (MacBook only, not exposed to the network).

Owns the radio HID link: sends 'PC' packets at 50 Hz, reads status reports, serves a live page.
Safety:
  * starts in WATCH mode: the laptop never requests control until you press the button on the page;
  * PC mode needs the page open and polling: no poll for 0.7 s -> the laptop stops requesting control
    (radio goes to LOCKED -> hand sticks; background tabs are throttled by the browser, so this also triggers);
  * throttle capped at 1300 us unless unlocked on the page;
  * the radio itself still requires SC up, and SA (arm) is never touched by the laptop.
Do not run tools/pc_control.py at the same time.
"""
import argparse, json, os, struct, threading, time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
import hid

VID, PID = 0x0483, 0x5750
HERE = os.path.dirname(os.path.abspath(__file__))
THR_CAP = 1300
POS = ['low (988)', 'mid (1500)', 'high (2012)']


def pos(x):
    return POS[x] if 0 <= x < 3 else '?'


class Link:
    def __init__(self):
        self.lock = threading.RLock()
        self.mode = 'watch'
        self.cmd = [1500, 1500, 988, 1500]
        self.thr_unlock = False
        self.pause_until = 0.0
        self.browser_seen = 0.0
        self.connected = False
        self.status = None
        self.status_time = 0.0
        self.seq = 0
        self.tx_times, self.rx_times = [], []
        self.events = []
        self._prev = None
        self.requesting = False
        threading.Thread(target=self.run, daemon=True).start()

    def event(self, text):
        with self.lock:
            self.events.append({'t': time.time(), 'text': text})
            del self.events[:-80]

    def packet(self):
        with self.lock:
            active = self.mode == 'pc' and time.time() - self.browser_seen < 0.7
            a, e, t, r = self.cmd
            t = min(t, 2012 if self.thr_unlock else THR_CAP)
            if active != self.requesting:
                self.requesting = active
                if self.mode == 'pc' and not active:
                    self.event('Страница не отвечает - ноутбук перестал запрашивать управление')
        self.seq = (self.seq + 1) & 0xFFFF
        ch = [int(max(988, min(2012, v))) for v in (a, e, t, r)]
        body = struct.pack('<2sBBHH4H', b'PC', 1, 1 if active else 0, self.seq, 0x0F, *ch)
        return [0] + list(body.ljust(64, b'\0'))

    @staticmethod
    def parse(r):
        sw = r[3]
        return dict(state=r[2], sa_high=bool(sw & 1), sb=(sw >> 1) & 3, sc=(sw >> 3) & 3, sd_high=bool(sw & 0x20),
                    rf_on=bool(sw & 0x80), seq=r[4] | (r[5] << 8), age_ms=r[6], rx=r[7],
                    out=list(struct.unpack('<4H', bytes(r[8:16]))))

    def track(self, s):
        key = (s['state'], s['sa_high'], s['sb'], s['sc'], s['sd_high'])
        p = self._prev
        if p == key:
            return
        names = {0: 'стики пульта', 1: 'НОУТБУК', 2: 'стики пульта (ноутбук заблокирован до SC вниз/вверх)'}
        if p is None or p[0] != key[0]: self.event('Управление: ' + names.get(key[0], str(key[0])))
        if p is None or p[1] != key[1]: self.event('SA (арм): ' + ('high - ARM' if key[1] else 'low - дизарм'))
        if p is None or p[2] != key[2]: self.event('SB (режим): ' + pos(key[2]))
        if p is None or p[3] != key[3]: self.event('SC (ноутбук/руки): ' + pos(key[3]))
        if p is None or p[4] != key[4]: self.event('SD (видео): ' + ('high' if key[4] else 'low'))
        self._prev = key

    def run(self):
        dev, next_t = None, time.time()
        while True:
            if dev is None:
                try:
                    d = hid.enumerate(VID, PID)
                    if not d:
                        raise OSError('not found')
                    dev = hid.device(); dev.open_path(d[0]['path']); dev.set_nonblocking(True)
                    with self.lock:
                        self.connected = True
                    self.event('Пульт найден по USB')
                except Exception:
                    with self.lock:
                        if self.connected:
                            self.event('Пульт пропал с USB')
                        self.connected, self.status = False, None
                    time.sleep(1); next_t = time.time()
                    continue
            try:
                now = time.time()
                if now >= self.pause_until:
                    if dev.write(self.packet()) < 0:
                        raise OSError('HID write failed')
                    with self.lock:
                        self.tx_times.append(now)
                while True:
                    r = dev.read(64)
                    if not r:
                        break
                    if len(r) >= 16 and r[0] == 0x50 and r[1] == 0x43:
                        s = self.parse(r)
                        with self.lock:
                            self.status, self.status_time = s, time.time()
                            self.rx_times.append(self.status_time)
                            self.track(s)
            except Exception as e:
                self.event(f'USB: ошибка связи ({e})')
                with self.lock:
                    self.connected, self.status = False, None
                try:
                    dev.close()
                except Exception:
                    pass
                dev = None
                continue
            next_t += 0.02
            delay = next_t - time.time()
            if delay < -0.5:
                next_t = time.time()
            time.sleep(max(0.0, delay))

    def snapshot(self):
        with self.lock:
            now = time.time()
            self.browser_seen = now
            self.tx_times = [t for t in self.tx_times if now - t < 1]
            self.rx_times = [t for t in self.rx_times if now - t < 1]
            st = dict(self.status) if self.status and now - self.status_time < 0.5 else None
            return dict(connected=self.connected, status=st, mode=self.mode, cmd=self.cmd,
                        thr_unlock=self.thr_unlock, thr_cap=THR_CAP, paused=now < self.pause_until,
                        tx_rate=len(self.tx_times), rx_rate=len(self.rx_times), events=self.events[-30:], now=now)

    def command(self, c):
        with self.lock:
            if c.get('center'):
                self.cmd = [1500, 1500, 988, 1500]
            if 'cmd' in c:
                self.cmd = [int(max(988, min(2012, float(v)))) for v in list(c['cmd'])[:4]]
            if 'thr_unlock' in c and bool(c['thr_unlock']) != self.thr_unlock:
                self.thr_unlock = bool(c['thr_unlock'])
                self.event('Ограничение газа ' + ('СНЯТО' if self.thr_unlock else f'включено ({THR_CAP})'))
            if c.get('mode') in ('watch', 'pc') and c['mode'] != self.mode:
                self.mode = c['mode']
                if self.mode == 'pc':
                    self.cmd = [1500, 1500, 988, 1500]
                self.event('Ноутбук: ' + ('ЗАПРАШИВАЕТ управление (нужен SC вверх)' if self.mode == 'pc' else 'только смотрит'))
            if c.get('pause_ms'):
                ms = max(0.0, min(10000.0, float(c['pause_ms'])))
                self.pause_until = time.time() + ms / 1000
                self.event(f'Тест обрыва: ноутбук молчит {ms / 1000:.1f} с')


LINK = None


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype):
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path in ('/', '/index.html'):
            with open(os.path.join(HERE, 'index.html'), 'rb') as f:
                self._send(200, f.read(), 'text/html; charset=utf-8')
        elif self.path.startswith('/api/state'):
            self._send(200, json.dumps(LINK.snapshot()).encode(), 'application/json')
        else:
            self._send(404, b'not found', 'text/plain')

    def do_POST(self):
        if not self.path.startswith('/api/cmd'):
            return self._send(404, b'not found', 'text/plain')
        try:
            n = int(self.headers.get('Content-Length', 0))
            LINK.command(json.loads(self.rfile.read(n) or b'{}'))
            self._send(200, b'{"ok":true}', 'application/json')
        except Exception as e:
            self._send(400, json.dumps({'error': str(e)}).encode(), 'application/json')


def main():
    global LINK
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', type=int, default=8765)
    a = ap.parse_args()
    LINK = Link()
    srv = ThreadingHTTPServer(('127.0.0.1', a.port), Handler)
    print(f'dashboard: http://127.0.0.1:{a.port}', flush=True)
    srv.serve_forever()


if __name__ == '__main__':
    main()
