# Deployment checklist — paper only

This repository is research software, not a production execution system. Never put private keys, seed phrases or exchange API trading keys in this repository.

## CI
- [ ] Open GitHub Actions and confirm **Paper-only CI** succeeds for Python 3.11 and 3.12
- [ ] Confirm no GitHub Actions failures or missing dependencies
- [ ] Confirm all modules import and tests pass on the GitHub checkout

## Local / VM
```bash
git clone https://github.com/qq56008673/hyperliquid-copy-trading-bot.git
cd hyperliquid-copy-trading-bot
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python -m unittest discover -v -p 'test_*.py'
python healthcheck.py
python v6_portfolio.py add --wallet 0xYOUR_PUBLIC_ADDRESS
python ws_paper_v6.py --watchlist
```

Second terminal:
```bash
. .venv/bin/activate
streamlit run dashboard.py --server.address 127.0.0.1 --server.port 8501
```

Access through SSH forwarding rather than publicly exposing the dashboard. Use a separate unprivileged OS user and a persistent data volume for `paper_wallets/`. Back up SQLite databases with SQLite backup API or `sqlite3 .backup` (not by copying active WAL files blindly).

## Critical caveats
- CI checks syntax and offline simulations; it does **not** prove exchange WebSocket payload compatibility, reliable event replay, true slippage or liquidation modelling.
- Realized-PnL charts are not complete mark-to-market equity charts.
- Daily circuit breakers must be tested for missed prices, open positions and restarts.
- Do not activate real trading or connect wallets.
