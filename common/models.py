from dataclasses import dataclass, field
from typing import Optional


@dataclass
class MarketplaceProduct:
    site_name: str
    product_name: str
    model_name: str
    price: int
    url: Optional[str]
    crawled_at: str
    sale_price: Optional[int] = None


@dataclass
class KreamProduct:
    model_name: str
    kream_name: str
    kream_price: int
    trade_count: int
    kream_url: str


# size_status 값. verified 만 사이즈 단위로 판정했고, 나머지는 모델 단위 판정에 사유만 붙인다.
SIZE_STATUS_VERIFIED = "verified"
SIZE_STATUS_NOT_CHECKED = "not_checked"
SIZE_STATUS_KREAM_LOGGED_OUT = "kream_logged_out"
SIZE_STATUS_KREAM_SIZES_UNREADABLE = "kream_sizes_unreadable"
SIZE_STATUS_MARKETPLACE_UNREADABLE = "marketplace_unreadable"
SIZE_STATUS_UNSUPPORTED_SITE = "unsupported_site"
SIZE_STATUS_NO_SIZE_OPTIONS = "no_size_options"
SIZE_STATUS_SIZE_UNMATCHED = "size_unmatched"


@dataclass
class KreamSizePrice:
    """Kream 상품 한 사이즈의 시세. size 는 정규화 키(common.sizes.normalize_size)다."""
    size: str
    buy_now_price: Optional[int]  # 즉시구매가(판매 입찰 최저가). 판매 물량이 없어 구매입찰뿐이면 None
    trade_count_30d: int


@dataclass
class KreamSizeData:
    """Kream 상품 하나의 사이즈 시세 수집 결과. sizes 는 status 가 verified 일 때만 의미가 있다."""
    status: str
    sizes: list[KreamSizePrice] = field(default_factory=list)


@dataclass
class MarketplaceStock:
    """구매처 상품 하나의 사이즈별 재고. in_stock 의 키는 정규화 사이즈, 값은 재고 여부다."""
    status: str
    in_stock: dict[str, bool] = field(default_factory=dict)


@dataclass
class SizeData:
    """한 청크의 사이즈 수집 결과. kream_sizes 는 kream_url, stock 은 구매처 상품 url 이 키다."""
    kream_sizes: dict[str, KreamSizeData] = field(default_factory=dict)
    stock: dict[str, MarketplaceStock] = field(default_factory=dict)


@dataclass
class SizeArbitrage:
    """차익이 나는 사이즈 하나. trade_count 는 최근 30일 해당 사이즈 체결 수다."""
    size: str
    kream_buy_now_price: int
    price_diff: int
    trade_count: int


@dataclass
class ArbitrageResult:
    model_name: str
    marketplace_site: str
    marketplace_price: int
    kream_price: int
    price_diff: int
    trade_count: int
    marketplace_url: Optional[str]
    kream_url: str
    checked_at: str
    sizes: list[SizeArbitrage] = field(default_factory=list)
    size_status: str = SIZE_STATUS_NOT_CHECKED


@dataclass
class FieldChange:
    field: str
    old_value: Optional[object]
    new_value: Optional[object]


@dataclass
class ItemDiff:
    key: str
    change_type: str  # "added" | "removed" | "modified"
    fields: list = field(default_factory=list)  # list[FieldChange], empty for added/removed
    old_item: Optional[dict] = None
    new_item: Optional[dict] = None
