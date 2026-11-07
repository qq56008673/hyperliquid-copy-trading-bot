"""Isolated paper ledgers and follower rankings; no exchange orders."""
import argparse
import json
import math
import sqlite3
from dataclasses import replace
from pathlib import Path
from config import SETTINGS
from discovery import validate
from v5_engine import SafePaperEngine

class Portfolio:
    def __init__(self, root='paper_wallets', cfg=SETTINGS):
        self.root=Path(root)
        self.root.mkdir(parents=True,exist_ok=True)
        self.cfg=cfg
        self.index=sqlite3.connect(self.root/'registry.db')
        self.index.row_factory=sqlite3.Row
        self.index.execute('CREATE TABLE IF NOT EXISTS registry(wallet TEXT PRIMARY KEY, enabled INTEGER NOT NULL DEFAULT 1, reason TEXT NOT NULL DEFAULT "", updated_at TEXT DEFAULT CURRENT_TIMESTAMP)')
        self.index.commit()

    def add(self,wallet):
        wallet=validate(wallet).lower()
        with self.index:
            self.index.execute('INSERT INTO registry(wallet,enabled,reason) VALUES (?,1,"") ON CONFLICT(wallet) DO UPDATE SET enabled=1,reason="",updated_at=CURRENT_TIMESTAMP',(wallet,))
        return wallet

    def engine(self,wallet):
        wallet=validate(wallet).lower()
        if not self.index.execute('SELECT 1 FROM registry WHERE wallet=?',(wallet,)).fetchone():
            raise ValueError('Unknown wallet; add first')
        return SafePaperEngine(replace(self.cfg,db_path=str(self.root/(wallet[2:]+'.db'))))

    def enabled(self,wallet):
        row=self.index.execute('SELECT enabled FROM registry WHERE wallet=?',(validate(wallet).lower(),)).fetchone()
        return bool(row and row['enabled'])

    def ranking(self,prices=None):
        results=[]
        for row in self.index.execute('SELECT wallet,enabled,reason FROM registry ORDER BY wallet'):
            engine=self.engine(row['wallet'])
            marks=engine.latest_prices()
            if prices: marks.update(prices)
            missing=[p['symbol'] for p in engine.positions() if p['symbol'] not in marks]
            eq=None if missing else engine.equity(marks)
            closed=engine.db.execute('SELECT pnl FROM events WHERE kind="close" ORDER BY id').fetchall()
            pnl=[float(x[0]) for x in closed]
            wins=sum(x>0 for x in pnl)
            losses=-sum(x for x in pnl if x<0)
            gains=sum(x for x in pnl if x>0)
            factor=(gains/losses if losses else None)
            results.append({'wallet':row['wallet'],'enabled':bool(row['enabled']),'reason':row['reason'],
                'equity':round(eq,4) if eq is not None else None,'missing_marks':missing,
                'net_return_pct':round((eq/self.cfg.starting_balance-1)*100,4) if eq is not None else None,
                'closed_trades':len(pnl),'win_rate_pct':round(wins/len(pnl)*100,2) if pnl else None,
                'profit_factor':round(factor,3) if factor is not None else None,
                'realized_pnl':round(sum(pnl),4),'open_positions':len(engine.positions())})
            engine.db.close()
        return sorted(results,key=lambda r:(r['net_return_pct'] is not None,r['net_return_pct'] if r['net_return_pct'] is not None else -math.inf),reverse=True)

    def review(self,min_closed=30,min_return_pct=-5.0,min_profit_factor=1.0):
        changes=[]
        for r in self.ranking():
            if not r['enabled'] or r['closed_trades']<min_closed or r['equity'] is None:
                continue
            reasons=[]
            if r['net_return_pct']<min_return_pct: reasons.append('poor_follow_return')
            if r['profit_factor'] is not None and r['profit_factor']<min_profit_factor: reasons.append('poor_profit_factor')
            if reasons:
                with self.index:
                    self.index.execute('UPDATE registry SET enabled=0,reason=?,updated_at=CURRENT_TIMESTAMP WHERE wallet=?',(','.join(reasons),r['wallet']))
                changes.append({'wallet':r['wallet'],'paused':True,'reason':reasons})
        return changes

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('action',choices=['add','ranking','review'])
    ap.add_argument('--wallet')
    ap.add_argument('--root',default='paper_wallets')
    args=ap.parse_args()
    p=Portfolio(args.root)
    if args.action=='add':
        if not args.wallet: ap.error('--wallet required')
        out={'added':p.add(args.wallet)}
    elif args.action=='review': out={'paused':p.review(),'ranking':p.ranking()}
    else: out={'ranking':p.ranking()}
    print(json.dumps(out,ensure_ascii=False,indent=2))
if __name__=='__main__': main()
