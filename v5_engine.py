"""Additional safety layer for PAPER-only execution; no exchange order methods."""
import time
from datetime import datetime, timezone
from paper import PaperEngine, utcnow

class SafePaperEngine(PaperEngine):
    def __init__(self, cfg=None):
        from config import SETTINGS
        super().__init__(cfg or SETTINGS)
        self.db.executescript('''
          CREATE TABLE IF NOT EXISTS price_marks(symbol TEXT PRIMARY KEY,price REAL NOT NULL,updated_at INTEGER NOT NULL);
          CREATE TABLE IF NOT EXISTS position_owners(symbol TEXT PRIMARY KEY,wallet TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS daily_baselines(day TEXT PRIMARY KEY,equity REAL NOT NULL);
          CREATE TABLE IF NOT EXISTS processed_ws(wallet TEXT NOT NULL,tid TEXT NOT NULL,ts INTEGER NOT NULL,PRIMARY KEY(wallet,tid,ts));
        ''')
        self.db.commit()

    def latest_prices(self, max_age=90):
        now=int(time.time())
        return {r['symbol']:r['price'] for r in self.db.execute('SELECT * FROM price_marks') if now-r['updated_at']<=max_age}

    def update_prices(self, prices):
        now=int(time.time())
        with self.db:
            for s,p in prices.items():
                if s in self.cfg.allowed_symbols and isinstance(p,(float,int)) and 0<p<float('inf'):
                    self.db.execute('INSERT OR REPLACE INTO price_marks VALUES (?,?,?)',(s,float(p),now))
        return self.mark(self.latest_prices())

    def daily_drawdown(self):
        day=datetime.now(timezone.utc).date().isoformat()
        prices=self.latest_prices()
        equity=self.equity(prices)
        row=self.db.execute('SELECT equity FROM daily_baselines WHERE day=?',(day,)).fetchone()
        if row is None:
            with self.db:self.db.execute('INSERT OR IGNORE INTO daily_baselines VALUES (?,?)',(day,equity))
            row=self.db.execute('SELECT equity FROM daily_baselines WHERE day=?',(day,)).fetchone()
        return float(row['equity'])-equity

    def open_for(self,wallet,symbol,side,price,signal_age=0):
        if self.daily_drawdown()>=self.cfg.starting_balance*self.cfg.daily_loss_limit:
            raise ValueError('Daily equity drawdown circuit breaker')
        if symbol not in self.latest_prices():
            raise ValueError('Fresh market mark required')
        result=super().open(symbol,side,price,signal_age)
        with self.db:self.db.execute('INSERT INTO position_owners VALUES (?,?)',(symbol,wallet.lower()))
        return result

    def close_fraction(self,symbol,price,fraction=1.0,wallet=None,reason='source_close'):
        if not 0<fraction<=1:raise ValueError('Invalid close fraction')
        row=self.db.execute('SELECT * FROM positions WHERE symbol=?',(symbol,)).fetchone()
        if row is None:raise ValueError('Position not found')
        owner=self.db.execute('SELECT wallet FROM position_owners WHERE symbol=?',(symbol,)).fetchone()
        if wallet is not None and (owner is None or owner['wallet']!=wallet.lower()):
            raise ValueError('Signal wallet does not own paper position')
        if fraction==1:
            result=self.close(symbol,price,reason)
            with self.db:self.db.execute('DELETE FROM position_owners WHERE symbol=?',(symbol,))
            return result
        p=dict(row);exit_px=price*(1-self.cfg.slippage if p['side']=='long' else 1+self.cfg.slippage)
        qty=p['qty']*fraction
        gross=(1 if p['side']=='long' else -1)*qty*(exit_px-p['entry'])
        fee=qty*exit_px*self.cfg.taker_fee
        net=gross-fee
        with self.db:
            self.db.execute('UPDATE positions SET qty=qty-?,margin=margin*(1-?) WHERE id=?',(qty,fraction,p['id']))
            self.db.execute('UPDATE account SET cash=cash+?,realized=realized+? WHERE id=1',(net,net))
            self.db.execute('INSERT INTO events(ts,kind,symbol,pnl,detail) VALUES (?,?,?,?,?)',(utcnow(),'close',symbol,net,reason+'_partial'))
        return {'symbol':symbol,'closed_fraction':fraction,'net_close':round(net,4)}

    def check_risk(self):
        prices=self.latest_prices()
        stopped=self.mark(prices)
        with self.db:
            for closed in stopped['closed']:
                self.db.execute('DELETE FROM position_owners WHERE symbol=?',(closed['symbol'],))
        if self.daily_drawdown()>=self.cfg.starting_balance*self.cfg.daily_loss_limit:
            for p in self.positions():
                if p['symbol'] in prices:
                    self.close_fraction(p['symbol'],prices[p['symbol']],reason='daily_equity_halt')
            return {'halted':True,'stop_result':stopped}
        return {'halted':False,'stop_result':stopped}
