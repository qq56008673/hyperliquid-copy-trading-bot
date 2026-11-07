"""V6 read-only WebSocket observer; independent simulated wallet ledgers."""
import argparse,asyncio,json,time
from discovery import connect,wallets,validate
from v6_portfolio import Portfolio

class WalletRouter:
 def __init__(self,portfolio):self.portfolio=portfolio
 def handle(self,wallet,fill,now_ms=None):
  from ws_paper import handle_fill
  if not self.portfolio.enabled(wallet):return "paused"
  engine=self.portfolio.engine(wallet)
  try:return handle_fill(engine,wallet,fill,now_ms)
  finally:engine.db.close()

async def watch_multi(addresses,portfolio):
 from monitor import info
 from websockets.asyncio.client import connect as ws_connect
 router=WalletRouter(portfolio)
 while True:
  try:
   async with ws_connect("wss://api.hyperliquid.xyz/ws",ping_interval=20,ping_timeout=20) as ws:
    for wallet in addresses:await ws.send(json.dumps({"method":"subscribe","subscription":{"type":"userFills","user":wallet}}))
    for wallet in addresses:
     engine=portfolio.engine(wallet)
     try:
      for fill in info({"type":"userFills","user":wallet,"aggregateByTime":False}):
       if fill.get("tid") is not None and fill.get("time") is not None:
        with engine.db:engine.db.execute("INSERT OR IGNORE INTO processed_ws VALUES(?,?,?)",(wallet,str(fill["tid"]),int(fill["time"])))
     finally:engine.db.close()
    last_mark=0
    while True:
     try:raw=await asyncio.wait_for(ws.recv(),timeout=2)
     except asyncio.TimeoutError:raw=None
     if time.monotonic()-last_mark>=2:
      mids=info({"type":"allMids"})
      for wallet in addresses:
       engine=portfolio.engine(wallet)
       try:
        engine.update_prices({s:float(mids[s]) for s in engine.cfg.allowed_symbols if s in mids})
        engine.check_risk()
       finally:engine.db.close()
      last_mark=time.monotonic()
     if raw is None:continue
     event=json.loads(raw)
     if event.get("channel")!="userFills":continue
     payload=event.get("data") or {}
     if not isinstance(payload,dict):continue
     wallet=str(payload.get("user","")).lower()
     if wallet not in addresses:continue
     for fill in payload.get("fills",[]):print(json.dumps({"wallet":wallet,"result":router.handle(wallet,fill)}),flush=True)
  except Exception as exc:
   print(json.dumps({"warning":str(exc),"retry_seconds":5}),flush=True)
   await asyncio.sleep(5)
def main():
 p=argparse.ArgumentParser();p.add_argument("--watchlist",action="store_true");p.add_argument("--wallet",action="append",default=[]);p.add_argument("--root",default="paper_wallets");a=p.parse_args()
 addresses=[validate(w).lower() for w in a.wallet]
 if a.watchlist:addresses+=wallets(connect())
 addresses=list(dict.fromkeys(addresses))
 if not 1<=len(addresses)<=10:p.error("1..10 public wallets required")
 portfolio=Portfolio(a.root)
 for wallet in addresses:portfolio.add(wallet)
 asyncio.run(watch_multi(addresses,portfolio))
if __name__=="__main__":main()
