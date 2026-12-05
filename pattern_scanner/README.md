# Pattern scanner (S&P 500, daily)

Python-port van `tradingview/swing_pattern_scanner.txt` (zelfde detectie, breakout op daily close,
standaardinstellingen + backtest-kwaliteitsfilter). Getoetst: op BTCUSDT 1D geeft de port exact
dezelfde 13 signalen en uitkomsten als het Pine-script.

    python3 pattern_scanner/daily_scan.py              # signalen van de laatste handelsdag, filter aan
    python3 pattern_scanner/daily_scan.py --no-filter  # alle klassieke breakouts
    python3 pattern_scanner/daily_scan.py --date 2026-11-30 --days 20

Rapport: `pattern_scanner/output/scan_<datum>.md`. Data: Yahoo Finance (5 jaar daily), S&P 500-lijst van Wikipedia.
Vereist: pandas, lxml.
