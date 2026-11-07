"""Public-fill research diagnostics, NOT complete account PnL."""
import argparse,json
from datetime import datetime,timezone
from monitor import info
from discovery import connect,wallets
def summarize(fills):
 ordered=sorted(fills,key=lambda f:int(f.get('time',0)));closing=[];volume=0.;coins=set();timestamps=[]
 for f in ordered:
  try:
   coin=f['coin'];px=float(f['px']);sz=float(f['sz']);ts=int(f['time'])
   if px<=0 or sz<=0:continue
   volume+=px*sz;coins.add(coin);timestamps.append(ts)
   if str(f.get('dir','')).startswith('Close ') and 'closedPnl' in f:closing.append(float(f['closedPnl']))
  except (KeyError,ValueError,TypeError):continue
 wins=sum(x>0 for x in closing);losses=sum(x<0 for x in closing)
 gross_win=sum(x for x in closing if x>0);gross_loss=-sum(x for x in closing if x<0)
 pf=gross_win/gross_loss if gross_loss>0 else None
 curve=peak=dd=0.
 for x in closing:curve+=x;peak=max(peak,curve);dd=max(dd,peak-curve)
 return {'fills':len(ordered),'closed_fills':len(closing),'wins':wins,'losses':losses,
 'win_rate':round(wins/len(closing),4) if closing else None,'closed_pnl':round(sum(closing),4),
 'profit_factor':round(pf,4) if pf is not None else None,'realized_pnl_drawdown_usdc':round(dd,4),
 'volume_usdc':round(volume,2),'symbols':sorted(coins),'last_fill_ms':max(timestamps) if timestamps else None,
 'coverage_warning':'Fill-level closedPnl is not full account performance; no equity drawdown, funding or deposits included.'}
def score(s,now_ms=None):
 now_ms=int(datetime.now(timezone.utc).timestamp()*1000) if now_ms is None else now_ms
 if s['closed_fills']<30 or s['closed_pnl']<=0 or s['profit_factor'] is None or s['profit_factor']<1.3:return {'eligible':False,'score':0,'reason':'insufficient_closed_fills_or_profit_factor'}
 if s['last_fill_ms'] is None or now_ms-s['last_fill_ms']>7*86400000:return {'eligible':False,'score':0,'reason':'inactive'}
 pf=min(3,s['profit_factor']);activity=min(1,s['closed_fills']/100);win=s['win_rate'] or 0
 dd_ratio=s['realized_pnl_drawdown_usdc']/max(1,s['closed_pnl']+s['realized_pnl_drawdown_usdc'])
 points=round(30*(pf-1)/2+20*win+20*activity+30*max(0,1-dd_ratio),2)
 return {'eligible':points>=65,'score':points,'reason':'research_proxy_not_audited'}
def main():
 p=argparse.ArgumentParser();p.add_argument('--wallet',action='append');p.add_argument('--watchlist',action='store_true');p.add_argument('--input');p.add_argument('--output',default='wallet_scores.json');a=p.parse_args()
 addresses=list(dict.fromkeys((a.wallet or [])+(wallets(connect()) if a.watchlist else [])))
 if a.input:
  with open(a.input,encoding='utf8') as f:rows=json.load(f)
  s=summarize(rows);results=[{'wallet':'offline','metrics':s,'rating':score(s)}]
 else:
  if not addresses:p.error('Supply --wallet or --watchlist or --input')
  results=[]
  for w in addresses[:10]:
   try:
    rows=info({'type':'userFillsByTime','user':w,'startTime':int(datetime.now(timezone.utc).timestamp()*1000)-30*86400000,'aggregateByTime':False})
    s=summarize(rows);results.append({'wallet':w,'metrics':s,'rating':score(s)})
   except Exception as e:results.append({'wallet':w,'error':str(e)})
 with open(a.output,'w',encoding='utf8') as f:json.dump(results,f,ensure_ascii=False,indent=2)
 print(json.dumps(results,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
