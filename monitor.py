"""Read-only Hyperliquid fill monitor. No signing or order endpoints."""
import argparse,json,re,time,urllib.request
from paper import PaperEngine
API='https://api.hyperliquid.xyz/info'
ADDRESS=re.compile(r'^0x[a-fA-F0-9]{40}$')
def info(payload):
 req=urllib.request.Request(API,data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'},method='POST')
 with urllib.request.urlopen(req,timeout=12) as resp:return json.load(resp)
def init_seen(db):
 db.execute('CREATE TABLE IF NOT EXISTS observed_fills(wallet TEXT,coin TEXT,tid TEXT,ts INTEGER,PRIMARY KEY(wallet,coin,tid,ts))');db.commit()
def process(wallet,fills,mids,ledger,allow_open=True,now_ms=None):
 now_ms=int(time.time()*1000) if now_ms is None else now_ms
 out=[]
 for f in sorted(fills,key=lambda x:int(x['time'])):
  coin=f.get('coin')
  if coin not in ('BTC','ETH','SOL'):continue
  ts=int(f['time']);tid=str(f['tid'])
  if ledger.db.execute('SELECT 1 FROM observed_fills WHERE wallet=? AND coin=? AND tid=? AND ts=?',(wallet,coin,tid,ts)).fetchone():continue
  with ledger.db:ledger.db.execute('INSERT INTO observed_fills VALUES (?,?,?,?)',(wallet,coin,tid,ts))
  direction=f.get('dir','');price=float(mids.get(coin,0));age=(now_ms-ts)/1000
  record={'wallet':wallet,'coin':coin,'direction':direction,'age_seconds':round(age,2),'action':'ignored'}
  if price<=0 or age<0 or age>ledger.cfg.max_signal_age_seconds:record['reason']='stale_or_missing_price'
  elif direction.startswith('Open ') and allow_open:
   side='long' if direction=='Open Long' else 'short' if direction=='Open Short' else None
   if side:
    try:record['paper_result']=ledger.open(coin,side,price,age);record['action']='paper_open'
    except ValueError as e:record['reason']=str(e)
  elif direction.startswith('Close ') or direction.startswith('Liquidated'):
   pos=next((p for p in ledger.positions() if p['symbol']==coin),None)
   if pos:
    try:record['paper_result']=ledger.close(coin,price,'source_close');record['action']='paper_close'
    except ValueError as e:record['reason']=str(e)
  out.append(record)
 return out
def run(wallets,interval=15):
 if not wallets or len(wallets)>10 or any(not ADDRESS.fullmatch(w) for w in wallets):raise ValueError('Provide 1–10 valid public 0x addresses')
 ledger=PaperEngine();init_seen(ledger.db);seeded=set()
 print('PAPER ONLY. First poll seeds observed fills; no historical trades.',flush=True)
 while True:
  try:
   mids=info({'type':'allMids'});prices={s:float(mids[s]) for s in ledger.cfg.allowed_symbols if s in mids}
   print(json.dumps({'mark':ledger.mark(prices)}),flush=True)
   for wallet in wallets:
    fills=info({'type':'userFills','user':wallet,'aggregateByTime':False})
    if wallet not in seeded:
     process(wallet,fills,mids,ledger,allow_open=False);seeded.add(wallet)
     print(json.dumps({'wallet':wallet,'seeded':len(fills)}),flush=True)
    else:
     for event in process(wallet,fills,mids,ledger):print(json.dumps(event),flush=True)
  except (OSError,ValueError,KeyError) as exc:print(json.dumps({'error':str(exc),'retry_seconds':interval}),flush=True)
  time.sleep(interval)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--wallet',action='append',default=[]);p.add_argument('--watchlist',action='store_true');p.add_argument('--interval',type=int,default=15);a=p.parse_args()
 from discovery import connect,wallets as saved_wallets
 selected=list(dict.fromkeys([w.lower() for w in a.wallet]+(saved_wallets(connect()) if a.watchlist else [])))
 run(selected,max(15,a.interval))
