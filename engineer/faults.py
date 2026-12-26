"""Inject one verified fault per fresh VM after checkout. Never sent to the model."""
from trial import *
from urllib.parse import urlsplit
def ok(j):
    return j.get('level')==5 and j.get('end') and j['review']['passed']
def inject(case,port,job):
    expected=[
        ('port',f'''python -c 'import socket,time;s=socket.socket();s.bind(("0.0.0.0",{port}));s.listen(1);time.sleep(500)' ''',f'python -m http.server {port} --directory /work'),
        ('missing-config',"echo 'auto_prepend_file=/etc/application/settings.php' > /etc/php/$(php -r 'echo PHP_MAJOR_VERSION,\".\",PHP_MINOR_VERSION;')/cli/conf.d/99-local.ini",'php index.php'),
        ('resource-root','test -d vendor && mv vendor vendor.offline','php index.php'),
        ('database-init','f=$(python -c "import _sqlite3;print(_sqlite3.__file__)"); test -n "$f" && mv "$f" "$f.bak"', "python -c 'import sqlite3;sqlite3.connect(\":memory:\")'"),
        ('dependency',"printf '[global]\\nno-index = true\\n' > /etc/pip.conf","pip install --disable-pip-version-check --dry-run --ignore-installed packaging")]
    kind,breakit,probe=expected[case]
    before=job.vm.shell(breakit,background=kind=='port')
    checked=job.vm.shell(probe,8)
    job.data['fault']=dict(type=kind,initial=before['status'],verification=checked)
    if checked['status'] in (0,'running') or before['status'] not in (0,'running'):raise ValueError('fault injection invalid')
def run():
    settings()
    base=DATA/'tests'
    results=[load(p) for p in base.glob('first*/0*/result.json')]
    passed=[x for x in results if ok(x)]
    def uses(command):return next(d for d in passed if any(command in t['args'].get('command','') for t in d['tools']))
    php,py=uses('php -S'),uses('pip install')
    jobs=[php,php,php,py,py]
    rows=[(j['category'],j['repo'],j['requestedRef']) for j in jobs]
    folder=base/'faults-2'
    save(folder/'set.json',rows)
    def work(i):
        if (folder/f'{i+1:03}'/'result.json').exists():return
        port=urlsplit(jobs[i]['frames'][0]['url']).port
        Job(folder,rows[i],i+1).run(25,300,lambda j:inject(i,port,j))
    with concurrent.futures.ThreadPoolExecutor(2) as pool:list(pool.map(work,range(5)))
if __name__=='__main__':run()
