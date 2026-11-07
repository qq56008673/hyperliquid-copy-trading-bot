"""Read-only Hyperliquid WebSocket -> paper simulation."""
import argparse,asyncio,json,time
from discovery import connect,wallets,validate
from v5_engine import SafePaperEngine
from monitor import info
def handle_fill(engine,wallet,fill,now_ms=None):
 now_ms=int(time.time()*1000) if now_ms is None else now_ms
 coin=fill.get('coin');direction=fill.get('dir','');ts=int(fill.get('time',0));tid=str(fill.get('tid',''))
 if coin not in engine.cfg.allowed_symbols or not tid or not ts:return 'ignored'
 if engine.db.execute('SELECT 1 FROM processed_ws WHERE wallet=? AND tid=? AND ts=?',(wallet,tid,ts)).fetchone():return 'duplicate'
 with engine.db:engine.db.execute('INSERT INTO processed_ws VALUES (?,?,?)',(wallet,tid,ts))
 age=(now_ms-ts)/1000
 if age<0 or age>engine.cfg.max_signal_age_seconds:return 'stale'
 price=engine.latest_prices().get(coin)
 if not price:return 'no_fresh_mark'
 try:
  if direction in ('Open Long','Open Short'):
   engine.open_for(wallet,coin,'long' if direction=='Open Long' else 'short',price,age)
   return 'paper_open'
  if direction in ('Close Long','Close Short'):
   pos=next((p for p in engine.positions() if p['symbol']==coin),None)
   if not pos:return 'no_position'
   engine.close_fraction(coin,price,1.0,wallet,'source_close')
   return 'paper_close'
 except ValueError as exc:return 'rejected:'+str(exc)
 return 'ignored'
async def watch(addresses,engine):
 from websockets.asyncio.client import connect as ws_connect
 while True:
  try:
   async with ws_connect('wss://api.hyperliquid.xyz/ws',ping_interval=20,ping_timeout=20) as ws:
    for wallet in addresses:await ws.send(json.dumps({'method':'subscribe','subscription':{'type':'userFills','user':wallet}}))
    for wallet in addresses:
     for f in info({'type':'userFills','user':wallet,'aggregateByTime':False}):
      if f.get('tid') is not None and f.get('time') is not None:
       with engine.db:engine.db.execute('INSERT OR IGNORE INTO processed_ws VALUES (?,?,?)',(wallet,str(f['tid']),int(f['time'])))
    last_price=0
    while True:
     try:raw=await asyncio.wait_for(ws.recv(),timeout=2)
     except asyncio.TimeoutError:raw=None
     if time.monotonic()-last_price>=2:
      mids=info({'type':'allMids'})
      engine.update_prices({s:float(mids[s]) for s in engine.cfg.allowed_symbols if s in mids})
      print(json.dumps({'risk':engine.check_risk()}),flush=True);last_price=time.monotonic()
     if raw is None:continue
     data=json.loads(raw)
     if data.get('channel')!='userFills':continue
     payload=data.get('data') or {}
     if not isinstance(payload,dict):continue
     wallet=str(payload.get('user','')).lower()
     if wallet not in addresses:continue
     for fill in payload.get('fills',[]):print(json.dumps({'wallet':wallet,'coin':fill.get('coin'),'result':handle_fill(engine,wallet,fill)}),flush=True)
  except Exception as exc:
   print(json.dumps({'warning':str(exc),'retry_seconds':5}),flush=True);await asyncio.sleep(5)
def main():
 p=argparse.ArgumentParser();p.add_argument('--wallet',action='append',default=[]);p.add_argument('--watchlist',action='store_true');a=p.parse_args()
 addresses=list(dict.fromkeys([validate(w) for w in a.wallet]+(wallets(connect()) if a.watchlist else [])))
 if not 1<=len(addresses)<=10:p.error('1..10 public wallets required')
 asyncio.run(watch([w.lower() for w in addresses],SafePaperEngine()))
if __name__=='__main__':main()
