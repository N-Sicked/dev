"""
MarketBot — app.py
Stratégie : SMA court/long + RSI + Score émotion sociale (StockTwits, Reddit, Google News)
Données de marché : cascade de 5 sources (yfinance → Finnhub → Twelve Data → Alpha Vantage → Polygon)
"""

import streamlit as st
import yfinance as yf
import pandas as pd
import ta as ta_lib
import feedparser
import requests
from transformers import pipeline
from datetime import datetime, timedelta
import time

# ─────────────────────────────────────────────
#  CONFIG PAGE
# ─────────────────────────────────────────────
st.set_page_config(page_title="MarketBot", page_icon="📈", layout="wide")

st.markdown("""
<style>
  @import url('https://fonts.googleapis.com/css2?family=Space+Mono:wght@400;700&family=DM+Sans:wght@300;400;600&display=swap');
  html, body, [class*="css"] {
    font-family: 'DM Sans', sans-serif;
    background-color: #0d0f14;
    color: #e8eaf0;
  }
  h1, h2, h3 { font-family: 'Space Mono', monospace; }
  .signal-buy {
    background: linear-gradient(135deg, #0d3b2e, #1a6b4a);
    border: 1px solid #2ecc71; border-radius: 12px; padding: 24px;
    text-align: center; font-size: 2rem; font-weight: 700;
    color: #2ecc71; letter-spacing: 2px;
  }
  .signal-sell {
    background: linear-gradient(135deg, #3b0d0d, #6b1a1a);
    border: 1px solid #e74c3c; border-radius: 12px; padding: 24px;
    text-align: center; font-size: 2rem; font-weight: 700;
    color: #e74c3c; letter-spacing: 2px;
  }
  .signal-wait {
    background: linear-gradient(135deg, #1a1a2e, #2a2a4a);
    border: 1px solid #f39c12; border-radius: 12px; padding: 24px;
    text-align: center; font-size: 2rem; font-weight: 700;
    color: #f39c12; letter-spacing: 2px;
  }
  .signal-blocked {
    background: linear-gradient(135deg, #1a1a1a, #2a2a2a);
    border: 1px solid #95a5a6; border-radius: 12px; padding: 24px;
    text-align: center; font-size: 1.8rem; font-weight: 700;
    color: #95a5a6; letter-spacing: 2px;
  }
  .source-badge {
    display: inline-block; padding: 2px 8px; border-radius: 4px;
    font-size: 0.7rem; font-weight: 600; margin-right: 4px;
    background: #1e2a3a; color: #4488ff;
  }
  .info-card {
    background: #161920; border: 1px solid #2a2d3a;
    border-radius: 10px; padding: 16px; margin-bottom: 10px;
  }
  .social-card {
    background: #12151c; border: 1px solid #1e2130;
    border-radius: 8px; padding: 10px 14px;
    margin-bottom: 6px; font-size: 0.85rem; color: #b0b8cc;
  }
  .stoploss-alert {
    background: #2d0a0a; border: 1px solid #e74c3c;
    border-radius: 10px; padding: 14px; color: #e74c3c;
    font-weight: 700; margin-bottom: 10px;
  }
  .takeprofit-alert {
    background: #0a2d1a; border: 1px solid #2ecc71;
    border-radius: 10px; padding: 14px; color: #2ecc71;
    font-weight: 700; margin-bottom: 10px;
  }
  div[data-testid="metric-container"] {
    background: #161920; border: 1px solid #2a2d3a;
    border-radius: 10px; padding: 12px;
  }
  .footer {
    text-align: center; color: #444; font-size: 0.75rem;
    margin-top: 40px; font-family: 'Space Mono', monospace;
  }
  .api-status {
    font-size: 0.72rem; padding: 3px 8px; border-radius: 4px;
    display: inline-block; margin-top: 4px;
  }
  .api-ok   { background: #0d3b2e; color: #2ecc71; }
  .api-warn { background: #2a1a00; color: #f39c12; }
  .api-fail { background: #2d0a0a; color: #e74c3c; }
</style>
""", unsafe_allow_html=True)


# ─────────────────────────────────────────────
#  TICKERS
# ─────────────────────────────────────────────
TICKERS = {
    "TotalEnergies (TTE.PA)": {"yf": "TTE.PA",  "st": "TTE",   "reddit": "TotalEnergies", "fh": "TTE",  "av": "TTE",   "td": "TTE",  "poly": "TTE"},
    "LVMH (MC.PA)":           {"yf": "MC.PA",   "st": "MC",    "reddit": "LVMH",          "fh": "MC",   "av": "MC",    "td": "MC",   "poly": "MC"},
    "Airbus (AIR.PA)":        {"yf": "AIR.PA",  "st": "AIR",   "reddit": "Airbus",        "fh": "AIR",  "av": "AIR",   "td": "AIR",  "poly": "AIR"},
    "BNP Paribas (BNP.PA)":   {"yf": "BNP.PA",  "st": "BNP",   "reddit": "BNPParibas",    "fh": "BNP",  "av": "BNP",   "td": "BNP",  "poly": "BNP"},
    "Sanofi (SAN.PA)":        {"yf": "SAN.PA",  "st": "SAN",   "reddit": "Sanofi",        "fh": "SAN",  "av": "SAN",   "td": "SAN",  "poly": "SAN"},
    "Apple (AAPL)":           {"yf": "AAPL",    "st": "AAPL",  "reddit": "AAPL",          "fh": "AAPL", "av": "AAPL",  "td": "AAPL", "poly": "AAPL"},
    "Microsoft (MSFT)":       {"yf": "MSFT",    "st": "MSFT",  "reddit": "MSFT",          "fh": "MSFT", "av": "MSFT",  "td": "MSFT", "poly": "MSFT"},
    "Nvidia (NVDA)":          {"yf": "NVDA",    "st": "NVDA",  "reddit": "nvda",          "fh": "NVDA", "av": "NVDA",  "td": "NVDA", "poly": "NVDA"},
    "Amazon (AMZN)":          {"yf": "AMZN",    "st": "AMZN",  "reddit": "AMZN",          "fh": "AMZN", "av": "AMZN",  "td": "AMZN", "poly": "AMZN"},
    "Tesla (TSLA)":           {"yf": "TSLA",    "st": "TSLA",  "reddit": "teslainvestorsclub", "fh": "TSLA", "av": "TSLA", "td": "TSLA", "poly": "TSLA"},
    "Palantir (PLTR)":        {"yf": "PLTR",    "st": "PLTR",  "reddit": "PLTR",          "fh": "PLTR", "av": "PLTR",  "td": "PLTR", "poly": "PLTR"},
    "AMD (AMD)":              {"yf": "AMD",     "st": "AMD",   "reddit": "AMD_Stock",     "fh": "AMD",  "av": "AMD",   "td": "AMD",  "poly": "AMD"},
    "Netflix (NFLX)":         {"yf": "NFLX",    "st": "NFLX",  "reddit": "NFLX",          "fh": "NFLX", "av": "NFLX",  "td": "NFLX", "poly": "NFLX"},
    "S&P 500 ETF (SPY)":      {"yf": "SPY",     "st": "SPY",   "reddit": "SPY",           "fh": "SPY",  "av": "SPY",   "td": "SPY",  "poly": "SPY"},
    "Nasdaq ETF (QQQ)":       {"yf": "QQQ",     "st": "QQQ",   "reddit": "QQQTradingClub","fh": "QQQ",  "av": "QQQ",   "td": "QQQ",  "poly": "QQQ"},
    "World ETF (IWDA.AS)":    {"yf": "IWDA.AS", "st": "IWDA",  "reddit": "eupersonalfinance","fh": "IWDA","av": "IWDA", "td": "IWDA", "poly": "IWDA"},
    "CAC 40 ETF (EL4.DE)":   {"yf": "EL4.DE",  "st": "EL4",   "reddit": "EuropeanFIRE",  "fh": "EL4",  "av": "EL4",   "td": "EL4",  "poly": "EL4"},
}

REDDIT_SUBS = ["stocks", "investing", "wallstreetbets", "StockMarket"]


# ─────────────────────────────────────────────
#  CLÉS API  (laisser vide "" = source ignorée)
#
#  Comment obtenir chaque clé gratuitement :
#  • Finnhub      → https://finnhub.io/register
#  • Twelve Data  → https://twelvedata.com/register
#  • Alpha Vantage→ https://www.alphavantage.co/support/#api-key
#  • Polygon.io   → https://polygon.io/dashboard/signup
# ─────────────────────────────────────────────
CLE_FINNHUB       = ""   # Gratuit — 60 req/min, temps réel US
CLE_TWELVE_DATA   = ""   # Gratuit — 800 req/jour, délai ~1min
CLE_ALPHA_VANTAGE = ""   # Gratuit — 25 req/jour, délai 15min
CLE_POLYGON       = ""   # Gratuit — illimité mais délai 15min


# ─────────────────────────────────────────────
#  MODÈLE NLP
# ─────────────────────────────────────────────
@st.cache_resource
def charger_modele():
    return pipeline("text-classification", model="ProsusAI/finbert", top_k=1)


# ─────────────────────────────────────────────
#  CASCADE DE SOURCES DE DONNÉES MARCHÉ
#
#  Ordre de priorité (du plus fiable au moins) :
#  1. Finnhub      — temps réel, très stable, API officielle
#  2. Twelve Data  — ~1min délai, stable, bonne couverture internationale
#  3. yfinance     — gratuit sans clé, instable sur cloud/intervalles courts
#  4. Alpha Vantage — stable mais limité à 25 req/jour en gratuit
#  5. Polygon.io   — stable, 15min délai en gratuit
# ─────────────────────────────────────────────

def normaliser_colonnes(df: pd.DataFrame) -> pd.DataFrame:
    """
    Correctif bug yfinance : les colonnes peuvent être des tuples (Close, NVDA)
    au lieu de simples strings. On les aplatit proprement.
    """
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = [col[0] for col in df.columns]
    else:
        df.columns = [str(col) for col in df.columns]
    return df


def source_finnhub(symbole: str) -> pd.DataFrame:
    """
    PRIORITÉ 1 — Finnhub (temps réel, clé gratuite)
    Récupère les bougies 1 minute des dernières 3 heures.
    """
    if not CLE_FINNHUB:
        return pd.DataFrame()
    try:
        maintenant  = int(datetime.now().timestamp())
        trois_heures = int((datetime.now() - timedelta(hours=3)).timestamp())
        url = (
            f"https://finnhub.io/api/v1/stock/candle"
            f"?symbol={symbole}&resolution=1&from={trois_heures}&to={maintenant}"
            f"&token={CLE_FINNHUB}"
        )
        r = requests.get(url, timeout=10)
        data = r.json()
        if data.get("s") != "ok" or not data.get("c"):
            return pd.DataFrame()
        df = pd.DataFrame({
            "Open":   data["o"],
            "High":   data["h"],
            "Low":    data["l"],
            "Close":  data["c"],
            "Volume": data["v"],
        }, index=pd.to_datetime(data["t"], unit="s"))
        df.index.name = "Datetime"
        return df
    except Exception:
        return pd.DataFrame()


def source_twelve_data(symbole: str) -> pd.DataFrame:
    """
    PRIORITÉ 2 — Twelve Data (~1min délai, clé gratuite, 800 req/jour)
    """
    if not CLE_TWELVE_DATA:
        return pd.DataFrame()
    try:
        url = (
            f"https://api.twelvedata.com/time_series"
            f"?symbol={symbole}&interval=1min&outputsize=200"
            f"&apikey={CLE_TWELVE_DATA}"
        )
        r    = requests.get(url, timeout=10)
        data = r.json()
        if data.get("status") == "error" or "values" not in data:
            return pd.DataFrame()
        rows = data["values"]
        df = pd.DataFrame(rows)
        df.index = pd.to_datetime(df["datetime"])
        df = df.rename(columns={
            "open": "Open", "high": "High",
            "low": "Low", "close": "Close", "volume": "Volume"
        })
        df = df[["Open","High","Low","Close","Volume"]].astype(float)
        df = df.sort_index()
        return df
    except Exception:
        return pd.DataFrame()


def source_yfinance(symbole: str) -> pd.DataFrame:
    """
    PRIORITÉ 3 — yfinance (sans clé, instable sur cloud)
    Correctifs appliqués :
    - Tentative avec period="1d" d'abord (plus stable que "2d")
    - Fallback sur period="5d" interval="5m" si 1m échoue
    - Normalisation MultiIndex
    - Vérification que la colonne Close existe vraiment
    """
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        )
    }
    # Tentative 1 : 1 jour / 1 minute
    try:
        ticker = yf.Ticker(symbole)
        # On passe les headers pour imiter un navigateur
        df = ticker.history(period="1d", interval="1m")
        df = normaliser_colonnes(df)
        if not df.empty and "Close" in df.columns and len(df) > 10:
            df = df[["Open","High","Low","Close","Volume"]].copy()
            df = df.dropna(subset=["Close"])
            if not df.empty:
                return df
    except Exception:
        pass

    # Tentative 2 : 5 jours / 5 minutes (moins bloqué par Yahoo)
    try:
        ticker = yf.Ticker(symbole)
        df = ticker.history(period="5d", interval="5m")
        df = normaliser_colonnes(df)
        if not df.empty and "Close" in df.columns and len(df) > 10:
            df = df[["Open","High","Low","Close","Volume"]].copy()
            df = df.dropna(subset=["Close"])
            if not df.empty:
                return df
    except Exception:
        pass

    # Tentative 3 : yf.download en dernier recours
    try:
        df = yf.download(symbole, period="2d", interval="1m",
                         progress=False, auto_adjust=True)
        df = normaliser_colonnes(df)
        if not df.empty and "Close" in df.columns:
            df = df[["Open","High","Low","Close","Volume"]].copy()
            df = df.dropna(subset=["Close"])
            return df
    except Exception:
        pass

    return pd.DataFrame()


def source_alpha_vantage(symbole: str) -> pd.DataFrame:
    """
    PRIORITÉ 4 — Alpha Vantage (25 req/jour gratuit, 15min délai)
    """
    if not CLE_ALPHA_VANTAGE:
        return pd.DataFrame()
    try:
        url = (
            f"https://www.alphavantage.co/query"
            f"?function=TIME_SERIES_INTRADAY&symbol={symbole}"
            f"&interval=1min&outputsize=compact&apikey={CLE_ALPHA_VANTAGE}"
        )
        r    = requests.get(url, timeout=15)
        data = r.json()
        ts   = data.get("Time Series (1min)", {})
        if not ts:
            return pd.DataFrame()
        rows = []
        for dt_str, vals in ts.items():
            rows.append({
                "Datetime": pd.to_datetime(dt_str),
                "Open":     float(vals["1. open"]),
                "High":     float(vals["2. high"]),
                "Low":      float(vals["3. low"]),
                "Close":    float(vals["4. close"]),
                "Volume":   float(vals["5. volume"]),
            })
        df = pd.DataFrame(rows).set_index("Datetime").sort_index()
        return df
    except Exception:
        return pd.DataFrame()


def source_polygon(symbole: str) -> pd.DataFrame:
    """
    PRIORITÉ 5 — Polygon.io (15min délai en gratuit, illimité)
    """
    if not CLE_POLYGON:
        return pd.DataFrame()
    try:
        fin   = datetime.now().strftime("%Y-%m-%d")
        debut = (datetime.now() - timedelta(days=2)).strftime("%Y-%m-%d")
        url = (
            f"https://api.polygon.io/v2/aggs/ticker/{symbole}/range/1/minute"
            f"/{debut}/{fin}?adjusted=true&sort=asc&limit=500"
            f"&apiKey={CLE_POLYGON}"
        )
        r    = requests.get(url, timeout=10)
        data = r.json()
        if data.get("status") not in ("OK", "DELAYED") or not data.get("results"):
            return pd.DataFrame()
        df = pd.DataFrame(data["results"])
        df.index = pd.to_datetime(df["t"], unit="ms")
        df = df.rename(columns={"o":"Open","h":"High","l":"Low","c":"Close","v":"Volume"})
        df = df[["Open","High","Low","Close","Volume"]]
        return df
    except Exception:
        return pd.DataFrame()


def recuperer_donnees(info: dict) -> tuple[pd.DataFrame, str]:
    """
    Cascade complète : essaie chaque source dans l'ordre de priorité.
    Retourne (DataFrame, nom_source_utilisée).
    """
    symbole_yf   = info["yf"]
    symbole_base = info.get("fh", symbole_yf.split(".")[0])

    sources = [
        ("Finnhub",       lambda: source_finnhub(symbole_base)),
        ("Twelve Data",   lambda: source_twelve_data(symbole_yf)),
        ("Yahoo Finance", lambda: source_yfinance(symbole_yf)),
        ("Alpha Vantage", lambda: source_alpha_vantage(symbole_base)),
        ("Polygon.io",    lambda: source_polygon(symbole_base)),
    ]

    for nom, fn in sources:
        try:
            df = fn()
            if df is not None and not df.empty and "Close" in df.columns and len(df) >= 5:
                return df, nom
        except Exception:
            continue

    return pd.DataFrame(), "Aucune source disponible"


# ─────────────────────────────────────────────
#  INDICATEURS TECHNIQUES
# ─────────────────────────────────────────────

def calculer_indicateurs(df: pd.DataFrame) -> pd.DataFrame:
    """
    SMA 5 périodes (court terme) + SMA long terme (~3h)
    RSI 14 périodes
    Utilise la bibliothèque 'ta' (successeur de pandas-ta)
    """
    df   = df.copy()
    close = df["Close"].squeeze()

    # SMA court (5 périodes ≈ 5 minutes)
    df["SMA_court"] = ta_lib.trend.sma_indicator(close, window=5, fillna=False)

    # SMA long (180 périodes ≈ 3 heures — réduit si historique trop court)
    fenetre_long = min(180, len(df) - 1)
    df["SMA_long"] = ta_lib.trend.sma_indicator(close, window=fenetre_long, fillna=False)

    # RSI 14 périodes
    df["RSI"] = ta_lib.momentum.rsi(close, window=14, fillna=False)

    return df


# ─────────────────────────────────────────────
#  COLLECTE SOCIALE
# ─────────────────────────────────────────────

def recuperer_stocktwits(symbole: str) -> list:
    url = f"https://api.stocktwits.com/api/2/streams/symbol/{symbole}.json"
    try:
        r = requests.get(url, timeout=8, headers={"User-Agent": "MarketBot/1.0"})
        if r.status_code != 200:
            return []
        messages = r.json().get("messages", [])
        result   = []
        for m in messages[:20]:
            body     = m.get("body", "")
            sent_raw = m.get("entities", {}).get("sentiment")
            sent     = sent_raw.get("basic", "neutral") if sent_raw else "neutral"
            result.append({"texte": body, "sent_natif": sent, "source": "StockTwits"})
        return result
    except Exception:
        return []


def recuperer_reddit(symbole: str, subs: list) -> list:
    headers = {"User-Agent": "MarketBot/1.0"}
    result  = []
    for sub in subs[:2]:
        url = f"https://www.reddit.com/r/{sub}/search.json?q={symbole}&sort=new&limit=8&t=day"
        try:
            r = requests.get(url, headers=headers, timeout=8)
            if r.status_code == 200:
                posts = r.json().get("data", {}).get("children", [])
                for p in posts:
                    titre = p.get("data", {}).get("title", "")
                    if titre:
                        result.append({"texte": titre, "sent_natif": "neutral",
                                       "source": f"Reddit r/{sub}"})
        except Exception:
            continue
    return result


def recuperer_news_rss(ticker_yf: str) -> list:
    nom  = ticker_yf.replace(".PA","").replace(".MI","").replace(".AS","").replace(".DE","")
    url  = f"https://news.google.com/rss/search?q={nom}+stock+finance&hl=fr&gl=FR&ceid=FR:fr"
    feed = feedparser.parse(url)
    result = []
    for entry in feed.entries[:8]:
        result.append({
            "texte": entry.title, "sent_natif": "neutral",
            "source": "Google News",
            "lien":   entry.link,
            "date":   entry.get("published", ""),
        })
    return result


# ─────────────────────────────────────────────
#  ANALYSE NLP + SCORE ÉMOTION
# ─────────────────────────────────────────────

def analyser_textes(textes: list, modele) -> list:
    result = []
    for t in textes:
        try:
            pred   = modele(t["texte"][:512])
            label  = pred[0][0]["label"].lower()
            score  = pred[0][0]["score"]
            # Bonus sentiment natif StockTwits
            if t.get("sent_natif") == "Bullish" and label == "neutral":
                label = "positive"
            elif t.get("sent_natif") == "Bearish" and label == "neutral":
                label = "negative"
            result.append({**t, "sentiment": label, "confiance": score})
        except Exception:
            result.append({**t, "sentiment": "neutral", "confiance": 0.5})
    return result


def calculer_score_emotion(analyses: list) -> dict:
    if not analyses:
        return {"score": 0.5, "positifs": 0, "negatifs": 0, "neutres": 0, "total": 0}
    mapping    = {"positive": 1.0, "negative": 0.0, "neutral": 0.5}
    scores     = []
    compteurs  = {"positive": 0, "negative": 0, "neutral": 0}
    for t in analyses:
        val      = mapping.get(t["sentiment"], 0.5)
        val_pond = 0.5 + (val - 0.5) * t["confiance"]
        scores.append(val_pond)
        compteurs[t["sentiment"]] = compteurs.get(t["sentiment"], 0) + 1
    return {
        "score":    round(sum(scores) / len(scores), 3),
        "positifs": compteurs["positive"],
        "negatifs": compteurs["negative"],
        "neutres":  compteurs["neutral"],
        "total":    len(analyses),
    }


# ─────────────────────────────────────────────
#  LOGIQUE DE DÉCISION
# ─────────────────────────────────────────────

def calculer_signal(df, emotion, prix_achat, stop_loss_pct, take_profit_pct,
                    seuil_emo_achat, seuil_emo_vente, rsi_achat, rsi_vente):
    derniere = df.dropna(subset=["SMA_court", "SMA_long", "RSI"])
    if derniere.empty:
        return {"decision": "ATTENDRE", "raison": "Indicateurs insuffisants (historique trop court)"}

    row   = derniere.iloc[-1]
    sma_c = float(row["SMA_court"])
    sma_l = float(row["SMA_long"])
    rsi   = float(row["RSI"])
    prix  = float(row["Close"])
    score = emotion["score"]
    base  = {"rsi": rsi, "sma_c": sma_c, "sma_l": sma_l}

    # Priorité 1 : Stop Loss / Take Profit
    if prix_achat and prix_achat > 0:
        var = (prix - prix_achat) / prix_achat * 100
        if var <= -abs(stop_loss_pct):
            return {**base, "decision": "VENDRE", "type_alerte": "stoploss",
                    "raison": f"🛑 STOP LOSS déclenché ({var:+.2f}%)", "variation_achat": var}
        if var >= abs(take_profit_pct):
            return {**base, "decision": "VENDRE", "type_alerte": "takeprofit",
                    "raison": f"🎯 TAKE PROFIT déclenché ({var:+.2f}%)", "variation_achat": var}

    # Priorité 2 : Signal technique + filtre émotion
    if sma_c > sma_l and rsi < rsi_achat:
        if score < seuil_emo_achat:
            return {**base, "decision": "BLOQUÉ",
                    "raison": f"Signal ACHAT détecté mais émotion trop négative "
                              f"(score {score:.2f} < seuil {seuil_emo_achat:.2f}) — achat annulé"}
        return {**base, "decision": "ACHETER",
                "raison": f"Tendance haussière (SMA court > SMA long) + RSI bas ({rsi:.1f}) "
                          f"+ émotion favorable ({score:.2f})"}

    elif sma_c < sma_l and rsi > rsi_vente:
        if score > seuil_emo_vente:
            return {**base, "decision": "ATTENDRE",
                    "raison": f"Signal VENTE détecté mais émotion encore positive "
                              f"(score {score:.2f} > seuil {seuil_emo_vente:.2f}) — vente retardée"}
        return {**base, "decision": "VENDRE",
                "raison": f"Tendance baissière (SMA court < SMA long) + RSI élevé ({rsi:.1f}) "
                          f"+ émotion négative ({score:.2f})"}

    return {**base, "decision": "ATTENDRE",
            "raison": f"Pas de signal clair — RSI={rsi:.1f}, "
                      f"SMA court {'>' if sma_c > sma_l else '<'} SMA long"}


# ─────────────────────────────────────────────
#  INTERFACE
# ─────────────────────────────────────────────

st.markdown("# 📈 MarketBot")
st.markdown("*SMA + RSI + Score d'émotion sociale (StockTwits · Reddit · Presse)*")
st.divider()

with st.sidebar:
    st.markdown("### ⚙️ Actif")
    ticker_label = st.selectbox("Actif à analyser", list(TICKERS.keys()))
    info         = TICKERS[ticker_label]

    st.markdown("### 🔑 Clés API (optionnelles)")
    st.caption("Laisse vide pour utiliser Yahoo Finance seul.")
    cle_fh  = st.text_input("Finnhub (priorité 1 — temps réel)",     value=CLE_FINNHUB,       type="password")
    cle_td  = st.text_input("Twelve Data (priorité 2 — 1min délai)", value=CLE_TWELVE_DATA,   type="password")
    cle_av  = st.text_input("Alpha Vantage (priorité 4 — 25/jour)",  value=CLE_ALPHA_VANTAGE, type="password")
    cle_pol = st.text_input("Polygon.io (priorité 5 — 15min)",       value=CLE_POLYGON,       type="password")

    # Mise à jour dynamique des clés depuis la sidebar
    if cle_fh:  CLE_FINNHUB       = cle_fh
    if cle_td:  CLE_TWELVE_DATA   = cle_td
    if cle_av:  CLE_ALPHA_VANTAGE = cle_av
    if cle_pol: CLE_POLYGON       = cle_pol

    st.markdown("### 🔔 Sécurités")
    stop_loss_pct   = st.slider("Stop Loss (%)",   1.0, 10.0, 3.0, 0.5)
    take_profit_pct = st.slider("Take Profit (%)", 1.0, 20.0, 5.0, 0.5)

    st.markdown("### 💰 Prix d'achat")
    prix_achat_val = st.number_input("Prix d'achat (€/$)", min_value=0.0, value=0.0, step=0.01)
    prix_achat     = prix_achat_val if prix_achat_val > 0 else None

    st.markdown("### 📊 Signal technique")
    rsi_achat = st.slider("RSI seuil achat (< X)", 20, 50, 40)
    rsi_vente = st.slider("RSI seuil vente (> X)", 50, 80, 60)

    st.markdown("### 😊 Filtre émotion sociale")
    seuil_emo_achat = st.slider("Score min pour acheter", 0.0, 1.0, 0.50, 0.05)
    seuil_emo_vente = st.slider("Score max avant vente",  0.0, 1.0, 0.55, 0.05)

    st.markdown("### ⏱️ Actualisation")
    actualisation = st.slider("Intervalle (secondes)", 30, 300, 60, 30)

placeholder = st.empty()
modele_nlp  = charger_modele()

while True:
    with placeholder.container():
        with st.spinner("Analyse en cours..."):

            # ── Données de marché ──
            df, source_utilisee = recuperer_donnees(info)

            if df.empty:
                st.error(
                    "⚠️ Aucune source de données disponible.\n\n"
                    "**Solutions :**\n"
                    "1. Ajoute une clé Finnhub ou Twelve Data dans la sidebar (gratuit)\n"
                    "2. Vérifie ta connexion internet\n"
                    "3. Yahoo Finance est peut-être temporairement bloqué — réessaie dans 30s"
                )
                time.sleep(30)
                continue

            df = calculer_indicateurs(df)

            # ── Données sociales ──
            textes_st     = recuperer_stocktwits(info["st"])
            textes_reddit = recuperer_reddit(info["reddit"], REDDIT_SUBS)
            textes_news   = recuperer_news_rss(info["yf"])
            tous_textes   = textes_st + textes_reddit + textes_news
            tous_analyses = analyser_textes(tous_textes, modele_nlp)

            emotion = calculer_score_emotion(tous_analyses)
            signal  = calculer_signal(
                df, emotion, prix_achat,
                stop_loss_pct, take_profit_pct,
                seuil_emo_achat, seuil_emo_vente,
                rsi_achat, rsi_vente,
            )

        # ── Badge source utilisée ──
        couleur_source = {"Finnhub": "api-ok", "Twelve Data": "api-ok",
                          "Yahoo Finance": "api-warn",
                          "Alpha Vantage": "api-warn", "Polygon.io": "api-warn"
                          }.get(source_utilisee, "api-fail")
        st.markdown(
            f'<span class="api-status {couleur_source}">📡 Source données : {source_utilisee}</span>',
            unsafe_allow_html=True
        )

        # ── Métriques ──
        close_series = df["Close"].squeeze()
        prix_actuel  = float(close_series.iloc[-1])
        prix_debut   = float(close_series.iloc[0])
        variation_pct = (prix_actuel - prix_debut) / prix_debut * 100

        col1, col2, col3, col4, col5 = st.columns(5)
        col1.metric("💰 Prix",            f"{prix_actuel:.2f}",   f"{variation_pct:+.2f}%")

        rsi_v = signal.get("rsi")
        col2.metric("📉 RSI (14)",         f"{rsi_v:.1f}" if rsi_v else "N/A")

        sma_c = signal.get("sma_c")
        sma_l = signal.get("sma_l")
        tendance = "↗ Haussière" if (sma_c and sma_l and sma_c > sma_l) else "↘ Baissière"
        col3.metric("📊 Tendance SMA",     tendance)

        score_e = emotion["score"]
        label_e = "😊 Positif" if score_e >= 0.6 else ("😟 Négatif" if score_e <= 0.4 else "😐 Neutre")
        col4.metric("🧠 Émotion sociale",  label_e,               f"{score_e:.2f} / 1.0")
        col5.metric("📰 Sources analysées", str(emotion["total"]),
                    f"▲{emotion['positifs']} ▼{emotion['negatifs']} ●{emotion['neutres']}")

        if prix_achat:
            var_achat = (prix_actuel - prix_achat) / prix_achat * 100
            st.metric(f"📌 Vs prix d'achat ({prix_achat:.2f})",
                      f"{prix_actuel:.2f}", f"{var_achat:+.2f}%")

        st.divider()

        # ── Alertes Stop Loss / Take Profit ──
        if signal.get("type_alerte") == "stoploss":
            st.markdown(f'<div class="stoploss-alert">{signal["raison"]}</div>',
                        unsafe_allow_html=True)
        elif signal.get("type_alerte") == "takeprofit":
            st.markdown(f'<div class="takeprofit-alert">{signal["raison"]}</div>',
                        unsafe_allow_html=True)

        # ── Signal principal ──
        col_sig, col_detail = st.columns([1, 2])

        with col_sig:
            css   = {"ACHETER": "signal-buy", "VENDRE": "signal-sell",
                     "ATTENDRE": "signal-wait", "BLOQUÉ": "signal-blocked"
                     }.get(signal["decision"], "signal-wait")
            emoji = {"ACHETER": "🟢", "VENDRE": "🔴",
                     "ATTENDRE": "🟡", "BLOQUÉ": "⛔"
                     }.get(signal["decision"], "🟡")
            st.markdown(f'<div class="{css}">{emoji} {signal["decision"]}</div>',
                        unsafe_allow_html=True)
            st.markdown(
                f'<div class="info-card" style="margin-top:12px;font-size:0.88rem;color:#aab;">'
                f'{signal["raison"]}</div>',
                unsafe_allow_html=True
            )

        with col_detail:
            st.markdown("**🧠 Score d'émotion sociale**")
            pct     = int(score_e * 100)
            couleur = "#2ecc71" if score_e >= 0.6 else ("#e74c3c" if score_e <= 0.4 else "#f39c12")
            st.markdown(f"""
            <div style="margin-bottom:8px;">
              <span style="font-size:0.82rem;color:#666;">0.0 = panique totale · 1.0 = euphorie totale</span>
              <div style="background:#1a1d26;border-radius:8px;height:24px;width:100%;margin-top:6px;overflow:hidden;">
                <div style="background:{couleur};width:{pct}%;height:100%;border-radius:8px;
                            display:flex;align-items:center;justify-content:center;
                            font-size:0.85rem;font-weight:700;color:#0d0f14;">
                  {score_e:.2f}
                </div>
              </div>
              <div style="font-size:0.82rem;color:#666;margin-top:6px;">
                <b style="color:#e8eaf0;">{emotion['total']}</b> messages analysés ·
                <span style="color:#2ecc71;">▲ {emotion['positifs']} positifs</span> ·
                <span style="color:#e74c3c;">▼ {emotion['negatifs']} négatifs</span> ·
                <span style="color:#888;">● {emotion['neutres']} neutres</span>
              </div>
            </div>
            """, unsafe_allow_html=True)

            if sma_c and sma_l and rsi_v:
                st.markdown("**📊 Indicateurs techniques**")
                st.dataframe(pd.DataFrame({
                    "Indicateur":     ["SMA 5min", "SMA long", "RSI (14)", "Émotion sociale"],
                    "Valeur":         [f"{sma_c:.3f}", f"{sma_l:.3f}",
                                       f"{rsi_v:.1f}", f"{score_e:.3f}"],
                    "Interprétation": ["Court terme", "Long terme",
                                       "Suracheté >70 · Survendu <30",
                                       "0=panique · 1=euphorie"],
                }), use_container_width=True, hide_index=True)

        st.divider()

        # ── Graphique + Flux social ──
        col_chart, col_social = st.columns([3, 2])

        with col_chart:
            st.markdown(f"**📈 Cours — source : {source_utilisee}**")
            chart_df = df[["Close", "SMA_court", "SMA_long"]].dropna().tail(400)
            st.line_chart(chart_df, color=["#3a7bd5", "#f39c12", "#e74c3c"])
            st.caption("🔵 Prix  🟡 SMA court  🔴 SMA long")

        with col_social:
            st.markdown("**🗣️ Flux social analysé**")
            for t in tous_analyses[:10]:
                emoji_s = {"positive":"🟢","negative":"🔴","neutral":"⚪"
                           }.get(t.get("sentiment","neutral"),"⚪")
                texte   = t["texte"][:80] + ("…" if len(t["texte"]) > 80 else "")
                lien    = t.get("lien","")
                contenu = (f'<a href="{lien}" target="_blank" '
                           f'style="color:#e8eaf0;text-decoration:none;">{texte}</a>'
                           if lien else texte)
                conf    = t.get("confiance", 0.5)
                source  = t.get("source","")
                st.markdown(f"""
                <div class="social-card">
                  {emoji_s} {contenu}<br>
                  <span class="source-badge">{source}</span>
                  <span style="color:#444;font-size:0.72rem;">{conf:.0%} confiance</span>
                </div>
                """, unsafe_allow_html=True)

        st.markdown(f"""
        <div class="footer">
          Données : {source_utilisee} · Sentiment : StockTwits · Reddit · Google News · FinBERT<br>
          ⚠️ Outil d'aide à la réflexion uniquement — pas un conseil financier<br>
          Dernière analyse : {datetime.now().strftime("%d/%m/%Y %H:%M:%S")}
        </div>
        """, unsafe_allow_html=True)

    time.sleep(actualisation)