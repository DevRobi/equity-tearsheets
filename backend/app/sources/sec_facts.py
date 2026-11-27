"""SEC fundamentals backend dispatch.

Single entry point for producing :class:`NormalizedFacts` for a US filer, so
the rest of the app doesn't care which extractor is active. Controlled by
``settings.sec_backend`` ("legacy" | "edgar"). EdgarTools is synchronous, so it
runs in a worker thread; if it yields nothing for a ticker we fall back to the
legacy extractor so coverage never regresses.
"""
from __future__ import annotations

import asyncio
import logging

from ..config import settings
from . import sec
from .sec import NormalizedFacts

log = logging.getLogger("valueline.sec_facts")


async def normalized_facts_for(ticker: str, cik: str) -> NormalizedFacts:
    """NormalizedFacts via the configured backend, with legacy fallback."""
    if settings.sec_backend == "edgar":
        try:
            from . import sec_edgar_facts

            nf = await asyncio.to_thread(sec_edgar_facts.build_normalized_facts, ticker)
            if nf is not None and (nf.annual or nf.quarterly):
                if nf.reporting_currency is None:
                    # No us-gaap monetary facts (typically an IFRS 20-F filer
                    # such as TSM). Read the currency from raw companyfacts
                    # (disk-cached) so the sheet can flag a TWD-vs-USD mismatch.
                    try:
                        nf.reporting_currency = sec.reporting_currency(await sec.company_facts(cik))
                    except Exception as exc:  # noqa: BLE001
                        log.info("currency probe failed for %s (%s)", ticker, exc)
                return nf
            log.info("edgar backend empty for %s — falling back to legacy", ticker)
        except Exception as exc:  # noqa: BLE001 — never let backend choice break a fetch
            log.warning("edgar backend failed for %s (%s) — legacy fallback", ticker, exc)

    facts = await sec.company_facts(cik)
    return sec.normalize_facts(facts)
