"""KoreaX lookup tables (manufacturers, fuels, transmissions, colors, categories, options)."""

import json
from pathlib import Path
from typing import Optional

OPTIONS_FILE = Path(__file__).resolve().parent / "options_data.json"


def load_options_catalog() -> dict[str, dict[str, str]]:
    if OPTIONS_FILE.is_file():
        with open(OPTIONS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


OPTIONS_CATALOG: dict[str, dict[str, str]] = load_options_catalog()

# KR -> DE/EN Manufacturer display names
MANUFACTURERS_KR_TO_EN: dict[str, str] = {
    "현대": "Hyundai",
    "제네시스": "Genesis",
    "기아": "Kia",
    "쉐보레(GM대우)": "Chevrolet",
    "쉐보레": "Chevrolet",
    "GM대우": "GM Daewoo",
    "대우": "Daewoo",
    "르노코리아(삼성)": "Renault Samsung",
    "르노삼성": "Renault Samsung",
    "삼성": "Samsung",
    "KG모빌리티(쌍용)": "KG Mobility (SsangYong)",
    "쌍용": "SsangYong",
    "기타 제조사": "Andere",
    "기타": "Andere",
    "BMW": "BMW",
    "벤츠": "Mercedes-Benz",
    "메르세데스-벤츠": "Mercedes-Benz",
    "아우디": "Audi",
    "폭스바겐": "Volkswagen",
    "포르쉐": "Porsche",
    "오펠": "Opel",
    "스마트": "Smart",
    "볼보": "Volvo",
    "사브": "Saab",
    "폴스타": "Polestar",
    "랜드로버": "Land Rover",
    "재규어": "Jaguar",
    "미니": "MINI",
    "벤틀리": "Bentley",
    "롤스로이스": "Rolls-Royce",
    "애스턴마틴": "Aston Martin",
    "맥라렌": "McLaren",
    "로터스": "Lotus",
    "렉서스": "Lexus",
    "도요타": "Toyota",
    "토요타": "Toyota",
    "혼다": "Honda",
    "닛산": "Nissan",
    "마쓰다": "Mazda",
    "스바루": "Subaru",
    "미쓰비시": "Mitsubishi",
    "스즈키": "Suzuki",
    "인피니티": "Infiniti",
    "아큐라": "Acura",
    "다이하츠": "Daihatsu",
    "지프": "Jeep",
    "링컨": "Lincoln",
    "캐딜락": "Cadillac",
    "포드": "Ford",
    "테슬라": "Tesla",
    "크라이슬러": "Chrysler",
    "닷지": "Dodge",
    "GMC": "GMC",
    "험머": "Hummer",
    "뷰익": "Buick",
    "리비안": "Rivian",
    "루시드": "Lucid",
    "페라리": "Ferrari",
    "람보르기니": "Lamborghini",
    "마세라티": "Maserati",
    "알파로메오": "Alfa Romeo",
    "피아트": "Fiat",
    "푸조": "Peugeot",
    "시트로엥": "Citroën",
    "르노": "Renault",
    "DS": "DS",
    "세아트": "SEAT",
    "스코다": "Skoda",
    "BYD": "BYD",
    "지리": "Geely",
}

MANUFACTURER_ALIASES_TO_KR: dict[str, str] = {
    "hyundai": "현대",
    "genesis": "제네시스",
    "kia": "기아",
    "chevrolet": "쉐보레(GM대우)",
    "renault samsung": "르노코리아(삼성)",
    "ssangyong": "KG모빌리티(쌍용)",
    "kg mobility": "KG모빌리티(쌍용)",
    "bmw": "BMW",
    "mercedes": "벤츠",
    "mercedes-benz": "벤츠",
    "benz": "벤츠",
    "audi": "아우디",
    "vw": "폭스바겐",
    "volkswagen": "폭스바겐",
    "porsche": "포르쉐",
    "opel": "오펠",
    "smart": "스마트",
    "volvo": "볼보",
    "polestar": "폴스타",
    "land rover": "랜드로버",
    "jaguar": "재규어",
    "mini": "미니",
    "bentley": "벤틀리",
    "rolls-royce": "롤스로이스",
    "aston martin": "애스턴마틴",
    "mclaren": "맥라렌",
    "lotus": "로터스",
    "lexus": "렉서스",
    "toyota": "도요타",
    "honda": "혼다",
    "nissan": "닛산",
    "mazda": "마쓰다",
    "subaru": "스바루",
    "mitsubishi": "미쓰비시",
    "suzuki": "스즈키",
    "infiniti": "인피니티",
    "jeep": "지프",
    "lincoln": "링컨",
    "cadillac": "캐딜락",
    "ford": "포드",
    "tesla": "테슬라",
    "chrysler": "크라이슬러",
    "dodge": "닷지",
    "gmc": "GMC",
    "ferrari": "페라리",
    "lamborghini": "람보르기니",
    "maserati": "마세라티",
    "alfa romeo": "알파로메오",
    "fiat": "피아트",
    "peugeot": "푸조",
    "citroen": "시트로엥",
    "citroën": "시트로엥",
    "renault": "르노",
    "byd": "BYD",
}

FUELS_KR_TO_DE: dict[str, str] = {
    "가솔린": "Benzin",
    "디젤": "Diesel",
    "가솔린+전기": "Hybrid",
    "전기": "Elektro",
    "LPG": "LPG",
    "LPG(일반인 구입)": "LPG",
    "가솔린+LPG": "Benzin+LPG",
    "디젤+전기": "Diesel-Hybrid",
    "CNG": "CNG",
    "수소": "Wasserstoff",
    "하이브리드(가솔린)": "Hybrid",
    "하이브리드(디젤)": "Diesel-Hybrid",
    "하이브리드(LPG)": "LPG-Hybrid",
    "기타": "Sonstige",
}

FUEL_ALIASES_TO_KR: dict[str, str] = {
    "benzin": "가솔린",
    "petrol": "가솔린",
    "diesel": "디젤",
    "hybrid": "가솔린+전기",
    "elektro": "전기",
    "electric": "전기",
    "ev": "전기",
    "lpg": "LPG(일반인 구입)",
    "benzin+lpg": "가솔린+LPG",
    "diesel-hybrid": "디젤+전기",
    "cng": "CNG",
    "wasserstoff": "수소",
    "hydrogen": "수소",
}

TRANSMISSIONS_KR_TO_DE: dict[str, str] = {
    "오토": "Automatik",
    "수동": "Schaltgetriebe",
    "CVT": "CVT",
    "DCT": "Doppelkupplung",
    "세미오토": "Halbautomatik",
    "기타": "Sonstige",
}

TRANSMISSION_ALIASES_TO_KR: dict[str, str] = {
    "automatik": "오토",
    "automatic": "오토",
    "auto": "오토",
    "schaltgetriebe": "수동",
    "manual": "수동",
    "cvt": "CVT",
    "dct": "DCT",
    "doppelkupplung": "DCT",
    "halbautomatik": "세미오토",
}

DRIVETRAINS: dict[str, str] = {
    "AWD": "Allradantrieb",
    "FWD": "Frontantrieb",
    "RWD": "Hinterradantrieb",
}

DRIVETRAIN_ALIASES: dict[str, str] = {
    "awd": "AWD",
    "allrad": "AWD",
    "4wd": "AWD",
    "4x4": "AWD",
    "fwd": "FWD",
    "front": "FWD",
    "frontantrieb": "FWD",
    "rwd": "RWD",
    "heck": "RWD",
    "hinterrad": "RWD",
    "hinterradantrieb": "RWD",
}

BODY_CATEGORIES: dict[str, list[str]] = {
    "kompakt": ["소형차"],
    "limousine": ["준중형차", "중형차"],
    "oberklasse": ["대형차"],
    "sportwagen": ["스포츠카"],
    "suv": ["SUV"],
}

COLORS_KR_TO_DE: dict[str, str] = {
    "검정색": "Schwarz",
    "검정": "Schwarz",
    "흰색": "Weiß",
    "백색": "Weiß",
    "진주색": "Perlweiß",
    "진주": "Perlweiß",
    "회색": "Grau",
    "쥐색": "Grau",
    "은색": "Silber",
    "은회색": "Silbergrau",
    "빨간색": "Rot",
    "적색": "Rot",
    "파란색": "Blau",
    "청색": "Blau",
    "하늘색": "Hellblau",
    "녹색": "Grün",
    "담녹색": "Dunkelgrün",
    "연두색": "Lindgrün",
    "갈색": "Braun",
    "베이지": "Beige",
    "노란색": "Gelb",
    "황색": "Gelb",
    "주황색": "Orange",
    "보라색": "Violett",
    "분홍색": "Rosa",
    "금색": "Gold",
    "기타": "Sonstige",
}

COLOR_ALIASES_TO_KR: dict[str, str] = {
    "schwarz": "검정색",
    "black": "검정색",
    "weiß": "흰색",
    "weiss": "흰색",
    "white": "흰색",
    "perlweiß": "진주색",
    "perlweiss": "진주색",
    "grau": "쥐색",
    "grey": "쥐색",
    "gray": "쥐색",
    "silber": "은색",
    "silver": "은색",
    "rot": "빨간색",
    "red": "빨간색",
    "blau": "청색",
    "blue": "청색",
    "grün": "녹색",
    "gruen": "녹색",
    "green": "녹색",
    "braun": "갈색",
    "brown": "갈색",
    "beige": "베이지",
    "gelb": "노란색",
    "yellow": "노란색",
    "orange": "주황색",
    "gold": "금색",
}

SEAT_COLORS_KR_TO_DE: dict[str, str] = {
    "검정색 계열": "Schwarz",
    "갈색 계열": "Braun",
    "베이지색 계열": "Beige",
    "회색 계열": "Grau",
    "빨간색 계열": "Rot",
    "흰색 계열": "Weiß",
    "청색 계열": "Blau",
    "녹색 계열": "Grün",
    "주황색 계열": "Orange",
    "노란색 계열": "Gelb",
    "기타": "Sonstige",
}

SEAT_COLOR_ALIASES_TO_KR: dict[str, str] = {
    "schwarz": "검정색 계열",
    "black": "검정색 계열",
    "braun": "갈색 계열",
    "brown": "갈색 계열",
    "beige": "베이지색 계열",
    "grau": "회색 계열",
    "grey": "회색 계열",
    "rot": "빨간색 계열",
    "red": "빨간색 계열",
    "weiß": "흰색 계열",
    "weiss": "흰색 계열",
    "white": "흰색 계열",
    "blau": "청색 계열",
    "blue": "청색 계열",
    "grün": "녹색 계열",
    "gruen": "녹색 계열",
    "green": "녹색 계열",
    "orange": "주황색 계열",
    "gelb": "노란색 계열",
    "yellow": "노란색 계열",
}

SORT_OPTIONS: dict[str, tuple[str, bool]] = {
    "newest": ("ModifiedDate", False),
    "oldest": ("ModifiedDate", True),
    "price_asc": ("PriceAsc", False),
    "price_desc": ("PriceDesc", False),
    "year_desc": ("Year", False),
    "year_asc": ("Year", True),
    "mileage_asc": ("MileageAsc", False),
    "mileage_desc": ("MileageDesc", False),
}

# Common German -> English/Korean model group aliases (e.g. BMW '1er' -> '1-Series', 'E-Klasse' -> 'E-Class')
MODEL_GROUP_ALIASES: dict[str, list[str]] = {
    "1er": ["1-Series", "1시리즈"],
    "2er": ["2-Series", "2시리즈"],
    "3er": ["3-Series", "3시리즈"],
    "4er": ["4-Series", "4시리즈"],
    "5er": ["5-Series", "5시리즈"],
    "6er": ["6-Series", "6시리즈"],
    "7er": ["7-Series", "7시리즈"],
    "8er": ["8-Series", "8시리즈"],
    "a-klasse": ["A-Class", "A클래스"],
    "b-klasse": ["B-Class", "B클래스"],
    "c-klasse": ["C-Class", "C클래스"],
    "e-klasse": ["E-Class", "E클래스"],
    "s-klasse": ["S-Class", "S클래스"],
    "g-klasse": ["G-Class", "G클래스"],
    "v-klasse": ["V-Class", "V클래스"],
}

VALID_IMAGE_CATEGORIES: set[str] = {"OUTER", "INNER", "OPTION", "THUMBNAIL"}

# Models commonly translated from KR -> EN/DE
MODELS_KR_TO_EN: dict[str, str] = {
    "그랜저": "Grandeur",
    "쏘나타": "Sonata",
    "아반떼": "Elantra",
    "아이오닉5": "Ioniq 5",
    "아이오닉6": "Ioniq 6",
    "투싼": "Tucson",
    "싼타페": "Santa Fe",
    "팰리세이드": "Palisade",
    "코나": "Kona",
    "스타리아": "Staria",
    "쏘렌토": "Sorento",
    "스포티지": "Sportage",
    "카니발": "Carnival",
    "스팅어": "Stinger",
    "모델 Y": "Model Y",
    "모델 3": "Model 3",
    "모델 S": "Model S",
    "모델 X": "Model X",
    "우루스": "Urus",
}

RESERVED_PRICES: list[int] = [
    111, 222, 333, 444, 555, 666, 777, 888, 999,
    1111, 1234, 2222, 3333, 4444, 5555, 6666, 7777, 8888, 9999,
]

INSPECTION_PARTS_KR_TO_DE: dict[str, str] = {
    "후드": "Motorhaube",
    "프론트 휀더(좌)": "Kotflügel vorne links",
    "프론트 휀더(우)": "Kotflügel vorne rechts",
    "프론트 도어(좌)": "Vordertür links",
    "프론트 도어(우)": "Vordertür rechts",
    "리어 도어(좌)": "Hintertür links",
    "리어 도어(우)": "Hintertür rechts",
    "트렁크 리드": "Heckklappe / Kofferraumdeckel",
    "라디에이터 서포트": "Schlossträger / Kühlerträger",
    "쿼터 패널(좌)": "Seitenwand hinten links",
    "쿼터 패널(우)": "Seitenwand hinten rechts",
    "루프 패널": "Dachhaut",
    "사이드 실 패널(좌)": "Seitenschweller links",
    "사이드 실 패널(우)": "Seitenschweller rechts",
    "프론트 패널": "Frontblech",
    "크로스 멤버": "Querträger",
    "인사이드 패널(좌)": "Radhaus / Innenblech links",
    "인사이드 패널(우)": "Radhaus / Innenblech rechts",
    "사이드 멤버(좌)": "Längsträger links",
    "사이드 멤버(우)": "Längsträger rechts",
    "휠하우스(좌)": "Radhaus vorne links",
    "휠하우스(우)": "Radhaus vorne rechts",
    "필러 패널 A(좌)": "A-Säule links",
    "필러 패널 A(우)": "A-Säule rechts",
    "필러 패널 B(좌)": "B-Säule links",
    "필러 패널 B(우)": "B-Säule rechts",
    "필러 패널 C(좌)": "C-Säule links",
    "필러 패널 C(우)": "C-Säule rechts",
    "패키지 트레이": "Hutablage / Heckblech",
    "트렁크 플로어": "Kofferraumboden",
    "리어 패널": "Heckabschlussblech",
    "대쉬 패널": "Spritzwand",
    "플로어 패널": "Bodenblech",
}

INSPECTION_STATUS_KR_TO_DE: dict[str, str] = {
    "X": "Ausgetauscht (Ersatzteil)",
    "W": "Blecharbeit / Geschweißt",
    "C": "Korrosion / Rost",
    "A": "Kratzer",
    "U": "Delle / Unebenheit",
    "T": "Beschädigt",
    "교환": "Ausgetauscht (Ersatzteil)",
    "판금/용접": "Blecharbeit / Geschweißt",
    "부식": "Korrosion / Rost",
    "흠집": "Kratzer",
    "요철": "Delle / Unebenheit",
    "손상": "Beschädigt",
}

ACCIDENT_TYPE_MAP: dict[str, str] = {
    "1": "Eigenschaden (Kasko)",
    "2": "Fremdschaden (Gegner-Versicherung)",
    "3": "Haftpflichtschaden (Gegner)",
}


def resolve_manufacturer(name: str) -> str:
    s = (name or "").strip()
    if s in MANUFACTURERS_KR_TO_EN:
        return s
    return MANUFACTURER_ALIASES_TO_KR.get(s.lower(), s)


def resolve_fuel(name: str) -> str:
    s = (name or "").strip()
    if s in FUELS_KR_TO_DE:
        return s
    return FUEL_ALIASES_TO_KR.get(s.lower(), s)


def resolve_transmission(name: str) -> str:
    s = (name or "").strip()
    if s in TRANSMISSIONS_KR_TO_DE:
        return s
    return TRANSMISSION_ALIASES_TO_KR.get(s.lower(), s)


def resolve_drivetrain(name: str) -> str:
    s = (name or "").strip()
    if s.upper() in DRIVETRAINS:
        return s.upper()
    return DRIVETRAIN_ALIASES.get(s.lower(), s)


def resolve_color(name: str) -> str:
    s = (name or "").strip()
    if s in COLORS_KR_TO_DE:
        return s
    return COLOR_ALIASES_TO_KR.get(s.lower(), s)


def resolve_seat_color(name: str) -> str:
    s = (name or "").strip()
    if s in SEAT_COLORS_KR_TO_DE:
        return s
    return SEAT_COLOR_ALIASES_TO_KR.get(s.lower(), s)


def resolve_option_codes(options: list[str], strict: bool = True) -> list[str]:
    """Resolve 3-digit option codes or German/English option names (e.g. 'Sitzheizung') to codes."""
    resolved: list[str] = []
    unknown: list[str] = []
    for raw in options:
        val = str(raw).strip()
        if not val:
            continue
        if val in OPTIONS_CATALOG:
            resolved.append(val)
            continue
        low = val.lower()
        exact = None
        for code, meta in OPTIONS_CATALOG.items():
            if low == meta.get("de", "").lower() or low == meta.get("en", "").lower():
                exact = code
                break
        if exact:
            resolved.append(exact)
            continue
        matches = [
            code
            for code, meta in OPTIONS_CATALOG.items()
            if low in meta.get("de", "").lower() or low in meta.get("en", "").lower()
        ]
        if matches:
            resolved.extend(matches)
        else:
            unknown.append(val)
    if strict and unknown:
        sample = [f"{k} ({v['de']})" for k, v in list(OPTIONS_CATALOG.items())[:10]]
        raise ValueError(
            f"Unbekannte Ausstattungsoption(en): {', '.join(unknown)}. "
            f"Nutze koreax_list_filter_options für gültige Codes/Namen (z. B. {', '.join(sample)})."
        )
    return list(dict.fromkeys(resolved))


def translate_option_code(code: str) -> Optional[str]:
    meta = OPTIONS_CATALOG.get(str(code).strip())
    return meta.get("de") if meta else None
