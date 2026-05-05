"""
Universe — hardcoded slice for the vertical-slice build.

This is a deliberately small list of large-cap US names (mostly S&P 100)
with insurance / banks / REITs / mining / tobacco already excluded per
the May 4 design. Replaced by SEC bulk download in a later session.

Each entry: ticker, name, cik (zero-padded 10 digits, required by EDGAR).
"""
from __future__ import annotations

from pathlib import Path
import pandas as pd

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DATA_DIR.mkdir(exist_ok=True)

UNIVERSE = [
    # tech / software
    ("AAPL",  "Apple Inc.",                        "0000320193"),
    ("MSFT",  "Microsoft Corporation",             "0000789019"),
    ("GOOGL", "Alphabet Inc.",                     "0001652044"),
    ("META",  "Meta Platforms, Inc.",              "0001326801"),
    ("ORCL",  "Oracle Corporation",                "0001341439"),
    ("ADBE",  "Adobe Inc.",                        "0000796343"),
    ("CRM",   "Salesforce, Inc.",                  "0001108524"),
    ("NOW",   "ServiceNow, Inc.",                  "0001373715"),
    ("INTU",  "Intuit Inc.",                       "0000896878"),
    # semis
    ("NVDA",  "NVIDIA Corporation",                "0001045810"),
    ("AVGO",  "Broadcom Inc.",                     "0001730168"),
    ("AMD",   "Advanced Micro Devices, Inc.",      "0000002488"),
    ("TXN",   "Texas Instruments Incorporated",    "0000097210"),
    ("QCOM",  "QUALCOMM Incorporated",             "0000804328"),
    ("AMAT",  "Applied Materials, Inc.",           "0000006951"),
    # consumer / retail
    ("AMZN",  "Amazon.com, Inc.",                  "0001018724"),
    ("WMT",   "Walmart Inc.",                      "0000104169"),
    ("COST",  "Costco Wholesale Corporation",      "0000909832"),
    ("HD",    "The Home Depot, Inc.",              "0000354950"),
    ("LOW",   "Lowe's Companies, Inc.",            "0000060667"),
    ("NKE",   "NIKE, Inc.",                        "0000320187"),
    ("SBUX",  "Starbucks Corporation",             "0000829224"),
    ("MCD",   "McDonald's Corporation",            "0000063908"),
    ("TGT",   "Target Corporation",                "0000027419"),
    # health (drug mfg / devices / services — NOT insurance)
    ("JNJ",   "Johnson & Johnson",                 "0000200406"),
    ("LLY",   "Eli Lilly and Company",             "0000059478"),
    ("PFE",   "Pfizer Inc.",                       "0000078003"),
    ("MRK",   "Merck & Co., Inc.",                 "0000310158"),
    ("ABBV",  "AbbVie Inc.",                       "0001551152"),
    ("TMO",   "Thermo Fisher Scientific Inc.",     "0000097745"),
    ("ABT",   "Abbott Laboratories",               "0000001800"),
    ("DHR",   "Danaher Corporation",               "0000313616"),
    ("MDT",   "Medtronic plc",                     "0001613103"),
    # industrials
    ("HON",   "Honeywell International Inc.",      "0000773840"),
    ("CAT",   "Caterpillar Inc.",                  "0000018230"),
    ("DE",    "Deere & Company",                   "0000315189"),
    ("UNP",   "Union Pacific Corporation",         "0000100885"),
    ("RTX",   "RTX Corporation",                   "0000101829"),
    ("LMT",   "Lockheed Martin Corporation",       "0000936468"),
    # consumer staples (non-tobacco)
    ("PG",    "The Procter & Gamble Company",      "0000080424"),
    ("KO",    "The Coca-Cola Company",             "0000021344"),
    ("PEP",   "PepsiCo, Inc.",                     "0000077476"),
    ("CL",    "Colgate-Palmolive Company",         "0000021665"),
    # energy (integrated only, no pure-play mining)
    ("XOM",   "Exxon Mobil Corporation",           "0000034088"),
    ("CVX",   "Chevron Corporation",               "0000093410"),
    # comms / media
    ("DIS",   "The Walt Disney Company",           "0001744489"),
    ("CMCSA", "Comcast Corporation",               "0001166691"),
    ("NFLX",  "Netflix, Inc.",                     "0001065280"),
    # misc
    ("V",     "Visa Inc.",                         "0001403161"),
    ("MA",    "Mastercard Incorporated",           "0001141391"),
    ("ACN",   "Accenture plc",                     "0001467373"),
]


def load() -> pd.DataFrame:
    df = pd.DataFrame(UNIVERSE, columns=["ticker", "name", "cik"])
    out = DATA_DIR / "universe.parquet"
    df.to_parquet(out, index=False)
    return df


if __name__ == "__main__":
    df = load()
    print(f"universe: {len(df)} tickers -> {DATA_DIR / 'universe.parquet'}")
