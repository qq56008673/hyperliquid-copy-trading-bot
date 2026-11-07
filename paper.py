"""Offline paper trading ledger. Never sends orders."""
import argparse,json,sqlite3
from datetime import datetime,timezone
from config import SETTINGS,Settings
def utcnow():return datetime.now(timezone.utc).isoformat()
class PaperEngine:
 def __init__(self,cfg:Settings=SETTINGS):
  if not cfg.paper:raise ValueError("Live trading unsupported")
  self.cfg=cfg;self.db=sqlite3.connect(cfg.db_path);self.db.row_factory=sqlite3.Row
  self.db.executescript("""CREATE TABLE IF NOT EXISTS account(id INTEGER PRIMARY KEY CHECK(id=1),cash REAL NOT NULL,realized REAL NOT NULL);
CREATE TABLE IF NOT EXISTS positions(id INTEGER PRIMARY KEY AUTOINCREMENT,symbol TEXT NOT NULL UNIQUE,side TEXT NOT NULL,qty REAL NOT NULL,entry REAL NOT NULL,stop REAL NOT NULL,margin REAL NOT NULL,opened_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT,ts TEXT NOT NULL,kind TEXT NOT NULL,symbol TEXT,pnl REAL NOT NULL DEFAULT 0,detail TEXT);""")
  self.db.execute("INSERT OR IGNORE INTO account VALUES(1,?,0)",(cfg.starting_balance,));self.db.commit()
 def cash(self):return float(self.db.execute("SELECT cash FROM account WHERE id=1").fetchone()[0])
 def positions(self):return [dict(r) for r in self.db.execute("SELECT * FROM positions ORDER BY id")]
 def day_pnl(self):
  day=datetime.now(timezone.utc).date().isoformat()
  return float(self.db.execute('SELECT COALESCE(SUM(pnl),0) FROM events WHERE kind IN ("fee","close") AND substr(ts,1,10)=?',(day,)).fetchone()[0])
 def equity(self,prices=None):
  prices=prices or {};result=self.cash()
  for p in self.positions():result+=(1 if p["side"]=="long" else -1)*p["qty"]*(prices.get(p["symbol"],p["entry"])-p["entry"])
  return result
 def open(self,symbol,side,price,signal_age=0):
  c=self.cfg
  if symbol not in c.allowed_symbols or side not in ("long","short"):raise ValueError("Symbol or side not allowed")
  if price<=0 or not 0<=signal_age<=c.max_signal_age_seconds:raise ValueError("Invalid price or stale signal")
  if len(self.positions())>=c.max_positions or any(p["symbol"]==symbol for p in self.positions()):raise ValueError("Position limit or duplicate")
  if self.day_pnl()<=-c.starting_balance*c.daily_loss_limit:raise ValueError("Daily circuit breaker")
  risk=c.stop_pct+2*(c.taker_fee+c.slippage)
  notional=min(min(c.starting_balance,self.equity())*c.risk_per_trade/risk,max(0,self.cash())*c.max_leverage*0.5)
  if notional<=0:raise ValueError("Insufficient paper collateral")
  entry=price*(1+c.slippage if side=="long" else 1-c.slippage)
  qty=notional/entry;margin=notional/c.max_leverage;fee=notional*c.taker_fee
  stop=entry*(1-c.stop_pct if side=="long" else 1+c.stop_pct)
  with self.db:
   self.db.execute("INSERT INTO positions(symbol,side,qty,entry,stop,margin,opened_at) VALUES(?,?,?,?,?,?,?)",(symbol,side,qty,entry,stop,margin,utcnow()))
   self.db.execute("UPDATE account SET cash=cash-? WHERE id=1",(fee,))
   self.db.execute("INSERT INTO events(ts,kind,symbol,pnl,detail) VALUES(?,?,?,?,?)",(utcnow(),"fee",symbol,-fee,"entry fee"))
  return {"symbol":symbol,"side":side,"entry":round(entry,6),"notional":round(notional,2),"margin":round(margin,2),"stop":round(stop,6),"fee":round(fee,4)}
 def close(self,symbol,price,reason="manual"):
  if price<=0:raise ValueError("Price must be positive")
  row=self.db.execute("SELECT * FROM positions WHERE symbol=?",(symbol,)).fetchone()
  if not row:raise ValueError("Position not found")
  p=dict(row);exit_px=price*(1-self.cfg.slippage if p["side"]=="long" else 1+self.cfg.slippage)
  gross=(1 if p["side"]=="long" else -1)*p["qty"]*(exit_px-p["entry"])
  fee=p["qty"]*exit_px*self.cfg.taker_fee;net=gross-fee
  with self.db:
   self.db.execute("DELETE FROM positions WHERE id=?",(p["id"],))
   self.db.execute("UPDATE account SET cash=cash+?,realized=realized+? WHERE id=1",(net,net))
   self.db.execute("INSERT INTO events(ts,kind,symbol,pnl,detail) VALUES(?,?,?,?,?)",(utcnow(),"close",symbol,net,reason))
  return {"symbol":symbol,"reason":reason,"gross":round(gross,4),"exit_fee":round(fee,4),"net_close":round(net,4)}
 def mark(self,prices):
  closed=[]
  for p in self.positions():
   if p["symbol"] not in prices:continue
   px=prices[p["symbol"]]
   if (p["side"]=="long" and px<=p["stop"]) or (p["side"]=="short" and px>=p["stop"]):closed.append(self.close(p["symbol"],px,"stop"))
  return {"closed":closed,"equity":round(self.equity(prices),4),"daily_realized_pnl":round(self.day_pnl(),4)}
 def status(self):return {"paper":True,"cash":round(self.cash(),4),"equity_at_entry_marks":round(self.equity(),4),"daily_realized_pnl":round(self.day_pnl(),4),"positions":self.positions()}
def main():
 ap=argparse.ArgumentParser();ap.add_argument("action",choices=["status","open","close","mark"]);ap.add_argument("--symbol",default="BTC");ap.add_argument("--side",choices=["long","short"],default="long");ap.add_argument("--price",type=float,default=100);ap.add_argument("--age",type=float,default=0);ap.add_argument("--db",default=SETTINGS.db_path)
 a=ap.parse_args();from dataclasses import replace
 engine=PaperEngine(replace(SETTINGS,db_path=a.db))
 result=engine.open(a.symbol,a.side,a.price,a.age) if a.action=="open" else engine.close(a.symbol,a.price) if a.action=="close" else engine.mark({a.symbol:a.price}) if a.action=="mark" else engine.status()
 print(json.dumps(result,indent=2))
if __name__=="__main__":main()
