"""Host package gateway. GET only to fixed origins; no ambient credentials or redirects."""
import base64,json,time,httpx,threading,re,os,hashlib,shutil,uuid
from urllib.parse import unquote,urlsplit
from source import DATA
HTTP=httpx.Client(timeout=20,trust_env=False,follow_redirects=False)
def target(raw):
    p=unquote(raw)
    if len(p)>340 or '..' in p or not re.fullmatch(r'/[a-zA-Z0-9@_+./~-]+',p):raise ValueError()
    if re.fullmatch(r'/npm/(?:@[\w.-]+/)?[\w.-]+(?:/-/[\w.+~-]+\.tgz)?',p):
        return 'https://registry.npmjs.org/'+raw[5:]
    if re.fullmatch('/simple/[a-zA-Z0-9._-]+/',p):return 'https://pypi.org'+p
    if re.fullmatch('/packages/[a-f0-9]+/[a-f0-9]+/[a-f0-9]+/[a-zA-Z0-9+._-]+',p):return 'https://files.pythonhosted.org'+p
    raise ValueError()
class Broker:
    maximum = 32 * 1024**2

    def __init__(self):
        self.limit = 450 * 1024**2
        self.count = 0
        self.received = 0
        self.cache = DATA / 'packages'
        self.cache.mkdir(exist_ok=True, parents=True)
        self.lock = threading.Lock()
        self.journal = None
        self.pins = None
        self.closed = threading.Event()

    def record(self, key, status, reason, body=b''):
        if self.journal:
            row = dict(source=key, status=status, reason=reason, size=len(body),
                       sha256=hashlib.sha256(body).hexdigest() if status == 200 else None)
            with self.journal.open('a', encoding='utf8') as out:
                out.write(json.dumps(row) + '\n')

    def fetch(self, url, key, npm):
        # Publish one atomic record. Old raw cache files have no integrity evidence.
        path = self.cache / (key + '.v2')
        if self.pins is not None:
            expected = self.pins.get(url)
            if not expected:
                raise ValueError("not in dependency lock")
            for file in (path,self.cache/key):
                if not file.is_file() or file.is_symlink():
                    continue
                with file.open("rb") as src:
                    if file==path:
                        header=src.read(64)
                    body=src.read(self.maximum+1)
                if len(body)>self.maximum:
                    continue
                if file==path and header!=bytes.fromhex(key)+hashlib.sha256(body).digest():
                    continue
                integrity="sha512-"+base64.b64encode(hashlib.sha512(body).digest()).decode("ascii")
                if integrity==expected:
                    return body,"locked"
            raise ValueError("locked package missing or corrupt")
        if path.is_file():
            with path.open('rb') as src:
                header = src.read(64)
                body = src.read(self.maximum + 1)
            if (len(body) <= self.maximum and
                    header == bytes.fromhex(key) + hashlib.sha256(body).digest()):
                return body, 'hit'
            if os.getenv('LK_OFFLINE') == '1':
                raise ValueError('cache corruption')
            reason = 'repaired'
        else:
            reason = 'download'
        if os.getenv('LK_OFFLINE') == '1':
            raise ValueError('offline miss')
        with self.lock:
            if self.received >= self.network_limit:
                raise ValueError("network budget")
        headers = dict(Accept='application/vnd.npm.install-v1+json' if npm else '*/*')
        deadline = time.monotonic() + 75
        data = bytearray()
        with HTTP.stream('GET',url,headers=headers) as res:
            res.raise_for_status()
            if res.status_code != 200:
                raise ValueError('unexpected status')
            for piece in res.iter_bytes(131072):
                with self.lock:
                    self.received += len(piece)
                    if self.received > self.network_limit:
                        raise ValueError("network budget")
                if self.closed.is_set() or time.monotonic() > deadline:
                    raise TimeoutError()
                if len(data) + len(piece) > self.maximum:
                    raise ValueError('package size')
                data.extend(piece)
        body = bytes(data)
        return body, reason

    def publish(self, key, body):
        path = self.cache / (key + '.v2')
        if shutil.disk_usage(path.parent).free > 6*1024**3:
            tmp = path.with_suffix('.' + uuid.uuid4().hex)
            try:
                tmp.write_bytes(bytes.fromhex(key) + hashlib.sha256(body).digest() + body)
                tmp.replace(path)
            finally:
                tmp.unlink(missing_ok=True)

    def answer(self, path):
        key = None
        try:
            with self.lock:
                if not self.count:
                    self.network_limit = self.limit
                self.count += 1
                if self.closed.is_set() or self.count > 4400 or self.limit <= 0:
                    raise ValueError('request budget')
            url = target(path)
            key = hashlib.sha256(url.encode()).hexdigest()
            npm = path.startswith('/npm/')
            body, reason = self.fetch(url, key, npm)
            typ = 'application/octet-stream'
            data = body
            if path.startswith('/simple/'):
                typ = 'text/html'
                data = body.replace(b'https://files.pythonhosted.org/',b'http://127.0.0.1:8123/')
            elif npm and not path.endswith('.tgz'):
                typ = 'application/json'
                data = body.replace(b'https://registry.npmjs.org/',b'http://127.0.0.1:8123/npm/')
            with self.lock:
                charge = max(len(body),len(data))
                if self.closed.is_set() or charge > self.limit:
                    raise ValueError('byte budget')
                self.limit -= charge
                if reason not in ("hit","locked"):
                    self.publish(key,body)
                self.record(key,200,reason,body)
            return 200,typ,data
        except httpx.HTTPStatusError as exc:
            status, reason = exc.response.status_code, 'registry'
        except (TimeoutError,httpx.TimeoutException):
            status, reason = 504, 'timeout'
        except ValueError as exc:
            status, reason = 403, str(exc) if key else 'denied'
        except Exception as exc:
            status, reason = 403, type(exc).__name__
        with self.lock:
            if self.count <= 4401:
                self.record(key,status,reason)
        return status,'text/plain',b''
