"""Reconstruct the 57-passage reference trial with original and semantic filling."""
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE),str(ROOT/'src'),str(HERE/'knowledge')]
from corpus import read
from northstar_agent_memory import analogy
from local_model import run
from judge import request, revised_request, project


def material(path, size):
    library = read(path)['corpora'][str(size)]
    cards = library['cards']
    for entry in library['cases']:
        case = entry.copy()
        orders = case.pop('orders')
        if case['anchor'] or (size != 57 and not case['group'].startswith('new')):
            continue
        yield case, {method:[dict(cards[k],recorded_at=None) for k in orders[key]]
                     for method,key in (('hash','product'),('fill','fill_e5'))}


def main(opts):
    data = list(material(opts.corpus,opts.size))
    if opts.check:
        prior=read(opts.check)['cases']
        for case, orders in data:
            group={'original':'Q','variant':'alts','literal':'literal'}.get(case['group'])
            if group:
                for method, original in (('hash','product'),('fill','fill_e5')):
                    key=case['id'].split('-')[0]
                    if [r['source_id'] for r in orders[method]]!=prior[group][key]['orders'][original]:
                        print('different order from external review',key,group,method)
    print('verified inputs',len(data),flush=True)
    records = []
    with opts.out.open('x',encoding='utf8',newline='\n') as log, run(opts.directory,records.append,44,revised=opts.revised) as infer:
        for case, orders in data:
            for method, rows in orders.items():
                if method not in opts.methods:
                    continue
                q = case['query']
                packet = analogy.packet(q,rows)
                result = project(packet,infer(revised_request(packet))) if opts.revised else infer(request(packet))
                shown = analogy.resolve(rows,None,result)
                chosen = [r['source_id'] for r in shown['items']]
                item=dict(case=case,method=method,window=[r['source_id'] for r in rows],
                          raw=records.pop(),shown=shown,exact=sorted(chosen)==sorted(case['want']))
                print(json.dumps(item,ensure_ascii=False),file=log,flush=True)
                print(method,case['id'],shown['status'],chosen,item['exact'],item['raw']['seconds'],
                      item['raw'].get('error',''),flush=True)
                if item['raw'].get('error') and 'output' not in item['raw']:
                    raise RuntimeError('local backend error')


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--directory',type=Path,required=True)
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--corpus',type=Path,default=HERE/'knowledge/baseline.json')
    ap.add_argument('--size',type=int,default=57)
    ap.add_argument('--revised',action='store_true')
    ap.add_argument('--check',type=Path)
    ap.add_argument('--methods',nargs='+',default=['hash','fill'])
    main(ap.parse_args())
