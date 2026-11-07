"""Read-only Streamlit dashboard for isolated paper trading ledgers."""
import os
from pathlib import Path
import sqlite3
import pandas as pd
import streamlit as st
from config import SETTINGS
from v6_portfolio import Portfolio

st.set_page_config(page_title="Hyperliquid Paper Lab", page_icon="📊", layout="wide")
st.title("Hyperliquid · 模拟跟单看板")
st.caption("PAPER ONLY · 公开钱包信号 · 不连接钱包 · 不执行真实订单")
root = Path(os.environ.get("PAPER_ROOT", "paper_wallets"))
st.sidebar.header("风控参数（只读）")
for k, v in [
    ("模拟本金（每钱包）", f"{SETTINGS.starting_balance:,.0f} USDC"),
    ("单笔风险", f"{SETTINGS.risk_per_trade:.0%}"),
    ("最大杠杆", f"{SETTINGS.max_leverage:g}×"),
    ("止损", f"{SETTINGS.stop_pct:.0%}"),
    ("每日亏损熔断", f"{SETTINGS.daily_loss_limit:.0%}")
]:
    st.sidebar.text(f"{k}: {v}")
if not (root / "registry.db").exists():
    st.info("尚无模拟账本。请先添加公开钱包并启动模拟监控。")
    st.stop()
try:
    p = Portfolio(str(root))
    ranks = p.ranking()
except (sqlite3.Error, ValueError, OSError) as exc:
    st.error(f"无法读取模拟账本: {exc}")
    st.stop()
if not ranks:
    st.info("尚未添加钱包。")
    st.stop()
valid = [r for r in ranks if r["equity"] is not None]
cols = st.columns(4)
cols[0].metric("监控钱包", len(ranks))
cols[1].metric("启用钱包", sum(r["enabled"] for r in ranks))
cols[2].metric("已平仓交易", sum(r["closed_trades"] for r in ranks))
cols[3].metric("可估值钱包", len(valid))
st.subheader("模拟跟单收益排名")
st.dataframe(pd.DataFrame(ranks), use_container_width=True, hide_index=True)
wallet = st.selectbox("查看钱包", [r["wallet"] for r in ranks])
engine = p.engine(wallet)
st.subheader("模拟持仓")
positions = engine.positions()
if positions:
    st.dataframe(pd.DataFrame(positions), use_container_width=True, hide_index=True)
else:
    st.info("当前无模拟持仓")
st.subheader("模拟事件")
try:
    events = pd.read_sql_query("SELECT * FROM events ORDER BY id DESC LIMIT 300", engine.db)
    if len(events):
        st.dataframe(events, use_container_width=True, hide_index=True)
        if "pnl" in events.columns and "kind" in events.columns:
            closed = events.loc[events["kind"] == "close"].sort_values("id")
            if len(closed):
                curve = SETTINGS.starting_balance + pd.to_numeric(
                    closed["pnl"], errors="coerce"
                ).fillna(0).cumsum()
                st.subheader("已实现盈亏累计曲线（非完整账户净值）")
                st.line_chart(curve.reset_index(drop=True))
    else:
        st.info("暂无交易事件")
except (sqlite3.Error, ValueError) as exc:
    st.warning(f"事件表不可用: {exc}")
finally:
    engine.db.close()
st.caption("缺少价格时不展示净值。曲线仅统计已记录平仓盈亏；模拟手续费、滑点为估计值。本看板无交易按钮。")
