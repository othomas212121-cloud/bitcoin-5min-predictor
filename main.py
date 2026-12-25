
import os
import json
import time
import requests

COINBASE = "https://api.exchange.coinbase.com"
TELEGRAM = "https://api.telegram.org"
STATE_FILE = "bot_state.json"
INTERVAL = 300

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")


def get_candles():
    response = requests.get(
        f"{COINBASE}/products/BTC-USD/candles",
        params={"granularity": INTERVAL},
        timeout=20
    )
    response.raise_for_status()

    now = int(time.time())
    candles = sorted(response.json(), key=lambda c: c[0])

    return [
        c for c in candles
        if c[0] + INTERVAL <= now
    ]


def ema(values, period):
    alpha = 2 / (period + 1)
    result = [values[0]]

    for value in values[1:]:
        result.append(
            alpha * value + (1 - alpha) * result[-1]
        )

    return result


def rsi(values, period=14):
    changes = [
        values[i] - values[i - 1]
        for i in range(1, len(values))
    ]

    gains = [max(x, 0) for x in changes]
    losses = [max(-x, 0) for x in changes]

    if len(changes) < period:
        return 50

    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period

    for i in range(period, len(changes)):
        avg_gain = (
            avg_gain * (period - 1) + gains[i]
        ) / period
        avg_loss = (
            avg_loss * (period - 1) + losses[i]
        ) / period

    if avg_loss == 0:
        return 100

    return 100 - 100 / (1 + avg_gain / avg_loss)


def analyze(candles):
    closes = [float(c[4]) for c in candles]
    volumes = [float(c[5]) for c in candles]

    fast = ema(closes, 9)
    slow = ema(closes, 21)
    trend = ema(closes, 50)

    macd_fast = ema(closes, 12)
    macd_slow = ema(closes, 26)
    macd = [
        a - b for a, b in zip(macd_fast, macd_slow)
    ]
    macd_signal = ema(macd, 9)

    current_rsi = rsi(closes)

    score = 0

    if fast[-1] > slow[-1] > trend[-1]:
        score += 2
    elif fast[-1] < slow[-1] < trend[-1]:
        score -= 2

    if closes[-1] > closes[-4]:
        score += 1
    elif closes[-1] < closes[-4]:
        score -= 1

    if macd[-1] > macd_signal[-1]:
        score += 1
    elif macd[-1] < macd_signal[-1]:
        score -= 1

    if 52 <= current_rsi <= 68:
        score += 1
    elif 32 <= current_rsi <= 48:
        score -= 1

    avg_volume = sum(volumes[-21:-1]) / 20
    volume_ok = volumes[-1] > avg_volume

    if score >= 4 and volume_ok:
        direction, strength = "UP", "STRONG"
    elif score <= -4 and volume_ok:
        direction, strength = "DOWN", "STRONG"
    elif score >= 3:
        direction, strength = "UP", "MODERATE"
    elif score <= -3:
        direction, strength = "DOWN", "MODERATE"
    else:
        direction, strength = "NO TRADE", "WAIT"

    return direction, strength, current_rsi, score, volume_ok


def load_state():
    try:
        with open(STATE_FILE) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {"pending": [], "history": [], "last_candle": 0}


def save_state(state):
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2)


def send_telegram(message):
    if not TOKEN or not CHAT_ID:
        raise ValueError("Telegram credentials missing")

    response = requests.post(
        f"{TELEGRAM}/bot{TOKEN}/sendMessage",
        data={"chat_id": CHAT_ID, "text": message},
        timeout=20
    )
    response.raise_for_status()


def settle_predictions(state, candles):
    by_time = {int(c[0]): c for c in candles}
    remaining = []

    for p in state["pending"]:
        target = p["target_time"]

        if target not in by_time:
            remaining.append(p)
            continue

        close = float(by_time[target][4])

        if close > p["price"]:
            actual = "UP"
        elif close < p["price"]:
            actual = "DOWN"
        else:
            actual = "NEUTRAL"

        if actual == "NEUTRAL":
            result = "NEUTRAL"
        elif actual == p["direction"]:
            result = "WIN"
        else:
            result = "LOSS"

        p.update({
            "actual": actual,
            "close_price": close,
            "result": result
        })

        state["history"].append(p)

        send_telegram(
            "BTC PREDICTION RESULT\n\n"
            f"Prediction: {p['direction']}\n"
            f"Actual: {actual}\n"
            f"Result: {result}\n"
            f"Start: ${p['price']:,.2f}\n"
            f"Close: ${close:,.2f}"
        )

    state["pending"] = remaining
    state["history"] = state["history"][-500:]


def accuracy_report(state):
    results = [
        p for p in state["history"]
        if p.get("result") in ("WIN", "LOSS")
    ]

    if not results:
        return "No completed predictions yet."

    wins = sum(p["result"] == "WIN" for p in results)
    losses = sum(p["result"] == "LOSS" for p in results)

    recent = results[-20:]
    recent_wins = sum(p["result"] == "WIN" for p in recent)

    return (
        "BTC BOT ACCURACY\n\n"
        f"Completed: {len(results)}\n"
        f"Wins: {wins}\n"
        f"Losses: {losses}\n"
        f"Overall: {wins / len(results) * 100:.1f}%\n"
        f"Last {len(recent)}: {recent_wins / len(recent) * 100:.1f}%"
    )


def main():
    print("BTC PREDICTOR V2")

    candles = get_candles()

    if len(candles) < 60:
        raise ValueError("Not enough candles")

    state = load_state()

    settle_predictions(state, candles)

    latest = candles[-1]
    candle_time = int(latest[0])

    if state["last_candle"] == candle_time:
        print("Already processed this candle.")
        save_state(state)
        return

    direction, strength, current_rsi, score, volume_ok = analyze(candles)

    price = float(latest[4])

    message = (
        "BTC 5-MINUTE PREDICTOR V2\n\n"
        f"Signal: {direction}\n"
        f"Strength: {strength}\n"
        f"BTC Price: ${price:,.2f}\n"
        f"RSI: {current_rsi:.2f}\n"
        f"Score: {score}\n"
        f"Volume confirmation: {volume_ok}\n\n"
        "Research signal only. No guaranteed wins."
    )

    print(message)
    send_telegram(message)

    if direction in ("UP", "DOWN"):
        state["pending"].append({
            "direction": direction,
            "strength": strength,
            "price": price,
            "candle_time": candle_time,
            "target_time": candle_time + INTERVAL,
            "result": "PENDING"
        })

    state["last_candle"] = candle_time

    if len(state["history"]) and len(state["history"]) % 10 == 0:
        send_telegram(accuracy_report(state))

    save_state(state)


if __name__ == "__main__":
    main()
