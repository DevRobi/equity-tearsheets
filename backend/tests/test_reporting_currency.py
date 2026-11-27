from app.sources.sec import reporting_currency


def test_usd_filer():
    facts = {"facts": {"us-gaap": {"Assets": {"units": {"USD": [{}, {}]}},
                                   "EarningsPerShareDiluted": {"units": {"USD/shares": [{}]}}}}}
    assert reporting_currency(facts) == "USD"


def test_ifrs_filer_in_home_currency():
    # e.g. a 20-F filer reporting in TWD with a few USD convenience facts.
    facts = {"facts": {"ifrs-full": {
        "Revenue": {"units": {"TWD": [{}] * 20, "USD": [{}] * 2}},
        "Assets": {"units": {"TWD": [{}] * 10}},
    }}}
    assert reporting_currency(facts) == "TWD"


def test_unknown():
    assert reporting_currency({}) is None
    assert reporting_currency(None) is None
    assert reporting_currency({"facts": {"us-gaap": {"Assets": {"units": {"shares": [{}]}}}}}) is None
