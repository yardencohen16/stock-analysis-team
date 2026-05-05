"""End-to-end orchestrator. Run with: python -m screener.run [--dry]"""
from __future__ import annotations

import logging
import sys

from screener import universe, edgar, prices, metrics, screen, delivery_email


def main(dry_run: bool = False) -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    log = logging.getLogger("run")

    log.info("[1/6] universe")
    u = universe.load()

    log.info("[2/6] edgar fundamentals")
    f = edgar.build(u)

    log.info("[3/6] prices / market cap")
    p = prices.build(u, f)

    log.info("[4/6] metrics")
    m = metrics.compute(f, p)

    log.info("[5/6] screen + rank")
    sl_full = screen.screen(m, u)
    import pandas as pd
    from pathlib import Path
    sl = pd.read_parquet(Path(__file__).resolve().parent.parent / "data" / "shortlist.parquet")

    log.info("[6/6] deliver email%s", " (dry)" if dry_run else "")
    print(delivery_email.send(sl, top_n=30, dry_run=dry_run))


if __name__ == "__main__":
    main(dry_run="--dry" in sys.argv)
