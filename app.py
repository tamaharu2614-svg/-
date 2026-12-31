
import streamlit as st
import pandas as pd
import requests
from datetime import date, timedelta

st.set_page_config(
    page_title="悲壮感スキャナー",
    page_icon="📉",
    layout="wide"
)

API_URL = "https://api.jquants.com/v2"

st.title("📉 悲壮感スキャナー")
st.caption("STOCK SENTIMENT SCANNER")

st.info("J-Quants API V2 接続・全銘柄分析システム")

# APIキー
try:
    API_KEY = st.secrets["JQUANTS_API_KEY"]
except Exception:
    st.error("APIキーが設定されていません。Secretsを確認してください。")
    st.stop()

HEADERS = {"x-api-key": API_KEY}


# APIデータ取得
def get_api_data(endpoint, params=None):
    url = API_URL + endpoint
    rows = []
    query = params.copy() if params else {}

    while True:
        response = requests.get(
            url,
            headers=HEADERS,
            params=query,
            timeout=60
        )

        if response.status_code != 200:
            raise RuntimeError(
                f"APIエラー {response.status_code}: "
                f"{response.text[:300]}"
            )

        result = response.json()
        rows.extend(result.get("data", []))

        next_key = result.get("pagination_key")
        if not next_key:
            break

        query["pagination_key"] = next_key

    return pd.DataFrame(rows)


# 全銘柄マスター
@st.cache_data(ttl=86400)
def get_master():
    return get_api_data("/equities/master")


# 株価データ
@st.cache_data(ttl=1800)
def get_stock_data():
    end_date = date.today()
    start_date = end_date - timedelta(days=90)

    params = {
        "from": start_date.strftime("%Y-%m-%d"),
        "to": end_date.strftime("%Y-%m-%d")
    }

    return get_api_data("/equities/bars/daily", params)


# 悲壮感スコア計算
def analyze_stocks(data, master):

    df = data.copy()

    if df.empty:
        raise ValueError("株価データがありません。")

    required = ["Code", "Date", "C", "Vo"]
    missing = [c for c in required if c not in df.columns]

    if missing:
        raise ValueError(f"株価データの列が不足: {missing}")

    df["Code"] = df["Code"].astype(str)
    df["Date"] = pd.to_datetime(df["Date"])

    for col in ["C", "Vo"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.dropna(subset=["C", "Vo"])
    df = df[df["C"] > 0]
    df = df.sort_values(["Code", "Date"])

    grouped = df.groupby("Code", group_keys=False)

    # 前日比
    df["前日比"] = grouped["C"].pct_change() * 100

    # 5営業日騰落率
    df["5日騰落率"] = grouped["C"].pct_change(5) * 100

    # 出来高倍率（当日と過去5営業日平均）
    df["出来高平均"] = grouped["Vo"].transform(
        lambda x: x.shift(1).rolling(5, min_periods=3).mean()
    )

    df["出来高倍率"] = df["Vo"] / df["出来高平均"].replace(0, float("nan"))

    # RSI14
    def calc_rsi(series):
        delta = series.diff()
        gain = delta.clip(lower=0).rolling(14).mean()
        loss = -delta.clip(upper=0).rolling(14).mean()
        rs = gain / loss.replace(0, float("nan"))
        return 100 - (100 / (1 + rs))

    df["RSI"] = grouped["C"].transform(calc_rsi)

    # 最新日だけを抽出
    latest = df.groupby("Code", group_keys=False).tail(1).copy()

    latest = latest.dropna(
        subset=["前日比", "5日騰落率", "出来高倍率", "RSI"]
    )

    # 極端な値を制限してスコア化
    latest["急落点"] = (
        (-latest["前日比"]).clip(0, 10) / 10 * 30
    )

    latest["5日下落点"] = (
        (-latest["5日騰落率"]).clip(0, 20) / 20 * 25
    )

    latest["出来高点"] = (
        (latest["出来高倍率"] - 1).clip(0, 2) / 2 * 25
    )

    latest["RSI点"] = (
        (40 - latest["RSI"]).clip(0, 40) / 40 * 20
    )

    latest["悲壮感スコア"] = (
        latest["急落点"]
        + latest["5日下落点"]
        + latest["出来高点"]
        + latest["RSI点"]
    ).round(1)

    # 銘柄名を追加
    if "Code" in master.columns and "CoName" in master.columns:
        names = master[["Code", "CoName"]].copy()
        names["Code"] = names["Code"].astype(str)
        latest = latest.merge(names, on="Code", how="left")
    else:
        latest["CoName"] = ""

    return latest.sort_values(
        "悲壮感スコア",
        ascending=False
    )


# 画面
st.subheader("📊 分析ダッシュボード")

if st.button("🔄 全銘柄を再分析", type="primary"):
    st.cache_data.clear()

try:
    with st.spinner("日本株のデータを取得・分析しています..."):
        master = get_master()
        data = get_stock_data()
        ranking = analyze_stocks(data, master)

    latest_date = pd.to_datetime(data["Date"]).max().strftime("%Y-%m-%d")

    col1, col2, col3 = st.columns(3)

    col1.metric("分析銘柄数", f"{len(ranking):,} 銘柄")
    col2.metric("取得データ日", latest_date)
    col3.metric("ランキング", "TOP30")

    st.success("分析が完了しました！")

    st.subheader("🔥 悲壮感ランキング TOP30")

    display_cols = [
        "Code", "CoName", "C",
        "前日比", "5日騰落率",
        "出来高倍率", "RSI",
        "悲壮感スコア"
    ]

    table = ranking[display_cols].head(30).copy()

    table = table.rename(columns={
        "Code": "銘柄コード",
        "CoName": "銘柄名",
        "C": "終値",
        "前日比": "前日比(%)",
        "5日騰落率": "5日騰落率(%)",
        "出来高倍率": "出来高倍率",
        "RSI": "RSI14",
    })

    st.dataframe(
        table,
        use_container_width=True,
        hide_index=True
    )

    st.subheader("🔎 分析メニュー")

    mode = st.selectbox(
        "ランキングを選択",
        [
            "悲壮感ランキング",
            "急落ランキング",
            "出来高急増ランキング",
            "RSI売られすぎランキング",
            "反発候補ランキング"
        ]
    )

    if mode == "急落ランキング":
        result = ranking.sort_values("前日比").head(30)

    elif mode == "出来高急増ランキング":
        result = ranking.sort_values(
            "出来高倍率", ascending=False
        ).head(30)

    elif mode == "RSI売られすぎランキング":
        result = ranking.sort_values("RSI").head(30)

    elif mode == "反発候補ランキング":
        result = ranking[
            (ranking["RSI"] < 35)
            & (ranking["出来高倍率"] >= 1.5)
            & (ranking["5日騰落率"] < 0)
        ].sort_values("出来高倍率", ascending=False).head(30)

    else:
        result = ranking.head(30)

    st.dataframe(
        result[display_cols].rename(columns={
            "Code": "銘柄コード",
            "CoName": "銘柄名",
            "C": "終値",
            "前日比": "前日比(%)",
            "5日騰落率": "5日騰落率(%)",
            "RSI": "RSI14",
        }),
        use_container_width=True,
        hide_index=True
    )

    st.caption(
        "※悲壮感スコアは独自の分析指標です。"
        "売買推奨や将来の反発を保証するものではありません。"
    )

except Exception as e:
    st.error("データ取得または分析でエラーが発生しました。")
    st.code(str(e))
    st.info(
        "APIの利用プラン、データ提供期間、"
        "Secretsの設定を確認してください。"
    )
