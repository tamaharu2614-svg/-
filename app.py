
import streamlit as st

st.set_page_config(
    page_title="悲壮感スキャナー",
    page_icon="📉",
    layout="wide"
)

st.title("📉 悲壮感スキャナー")
st.caption("日本株の悲壮感を分析するツール")

st.divider()

st.subheader("株式分析ダッシュボード")

st.info("株価データ分析エンジンを接続する準備中です。")

col1, col2 = st.columns(2)

col1.metric("分析対象", "4,089銘柄")
col2.metric("ランキング", "TOP30")

st.subheader("分析メニュー")

menu = st.selectbox(
    "分析内容を選択",
    ["悲壮感ランキング", "掲示板心理分析", "反発候補銘柄"]
)

st.write("選択中:", menu)

st.caption("STOCK SENTIMENT SCANNER")

