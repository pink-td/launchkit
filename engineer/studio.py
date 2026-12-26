"""Local launcher for a single public GitHub project, or the evidence viewer."""
import argparse
import os
from pathlib import Path
import re
import runpy
import sys

HERE=Path(__file__).resolve().parent
for root in HERE, HERE.parent, HERE.parent.parent:
    if (root/'.env').is_file():
        os.environ.setdefault('LK_CONFIG',str(root/'.env'))
        break

from source import DATA, safe, get, save, load
from brain import settings
from machine import VM
from partial import supplement
from trial import Job
from report import publish
import httpx

def parse_repo(url):
    match=re.fullmatch(r'https://github\.com/([a-zA-Z0-9][a-zA-Z0-9-]{0,38}/[a-zA-Z0-9_.-]{1,100})/?',url.strip())
    if not match:raise ValueError('请提供公开项目的 https://github.com/组织/仓库 地址')
    name=safe(match[1].removesuffix('.git'))
    if any(getattr(os.path,'isreserved',lambda s:False)(x) or x.endswith('.') for x in name.split('/')):
        raise ValueError('仓库名不能用于本地路径')
    return name

def pin(repo):
    # Resolve a fresh commit even when an older HEAD is cached on this machine.
    r=httpx.get('https://api.github.com/repos/'+repo+'/commits/HEAD',
        headers={'Accept':'application/vnd.github.sha','User-Agent':'LaunchKit-agent'},
        trust_env=False,timeout=32)
    r.raise_for_status()
    ref=r.text.strip() if len(r.content)<80 else r.json()['sha']
    if not re.fullmatch('[a-f0-9]{40}',ref):raise ValueError('未取得 GitHub 提交号')
    return ref

def deploy(url):
    repo=parse_repo(url)
    model=settings()[2]
    print('正在获取',repo,'当前版本',flush=True)
    row=('自主部署',repo,pin(repo))
    folder=DATA/'tests'/'local'
    folder.mkdir(parents=True,exist_ok=True)
    n=max((int(p.name) for p in folder.iterdir() if p.name.isdecimal()),default=0)+1
    (folder/f'{n:03d}').mkdir()
    info=get(row)
    if not load(info/'info.json').get('hash'):
        print('下载完整源码失败，尝试 Git 部分检出',flush=True)
        try:supplement(row)
        except Exception as exc:print('Git 补充失败',type(exc).__name__)
    print('启动隔离环境',row[2],model,flush=True)
    d=Job(folder,row,n).run(36,600)
    publish()
    print('本次结果',d.get('error') or d.get('review',{}).get('evidence') or d.get('finish',{}).get('claim'))
    print((DATA/'index.html').as_uri()+f'#local-{n:03d}')
    return 0 if d['level']==5 else 2

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('url',nargs='?')
    parser.add_argument('--doctor',action='store_true')
    parser.add_argument('--resume',action='store_true')
    parser.add_argument('--report',action='store_true')
    args=parser.parse_args()
    DATA.mkdir(parents=True,exist_ok=True)
    if args.doctor:
        print('模型配置',settings()[2])
        with VM() as vm:
            print('虚拟机',vm.info['version'])
            r=vm.shell('node --version && php -v && python -V && chromium-headless-shell --version')
            print(r['output'])
            return r['status']
    if args.resume:
        module=runpy.run_path(str(HERE/'tests/resume_batch.py'))
        return module['resume']()
    if args.report:
        publish()
        return 0
    if args.url:return deploy(args.url)
    sys.argv=[str(HERE/'live.py')]
    runpy.run_path(sys.argv[0],run_name='__main__')
    return 0

if __name__=='__main__':
    try:sys.exit(main())
    except (ValueError,RuntimeError,OSError,httpx.HTTPError) as exc:
        print('未能完成',str(exc)[:360],file=sys.stderr)
        sys.exit(1)
