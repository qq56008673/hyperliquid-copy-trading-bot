"""Public leaderboard candidate discovery + local manual watchlist. Read-only."""
import argparse
import json
import re
import sqlite3
import time
import urllib.request
from pathlib import Path

LEADERBOARD = 'https://stats-data.hyperliquid.xyz/Mainnet/leaderboard'
ADDRESS = re.compile(r'^0x[0-9a-fA-F]{40}$')

def connect(path='paper.db'):
    db = sqlite3.connect(path)
    db.execute('CREATE TABLE IF NOT EXISTS watchlist (address TEXT PRIMARY KEY, source TEXT NOT NULL, score REAL, updated_at INTEGER NOT NULL)')
    db.commit()
    return db

def validate(address):
    if not ADDRESS.fullmatch(address):
        raise ValueError('Expected a 0x address followed by exactly 40 hex characters')
    return address.lower()

def add(db, address, source='manual', score=None):
    address = validate(address)
    if source not in ('manual', 'auto'):
        raise ValueError('Invalid source')
    db.execute('INSERT INTO watchlist VALUES (?,?,?,?) ON CONFLICT(address) DO UPDATE SET source=CASE WHEN watchlist.source="manual" THEN "manual" ELSE excluded.source END, score=COALESCE(excluded.score,watchlist.score),updated_at=excluded.updated_at', (address,source,score,int(time.time())))
    db.commit()
    return address

def wallets(db, limit=10):
    return [r[0] for r in db.execute('SELECT address FROM watchlist ORDER BY CASE source WHEN "manual" THEN 0 ELSE 1 END, score DESC, address LIMIT ?', (limit,))]

def remove(db, address):
    db.execute('DELETE FROM watchlist WHERE address=?', (validate(address),))
    db.commit()

def num(v):
    try: return float(v)
    except (ValueError, TypeError): return 0.0

def evaluate(row):
    """Heuristic prefilter, NOT audited risk-adjusted wallet performance."""
    addr = row.get('ethAddress', '')
    if not ADDRESS.fullmatch(addr): return None
    perf = dict(row.get('windowPerformances') or [])
    month, week = perf.get('month', {}), perf.get('week', {})
    pnl, roi, volume = num(month.get('pnl')), num(month.get('roi')), num(month.get('vlm'))
    week_pnl = num(week.get('pnl'))
    account = num(row.get('accountValue'))
    if pnl <= 0 or week_pnl <= 0 or volume < 10000 or account < 1000 or roi <= 0 or roi > 3:
        return None
    score = min(30, 10 * __import__('math').log10(1 + pnl)) + min(25, roi * 25) + min(20, __import__('math').log10(1 + volume) * 3) + min(15, __import__('math').log10(1 + account) * 3) + 10
    return {'address':addr.lower(), 'score':round(score,2),'month_pnl':pnl,'month_roi':roi,'month_volume':volume,'week_pnl':week_pnl,'account_value':account}

def select(rows, count=10):
    ranked = [x for row in rows if (x := evaluate(row)) is not None]
    ranked.sort(key=lambda x:(-x['score'],x['address']))
    return ranked[:count]

def fetch(timeout=35):
    req=urllib.request.Request(LEADERBOARD,headers={'User-Agent':'HyperliquidPaperResearch/0.3'})
    with urllib.request.urlopen(req,timeout=timeout) as r:
        data=json.load(r)
    if not isinstance(data,dict) or not isinstance(data.get('leaderboardRows'),list):
        raise ValueError('Unexpected leaderboard schema')
    return data['leaderboardRows']

def main():
    p=argparse.ArgumentParser(description='Read-only candidate wallet discovery')
    p.add_argument('--db',default='paper.db')
    sub=p.add_subparsers(dest='command',required=True)
    a=sub.add_parser('add');a.add_argument('address')
    a=sub.add_parser('remove');a.add_argument('address')
    sub.add_parser('list')
    a=sub.add_parser('discover');a.add_argument('--count',type=int,default=10);a.add_argument('--input',help='Optional saved leaderboard JSON for offline use')
    args=p.parse_args(); db=connect(args.db)
    if args.command=='add': print('Added',add(db,args.address))
    elif args.command=='remove': remove(db,args.address);print('Removed')
    elif args.command=='list':
        for row in db.execute('SELECT address,source,score FROM watchlist ORDER BY source DESC,score DESC'):print(*row)
    else:
        if not 1<=args.count<=10: p.error('count must be 1..10')
        data=json.loads(Path(args.input).read_text()) if args.input else {'leaderboardRows':fetch()}
        picks=select(data['leaderboardRows'],args.count)
        for item in picks:
            add(db,item['address'],'auto',item['score'])
            print(json.dumps(item))
        print('Selected candidates are NOT verified profitable or safe to copy. Review fills and drawdowns before enabling signals.')

if __name__=='__main__': main()
