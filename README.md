# MarketAnalyzer

CLI-based stock analysis agent for Indian markets (NSE/BSE symbols).

It can read stock symbols from:
- text files (`.txt`)
- CSV files (`.csv`)
- Excel files (`.xlsx`, `.xls`)

Then it fetches recent market data and prepares a ranked list including:
- RSI (Relative Strength Index)
- RSI status (oversold / overbought / neutral)
- RSI divergence (bullish / bearish / none)
- Additional pattern flags (trend, breakout/breakdown, engulfing candles)

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Input format

### Text file example
One symbol per line:

```text
RELIANCE
TCS
INFY
```

### CSV / Excel example
Use first column by default, or pass `--column SYMBOL_COLUMN_NAME`.

## Run

```bash
python3 stock_pattern_agent.py --input sample_symbols.txt --output analysis_output.csv
```

With Excel input:

```bash
python3 stock_pattern_agent.py --input stocks.xlsx --column Symbol --output analysis_output.csv
```

## Output columns

- `symbol`
- `close`
- `rsi`
- `rsi_status`
- `divergence`
- `trend`
- `patterns`

## Notes

- Plain symbols are auto-converted to NSE format (`RELIANCE` → `RELIANCE.NS`).
- For BSE symbols, provide suffix explicitly (example: `500325.BO`).
- This is a screening helper and not financial advice.
