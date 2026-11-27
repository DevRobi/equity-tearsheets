from app.sources import best_ideas as bi

XML = """<informationTable xmlns="http://www.sec.gov/edgar/document/thirteenf/informationtable">
<infoTable><nameOfIssuer>ALPHABET INC</nameOfIssuer><titleOfClass>CAP STK CL A</titleOfClass><cusip>02079K305</cusip>
<value>600</value><shrsOrPrnAmt><sshPrnamt>6</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt></infoTable>
<infoTable><nameOfIssuer>ALPHABET INC</nameOfIssuer><titleOfClass>CAP STK CL C</titleOfClass><cusip>02079K107</cusip>
<value>200</value><shrsOrPrnAmt><sshPrnamt>2</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt></infoTable>
<infoTable><nameOfIssuer>VISA INC</nameOfIssuer><titleOfClass>COM CL A</titleOfClass><cusip>92826C839</cusip>
<value>200</value><shrsOrPrnAmt><sshPrnamt>1</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt></infoTable>
<infoTable><nameOfIssuer>SPDR S&amp;P 500</nameOfIssuer><titleOfClass>PUT</titleOfClass><cusip>78462F103</cusip>
<value>5000</value><shrsOrPrnAmt><sshPrnamt>10</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt><putCall>Put</putCall></infoTable>
</informationTable>"""


def test_parse_and_aggregate_merges_classes_and_drops_options():
    rows = bi.parse_info_table(XML)
    assert len(rows) == 4 and rows[3]["put_call"] == "PUT"
    agg = bi.aggregate(rows, "2026-09-30")
    assert set(agg) == {"02079K", "92826C"}            # option line excluded
    assert agg["02079K"]["value"] == 800 and agg["02079K"]["shares"] == 8
    assert agg["02079K"]["cusip"] == "02079K305"       # largest class names the ticker
    assert abs(agg["02079K"]["weight"] - 0.8) < 1e-9   # weights exclude the put's notional


def test_pre_2023_values_are_thousands():
    agg = bi.aggregate(bi.parse_info_table(XML), "2022-09-30")
    assert agg["92826C"]["value"] == 200_000


def test_classify():
    assert bi.classify({"shares": 10}, None) == ("NEW", None)
    status, chg = bi.classify({"shares": 15}, {"shares": 10})
    assert status == "ADD" and abs(chg - 0.5) < 1e-9
    assert bi.classify({"shares": 5}, {"shares": 10})[0] == "TRIM"
    assert bi.classify({"shares": 10}, {"shares": 10})[0] == "HOLD"
    assert bi.classify({"shares": 0, "value": 300}, {"shares": 0, "value": 100})[0] == "ADD"  # bonds: by value


def test_recent_filings_prefers_original_over_amendment():
    sub = {"filings": {"recent": {
        "form": ["13F-HR/A", "13F-HR", "10-K", "13F-HR", "13F-HR"],
        "accessionNumber": ["a", "b", "x", "c", "d"],
        "filingDate": ["2026-11-20", "2026-11-14", "2026-03-01", "2026-08-14", "2026-05-15"],
        "reportDate": ["2026-09-30", "2026-09-30", "2025-12-31", "2026-06-30", "2026-03-31"],
    }}}
    got = bi.recent_13f_filings(sub)
    assert [g["accession"] for g in got] == ["b", "c"]


def test_pool_ranks_by_weight_and_lists_moves():
    portfolios = [
        {"slug": "a", "person": "A", "firm": "A", "period": "2026-09-30", "source": "13F", "positions": [
            {"ticker": "V", "name": "Visa", "issuer": "92826C", "weight": 0.2, "value": 2, "status": "ADD"},
            {"ticker": "GOOGL", "name": "Alphabet", "issuer": "02079K", "weight": 0.8, "value": 8, "status": "HOLD"}]},
        {"slug": "b", "person": "B", "firm": "B", "period": "2026-09-30", "source": "13F", "positions": [
            {"ticker": "V", "name": "Visa", "issuer": "92826C", "weight": 0.5, "value": 5, "status": "NEW"}]},
    ]
    out = bi.pool(portfolios)
    assert [r["weight"] for r in out["positions"]] == [0.8, 0.5, 0.2]
    assert out["by_stock"][0]["ticker"] == "GOOGL" and out["by_stock"][1]["holder_count"] == 2
    assert [(m["manager"], m["status"]) for m in out["moves"]] == [("b", "NEW"), ("a", "ADD")]


def test_figi_pick_prefers_us_listing():
    data = [{"ticker": "BRK/B", "exchCode": "UN", "marketSector": "Equity"},
            {"ticker": "BRK/B", "exchCode": "US", "marketSector": "Equity"}]
    assert bi._figi_pick(data) == "BRK.B"
    assert bi._figi_pick([]) is None


def test_manual_holdings_normalise_percent():
    m = bi.MANAGER_BY_SLUG["vic"]
    p = bi._manual_portfolio(m, {"as_of": "2026-11-01", "holdings": [
        {"ticker": "abc", "weight": 10}, {"ticker": "xyz", "weight": 30, "status": "new"}]})
    assert [x["ticker"] for x in p["positions"]] == ["XYZ", "ABC"]
    assert p["positions"][0]["weight"] == 0.3 and p["positions"][0]["status"] == "NEW"


def test_values_reported_in_thousands_are_detected():
    xml = XML.replace("<value>600</value>", "<value>0.6</value>").replace("<value>200</value>", "<value>0.2</value>")
    agg = bi.aggregate(bi.parse_info_table(xml), "2026-09-30")
    assert agg["02079K"]["value"] == 800  # scaled back to dollars
