"""Unit tests for koreax-mcp pricing, query DSL, parsers, and cron cache."""

from pathlib import Path

from src.client import KoreaxClient
from src.constants import resolve_option_codes, resolve_seat_color
from src.cron_cache import KoreaxCronCache
from src.models import KoreaxCarSummary
from src.parser import (
    parse_accident_record,
    parse_detail_html,
    parse_facets_response,
    parse_inspection_report,
    parse_search_response,
)
from src.pricing import api_price_to_final_eur, extract_pricing_config_from_js, final_eur_to_api_price
from src.query_builder import build_encar_query


def test_exact_landed_pricing():
    # Verified against live car 42573827: Price=1890, rate=1435.97 -> port=19900 + 2300 = 22200 EUR
    res = api_price_to_final_eur(1890, 1435.97)
    assert res["price_status"] == "estimated_final_eur"
    assert res["final_price_eur"] == 22200
    assert res["port_price_eur"] == 19900
    assert res["port_to_registration_eur"] == 2300

    # Placeholder reserved price
    res_res = api_price_to_final_eur(9999, 1435.97)
    assert res_res["final_price_eur"] is None
    assert res_res["price_status"] == "reserved_placeholder"

    # Over 100k port price -> price on request
    res_big = api_price_to_final_eur(18400, 1435.97)
    assert res_big["final_price_eur"] is None
    assert res_big["price_status"] == "price_on_request_over_100k"

    # Inverse check
    api_back = final_eur_to_api_price(22200, 1435.97)
    assert abs(api_back - 1890) <= 15

    # Dynamic JS bundle pricing extraction (simulating altered KoreaX fees)
    sample_js = (
        'a.d(r,{Dh:function(){return g},NU:function(){return t},Vk:function(){return c},jB:function(){return s}});'
        'let t=900,s=12e4,c=[111,9999],d={RATE:.007,BASE:25},g=2600,'
        'S={FIRST_PERCENTAGE:.1,SECOND_PERCENTAGE:.19,FLAT_SURCHARGE:2500,'
        'LOW_PRICE_TIERS:[{UP_TO_EUR:15e3,EXTRA_EUR:1200},{UP_TO_EUR:20e3,EXTRA_EUR:600}]}'
    )
    cfg = extract_pricing_config_from_js(sample_js)
    assert cfg is not None
    assert cfg.source == "live_js"
    assert cfg.port_to_registration_eur == 2600
    assert cfg.flat_surcharge == 2500.0
    assert cfg.surcharge_rate == 0.007
    assert cfg.min_api_price == 900
    assert cfg.price_on_request_port_eur == 120000
    assert cfg.reserved_prices == [111, 9999]
    dyn_res = api_price_to_final_eur(1890, 1435.97, config=cfg)
    assert dyn_res["final_price_eur"] is not None and dyn_res["final_price_eur"] > 22200


def test_query_builder_and_options():
    import pytest

    codes = resolve_option_codes(["Sitzheizung", "010"])
    assert "010" in codes

    with pytest.raises(ValueError):
        resolve_option_codes(["NICHT_EXISTIERENDE_OPTION_123"], strict=True)

    # Alias matching ('1er' -> '1-Series') & seat color 'Blau' -> '청색 계열'
    assert resolve_seat_color("Blau") == "청색 계열"
    assert resolve_seat_color("Grün") == "녹색 계열"
    bmw_facets = [{"value": "1시리즈", "label": "1-Series", "count": 299}, {"value": "5시리즈", "label": "5-Series", "count": 500}]
    assert KoreaxClient._match_facet_value(bmw_facets, "1er", strict=True) == "1시리즈"
    with pytest.raises(ValueError):
        KoreaxClient._match_facet_value(bmw_facets, "NichtExistentModell", strict=True)

    q = build_encar_query(
        manufacturers=["Mercedes-Benz"],
        model_group="E-Klasse",
        year_from=2019,
        year_to=2023,
        mileage_from=10000,
        mileage_to=90000,
        min_price_eur=20000,
        max_price_eur=40000,
        exchange_rate=1435.97,
        fuel_type="Diesel",
        transmissions=["Automatik"],
        drivetrains=["AWD"],
        color="Schwarz",
        seat_colors=["Braun"],
        category="limousine",
        options=["010", "082"],
    )
    assert "Manufacturer.벤츠." in q
    assert "ModelGroup.E-Klasse." in q
    assert "Year.range(201901..202312)." in q
    assert "Mileage.range(10000..90000)." in q
    assert "FuelType.디젤." in q
    assert "Transmission.오토." in q
    assert "Drivetrain.AWD." in q
    assert "Color.검정색." in q
    assert "SeatColor.갈색 계열." in q
    assert "Options.010." in q and "Options.082." in q


def test_parsers():
    sample_r4 = '0:["$@1",["x",null]]\n1:{"Count":1,"SearchResults":[{"Id":"42573827","Year":202105,"Badge":"350d","Model":"E-클래스","Price":1890,"Mileage":45000,"FuelType":"디젤","Condition":["Inspection","Record"],"Photos":[{"location":"/carpicture01/pic/42573827_001.jpg"}]}]}'
    total, items = parse_search_response(sample_r4, 1435.97)
    assert total == 1
    assert len(items) == 1
    assert items[0].final_price_eur == 22200
    assert items[0].first_registration == "05/2021"
    assert items[0].has_inspection and items[0].has_record

    sample_zj = '0:["$@1",["x",null]]\n1:{"Count":10,"iNav":{"Nodes":[{"Name":"Manufacturer","Facets":[{"Value":"벤츠","DisplayValueEn":"Mercedes-Benz","Count":10}]}]}}'
    f_parsed = parse_facets_response(sample_zj)
    assert f_parsed["total_count"] == 10
    assert f_parsed["facets"]["Manufacturer"][0]["label"] == "Mercedes-Benz"

    sample_html = '''
    <html><head><title>BMW 5er aus Korea | KoreaX</title></head><body>
    <script>self.__next_f.push([1,"{\\"initialRate\\":1435.97,\\"initialData\\":{\\"car\\":{\\"spec\\":{\\"mileage\\":50000,\\"bodyName\\":\\"Limousine\\",\\"fuelName\\":\\"가솔린\\",\\"colorName\\":\\"흰색\\",\\"seatCount\\":5,\\"transmissionName\\":\\"오토\\",\\"displacement\\":2979},\\"category\\":{\\"manufacturerName\\":\\"BMW\\",\\"modelGroupName\\":\\"5시리즈\\",\\"gradeName\\":\\"530i\\",\\"yearMonth\\":202003},\\"advertisement\\":{\\"price\\":1890},\\"manage\\":{\\"viewCount\\":123},\\"options\\":[{\\"code\\":\\"010\\",\\"title\\":\\"Schiebedach\\",\\"category\\":\\"exterior\\"},{\\"code\\":\\"082\\",\\"title\\":\\"Lenkradheizung\\",\\"category\\":\\"comfort\\"}],\\"photos\\":[{\\"type\\":\\"OUTER\\",\\"path\\":\\"/carpicture01/pic/1_001.jpg\\"}]},\\"vehicleSpecs\\":{\\"enginePowerHp\\":320,\\"enginePowerKw\\":235.36,\\"driveType\\":\\"RWD\\"}}}"])</script>
    </body></html>
    '''
    det = parse_detail_html(sample_html, "12345")
    assert det is not None
    assert det.final_price_eur == 22200
    assert det.price_breakdown is not None and det.price_breakdown.port_price_eur == 19900
    assert det.power_ps == 320
    assert det.power_kw == 235
    assert det.displacement_cc == 2979
    assert det.drivetrain == "RWD"
    assert det.option_codes == ["010", "082"]
    assert det.options[0].code == "010" and det.options[0].title == "Schiebedach"

    sample_html_with_history = '''
    <html><head><title>BMW 6er aus Korea | KoreaX</title></head><body>
    <script>self.__next_f.push([1,"{\\"initialRate\\":1435.97,\\"initialData\\":{\\"car\\":{\\"spec\\":{\\"mileage\\":71442,\\"bodyName\\":\\"Sportwagen\\",\\"fuelName\\":\\"가솔린\\",\\"colorName\\":\\"쥐색\\",\\"seatCount\\":4,\\"transmissionName\\":\\"오토\\",\\"displacement\\":2979},\\"category\\":{\\"manufacturerName\\":\\"BMW\\",\\"modelGroupName\\":\\"6시리즈\\",\\"gradeName\\":\\"640i\\",\\"yearMonth\\":201211},\\"advertisement\\":{\\"price\\":850},\\"manage\\":{\\"viewCount\\":28},\\"options\\":[{\\"code\\":\\"010\\",\\"title\\":\\"Schiebedach\\",\\"category\\":\\"exterior\\"}],\\"photos\\":[{\\"type\\":\\"OUTER\\",\\"path\\":\\"/carpicture01/pic/2_001.jpg\\"}]},\\"inspection\\":{\\"master\\":{\\"accdient\\":false,\\"simpleRepair\\":true,\\"detail\\":{\\"vin\\":\\"WBA6A010XDDY66791\\"}},\\"outers\\":[]},\\"insuranceRecord\\":{\\"openData\\":true,\\"myAccidentCnt\\":1,\\"otherAccidentCnt\\":0,\\"myAccidentCost\\":2000000,\\"otherAccidentCost\\":0,\\"accidents\\":[{\\"date\\":\\"2024-01-01\\",\\"type\\":\\"1\\",\\"partCost\\":1000000,\\"laborCost\\":500000,\\"paintingCost\\":500000,\\"insuranceBenefit\\":2200000}]}}}"])</script>
    </body></html>
    '''
    det_no_hist = parse_detail_html(sample_html_with_history, "99999", include_history=False)
    assert det_no_hist is not None
    assert det_no_hist.accident_history is None
    assert det_no_hist.inspection_report is None
    assert det_no_hist.history_sources.inspection_status == "skipped_by_request"
    assert det_no_hist.history_sources.record_status == "skipped_by_request"

    # Test accident record & inspection parser
    rec = parse_accident_record(
        {
            "myAccidentCnt": 1,
            "otherAccidentCnt": 1,
            "myAccidentCost": 2871940,
            "otherAccidentCost": 1435970,
            "ownerChangeCnt": 2,
            "totalLossCnt": 0,
            "floodTotalLossCnt": 0,
            "loan": 1,
            "accidents": [
                {
                    "type": "1",
                    "date": "2025-07-19",
                    "insuranceBenefit": 3159134,
                    "partCost": 717985,
                    "laborCost": 1435970,
                    "paintingCost": 717985,
                }
            ],
        },
        exchange_rate=1435.97,
    )
    assert rec.my_accident_count == 1
    assert rec.my_accident_cost_eur == 2000
    assert rec.repair_cost_sum_total_eur == 2000
    assert rec.insurance_benefit_sum_eur == 2200
    assert rec.commercial_or_rental_flag is True
    assert rec.accidents[0].accident_type == "Eigenschaden (Kasko)"
    assert rec.accidents[0].parts_cost_eur == 500
    assert rec.accidents[0].repair_cost_sum_eur == 2000
    assert rec.accidents[0].insurance_benefit_eur == 2200
    assert "repair_cost_sum_eur" in rec.aggregation_note

    insp = parse_inspection_report(
        {
            "master": {
                "accdient": False,
                "simpleRepair": True,
                "detail": {"vin": "5YJSA1E25HF214792", "motorType": "L2S", "usageChangeTypes": [{"title": "렌트"}]},
            },
            "outers": [
                {"type": {"code": "P062", "title": "쿼터 패널(우)"}, "statusTypes": [{"code": "W", "title": "판금/용접"}], "attributes": ["RANK_TWO"]}
            ],
            "inners": [],
        }
    )
    assert insp.vin == "5YJSA1E25HF214792"
    assert insp.usage_history == ["Mietwagen"]
    assert insp.repaired_or_damaged_parts[0].part_name == "Seitenwand hinten rechts"
    assert insp.repaired_or_damaged_parts[0].statuses == ["Blecharbeit / Geschweißt"]


def test_cron_cache(tmp_path: Path):
    cache = KoreaxCronCache(db_path=str(tmp_path / "cron.db"))
    car1 = KoreaxCarSummary(
        car_id="1001",
        manufacturer="BMW",
        model="5er",
        final_price_eur=25000,
        detail_url="https://koreax.de/catalog/1001",
    )
    d1 = cache.diff_and_update("job1", [car1])
    assert len(d1["new"]) == 1 and len(d1["price_changed"]) == 0

    d2 = cache.diff_and_update("job1", [car1])
    assert len(d2["new"]) == 0 and len(d2["price_changed"]) == 0

    car1_drop = car1.model_copy(update={"final_price_eur": 23500})
    d3 = cache.diff_and_update("job1", [car1_drop])
    assert len(d3["price_changed"]) == 1
    assert d3["price_changed"][0]["diff_eur"] == -1500
