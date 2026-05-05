"""
HTML email delivery via Gmail SMTP.

Reads /etc/screener/secrets.env for GMAIL_USER, GMAIL_APP_PASSWORD,
GMAIL_TO. Sends top-N shortlist as an HTML table.
"""
from __future__ import annotations

import logging
import os
import smtplib
from datetime import date
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

import pandas as pd

LOG = logging.getLogger(__name__)
DATA_DIR = Path(__file__).resolve().parent.parent / "data"

SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 587


def _load_secrets() -> dict:
    out = {}
    try:
        with open("/etc/screener/secrets.env") as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip('"').strip("'")
    except FileNotFoundError:
        pass
    # env overrides
    for k in ["GMAIL_USER", "GMAIL_APP_PASSWORD", "GMAIL_TO"]:
        if os.environ.get(k):
            out[k] = os.environ[k]
    return out


def _fmt_pct(x, dp=1):
    if pd.isna(x):
        return ""
    return f"{x*100:.{dp}f}%"


def _fmt_x(x, dp=1):
    if pd.isna(x):
        return "N/A"
    return f"{x:.{dp}f}x"


def _fmt_mc(x):
    if pd.isna(x):
        return ""
    if x >= 1e12:
        return f"${x/1e12:.2f}T"
    if x >= 1e9:
        return f"${x/1e9:.1f}B"
    return f"${x/1e6:.0f}M"


def render_html(shortlist: pd.DataFrame, top_n: int = 30) -> str:
    df = shortlist.head(top_n).copy()
    rows_html = []
    for _, r in df.iterrows():
        pass_dot = "🟢" if r.get("passes") else "⚪"
        rows_html.append(f"""
<tr>
  <td style="text-align:right">{int(r['rank'])}</td>
  <td><b>{r['ticker']}</b></td>
  <td>{r.get('name','')}</td>
  <td style="text-align:right">{_fmt_mc(r.get('market_cap'))}</td>
  <td style="text-align:right">{pass_dot}</td>
  <td style="text-align:right">{_fmt_pct(r.get('roic_ttm'),0)}</td>
  <td style="text-align:right">{_fmt_pct(r.get('gm_avg'),0)}</td>
  <td style="text-align:right">{_fmt_x(r.get('net_debt_ebitda'))}</td>
  <td style="text-align:right">{_fmt_x(r.get('interest_coverage'))}</td>
  <td style="text-align:right">{_fmt_pct(r.get('fcf_ev_5y'))}</td>
  <td style="text-align:right">{r.get('score',0):.2f}</td>
  <td style="font-size:12px">{r.get('notes','')}</td>
</tr>""")

    n_total = len(shortlist)
    n_pass = int(shortlist["passes"].sum()) if "passes" in shortlist else 0
    today = date.today().isoformat()

    html = f"""<!doctype html>
<html><body style="font-family:-apple-system,Segoe UI,sans-serif;color:#222">
<h2 style="margin-bottom:4px">Quality Compounders — {today}</h2>
<p style="color:#666;margin-top:0">Buffett-Munger lens · Composite score watchlist (vertical slice build)</p>

<p>Universe: <b>{n_total}</b> S&amp;P-100-style large caps.
Names that pass <i>all</i> hard filters: <b>{n_pass}</b> (🟢).
The rest are ranked by composite score so you can see how the lens behaves; ⚪ means at least one filter failed (usually FCF yield — the market is expensive).</p>

<table cellpadding="6" cellspacing="0" style="border-collapse:collapse;font-size:13px">
<thead>
<tr style="background:#f3f3f3;border-bottom:2px solid #ccc">
<th>#</th><th>Tkr</th><th>Name</th><th>Mkt Cap</th><th>Pass</th>
<th>ROIC TTM</th><th>GM avg</th><th>ND/EBITDA</th><th>IntCov</th>
<th>FCF/EV 5y</th><th>Score</th><th>Notes</th>
</tr>
</thead>
<tbody>
{''.join(rows_html)}
</tbody>
</table>

<hr style="margin-top:24px"/>
<p style="color:#888;font-size:12px">
<b>Methodology:</b> Buffett-Munger filter requires ROIC TTM ≥12%, ROIC ≥10% in 80% of available years, gross margin ≥30% with stdev ≤5pp, net debt/EBITDA ≤2.5x, interest coverage ≥6x (or no debt), 5y avg FCF/EV ≥5%, revenue CAGR ≥5%, no >5% dilution in last 3y.<br/>
<b>Composite score</b> z-weighted: 35% ROIC, 25% FCF/EV, 15% gross margin, 10% leverage (lower better), 10% buybacks, 5% revenue CAGR.<br/>
<b>Data:</b> SEC EDGAR companyfacts (annual XBRL) + yfinance fast_info (latest price/market cap). No analyst estimates, no LLM commentary.<br/>
<b>Limitations:</b> universe is a hardcoded 51-name slice (S&amp;P-100 minus banks/insurance/REITs/mining/tobacco). Full universe via SEC bulk download = next session. Survivorship bias (delisted names not included).<br/>
<b>Not investment advice.</b>
</p>
</body></html>"""
    return html


def send(shortlist: pd.DataFrame, top_n: int = 30, dry_run: bool = False) -> str:
    html = render_html(shortlist, top_n=top_n)
    if dry_run:
        out = DATA_DIR / "email_preview.html"
        out.write_text(html)
        LOG.info("Dry run — wrote preview to %s", out)
        return str(out)

    secrets = _load_secrets()
    user = secrets.get("GMAIL_USER")
    pw = secrets.get("GMAIL_APP_PASSWORD")
    to = secrets.get("GMAIL_TO", "yardencohen@gmail.com")
    if not user or not pw:
        raise RuntimeError("GMAIL_USER / GMAIL_APP_PASSWORD not in /etc/screener/secrets.env")

    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"Quality Compounders Shortlist — {date.today().isoformat()}"
    msg["From"] = user
    msg["To"] = to
    msg.attach(MIMEText(html, "html"))

    with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as s:
        s.starttls()
        s.login(user, pw)
        s.sendmail(user, [to], msg.as_string())
    LOG.info("Sent email %s -> %s", user, to)
    return f"sent to {to}"


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    import sys
    sl = pd.read_parquet(DATA_DIR / "shortlist.parquet")
    dry = "--dry" in sys.argv
    print(send(sl, top_n=30, dry_run=dry))
