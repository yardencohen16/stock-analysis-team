# stock-analysis-team

Multi-agent equity screener applying a Buffett–Munger quality-compounder
lens to US-listed common stocks. Daily output is a ranked shortlist
delivered as an HTML email.

This repo is the **vertical-slice build** (May 5, 2026): one lens, one
delivery channel, ~50-name hardcoded universe. Full design covers four
lenses (Buffett-Munger, Magic Formula, Piotroski, Turnaround/Special
Situations), full SEC universe, Notion sync, and systemd timer — those
land in subsequent sessions.

## Architecture

```
universe.py     hardcoded ticker slice (S&P 100 minus banks/insurance/REITs/mining/tobacco)
edgar.py        SEC EDGAR companyfacts API → 10y+ annual fundamentals (cached locally)
prices.py       yfinance fast_info → latest close + market cap
metrics.py      Buffett-Munger metric calc (ROIC, GM stability, leverage, FCF/EV, buybacks)
screen.py       hard-filter pass/fail + composite z-score ranking + deterministic notes
delivery_email.py   HTML email via Gmail SMTP
run.py          orchestrator
```

Data flow:
```
universe.parquet → fundamentals.parquet → prices.parquet
                                       ↓
                                  metrics.parquet → shortlist.parquet → email
```

## Run

```bash
python -m screener.run --dry   # writes data/email_preview.html
python -m screener.run         # actually sends email
```

Secrets in `/etc/screener/secrets.env` (chmod 600, root):
```
GITHUB_PAT=ghp_...
GMAIL_USER=yarden.screener@gmail.com
GMAIL_APP_PASSWORD=<app-password>
GMAIL_TO=yardencohen@gmail.com
```

## Buffett-Munger filter (this session)

A ticker passes if **all** of:
1. ROIC TTM ≥ 12%
2. ROIC ≥ 10% in ≥ 80% of available fiscal years
3. Gross margin avg ≥ 30% AND stdev ≤ 5pp
4. Net debt / EBITDA ≤ 2.5x (or net cash)
5. Interest coverage ≥ 6x (or no interest expense)
6. 5y avg FCF / EV ≥ 5%
7. Revenue CAGR (over available years) ≥ 5%
8. Share count change (last 3y) ≤ +5% (i.e. no meaningful dilution)

## Composite score (z-weighted)

| Metric | Weight |
|---|---|
| ROIC TTM | 35% |
| 5y avg FCF / EV | 25% |
| Gross margin | 15% |
| Leverage (lower better) | 10% |
| Buybacks (more negative share change better) | 10% |
| Revenue CAGR | 5% |

Watchlist mode (current default): all names ranked by score, with a
🟢/⚪ flag for true pass/fail. This is useful while the universe is
small — at full scale the email will only show true passes.

## Limitations (carried into next session)

- Universe is 51 hardcoded tickers; full universe via SEC bulk download = TODO.
- yfinance income/balance/cashflow accessors are broken in 2026 (Yahoo bug);
  we use EDGAR for financials and yfinance only for fast_info (price).
- Stooq deprecated free CSV (now requires API key). Not used.
- Share count change limited to last 3y to dodge stock splits not
  reflected in XBRL CommonStockSharesOutstanding.
- No Magic Formula, Piotroski, or Turnaround lenses yet.
- No Notion sync. No automated systemd timer.
- Survivorship bias: delisted names not included.

## Next session

1. Replace `universe.py` with SEC bulk-companyfacts download → full ~3500 ticker universe.
2. Add Magic Formula + Piotroski cross-checks (lens B + C).
3. Add Turnaround Watch list (lens D).
4. Sync to Notion "Daily Shortlist" DB (page id `3565fd7697b4801caff8df6cba615036`).
5. Systemd timer: weekday 06:30 ET pipeline run.

**Not investment advice.**
