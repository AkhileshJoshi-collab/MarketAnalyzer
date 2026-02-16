#!/usr/bin/env python3
"""Indian stock screener from text/Excel input.

Reads stock symbols from .txt/.csv/.xlsx, fetches OHLCV data from Yahoo Finance,
calculates RSI, finds simple RSI divergences, and flags additional patterns.
"""

from __future__ import annotations

import argparse
import os
from dataclasses import dataclass
from typing import Iterable, List

import numpy as np
import pandas as pd
import yfinance as yf


@dataclass
class SymbolResult:
    symbol: str
    close: float
    rsi: float
    rsi_status: str
    divergence: str
    trend: str
    patterns: str


def read_symbols(path: str, column: str | None = None) -> List[str]:
    """Read symbols from text/csv/excel and normalize for NSE lookup."""
    ext = os.path.splitext(path)[1].lower()

    if ext == ".txt":
        with open(path, "r", encoding="utf-8") as handle:
            raw_symbols = [line.strip() for line in handle if line.strip()]
    elif ext == ".csv":
        frame = pd.read_csv(path)
        col = column or frame.columns[0]
        raw_symbols = frame[col].dropna().astype(str).str.strip().tolist()
    elif ext in {".xlsx", ".xls"}:
        frame = pd.read_excel(path)
        col = column or frame.columns[0]
        raw_symbols = frame[col].dropna().astype(str).str.strip().tolist()
    else:
        raise ValueError("Unsupported input format. Use .txt, .csv, .xlsx, or .xls")

    # Normalize symbols for NSE when a suffix is not provided.
    normalized = []
    for symbol in raw_symbols:
        s = symbol.upper().replace(" ", "")
        if ".NS" not in s and ".BO" not in s:
            s = f"{s}.NS"
        normalized.append(s)

    return sorted(set(normalized))


def rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)

    avg_gain = gain.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()

    rs = avg_gain / avg_loss.replace(0, np.nan)
    rsi_val = 100 - (100 / (1 + rs))
    return rsi_val.fillna(50)


def local_extrema(series: pd.Series, lookback: int = 2, minima: bool = True) -> List[int]:
    vals = series.values
    idxs: List[int] = []
    for i in range(lookback, len(vals) - lookback):
        window = vals[i - lookback : i + lookback + 1]
        center = vals[i]
        if minima and center == np.min(window):
            idxs.append(i)
        if not minima and center == np.max(window):
            idxs.append(i)
    return idxs


def detect_rsi_divergence(data: pd.DataFrame) -> str:
    """Detect simple bullish/bearish divergence from last two pivots."""
    if len(data) < 30:
        return "insufficient_data"

    lows = local_extrema(data["Close"], minima=True)
    highs = local_extrema(data["Close"], minima=False)

    # bullish divergence: lower low in price but higher low in RSI
    if len(lows) >= 2:
        i1, i2 = lows[-2], lows[-1]
        if data["Close"].iloc[i2] < data["Close"].iloc[i1] and data["RSI"].iloc[i2] > data["RSI"].iloc[i1]:
            return "bullish"

    # bearish divergence: higher high in price but lower high in RSI
    if len(highs) >= 2:
        i1, i2 = highs[-2], highs[-1]
        if data["Close"].iloc[i2] > data["Close"].iloc[i1] and data["RSI"].iloc[i2] < data["RSI"].iloc[i1]:
            return "bearish"

    return "none"


def detect_patterns(data: pd.DataFrame) -> List[str]:
    """Add practical pattern flags for screening."""
    patterns: List[str] = []

    if len(data) < 60:
        return patterns

    latest = data.iloc[-1]
    prev = data.iloc[-2]

    sma20 = data["Close"].rolling(20).mean().iloc[-1]
    sma50 = data["Close"].rolling(50).mean().iloc[-1]

    if pd.notna(sma20) and pd.notna(sma50):
        if latest["Close"] > sma20 > sma50:
            patterns.append("uptrend")
        elif latest["Close"] < sma20 < sma50:
            patterns.append("downtrend")

    recent_20_high = data["High"].iloc[-21:-1].max()
    recent_20_low = data["Low"].iloc[-21:-1].min()
    if latest["Close"] > recent_20_high:
        patterns.append("20d_breakout")
    if latest["Close"] < recent_20_low:
        patterns.append("20d_breakdown")

    # engulfing approximations
    if prev["Close"] < prev["Open"] and latest["Close"] > latest["Open"]:
        if latest["Close"] >= prev["Open"] and latest["Open"] <= prev["Close"]:
            patterns.append("bullish_engulfing")

    if prev["Close"] > prev["Open"] and latest["Close"] < latest["Open"]:
        if latest["Open"] >= prev["Close"] and latest["Close"] <= prev["Open"]:
            patterns.append("bearish_engulfing")

    return patterns


def analyze_symbol(symbol: str, period: str = "6mo", interval: str = "1d") -> SymbolResult | None:
    data = yf.download(symbol, period=period, interval=interval, progress=False, auto_adjust=False)
    if data is None or data.empty:
        return None

    data = data[["Open", "High", "Low", "Close", "Volume"]].dropna().copy()
    if len(data) < 30:
        return None

    data["RSI"] = rsi(data["Close"])

    latest_rsi = float(data["RSI"].iloc[-1])
    latest_close = float(data["Close"].iloc[-1])

    if latest_rsi >= 70:
        status = "overbought"
    elif latest_rsi <= 30:
        status = "oversold"
    else:
        status = "neutral"

    divergence = detect_rsi_divergence(data)
    patterns = detect_patterns(data)

    trend = "sideways"
    if "uptrend" in patterns:
        trend = "bullish"
    elif "downtrend" in patterns:
        trend = "bearish"

    return SymbolResult(
        symbol=symbol,
        close=round(latest_close, 2),
        rsi=round(latest_rsi, 2),
        rsi_status=status,
        divergence=divergence,
        trend=trend,
        patterns=", ".join(patterns) if patterns else "none",
    )


def analyze_symbols(symbols: Iterable[str], period: str, interval: str) -> pd.DataFrame:
    rows = []
    for symbol in symbols:
        try:
            result = analyze_symbol(symbol, period=period, interval=interval)
            if result:
                rows.append(result.__dict__)
            else:
                print(f"[warn] No usable data for {symbol}")
        except Exception as exc:  # noqa: BLE001 - keep tool resilient for batch mode
            print(f"[warn] Failed {symbol}: {exc}")

    if not rows:
        return pd.DataFrame(
            columns=["symbol", "close", "rsi", "rsi_status", "divergence", "trend", "patterns"]
        )

    frame = pd.DataFrame(rows)
    frame = frame.sort_values(["divergence", "rsi", "trend"], ascending=[True, True, True])
    return frame


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Analyze Indian exchange stocks from text/excel input for RSI, RSI divergence, "
            "and additional chart patterns."
        )
    )
    parser.add_argument("--input", required=True, help="Input file (.txt/.csv/.xlsx) with stock symbols")
    parser.add_argument("--column", default=None, help="Column name (for csv/excel). Defaults to first column")
    parser.add_argument("--period", default="6mo", help="History period for yfinance (default: 6mo)")
    parser.add_argument("--interval", default="1d", help="OHLC interval for yfinance (default: 1d)")
    parser.add_argument("--output", default="analysis_output.csv", help="Output CSV path")
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    symbols = read_symbols(args.input, args.column)
    print(f"Loaded {len(symbols)} symbols")

    report = analyze_symbols(symbols, period=args.period, interval=args.interval)
    report.to_csv(args.output, index=False)

    print(f"\nSaved report to: {args.output}")
    if not report.empty:
        print(report.to_string(index=False))


if __name__ == "__main__":
    main()
