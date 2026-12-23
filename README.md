# bitcoin-5min-predictor
Free Polymarket Bitcoin 5-minute prediction assistant

import json
import urllib.request
from datetime import datetime, timezone

BINANCE_URL = "https://api.binance.com/api/v3/klines?symbol=BTCUSDT&interval=1m&limit=30"

def get_bitcoin_data():
    request = urllib.request.Request(
        BINANCE_URL,
        headers={"User-Agent": "BitcoinPredictor"}
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.loads(response.read().decode())

def predict():
    candles = get_bitcoin_data()

    closes = [float(candle[4]) for candle in candles]
    volumes = [float(candle[5]) for candle in candles]

    previous = closes[-2]
    current = closes[-1]
    change = (current - previous) / previous * 100

    short_average = sum(closes[-5:]) / 5
    long_average = sum(closes[-15:]) / 15

    if current > short_average > long_average and change > 0:
        signal = "UP"
        confidence = 60
    elif current < short_average < long_average and change < 0:
        signal = "DOWN"
        confidence = 60
    else:
        signal = "NO TRADE"
        confidence = 50

    return {
        "time_utc": datetime.now(timezone.utc).isoformat(),
        "bitcoin_price": round(current, 2),
        "one_minute_change_percent": round(change, 4),
        "signal": signal,
        "estimated_confidence": confidence,
        "volume": round(volumes[-1], 4),
        "note": "Experimental indicator, not a validated win probability."
    }

if __name__ == "__main__":
    print(json.dumps(predict(), indent=2))

