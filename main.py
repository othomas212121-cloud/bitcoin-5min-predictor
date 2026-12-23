
import os
import requests
from datetime import datetime, timezone

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]

COINBASE_URL = (
    "https://api.exchange.coinbase.com/products/"
    "BTC-USD/candles?granularity=300"
)

def get_price_data():
    response = requests.get(COINBASE_URL, timeout=15)
    response.raise_for_status()

    candles = sorted(response.json(), key=lambda x: x[0])

    # Exclude the currently forming 5-minute candle
    current_bucket = int(datetime.now(timezone.utc).timestamp()) // 300 * 300
    candles = [c for c in candles if c[0] < current_bucket]

    if len(candles) < 30:
        raise ValueError("Not enough completed candles")

    return [float(c[4]) for c in candles[-30:]]

def analyze(prices):
    recent = prices[-21:]

    short_ema = sum(recent[-9:]) / 9
    long_ema = sum(recent[-21:]) / 21

    changes = [
        prices[i] - prices[i - 1]
        for i in range(len(prices) - 14, len(prices))
    ]

    gains = sum(max(x, 0) for x in changes) / 14
    losses = sum(max(-x, 0) for x in changes) / 14

    if losses == 0:
        rsi = 100
    else:
        rsi = 100 - (100 / (1 + gains / losses))

    if short_ema > long_ema and rsi > 52:
        signal = "UP"
    elif short_ema < long_ema and rsi < 48:
        signal = "DOWN"
    else:
        signal = "NO SIGNAL"

    return signal, rsi, prices[-1]

def send_telegram(message):
    updates = requests.get(
        f"https://api.telegram.org/bot{TOKEN}/getUpdates",
        timeout=15
    )
    updates.raise_for_status()

    results = updates.json().get("result", [])

    chats = [
        update["message"]["chat"]["id"]
        for update in results
        if update.get("message")
        and update["message"].get("text", "").startswith("/start")
    ]

    if not chats:
        raise ValueError(
            "Open your Telegram bot and send /start first"
        )

    chat_id = chats[-1]

    response = requests.post(
        f"https://api.telegram.org/bot{TOKEN}/sendMessage",
        json={"chat_id": chat_id, "text": message},
        timeout=15
    )
    response.raise_for_status()

def main():
    prices = get_price_data()
    signal, rsi, price = analyze(prices)

    message = (
        "₿ BITCOIN 5-MINUTE SIGNAL\n\n"
        f"Signal: {signal}\n"
        f"BTC Price: ${price:,.2f}\n"
        f"RSI: {rsi:.1f}\n\n"
        "Based on completed 5-minute candles.\n"
        "Not a guaranteed prediction."
    )

    send_telegram(message)
    print(message)

if __name__ == "__main__":
    main()
