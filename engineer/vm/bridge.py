"""Read-only container supervisor. No host mount, Docker socket or external network."""
import os,sys,subprocess as sp,socket,time,threading,shutil
main=len(sys.argv)==1
log='/tmp/boot'
if main:
    disk='/tmp/delta'
    sp.run(['qemu-img','create','-q','-f','qcow2','-F','qcow2','-b','/kernel/base.qcow2',disk],check=True)
    p=sp.Popen(['qemu-system-x86_64','-accel','kvm','-cpu','host','-smp','2','-m',os.getenv('MEM','1248'),'-nodefaults','-no-reboot','-display','none','-serial','file:'+log,
        '-kernel','/kernel/vmlinuz','-initrd','/kernel/initrd','-append','root=/dev/vda rw rootfstype=ext4 console=ttyS0 noresume quiet init=/lk-init net.ifnames=0 panic=1',
        '-device','virtio-rng-pci','-drive','file='+disk+',if=virtio,format=qcow2,cache=unsafe',
        '-netdev','user,id=n,restrict=on,hostfwd=tcp:127.0.0.1:8745-:8745,hostfwd=tcp:127.0.0.1:8746-:8746',
        '-device','virtio-net-pci,netdev=n'],stdin=sp.DEVNULL,stdout=sys.stderr)
if main:
    h=sys.stdin.buffer.read(4)
    payload=h+sys.stdin.buffer.read(int.from_bytes(h,'big'))+sys.stdin.buffer.readline()
until=time.monotonic()+65
while time.monotonic()<until:
    try:
        s=socket.create_connection(('127.0.0.1',8745 if main else 8746),timeout=1)
        if main:
            s.sendall(payload)
            s.settimeout(3)
            if not s.recv(1,socket.MSG_PEEK):raise OSError('boot')
        else:s.sendall(b'LK')
        s.settimeout(None)
        break
    except OSError:
        if main and p.poll() is not None:break
        time.sleep(.18)
else:sys.exit('boot timeout')
if main and p.poll() is not None:
    sys.exit(open(log,'rb').read()[-1400:])
def pump():
    try:
        while data:=s.recv(196608):
            sys.stdout.buffer.write(data)
            sys.stdout.buffer.flush()
    finally:os._exit(0)
threading.Thread(target=pump,daemon=True).start()
try:
    while data:=os.read(0,196608):s.sendall(data)
finally:
    if main:p.terminate()
