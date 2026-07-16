import streamlit as st
import pandas as pd
import requests
import json
import time
from datetime import datetime

# Настройки страницы
st.set_page_config(
    page_title="Hyperliquid Momentum Scanner for Veles",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Кастомный CSS для красивого темного стиля
st.markdown("""
    <style>
        .reportview-container {
            background-color: #0f111a;
        }
        .main {
            background-color: #0f111a;
            color: #e2e8f0;
        }
        h1, h2, h3 {
            color: #a78bfa !important;
            font-family: 'Inter', sans-serif;
        }
        .stButton>button {
            background-color: #7c3aed !important;
            color: white !important;
            border-radius: 6px;
            border: none;
            padding: 0.5rem 1rem;
            font-weight: bold;
        }
        .stButton>button:hover {
            background-color: #6d28d9 !important;
        }
        .metric-card {
            background-color: #1e1b4b;
            padding: 15px;
            border-radius: 8px;
            border-left: 5px solid #a78bfa;
            margin-bottom: 15px;
        }
        .highlight-text {
            color: #34d399;
            font-weight: bold;
        }
    </style>
""", unsafe_allow_html=True)

# API Endpoint Hyperliquid
HYPERLIQUID_API_URL = "https://api.hyperliquid.xyz/info"

def get_hyperliquid_meta():
    """Получение метаданных по всем парам"""
    payload = {"type": "meta"}
    try:
        response = requests.post(HYPERLIQUID_API_URL, json=payload, timeout=10)
        if response.status_code == 200:
            return response.json()
    except Exception as e:
        st.error(f"Ошибка получения метаданных: {e}")
    return None

def get_all_mids():
    """Получение текущих средних цен"""
    payload = {"type": "allMids"}
    try:
        response = requests.post(HYPERLIQUID_API_URL, json=payload, timeout=10)
        if response.status_code == 200:
            return response.json()
    except Exception as e:
        st.error(f"Ошибка получения цен: {e}")
    return {}

def get_historical_candles(coin, interval="15m", limit=100):
    """Загрузка исторических свечей для расчета ATR и Импульса"""
    now_ms = int(time.time() * 1000)
    multiplier = 60 * 1000
    if interval == "5m":
        multiplier *= 5
    elif interval == "15m":
        multiplier *= 15
    elif interval == "1h":
        multiplier *= 60
    elif interval == "1d":
        multiplier *= 1440
        
    start_ms = now_ms - (limit * multiplier)
    
    payload = {
        "type": "candleSnapshot",
        "req": {
            "coin": coin,
            "interval": interval,
            "startTime": start_ms,
            "endTime": now_ms
        }
    }
    try:
        response = requests.post(HYPERLIQUID_API_URL, json=payload, timeout=10)
        if response.status_code == 200:
            data = response.json()
            if data:
                df = pd.DataFrame(data)
                df.rename(columns={
                    't': 'timestamp', 'o': 'open', 'h': 'high', 
                    'l': 'low', 'c': 'close', 'v': 'volume'
                }, inplace=True)
                for col in ['open', 'high', 'low', 'close', 'volume']:
                    df[col] = df[col].astype(float)
                df['datetime'] = pd.to_datetime(df['timestamp'], unit='ms')
                return df
    except Exception as e:
        pass
    return pd.DataFrame()

# Главный экран
st.title("⚡ Hyperliquid Momentum Scanner for Veles")
st.markdown("Сканер горячих импульсных монет на бирже **Hyperliquid** для быстрой интрадей-настройки ботов **Veles Finance**.")

# Боковое меню
st.sidebar.header("🎛️ Настройки Сканера")
timeframe = st.sidebar.selectbox("Интервал импульса", ["5m", "15m", "1h"], index=1)
min_volume = st.sidebar.number_input("Минимальный объем (24ч, $)", value=1000000, step=100000)
atr_period = st.sidebar.slider("Период ATR (свечей)", 5, 20, 14)

st.sidebar.markdown("---")
st.sidebar.markdown("### 💡 Как связать с Veles:")
st.sidebar.info(
    "1. Выберите самую волатильную монету из таблицы.\n"
    "2. Настройте сигнальный вебхук в TradingView или используйте внутренние индикаторы Veles.\n"
    "3. Скопируйте параметры сетки и вставьте их в настройки вашего бота."
)

# Загрузка данных
with st.spinner("Получение данных с Hyperliquid API..."):
    meta = get_hyperliquid_meta()
    mids = get_all_mids()

if meta and mids:
    universe = meta.get("universe", [])
    data_rows = []
    
    total_assets = len(universe)
    st.write(f"Обнаружено активных пар: **{total_assets}**")
    
    search_query = st.text_input("🔍 Быстрый поиск монеты (например, BTC, PURR, SOL)", "").upper()
    
    processed_count = 0
    progress_bar = st.progress(0)
    
    scanned_assets = []
    for idx, asset_info in enumerate(universe):
        name = asset_info["name"]
        
        if search_query and search_query not in name:
            continue
            
        # Ограничиваем сканирование топ-30 монетами для высокой скорости, если нет точного поиска
        if not search_query and processed_count >= 30:
            break
            
        scanned_assets.append(name)
        processed_count += 1
        
    for idx, name in enumerate(scanned_assets):
        progress_bar.progress((idx + 1) / len(scanned_assets))
        
        df = get_historical_candles(name, interval=timeframe, limit=20)
        
        if not df.empty:
            curr_price = float(mids.get(name, 0))
            if curr_price == 0:
                curr_price = df['close'].iloc[-1]
                
            if len(df) >= 4:
                price_prev = df['close'].iloc[-4]
                pct_change = ((curr_price - price_prev) / price_prev) * 100
                
                # Расчет ATR
                df['prev_close'] = df['close'].shift(1)
                df['tr1'] = df['high'] - df['low']
                df['tr2'] = (df['high'] - df['prev_close']).abs()
                df['tr3'] = (df['low'] - df['prev_close']).abs()
                df['tr'] = df[['tr1', 'tr2', 'tr3']].max(axis=1)
                atr = df['tr'].rolling(window=min(atr_period, len(df))).mean().iloc[-1]
                atr_percent = (atr / curr_price) * 100
                
                volume_24h = df['volume'].iloc[-20:].sum() * curr_price
                
                if volume_24h >= min_volume:
                    data_rows.append({
                        "Монета": name,
                        "Цена ($)": f"{curr_price:.6g}",
                        "Импульс (%)": round(pct_change, 2),
                        "ATR (%)": round(atr_percent, 2),
                        "Объем 24ч ($)": int(volume_24h)
                    })
                    
    progress_bar.empty()
    
    if data_rows:
        scan_df = pd.DataFrame(data_rows)
        scan_df['Абс_Импульс'] = scan_df['Импульс (%)'].abs()
        scan_df = scan_df.sort_values(by="Абс_Импульс", ascending=False).drop(columns=['Абс_Импульс'])
        
        col1, col2 = st.columns([2, 1])
        
        with col1:
            st.subheader("🔥 Таблица Горячих Монет (Alpha Hot Coins)")
            st.dataframe(
                scan_df.style.background_gradient(subset=['Импульс (%)'], cmap='coolwarm'),
                use_container_width=True,
                hide_index=True
            )
            
        with col2:
            st.subheader("🛠️ Генератор настроек Veles")
            
            selected_coin = st.selectbox("Выберите монету для настройки Veles", scan_df['Монета'].tolist())
            coin_data = scan_df[scan_df['Монета'] == selected_coin].iloc[0]
            
            atr_val = float(coin_data['ATR (%)'])
            imp_val = float(coin_data['Импульс (%)'])
            
            # Динамический расчет параметров Veles на основе ATR актива
            suggested_coverage = max(4.0, round(atr_val * 1.5, 2))
            suggested_orders = 6
            suggested_step = round(suggested_coverage / suggested_orders, 2)
            
            st.markdown(f"""
            <div class="metric-card">
                <h4>Аналитика по {selected_coin}</h4>
                <p>Текущий ATR ({timeframe}): <span class="highlight-text">{atr_val}%</span></p>
                <p>Импульс за 3 свечи: <span class="highlight-text">{imp_val}%</span></p>
            </div>
            """, unsafe_allow_html=True)
            
            st.markdown("### Рекомендуемые параметры Veles:")
            
            veles_mode = "LONG" if imp_val >= 0 else "SHORT"
            veles_filter = f"Цена изм. за 1м > {round(max(0.3, atr_val * 0.15), 2)}%" if veles_mode == "LONG" else f"Цена изм. за 1м < -{round(max(0.3, atr_val * 0.15), 2)}%"
            
            st.write(f"**Направление:** `{veles_mode}`")
            st.write(f"**Фильтр входа:** `{veles_filter}`")
            st.write(f"**Перекрытие сетки:** `{suggested_coverage}%` (подстроено под ATR)")
            st.write(f"**Количество ордеров:** `{suggested_orders}`")
            st.write(f"**Шаг распределения:** `{suggested_step}%` (Мартингейл ~80%)")
            st.write(f"**Стоп-Лосс:** `-{round(suggested_coverage * 0.6, 2)}%` от средней цены")
            st.write(f"**Стоп в БУ:** при достижении `+{round(suggested_step * 1.2, 2)}%` прибыли")
            
            st.success("🎯 Конфигурация автоматически защищает от выбивания сетки за счет динамической подстройки под волатильность.")
    else:
        st.warning("Нет монет, соответствующих критериям фильтрации.")
else:
    st.error("Не удалось подключиться к API Hyperliquid.")