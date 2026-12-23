"""One bounded trusted module-map process per immutable browser source graph."""
import queue
import struct
import subprocess
import threading

MAX_REQUEST=7*1024**2
MAX_RESPONSE=1_500_001
MAX_CALLS=400


class LinkWorkerError(ValueError):
    pass


def _read_exact(pipe,n):
    result=bytearray()
    while len(result)<n:
        part=pipe.read(n-len(result))
        if not part:raise LinkWorkerError("trusted_link_worker_ended_mid_frame")
        result.extend(part)
    return bytes(result)


def _write_exact(pipe,data):
    remain=memoryview(data)
    while remain:
        count=pipe.write(remain)
        if not count:raise LinkWorkerError("trusted_link_worker_pipe")

        remain=remain[count:]


class LinkScope:
    """Run only the caller-verified Node and parser. Start on the first request."""
    def __init__(self):
        self.process=None
        self.thread=None
        self.requests=queue.Queue(maxsize=1)
        self.replies=queue.Queue(maxsize=1)
        self.count=0
        self.closed=False
        self.route=None

    def _session(self,process):
        try:
            while True:
                wire=self.requests.get()
                if wire is None:
                    return
                _write_exact(process.stdin, struct.pack(">I",len(wire)))
                _write_exact(process.stdin,wire)
                process.stdin.flush()
                n=struct.unpack(">I",_read_exact(process.stdout,4))[0]
                if not 2<=n<=MAX_RESPONSE:raise LinkWorkerError("trusted_link_worker_invalid_length")
                frame=_read_exact(process.stdout,n)
                if frame[0] not in (0,1):raise LinkWorkerError("trusted_link_worker_invalid_status")
                self.replies.put((frame[0],frame[1:]))
        except (LinkWorkerError,OSError,ValueError) as exc:
            try:self.replies.put_nowait(exc)
            except queue.Full:pass
        finally:
            try:process.stdin.close()
            except (OSError,ValueError):pass
            try:process.stdout.close()
            except (OSError,ValueError):pass

    def request(self,node,parser,scope,env,wire,timeout):
        route=(node,parser,scope,tuple(sorted(env.items())))
        if (self.closed or self.route not in (None,route) or self.count>=MAX_CALLS or
                not isinstance(wire,bytes) or not 0<len(wire)<=MAX_REQUEST or time_budget_invalid(timeout)):
            raise LinkWorkerError("trusted_link_worker_budget")
        if self.process is None:
            self.route=route
            self.process=subprocess.Popen([str(node),str(parser),"--framed-worker"],
                    stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                    cwd=scope,env=env,shell=False,bufsize=0,
                    creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            self.thread=threading.Thread(target=self._session,args=(self.process,),daemon=True,
                                         name="studio-browser-link-io")
            self.thread.start()
        self.count+=1
        self.requests.put_nowait(wire)
        try:result=self.replies.get(timeout=timeout)
        except queue.Empty:
            self.close(abort=True)
            raise LinkWorkerError("trusted_link_worker_timeout") from None
        if isinstance(result,BaseException):
            self.close(abort=True)
            raise LinkWorkerError("trusted_link_worker_invalid_pipe") from None
        return result

    def close(self,*,abort=False):
        if self.closed:return
        self.closed=True
        proc=self.process
        if proc is None:return
        if not abort:
            try:self.requests.put_nowait(None)
            except queue.Full:abort=True
        if not abort:
            try:proc.wait(timeout=.35)
            except (OSError,subprocess.TimeoutExpired):abort=True
        if abort and proc.poll() is None:
            try:proc.kill()
            except OSError:pass
            try:proc.wait(timeout=.65)
            except (OSError,subprocess.TimeoutExpired):pass
        try:self.requests.put_nowait(None)
        except queue.Full:pass
        if self.thread is not None:self.thread.join(timeout=.35)


def time_budget_invalid(timeout):
    return type(timeout) not in (int,float) or not .015<=timeout<=8.
