"""
MarketBot — app.py
• Recherche d'actifs libre (n'importe quel ticker Yahoo Finance)
• Choix manuel de la source de données
• Interface optimisée mobile
"""

import streamlit as st
import yfinance as yf
import pandas as pd
import ta as ta_lib
import feedparser
import requests
import os
from dotenv import load_dotenv
from transformers import pipeline
from datetime import datetime, timedelta
import time

# ─────────────────────────────────────────────
#  CLÉS API
# ─────────────────────────────────────────────
load_dotenv()
CLE_FINNHUB       = os.getenv("CLE_FINNHUB",       "")
CLE_TWELVE_DATA   = os.getenv("CLE_TWELVE_DATA",   "")
CLE_ALPHA_VANTAGE = os.getenv("CLE_ALPHA_VANTAGE", "")
CLE_POLYGON       = os.getenv("CLE_POLYGON",       "")

# ─────────────────────────────────────────────
#  CONFIG PAGE — layout "centered" meilleur sur mobile
# ─────────────────────────────────────────────
st.set_page_config(
    page_title="MarketBot",
    page_icon="📈",
    layout="centered",   # centré = meilleur rendu mobile
    initial_sidebar_state="collapsed",
)

st.markdown("""
<style>
  @import url('https://fonts.googleapis.com/css2?family=Space+Mono:wght@400;700&family=DM+Sans:wght@300;400;600&display=swap');

  /* ── BASE ── */
  html, body, [class*="css"] {
    font-family: 'DM Sans', sans-serif;
    background-color: #0d0f14;
    color: #e8eaf0;
  }
  h1, h2, h3 { font-family: 'Space Mono', monospace; font-size: 1.1rem; }

  /* ── MOBILE : réduire les marges Streamlit ── */
  .block-container {
    padding: 1rem 0.8rem 4rem 0.8rem !important;
    max-width: 100% !important;
  }

  /* ── MÉTRIQUES ── */
  div[data-testid="metric-container"] {
    background: #161920;
    border: 1px solid #2a2d3a;
    border-radius: 10px;
    padding: 10px 8px;
  }
  div[data-testid="metric-container"] label {
    font-size: 0.7rem !important;
  }
  div[data-testid="metric-container"] [data-testid="stMetricValue"] {
    font-size: 1rem !important;
    font-family: 'Space Mono', monospace;
  }

  /* ── SIGNAUX ── */
  .signal-box {
    border-radius: 12px; padding: 18px 12px;
    text-align: center; font-size: 1.6rem; font-weight: 700;
    letter-spacing: 2px; margin-bottom: 10px;
    font-family: 'Space Mono', monospace;
  }
  .signal-buy     { background: linear-gradient(135deg,#0d3b2e,#1a6b4a); border:1px solid #2ecc71; color:#2ecc71; }
  .signal-sell    { background: linear-gradient(135deg,#3b0d0d,#6b1a1a); border:1px solid #e74c3c; color:#e74c3c; }
  .signal-wait    { background: linear-gradient(135deg,#1a1a2e,#2a2a4a); border:1px solid #f39c12; color:#f39c12; }
  .signal-blocked { background: linear-gradient(135deg,#1a1a1a,#2a2a2a); border:1px solid #95a5a6; color:#95a5a6; }

  /* ── CARTES INFO ── */
  .info-card {
    background: #161920; border: 1px solid #2a2d3a;
    border-radius: 10px; padding: 12px; margin-bottom: 10px;
    font-size: 0.82rem; color: #9aa0ba; line-height: 1.55;
  }
  .social-card {
    background: #12151c; border: 1px solid #1e2130;
    border-radius: 8px; padding: 10px 12px;
    margin-bottom: 6px; font-size: 0.8rem; color: #b0b8cc;
  }

  /* ── ALERTES ── */
  .stoploss-alert {
    background:#2d0a0a; border:1px solid #e74c3c;
    border-radius:10px; padding:12px; color:#e74c3c;
    font-weight:700; margin-bottom:10px; font-size:0.9rem;
  }
  .takeprofit-alert {
    background:#0a2d1a; border:1px solid #2ecc71;
    border-radius:10px; padding:12px; color:#2ecc71;
    font-weight:700; margin-bottom:10px; font-size:0.9rem;
  }

  /* ── BADGE SOURCE ── */
  .api-status { font-size:0.7rem; padding:3px 8px; border-radius:4px; display:inline-block; margin-bottom:8px; }
  .api-ok     { background:#0d3b2e; color:#2ecc71; }
  .api-warn   { background:#2a1a00; color:#f39c12; }
  .api-fail   { background:#2d0a0a; color:#e74c3c; }

  /* ── BARRE ÉMOTION ── */
  .emo-bar-bg   { background:#1a1d26; border-radius:8px; height:22px; overflow:hidden; margin:6px 0; }
  .emo-bar-fill { height:100%; border-radius:8px; display:flex; align-items:center;
                  justify-content:center; font-family:'Space Mono',monospace;
                  font-size:0.75rem; font-weight:700; color:#0d0f14; }

  /* ── SOURCE BADGE ── */
  .src-badge { display:inline-block; padding:1px 6px; border-radius:4px;
               font-size:0.68rem; font-weight:600; background:#1e2a3a; color:#4488ff; margin-right:4px; }

  /* ── FOOTER ── */
  .footer { text-align:center; color:#444; font-size:0.68rem;
            margin-top:30px; font-family:'Space Mono',monospace; line-height:1.8; }

  /* ── SIDEBAR mobile ── */
  [data-testid="stSidebar"] { min-width: 280px !important; }

  /* ── TABS ── */
  .stTabs [data-baseweb="tab"] { font-size:0.8rem; padding: 6px 10px; }
</style>
""", unsafe_allow_html=True)


# ─────────────────────────────────────────────
#  TICKERS PRÉDÉFINIS
# ─────────────────────────────────────────────
TICKERS_PREDEFINIS = {
    # CAC 40
    "TotalEnergies (TTE.PA)": "TTE.PA",
    "LVMH (MC.PA)":           "MC.PA",
    "Airbus (AIR.PA)":        "AIR.PA",
    "BNP Paribas (BNP.PA)":   "BNP.PA",
    "Sanofi (SAN.PA)":        "SAN.PA",
    # S&P 500
    "Apple (AAPL)":           "AAPL",
    "Microsoft (MSFT)":       "MSFT",
    "Nvidia (NVDA)":          "NVDA",
    "Amazon (AMZN)":          "AMZN",
    "Tesla (TSLA)":           "TSLA",
    "Palantir (PLTR)":        "PLTR",
    "AMD (AMD)":              "AMD",
    "Netflix (NFLX)":         "NFLX",
    # ETF
    "S&P 500 ETF (SPY)":      "SPY",
    "Nasdaq ETF (QQQ)":       "QQQ",
    "World ETF (IWDA.AS)":    "IWDA.AS",
    "CAC 40 ETF (EL4.DE)":   "EL4.DE",
}

REDDIT_SUBS = ["stocks", "investing", "wallstreetbets", "StockMarket"]

SOURCES_DISPONIBLES = {
    "🥇 Finnhub (temps réel)":        "finnhub",
    "🥈 Twelve Data (~1min)":         "twelve_data",
    "🥉 Yahoo Finance (15min, gratuit)":"yfinance",
    "4️⃣  Alpha Vantage (15min)":       "alpha_vantage",
    "5️⃣  Polygon.io (15min)":          "polygon",
    "🔄 Cascade automatique":          "auto",
}


# ─────────────────────────────────────────────
#  MODÈLE NLP
# ─────────────────────────────────────────────
@st.cache_resource
def charger_modele():
    return pipeline("text-classification", model="ProsusAI/finbert", top_k=1)


# ─────────────────────────────────────────────
#  RECHERCHE DE TICKER VIA YFINANCE
# ─────────────────────────────────────────────
@st.cache_data(ttl=3600)
def verifier_ticker(ticker: str) -> dict | None:
    """
    Vérifie qu'un ticker existe sur Yahoo Finance et retourne ses infos.
    Résultat mis en cache 1 heure pour éviter les appels répétés.
    """
    try:
        t    = yf.Ticker(ticker.upper().strip())
        info = t.fast_info
        nom  = getattr(info, "exchange", "") or ""
        prix = getattr(info, "last_price", None)
        if prix and prix > 0:
            return {
                "ticker": ticker.upper().strip(),
                "nom":    t.info.get("longName", ticker.upper()),
                "prix":   prix,
            }
        return None
    except Exception:
        return None


# ─────────────────────────────────────────────
#  SOURCES DE DONNÉES
# ─────────────────────────────────────────────

def normaliser_colonnes(df: pd.DataFrame) -> pd.DataFrame:
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = [col[0] for col in df.columns]
    else:
        df.columns = [str(col) for col in df.columns]
    return df


def source_finnhub(symbole: str) -> pd.DataFrame:
    if not CLE_FINNHUB:
        return pd.DataFrame()
    try:
        maintenant   = int(datetime.now().timestamp())
        trois_heures = int((datetime.now() - timedelta(hours=3)).timestamp())
        url  = (f"https://finnhub.io/api/v1/stock/candle"
                f"?symbol={symbole}&resolution=1&from={trois_heures}&to={maintenant}"
                f"&token={CLE_FINNHUB}")
        r    = requests.get(url, timeout=10)
        data = r.json()
        if data.get("s") != "ok" or not data.get("c"):
            return pd.DataFrame()
        df = pd.DataFrame({
            "Open": data["o"], "High": data["h"],
            "Low":  data["l"], "Close": data["c"], "Volume": data["v"],
        }, index=pd.to_datetime(data["t"], unit="s"))
        return df
    except Exception:
        return pd.DataFrame()


def source_twelve_data(symbole: str) -> pd.DataFrame:
    if not CLE_TWELVE_DATA:
        return pd.DataFrame()
    try:
        url  = (f"https://api.twelvedata.com/time_series"
                f"?symbol={symbole}&interval=1min&outputsize=200&apikey={CLE_TWELVE_DATA}")
        data = requests.get(url, timeout=10).json()
        if data.get("status") == "error" or "values" not in data:
            return pd.DataFrame()
        df = pd.DataFrame(data["values"])
        df.index = pd.to_datetime(df["datetime"])
        df = df.rename(columns={"open":"Open","high":"High","low":"Low","close":"Close","volume":"Volume"})
        df = df[["Open","High","Low","Close","Volume"]].astype(float).sort_index()
        return df
    except Exception:
        return pd.DataFrame()


def source_yfinance(symbole: str) -> pd.DataFrame:
    for periode, intervalle in [("1d","1m"), ("5d","5m"), ("1mo","30m")]:
        try:
            ticker = yf.Ticker(symbole)
            df     = ticker.history(period=periode, interval=intervalle)
            df     = normaliser_colonnes(df)
            if not df.empty and "Close" in df.columns and len(df) > 10:
                return df[["Open","High","Low","Close","Volume"]].dropna(subset=["Close"])
        except Exception:
            continue
    try:
        df = yf.download(symbole, period="2d", interval="1m", progress=False, auto_adjust=True)
        df = normaliser_colonnes(df)
        if not df.empty and "Close" in df.columns:
            return df[["Open","High","Low","Close","Volume"]].dropna(subset=["Close"])
    except Exception:
        pass
    return pd.DataFrame()


def source_alpha_vantage(symbole: str) -> pd.DataFrame:
    if not CLE_ALPHA_VANTAGE:
        return pd.DataFrame()
    try:
        url  = (f"https://www.alphavantage.co/query"
                f"?function=TIME_SERIES_INTRADAY&symbol={symbole}"
                f"&interval=1min&outputsize=compact&apikey={CLE_ALPHA_VANTAGE}")
        data = requests.get(url, timeout=15).json()
        ts   = data.get("Time Series (1min)", {})
        if not ts:
            return pd.DataFrame()
        rows = [{"Datetime": pd.to_datetime(dt),
                 "Open":  float(v["1. open"]),  "High": float(v["2. high"]),
                 "Low":   float(v["3. low"]),   "Close": float(v["4. close"]),
                 "Volume":float(v["5. volume"])} for dt, v in ts.items()]
        return pd.DataFrame(rows).set_index("Datetime").sort_index()
    except Exception:
        return pd.DataFrame()


def source_polygon(symbole: str) -> pd.DataFrame:
    if not CLE_POLYGON:
        return pd.DataFrame()
    try:
        fin   = datetime.now().strftime("%Y-%m-%d")
        debut = (datetime.now() - timedelta(days=2)).strftime("%Y-%m-%d")
        url   = (f"https://api.polygon.io/v2/aggs/ticker/{symbole}/range/1/minute"
                 f"/{debut}/{fin}?adjusted=true&sort=asc&limit=500&apiKey={CLE_POLYGON}")
        data  = requests.get(url, timeout=10).json()
        if data.get("status") not in ("OK","DELAYED") or not data.get("results"):
            return pd.DataFrame()
        df = pd.DataFrame(data["results"])
        df.index = pd.to_datetime(df["t"], unit="ms")
        df = df.rename(columns={"o":"Open","h":"High","l":"Low","c":"Close","v":"Volume"})
        return df[["Open","High","Low","Close","Volume"]]
    except Exception:
        return pd.DataFrame()


def recuperer_donnees(symbole: str, source_choisie: str) -> tuple[pd.DataFrame, str]:
    """
    Récupère les données selon la source choisie par l'utilisateur.
    Si 'auto' → cascade du plus fiable au moins fiable.
    """
    sym_base = symbole.split(".")[0].upper()

    if source_choisie == "auto":
        sources = [
            ("Finnhub",       lambda: source_finnhub(sym_base)),
            ("Twelve Data",   lambda: source_twelve_data(symbole)),
            ("Yahoo Finance", lambda: source_yfinance(symbole)),
            ("Alpha Vantage", lambda: source_alpha_vantage(sym_base)),
            ("Polygon.io",    lambda: source_polygon(sym_base)),
        ]
    else:
        mapping = {
            "finnhub":       ("Finnhub",       lambda: source_finnhub(sym_base)),
            "twelve_data":   ("Twelve Data",   lambda: source_twelve_data(symbole)),
            "yfinance":      ("Yahoo Finance", lambda: source_yfinance(symbole)),
            "alpha_vantage": ("Alpha Vantage", lambda: source_alpha_vantage(sym_base)),
            "polygon":       ("Polygon.io",    lambda: source_polygon(sym_base)),
        }
        nom, fn = mapping[source_choisie]
        df = fn()
        if df is not None and not df.empty and "Close" in df.columns and len(df) >= 5:
            return df, nom
        # Si la source choisie échoue → on prévient et on tente Yahoo en fallback
        df_yf = source_yfinance(symbole)
        if not df_yf.empty:
            return df_yf, f"Yahoo Finance (fallback — {nom} indisponible)"
        return pd.DataFrame(), f"{nom} indisponible"

    for nom, fn in sources:
        try:
            df = fn()
            if df is not None and not df.empty and "Close" in df.columns and len(df) >= 5:
                return df, nom
        except Exception:
            continue
    return pd.DataFrame(), "Aucune source disponible"


# ─────────────────────────────────────────────
#  INDICATEURS
# ─────────────────────────────────────────────
def calculer_indicateurs(df: pd.DataFrame) -> pd.DataFrame:
    df    = df.copy()
    close = df["Close"].squeeze()
    df["SMA_court"] = ta_lib.trend.sma_indicator(close, window=5, fillna=False)
    fenetre_long    = min(180, len(df) - 1)
    df["SMA_long"]  = ta_lib.trend.sma_indicator(close, window=fenetre_long, fillna=False)
    df["RSI"]       = ta_lib.momentum.rsi(close, window=14, fillna=False)
    return df


# ─────────────────────────────────────────────
#  COLLECTE SOCIALE
# ─────────────────────────────────────────────
def recuperer_stocktwits(symbole: str) -> list:
    try:
        sym  = symbole.split(".")[0].upper()
        r    = requests.get(f"https://api.stocktwits.com/api/2/streams/symbol/{sym}.json",
                            timeout=8, headers={"User-Agent": "MarketBot/1.0"})
        if r.status_code != 200:
            return []
        result = []
        for m in r.json().get("messages", [])[:20]:
            sr = m.get("entities", {}).get("sentiment")
            result.append({"texte": m.get("body",""),
                           "sent_natif": sr.get("basic","neutral") if sr else "neutral",
                           "source": "StockTwits"})
        return result
    except Exception:
        return []


def recuperer_reddit(symbole: str) -> list:
    sym     = symbole.split(".")[0].upper()
    headers = {"User-Agent": "MarketBot/1.0"}
    result  = []
    for sub in REDDIT_SUBS[:2]:
        try:
            r = requests.get(
                f"https://www.reddit.com/r/{sub}/search.json?q={sym}&sort=new&limit=8&t=day",
                headers=headers, timeout=8)
            if r.status_code == 200:
                for p in r.json().get("data",{}).get("children",[]):
                    t = p.get("data",{}).get("title","")
                    if t:
                        result.append({"texte":t,"sent_natif":"neutral","source":f"Reddit r/{sub}"})
        except Exception:
            continue
    return result


def recuperer_news(symbole: str) -> list:
    nom  = symbole.replace(".PA","").replace(".AS","").replace(".DE","").replace(".MI","")
    feed = feedparser.parse(
        f"https://news.google.com/rss/search?q={nom}+stock+finance&hl=fr&gl=FR&ceid=FR:fr")
    return [{"texte": e.title, "sent_natif":"neutral", "source":"Google News",
             "lien": e.link, "date": e.get("published","")}
            for e in feed.entries[:8]]


# ─────────────────────────────────────────────
#  ANALYSE SENTIMENT
# ─────────────────────────────────────────────
def analyser_textes(textes: list, modele) -> list:
    result = []
    for t in textes:
        try:
            pred  = modele(t["texte"][:512])
            label = pred[0][0]["label"].lower()
            score = pred[0][0]["score"]
            if t.get("sent_natif") == "Bullish" and label == "neutral":  label = "positive"
            elif t.get("sent_natif") == "Bearish" and label == "neutral": label = "negative"
            result.append({**t, "sentiment": label, "confiance": score})
        except Exception:
            result.append({**t, "sentiment":"neutral", "confiance":0.5})
    return result


def calculer_score_emotion(analyses: list) -> dict:
    if not analyses:
        return {"score":0.5,"positifs":0,"negatifs":0,"neutres":0,"total":0}
    mapping   = {"positive":1.0,"negative":0.0,"neutral":0.5}
    scores    = []
    compteurs = {"positive":0,"negative":0,"neutral":0}
    for t in analyses:
        val = mapping.get(t["sentiment"],0.5)
        scores.append(0.5 + (val-0.5) * t["confiance"])
        compteurs[t["sentiment"]] = compteurs.get(t["sentiment"],0) + 1
    return {"score": round(sum(scores)/len(scores),3),
            "positifs": compteurs["positive"],
            "negatifs": compteurs["negative"],
            "neutres":  compteurs["neutral"],
            "total":    len(analyses)}


# ─────────────────────────────────────────────
#  SIGNAL
# ─────────────────────────────────────────────
def calculer_signal(df, emotion, prix_achat, sl_pct, tp_pct,
                    seuil_ea, seuil_ev, rsi_a, rsi_v):
    derniere = df.dropna(subset=["SMA_court","SMA_long","RSI"])
    if derniere.empty:
        return {"decision":"ATTENDRE","raison":"Historique insuffisant pour calculer les indicateurs"}
    row   = derniere.iloc[-1]
    sma_c = float(row["SMA_court"])
    sma_l = float(row["SMA_long"])
    rsi   = float(row["RSI"])
    prix  = float(row["Close"])
    score = emotion["score"]
    base  = {"rsi":rsi,"sma_c":sma_c,"sma_l":sma_l}

    if prix_achat and prix_achat > 0:
        var = (prix - prix_achat) / prix_achat * 100
        if var <= -abs(sl_pct):
            return {**base,"decision":"VENDRE","type_alerte":"stoploss",
                    "raison":f"🛑 STOP LOSS déclenché ({var:+.2f}%)","variation_achat":var}
        if var >= abs(tp_pct):
            return {**base,"decision":"VENDRE","type_alerte":"takeprofit",
                    "raison":f"🎯 TAKE PROFIT déclenché ({var:+.2f}%)","variation_achat":var}

    if sma_c > sma_l and rsi < rsi_a:
        if score < seuil_ea:
            return {**base,"decision":"BLOQUÉ",
                    "raison":f"Signal ACHAT détecté mais émotion trop négative ({score:.2f} < {seuil_ea:.2f})"}
        return {**base,"decision":"ACHETER",
                "raison":f"Tendance haussière + RSI bas ({rsi:.1f}) + émotion {score:.2f}"}

    if sma_c < sma_l and rsi > rsi_v:
        if score > seuil_ev:
            return {**base,"decision":"ATTENDRE",
                    "raison":f"Signal VENTE mais émotion encore positive ({score:.2f} > {seuil_ev:.2f})"}
        return {**base,"decision":"VENDRE",
                "raison":f"Tendance baissière + RSI haut ({rsi:.1f}) + émotion {score:.2f}"}

    return {**base,"decision":"ATTENDRE",
            "raison":f"Pas de signal — RSI={rsi:.1f}, SMA court {'>' if sma_c>sma_l else '<'} SMA long"}


# ═══════════════════════════════════════════
#  INTERFACE
# ═══════════════════════════════════════════

st.markdown("## 📈 MarketBot")
st.caption("SMA · RSI · Émotion sociale — StockTwits · Reddit · Presse")

# ── Initialisation session ──
if "tickers_custom" not in st.session_state:
    st.session_state.tickers_custom = {}   # {"NOM": "TICKER"} ajoutés par recherche

# ── SIDEBAR ──
with st.sidebar:
    st.markdown("### 🔍 Rechercher un actif")
    st.caption("Tape un ticker Yahoo Finance (ex: AAPL, MC.PA, BTC-USD)")
    ticker_input = st.text_input("Ticker", placeholder="ex: LVMH → MC.PA").strip().upper()

    if ticker_input:
        with st.spinner("Vérification..."):
            infos = verifier_ticker(ticker_input)
        if infos:
            st.success(f"✅ {infos['nom']} — {infos['prix']:.2f}")
            if st.button("➕ Ajouter à ma liste"):
                label = f"{infos['nom']} ({ticker_input})"
                st.session_state.tickers_custom[label] = ticker_input
                st.rerun()
        else:
            st.error("Ticker introuvable. Vérifie l'orthographe (ex: AAPL, MC.PA)")

    st.markdown("---")

    # Fusionner tickers prédéfinis + custom
    tous_tickers = {**TICKERS_PREDEFINIS, **st.session_state.tickers_custom}

    st.markdown("### 📊 Actif à analyser")
    ticker_label = st.selectbox("", list(tous_tickers.keys()), label_visibility="collapsed")
    symbole      = tous_tickers[ticker_label]

    # Supprimer un ticker custom
    if ticker_label in st.session_state.tickers_custom:
        if st.button("🗑️ Retirer cet actif de la liste"):
            del st.session_state.tickers_custom[ticker_label]
            st.rerun()

    st.markdown("---")
    st.markdown("### 📡 Source de données")
    source_label  = st.selectbox("", list(SOURCES_DISPONIBLES.keys()), label_visibility="collapsed",
                                  index=5)  # Cascade auto par défaut
    source_choisie = SOURCES_DISPONIBLES[source_label]

    # Info disponibilité selon clés chargées
    dispo = {
        "finnhub":       "✅ Clé trouvée" if CLE_FINNHUB       else "❌ Clé manquante dans .env",
        "twelve_data":   "✅ Clé trouvée" if CLE_TWELVE_DATA   else "❌ Clé manquante dans .env",
        "yfinance":      "✅ Toujours disponible (gratuit)",
        "alpha_vantage": "✅ Clé trouvée" if CLE_ALPHA_VANTAGE else "❌ Clé manquante dans .env",
        "polygon":       "✅ Clé trouvée" if CLE_POLYGON       else "❌ Clé manquante dans .env",
        "auto":          "✅ Utilise la meilleure source disponible",
    }
    st.caption(dispo.get(source_choisie, ""))

    st.markdown("---")
    st.markdown("### 🔔 Sécurités")
    sl_pct = st.slider("Stop Loss (%)",   1.0, 10.0, 3.0, 0.5)
    tp_pct = st.slider("Take Profit (%)", 1.0, 20.0, 5.0, 0.5)

    st.markdown("### 💰 Prix d'achat")
    pa_val     = st.number_input("Prix d'achat (€/$)", min_value=0.0, value=0.0, step=0.01)
    prix_achat = pa_val if pa_val > 0 else None

    st.markdown("### 📊 Signal technique")
    rsi_a = st.slider("RSI seuil achat (< X)", 20, 50, 40)
    rsi_v_seuil = st.slider("RSI seuil vente (> X)", 50, 80, 60)

    st.markdown("### 😊 Filtre émotion")
    seuil_ea = st.slider("Score min pour acheter", 0.0, 1.0, 0.50, 0.05)
    seuil_ev = st.slider("Score max avant vente",  0.0, 1.0, 0.55, 0.05)

    st.markdown("### ⏱️ Actualisation")
    actualisation = st.slider("Intervalle (secondes)", 30, 300, 60, 30)

# ── CHARGEMENT MODÈLE ──
modele_nlp = charger_modele()
placeholder = st.empty()

while True:
    with placeholder.container():
        with st.spinner("Analyse en cours..."):
            df, source_utilisee = recuperer_donnees(symbole, source_choisie)

            if df.empty:
                st.error(
                    "⚠️ **Aucune donnée disponible.**\n\n"
                    "**Solutions :**\n"
                    "- Change de source dans la sidebar\n"
                    "- Vérifie que le ticker est correct\n"
                    "- Ajoute une clé API dans le fichier `.env`\n"
                    "- Yahoo Finance est parfois temporairement bloqué — réessaie dans 30s"
                )
                time.sleep(30)
                continue

            df            = calculer_indicateurs(df)
            textes        = (recuperer_stocktwits(symbole)
                             + recuperer_reddit(symbole)
                             + recuperer_news(symbole))
            analyses      = analyser_textes(textes, modele_nlp)
            emotion       = calculer_score_emotion(analyses)
            signal        = calculer_signal(df, emotion, prix_achat,
                                            sl_pct, tp_pct, seuil_ea, seuil_ev,
                                            rsi_a, rsi_v_seuil)

        # ── En-tête actif ──
        close_s      = df["Close"].squeeze()
        prix_actuel  = float(close_s.iloc[-1])
        prix_debut   = float(close_s.iloc[0])
        var_pct      = (prix_actuel - prix_debut) / prix_debut * 100
        couleur_src  = ("api-ok" if source_utilisee in ("Finnhub","Twelve Data")
                        else "api-warn" if "indisponible" not in source_utilisee
                        else "api-fail")

        st.markdown(
            f"<span class='api-status {couleur_src}'>📡 {source_utilisee}</span>",
            unsafe_allow_html=True)

        # ── MÉTRIQUES — 2 colonnes sur mobile ──
        col1, col2 = st.columns(2)
        col1.metric("💰 Prix",      f"{prix_actuel:.2f}", f"{var_pct:+.2f}%")
        rsi_v = signal.get("rsi")
        col2.metric("📉 RSI (14)",  f"{rsi_v:.1f}" if rsi_v else "N/A")

        col3, col4 = st.columns(2)
        sma_c = signal.get("sma_c"); sma_l = signal.get("sma_l")
        col3.metric("📊 Tendance",  "↗ Haussière" if (sma_c and sma_l and sma_c > sma_l) else "↘ Baissière")
        score_e = emotion["score"]
        col4.metric("🧠 Émotion",   f"{score_e:.2f}/1.0",
                    "😊 Positif" if score_e>=0.6 else ("😟 Négatif" if score_e<=0.4 else "😐 Neutre"))

        if prix_achat:
            var_a = (prix_actuel - prix_achat) / prix_achat * 100
            st.metric(f"📌 Vs achat ({prix_achat:.2f})", f"{prix_actuel:.2f}", f"{var_a:+.2f}%")

        st.divider()

        # ── ALERTES ──
        if signal.get("type_alerte") == "stoploss":
            st.markdown(f'<div class="stoploss-alert">{signal["raison"]}</div>',
                        unsafe_allow_html=True)
        elif signal.get("type_alerte") == "takeprofit":
            st.markdown(f'<div class="takeprofit-alert">{signal["raison"]}</div>',
                        unsafe_allow_html=True)

        # ── SIGNAL ──
        css   = {"ACHETER":"signal-buy","VENDRE":"signal-sell",
                 "ATTENDRE":"signal-wait","BLOQUÉ":"signal-blocked"
                 }.get(signal["decision"],"signal-wait")
        emoji = {"ACHETER":"🟢","VENDRE":"🔴","ATTENDRE":"🟡","BLOQUÉ":"⛔"
                 }.get(signal["decision"],"🟡")
        st.markdown(f'<div class="signal-box {css}">{emoji} {signal["decision"]}</div>',
                    unsafe_allow_html=True)
        st.markdown(f'<div class="info-card">{signal["raison"]}</div>',
                    unsafe_allow_html=True)

        # ── ONGLETS : Émotion / Indicateurs / Graphique / Social ──
        tab1, tab2, tab3, tab4 = st.tabs(["🧠 Émotion", "📊 Indicateurs", "📈 Graphique", "🗣️ Social"])

        with tab1:
            pct     = int(score_e * 100)
            couleur = "#2ecc71" if score_e>=0.6 else ("#e74c3c" if score_e<=0.4 else "#f39c12")
            st.markdown("""<div style='display:flex;justify-content:space-between;
                         font-size:.7rem;color:#666;'>
                         <span>0.0 — panique</span><span>1.0 — euphorie</span></div>""",
                        unsafe_allow_html=True)
            st.markdown(f"""<div class="emo-bar-bg">
              <div class="emo-bar-fill" style="width:{pct}%;background:{couleur}">
                {score_e:.2f}
              </div></div>""", unsafe_allow_html=True)
            c1, c2, c3 = st.columns(3)
            c1.metric("😊 Positifs", emotion["positifs"])
            c2.metric("😟 Négatifs", emotion["negatifs"])
            c3.metric("😐 Neutres",  emotion["neutres"])
            st.caption(f"Total : {emotion['total']} messages analysés — StockTwits · Reddit · Google News")

        with tab2:
            if sma_c and sma_l and rsi_v:
                st.dataframe(pd.DataFrame({
                    "Indicateur":     ["SMA court", "SMA long", "RSI (14)", "Émotion"],
                    "Valeur":         [f"{sma_c:.3f}", f"{sma_l:.3f}",
                                       f"{rsi_v:.1f}", f"{score_e:.3f}"],
                    "Signal":         [
                        "🟢 Haussier" if sma_c > sma_l else "🔴 Baissier",
                        "🟢 Haussier" if sma_c > sma_l else "🔴 Baissier",
                        "🟢 Survendu" if rsi_v<40 else ("🔴 Suracheté" if rsi_v>60 else "🟡 Neutre"),
                        "🟢 Positif"  if score_e>=0.6 else ("🔴 Négatif" if score_e<=0.4 else "🟡 Neutre"),
                    ],
                }), use_container_width=True, hide_index=True)
            else:
                st.warning("Indicateurs en cours de calcul — historique insuffisant.")

        with tab3:
            chart_df = df[["Close","SMA_court","SMA_long"]].dropna().tail(300)
            st.line_chart(chart_df, color=["#3a7bd5","#f39c12","#e74c3c"],
                          height=220)
            st.caption("🔵 Prix  🟡 SMA court  🔴 SMA long")

        with tab4:
            for t in analyses[:8]:
                e_s     = {"positive":"🟢","negative":"🔴","neutral":"⚪"
                           }.get(t.get("sentiment","neutral"),"⚪")
                texte   = t["texte"][:90] + ("…" if len(t["texte"])>90 else "")
                lien    = t.get("lien","")
                contenu = (f'<a href="{lien}" target="_blank" '
                           f'style="color:#e8eaf0;text-decoration:none;">{texte}</a>'
                           if lien else texte)
                st.markdown(f"""<div class="social-card">
                  {e_s} {contenu}<br>
                  <span class="src-badge">{t.get('source','')}</span>
                  <span style="color:#444;font-size:.68rem;">{t.get('confiance',0.5):.0%}</span>
                </div>""", unsafe_allow_html=True)

        st.markdown(f"""<div class="footer">
          📡 Données : {source_utilisee} · Sentiment : FinBERT NLP<br>
          ⚠️ Outil d'aide à la réflexion — pas un conseil financier<br>
          🕐 {datetime.now().strftime("%d/%m/%Y %H:%M:%S")}
        </div>""", unsafe_allow_html=True)

    time.sleep(actualisation)