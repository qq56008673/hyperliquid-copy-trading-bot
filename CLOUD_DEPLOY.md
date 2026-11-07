# Cloud deployment (paper only)

Python 3.10+ on a Linux VM. No wallet connection, keys or live orders.

```bash
git clone https://github.com/qq56008673/hyperliquid-copy-trading-bot.git
cd hyperliquid-copy-trading-bot
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m unittest discover -p 'test_*.py'
python v6_portfolio.py add --wallet 0xYOUR_PUBLIC_WALLET_ADDRESS
python ws_paper_v6.py --watchlist
```

In a second shell:

```bash
source .venv/bin/activate
streamlit run dashboard.py --server.address 127.0.0.1 --server.port 8501
```

Use SSH forwarding `ssh -L 8501:127.0.0.1:8501 user@your-vm`. Do not expose Streamlit publicly without authentication/TLS. Persist `paper_wallets/` outside Git and back it up. This is a research prototype; real-time mainnet connectivity and 24/7 reliability remain unverified.
