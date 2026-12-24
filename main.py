
import os
import time
import requests

COINBASE_URL = "https://api.exchange.coinbase.com"
TELEGRAM_URL = "https://api.telegram.org"

def get_candles():
    url = f"{COINBASE_URL}/products/BTC-USD/candles"
    response = requests.get(
        url,
        params={"granularity": 300},
        timeout=20
    )
    response.raise_for_status()

    now = int(time.time())
    candles = response.json()

    # Coinbase format: time, low, high, open, close, volume
    candles = sorted(candles, key=lambda x: x[0])

    # Keep only fully completed 5-minute candles
    candles = [
        c for c in candles
        if int(c[0]) + 300 <= now
    ]

    if len(candles) < 60:
        raise ValueError("Not enough completed candles")

    return candles

def ema(values, period):
    multiplier = 2 / (period + 1)
    result = values[0]

    for value in values[1:]:
        result = (value * multiplier) + (
            result * (1 - multiplier)
        )

    return result

def calculate_rsi(values, period=14):
    changes = [
        values[i] - values[i - 1]
        for i in range(1, len(values))
    ]

    recent = changes[-period:]
    gains = [max(x, 0) for x in recent]
    losses = [max(-x, 0) for x in recent]

    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period

    if avg_loss == 0:
        return 100 if avg_gain > 0 else 50

    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))

def analyze():
    candles = get_candles()

    closes = [float(c[4]) for c in candles]
    volumes = [float(c[5]) for c in candles]

    price = closes[-1]

    ema9 = ema(closes[-40:], 9)
    ema21 = ema(closes[-80:], 21)

    # MACD using 12 and 26 period EMAs
    fast = ema(closes[-60:], 12)
    slow = ema(closes[-60:], 26)
    macd = fast - slow

    macd_values = []
    for i in range(35, len(closes)):
        sample = closes[:i + 1]
        macd_values.append(
            ema(sample[-35:], 12) -
            ema(sample[-35:], 26)
        )

    signal_line = ema(macd_values[-9:], 9)
    histogram = macd - signal_line

    rsi = calculate_rsi(closes)

    average_volume = sum(volumes[-21:-1]) / 20
    volume_ratio = (
        volumes[-1] / average_volume
        if average_volume > 0 else 0
    )

    score = 0
    reasons = []

    if ema9 > ema21:
        score += 1
        reasons.append("EMA bullish")
    else:
        score -= 1
        reasons.append("EMA bearish")

    if histogram > 0:
        score += 1
        reasons.append("MACD bullish")
    else:
        score -= 1
        reasons.append("MACD bearish")

    if 50 < rsi < 70:
        score += 1
        reasons.append("RSI bullish")
    elif 30 < rsi < 50:
        score -= 1
        reasons.append("RSI bearish")
    else:
        reasons.append("RSI extreme")

    if closes[-1] > closes[-2]:
        score += 1
        reasons.append("Price rising")
    else:
        score -= 1
        reasons.append("Price falling")

    if volume_ratio >= 1.2:
        reasons.append("Volume confirmed")
    else:
        reasons.append("Weak volume confirmation")

    if score >= 3 and volume_ratio >= 1.2:
        signal = "UP"
    elif score <= -3 and volume_ratio >= 1.2:
        signal = "DOWN"
    else:
        signal = "NO TRADE"

    message = (
        "₿ BITCOIN 5-MINUTE SIGNAL\n\n"
        f"Signal: {signal}\n"
        f"BTC Price: ${price:,.2f}\n"
        f"RSI: {rsi:.1f}\n"
        f"EMA 9: ${ema9:,.2f}\n"
        f"EMA 21: ${ema21:,.2f}\n"
        f"MACD Histogram: {histogram:.4f}\n"
        f"Volume Ratio: {volume_ratio:.2f}x\n"
        f"Indicator Score: {score}/4\n\n"
        "Analysis: " + ", ".join(reasons) + "\n\n"
        "Based on completed 5-minute candles.\n"
        "Experimental signal, not guaranteed."
    )

    return message

def send_telegram(message):
    token = os.environ.get(
        "TELEGRAM_BOT_TOKEN", ""
    ).strip()

    if not token:
        raise ValueError("Missing Telegram token")

    base = f"{TELEGRAM_URL}/bot{token}"

    updates = requests.get(
        f"{base}/getUpdates",
        timeout=20
    )
    updates.raise_for_status()

    data = updates.json()

    if not data.get("ok"):
        raise ValueError("Telegram could not read updates")

    chat_id = None

    for update in reversed(data.get("result", [])):
        msg = (
            update.get("message")
            or update.get("edited_message")
        )
        if msg and msg.get("chat"):
            chat_id = msg["chat"]["id"]
            break

    if chat_id is None:
        raise ValueError(
            "Open your Telegram bot and send /start first"
        )

    response = requests.post(
        f"{base}/sendMessage",
        data={
            "chat_id": chat_id,
            "text": message
        },
        timeout=20
    )
    response.raise_for_status()

    if not response.json().get("ok"):
        raise ValueError("Telegram failed to send message")

def main():
    message = analyze()
    print(message)
    send_telegram(message)
    print("Telegram signal sent successfully!")

if __name__ == "__main__":
    main()
