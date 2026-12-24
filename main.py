
import os
import time
import requests

COINBASE_URL = "https://api.exchange.coinbase.com"
TELEGRAM_URL = "https://api.telegram.org"

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")
print("Telegram token loaded:", bool(TOKEN))
print("Telegram chat ID loaded:", bool(CHAT_ID))

def get_candles():
    url = f"{COINBASE_URL}/products/BTC-USD/candles"

    response = requests.get(
        url,
        params={"granularity": 300},
        timeout=20
    )
    response.raise_for_status()

    candles = sorted(
        response.json(),
        key=lambda x: x[0]
    )

    now = int(time.time())
    candles = [
        c for c in candles
        if c[0] + 300 <= now
    ]

    if len(candles) < 60:
        raise ValueError("Not enough completed candles")

    return candles


def ema(values, period):
    multiplier = 2 / (period + 1)
    result = [values[0]]

    for value in values[1:]:
        result.append(
            value * multiplier +
            result[-1] * (1 - multiplier)
        )

    return result


def rsi(values, period=14):
    changes = [
        values[i] - values[i - 1]
        for i in range(1, len(values))
    ]

    gains = [max(x, 0) for x in changes]
    losses = [max(-x, 0) for x in changes]

    avg_gain = sum(gains[-period:]) / period
    avg_loss = sum(losses[-period:]) / period

    if avg_loss == 0:
        return 100

    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))


def analyze(candles):
    closes = [float(c[4]) for c in candles]
    volumes = [float(c[5]) for c in candles]

    fast = ema(closes, 9)
    slow = ema(closes, 21)
    trend = ema(closes, 50)

    current_rsi = rsi(closes)

    macd_fast = ema(closes, 12)
    macd_slow = ema(closes, 26)

    macd = [
        a - b for a, b in zip(macd_fast, macd_slow)
    ]

    signal = ema(macd, 9)

    score = 0

    if fast[-1] > slow[-1] > trend[-1]:
        score += 2
    elif fast[-1] < slow[-1] < trend[-1]:
        score -= 2

    if closes[-1] > closes[-4]:
        score += 1
    elif closes[-1] < closes[-4]:
        score -= 1

    if macd[-1] > signal[-1]:
        score += 1
    elif macd[-1] < signal[-1]:
        score -= 1

    if 52 <= current_rsi <= 68:
        score += 1
    elif 32 <= current_rsi <= 48:
        score -= 1

    avg_volume = sum(volumes[-21:-1]) / 20
    volume_ok = volumes[-1] > avg_volume

    if score >= 4 and volume_ok:
        return "UP", "STRONG"
    elif score <= -4 and volume_ok:
        return "DOWN", "STRONG"
    elif score >= 3:
        return "UP", "MODERATE"
    elif score <= -3:
        return "DOWN", "MODERATE"

    return "NO TRADE", "WAIT"


def send_telegram(message):
    if not TOKEN or not CHAT_ID:
        raise ValueError("Missing Telegram token or chat ID")

    url = f"{TELEGRAM_URL}/bot{TOKEN}/sendMessage"

    response = requests.post(
        url,
        data={
            "chat_id": CHAT_ID,
            "text": message
        },
        timeout=20
    )

    response.raise_for_status()


def main():
    candles = get_candles()

    direction, strength = analyze(candles)

    price = float(candles[-1][4])

    message = (
        "BTC 5-MINUTE PREDICTOR\n\n"
        f"Signal: {direction}\n"
        f"Strength: {strength}\n"
        f"BTC Price: ${price:,.2f}\n\n"
        "Research signal only. No guaranteed wins."
    )

    print(message)

    # Send ALL results, including NO TRADE.
    send_telegram(message)


if __name__ == "__main__":
    main()
