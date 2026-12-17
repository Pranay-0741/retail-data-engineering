"""Expand the existing warehouse without overwriting existing outlets."""
from pathlib import Path
from time import perf_counter
import argparse
import shutil
import pandas as pd
from db import get_connection
from etl import get_registered_outlets, process_file

ROOT = Path(__file__).resolve().parents[1]
SCALE = ROOT / 'data' / 'scale_test'
COLS = ['outlet_id','outlet_name','country','region','timezone','source_path','collection_interval_hours','collection_time_local','operating_days','activation_date','is_active']

def query(sql, args=()):
    c = get_connection(); cur = c.cursor()
    try:
        cur.execute(sql,args); return cur.fetchall()
    finally:
        cur.close(); c.close()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--mode', choices=['expand','duplicates'], default='expand')
    args = parser.parse_args()
    assert query('SELECT DATABASE()')[0][0] == 'retail_dw', 'Wrong database'
    config = pd.read_csv(SCALE/'outlet_config.csv', dtype=str, keep_default_na=False)
    assert len(config)==500 and config.outlet_id.nunique()==500
    existing = dict(query('SELECT outlet_id, source_path FROM dim_outlet'))
    assert set(existing) <= set(config.outlet_id), 'Unexpected existing outlet IDs'
    new = config[~config.outlet_id.isin(existing)].copy()
    # Existing baseline paths are preserved; new paths use the normal source directory.
    for oid in new.outlet_id:
        src = SCALE/'sources'/oid/'historical.csv'
        df = pd.read_csv(src, dtype=str)
        assert len(df)==730 and set(df.outlet_id)=={oid} and df.business_date.nunique()==730
        dest = ROOT/'data'/'sources'/oid/'historical.csv'
        dest.parent.mkdir(parents=True,exist_ok=True)
        if dest.exists() and dest.read_bytes()!=src.read_bytes():
            raise RuntimeError(f'Conflicting source file: {dest}')
        shutil.copyfile(src,dest)
    if args.mode=='duplicates' and len(new):
        raise RuntimeError('Complete expansion first')
    if len(new):
        new['source_path'] = new.outlet_id.map(lambda x: f'data/sources/{x}')
        c=get_connection(); cur=c.cursor()
        try:
            cur.executemany('INSERT INTO dim_outlet ('+','.join(COLS)+') VALUES ('+','.join(['%s']*len(COLS))+')',list(new[COLS].itertuples(index=False,name=None)))
            c.commit()
        except Exception:
            c.rollback(); raise
        finally:
            cur.close(); c.close()
    outlets=get_registered_outlets()
    assert len(outlets)==500, 'Expected 500 active outlets'
    # Process only new expansion cohort; on reruns detect it by baseline ID set.
    baseline=pd.read_csv(ROOT/'data'/'outlet_config.csv',dtype=str)
    protected=set(baseline.outlet_id)|{'IND005'}
    cohort=[o for o in outlets if o['outlet_id'] not in protected]
    assert len(cohort)==443, 'Unexpected expansion cohort'
    before=query('SELECT COUNT(*) FROM fact_outlet_daily')[0][0]
    totals={k:0 for k in ('read','inserted','updated','skipped','rejected')}
    bad=[]; start=perf_counter()
    for o in cohort:
        path=ROOT/o['source_path']/'historical.csv'
        status, stats=process_file(o,path,mode='MANUAL',triggered_by='scale_'+args.mode)
        for k in totals: totals[k]+=stats.get(k,0)
        if status not in ('SUCCESS','DUPLICATE'): bad.append((o['outlet_id'],status))
        print(o['outlet_id'],status,stats,flush=True)
    elapsed=perf_counter()-start
    after=query('SELECT COUNT(*) FROM fact_outlet_daily')[0][0]
    print('REGISTERED OUTLETS:',len(outlets))
    print('NEW CONFIGURATIONS:',len(new))
    print('FILES PROCESSED:',len(cohort))
    print('TOTALS:',totals)
    print('FAILED OR REJECTED BATCHES:',bad)
    print('FACT ROWS BEFORE:',before,'AFTER:',after)
    print(f'ELAPSED SECONDS: {elapsed:.3f}')
    print(f'ROWS READ PER SECOND: {totals["read"]/elapsed:.2f}')
    print(f'ROWS INSERTED PER SECOND: {totals["inserted"]/elapsed:.2f}')
    assert not bad and totals['rejected']==0
    assert totals['read']==323390 and totals['inserted']+totals['skipped']==323390
    assert after-before==totals['inserted']
    if args.mode=='duplicates': assert totals['inserted']==0 and totals['skipped']==323390
    assert query("SELECT COUNT(*) FROM fact_outlet_daily WHERE business_date BETWEEN '2025-01-01' AND '2026-12-31'")[0][0]==364270
    print('BENCHMARK PASSED')

if __name__=='__main__': main()
