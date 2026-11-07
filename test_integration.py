"""Offline integration smoke tests for GitHub checkout."""
import tempfile
import time
import unittest
from dataclasses import replace
from pathlib import Path
from config import SETTINGS
from discovery import add,connect,wallets
from healthcheck import check
from paper import PaperEngine
from scoring import summarize,score
from v5_engine import SafePaperEngine
from v6_portfolio import Portfolio
from ws_paper import handle_fill
from ws_paper_v6 import WalletRouter
A='0x'+'a'*40
B='0x'+'b'*40
class IntegrationTests(unittest.TestCase):
 def test_live_disabled(self):
  with tempfile.TemporaryDirectory() as d:
   with self.assertRaises(ValueError):PaperEngine(replace(SETTINGS,paper=False,db_path=d+'/x.db'))
 def test_paper_persistence(self):
  with tempfile.TemporaryDirectory() as d:
   cfg=replace(SETTINGS,db_path=d+'/x.db')
   e=PaperEngine(cfg);e.open('BTC','long',100000);e.db.close()
   e=PaperEngine(cfg);self.assertEqual(e.positions()[0]['symbol'],'BTC');e.db.close()
 def test_watchlist(self):
  with tempfile.TemporaryDirectory() as d:
   db=connect(d+'/x.db');add(db,A);self.assertEqual(wallets(db),[A]);db.close()
 def test_scoring_empty(self):
  self.assertFalse(score(summarize([]))['eligible'])
 def test_websocket_dedupe(self):
  with tempfile.TemporaryDirectory() as d:
   e=SafePaperEngine(replace(SETTINGS,db_path=d+'/x.db'));e.update_prices({'BTC':100000})
   f={'coin':'BTC','dir':'Open Long','tid':123,'time':int(time.time()*1000)}
   self.assertEqual(handle_fill(e,A,f),'paper_open')
   self.assertEqual(handle_fill(e,A,f),'duplicate');e.db.close()
 def test_isolation(self):
  with tempfile.TemporaryDirectory() as d:
   p=Portfolio(d)
   for w in (A,B):
    p.add(w);e=p.engine(w);e.update_prices({'BTC':100000});e.open_for(w,'BTC','long',100000);e.db.close()
   e=p.engine(A);e.close_fraction('BTC',101000,wallet=A);e.db.close()
   e=p.engine(B);self.assertEqual(len(e.positions()),1);e.db.close()
   self.assertEqual(len(p.ranking()),2);p.index.close()
 def test_paused_wallet(self):
  with tempfile.TemporaryDirectory() as d:
   p=Portfolio(d);p.add(A)
   p.index.execute('UPDATE registry SET enabled=0 WHERE wallet=?',(A,));p.index.commit()
   self.assertEqual(WalletRouter(p).handle(A,{'coin':'BTC'}),'paused');p.index.close()
 def test_healthcheck_empty(self):
  with tempfile.TemporaryDirectory() as d:
   r=check(d);self.assertTrue(r['risk_parameters_ok']);self.assertFalse(r['registry_exists'])
 def test_healthcheck_corrupt(self):
  with tempfile.TemporaryDirectory() as d:
   Path(d,'registry.db').write_bytes(b'not sqlite')
   self.assertTrue(check(d)['database_errors'])
if __name__=='__main__':unittest.main()
