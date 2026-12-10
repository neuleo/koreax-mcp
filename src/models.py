"""Pydantic data models for KoreaX vehicles (with transparent EUR estimates and full damage/inspection reporting)."""

from typing import Optional
from pydantic import BaseModel, Field


class KoreaxPriceBreakdown(BaseModel):
    estimated_final_price_eur: Optional[int] = None
    port_price_eur: Optional[int] = None
    port_to_registration_eur: Optional[int] = None
    pre_purchase_check_eur: int = 99
    price_is_estimate: bool = True
    price_status: str = "estimated_final_eur"
    disclaimer: str = (
        "Unverbindliche Schätzung zum aktuellen Wechselkurs inkl. Import, Zoll/MwSt-Pauschalkalkulation "
        "und ca. 2.300 EUR Hafen-bis-Zulassung (fahrzeugabhängig). 99 EUR Pflicht-Check vor Ort wird beim "
        "Kauf angerechnet. Zusatzarbeiten nur nach Freigabe; verbindlich ist allein der Kaufvertrag."
    )


class KoreaxOptionItem(BaseModel):
    code: str
    title: str
    category: str = "other"


class KoreaxCarSummary(BaseModel):
    car_id: str
    manufacturer: str
    model: str
    badge: str = ""
    year_raw: Optional[int] = None
    first_registration: Optional[str] = None
    mileage_km: Optional[int] = None
    fuel_type: str = ""
    ev_type: Optional[str] = None
    final_price_eur: Optional[int] = None
    price_is_estimate: bool = True
    price_status: str = "estimated_final_eur"
    has_inspection: bool = False
    has_record: bool = False
    thumbnail_url: Optional[str] = None
    detail_url: str


class KoreaxPhotoRef(BaseModel):
    index: int
    category: str = ""  # OUTER, INNER, OPTION, THUMBNAIL
    source_url: str


class KoreaxCachedImage(BaseModel):
    image_id: str
    filename: str
    category: str = ""
    width: int
    height: int
    size_bytes: int
    local_path: str
    http_url: Optional[str] = None
    source_url: str


class KoreaxAccidentEntry(BaseModel):
    date: str
    accident_type: str
    repair_cost_sum_eur: Optional[int] = None
    insurance_benefit_eur: Optional[int] = None
    parts_cost_eur: Optional[int] = None
    labor_cost_eur: Optional[int] = None
    painting_cost_eur: Optional[int] = None


class KoreaxBodyRepairPart(BaseModel):
    part_name: str
    part_code: Optional[str] = None
    statuses: list[str] = Field(default_factory=list)
    rank: Optional[str] = None


class KoreaxInspectionSummary(BaseModel):
    vin: Optional[str] = None
    motor_type: Optional[str] = None
    structural_frame_damage: Optional[bool] = None
    simple_repair: Optional[bool] = None
    outer_body_repairs_count: int = 0
    tuning: Optional[bool] = None
    usage_history: list[str] = Field(default_factory=list)
    repaired_or_damaged_parts: list[KoreaxBodyRepairPart] = Field(default_factory=list)
    technical_defects: list[str] = Field(default_factory=list)


class KoreaxAccidentHistory(BaseModel):
    my_accident_count: int = 0
    other_accident_count: int = 0
    my_accident_cost_eur: Optional[int] = None
    other_accident_cost_eur: Optional[int] = None
    repair_cost_sum_total_eur: Optional[int] = None
    insurance_benefit_sum_eur: Optional[int] = None
    owner_change_count: Optional[int] = None
    owner_change_dates: list[str] = Field(default_factory=list)
    total_loss_count: int = 0
    flood_loss_count: int = 0
    theft_count: int = 0
    commercial_or_rental_flag: Optional[bool] = None
    uninsured_periods: list[str] = Field(default_factory=list)
    accidents: list[KoreaxAccidentEntry] = Field(default_factory=list)
    aggregation_note: str = (
        "my_accident_cost_eur / other_accident_cost_eur entsprechen bei Encar/CarHistory der Summe der "
        "Reparaturpositionen (Teile + Arbeit + Lack = repair_cost_sum_eur), während insurance_benefit_eur "
        "die jeweilige Versicherungsleistung (insuranceBenefit) darstellt und z. B. durch Selbstbeteiligung "
        "oder nicht aufgeschlüsselte Nebenkosten abweichen kann. Einträge mit 0 € sind gemeldete Vorgänge "
        "ohne bezifferte Abrechnung; leichte Rundungsdifferenzen (~1 €) entstehen bei Einzelumrechnung KRW→EUR."
    )


class KoreaxHistorySources(BaseModel):
    inspection_status: str = "missing"  # available, missing, unavailable, skipped_by_request
    inspection_source: Optional[str] = None  # koreax_ssr, encar_readside_api
    inspection_date: Optional[str] = None
    record_status: str = "missing"  # available, missing, unavailable, skipped_by_request
    record_source: Optional[str] = None  # koreax_ssr, encar_readside_api
    record_date: Optional[str] = None
    note: str = (
        "Fehlende oder nicht abrufbare Inspektions-/Schadensberichte bedeuten NICHT Unfallfreiheit. "
        "Rahmen ohne Befund bedeutet ebenfalls NICHT unfallfrei."
    )


class KoreaxCarDetail(BaseModel):
    car_id: str
    vehicle_id: Optional[str] = None
    vehicle_no: Optional[str] = None
    vin: Optional[str] = None
    title: str
    url: str
    manufacturer: str = ""
    model: str = ""
    badge: str = ""
    first_registration: Optional[str] = None
    mileage_km: Optional[int] = None
    fuel_type: str = ""
    transmission: str = ""
    drivetrain: Optional[str] = None
    body_type: str = ""
    color: str = ""
    seat_count: Optional[int] = None
    power_ps: Optional[int] = None
    power_kw: Optional[int] = None
    torque_nm: Optional[int] = None
    displacement_cc: Optional[int] = None
    final_price_eur: Optional[int] = None
    price_is_estimate: bool = True
    price_status: str = "estimated_final_eur"
    price_breakdown: Optional[KoreaxPriceBreakdown] = None
    exchange_rate_used: Optional[float] = None
    view_count: Optional[int] = None
    first_advertised: Optional[str] = None
    last_modified: Optional[str] = None
    options: list[KoreaxOptionItem] = Field(default_factory=list)
    option_codes: list[str] = Field(default_factory=list)
    photos: list[KoreaxPhotoRef] = Field(default_factory=list)
    history_sources: KoreaxHistorySources = Field(default_factory=KoreaxHistorySources)
    accident_history: Optional[KoreaxAccidentHistory] = None
    inspection_report: Optional[KoreaxInspectionSummary] = None
