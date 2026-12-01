# F&O Trend Scanner

Sends NSE F&O trend signals to Telegram at 09:15 and 15:15 IST on trading days.

- LONG+SECTOR  : close > EMA20, >=5 of last 10 days up, sector index positive (top 10)
- SHORT+SECTOR : close < EMA20, >=5 of last 10 days down, sector index negative (top 10)
- LONG_ONLY    : long rule passed, sector not confirming (top 2)

Data: Yahoo Finance (yfinance). Secrets: TELEGRAM_BOT_KEY, TELEGRAM_CHAT_ID.
Update NSE_HOLIDAYS in fo_scanner.py every year.
Data is unofficial and may lag; signals are screening aids, not trade advice.
