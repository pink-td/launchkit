"""Run only the research and positioning stages. No capture, director or renderer."""
import argparse,threading
from backend.core import *
from backend.providers import Agents
from backend.understanding.repository import acquire
from backend.understanding.agents import investigate,plan_market,contract
from backend.understanding.verify import verify
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('repo')
    ap.add_argument('--seconds',default=30,type=int)
    ap.add_argument('--audience',default='开发者')
    ap.add_argument('--focus',default='')
    ap.add_argument('--refresh',action='store_true')
    q=Request.model_validate(vars(ap.parse_args())).model_dump()
    job={'id':uuid.uuid4().hex[:20],'request':q}
    run=Run(job,lambda j:print(j['log'][-1]['text']),threading.Event())
    idx=acquire(run)
    try:
        agents=Agents(run)
        s=investigate(run,agents,idx)
        m=plan_market(run,agents,idx,s)
        contract(run,s,m,idx);verify(run,idx)
        save(run.path/'study-log.json',{'calls':job['calls'],'log':job['log']})
        print(run.path/'brief.json')
    finally:idx.close()
if __name__=='__main__':main()
