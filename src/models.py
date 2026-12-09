"""Pydantic data models for KoreaX vehicles (strictly using final private-buyer EUR prices)."""

from typing import Optional
from pydantic import BaseModel, Field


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
    price_status: str = "final_eur"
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


class KoreaxCarDetail(BaseModel):
    car_id: str
    title: str
    url: str
    manufacturer: str = ""
    model: str = ""
    badge: str = ""
    first_registration: Optional[str] = None
    mileage_km: Optional[int] = None
    fuel_type: str = ""
    transmission: str = ""
    body_type: str = ""
    color: str = ""
    seat_count: Optional[int] = None
    power_ps: Optional[int] = None
    power_kw: Optional[int] = None
    displacement_cc: Optional[int] = None
    final_price_eur: Optional[int] = None
    price_status: str = "final_eur"
    exchange_rate_used: Optional[float] = None
    view_count: Optional[int] = None
    first_advertised: Optional[str] = None
    last_modified: Optional[str] = None
    options: list[str] = Field(default_factory=list)
    option_codes: list[str] = Field(default_factory=list)
    photos: list[KoreaxPhotoRef] = Field(default_factory=list)
