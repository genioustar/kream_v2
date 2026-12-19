# 변경 히스토리

## 2026-12-19 — Kream 검색 카드의 다른 레이아웃 인식

- [Kream] `KREAM_PRODUCT_CARD_SELECTOR`에 `.product_card > a.layout_list_vertical[href*="/products/"]`를 더했다. 원인은 일부 검색(예: `1BZ811-V44`)에서 Kream이 `product_card`를 바깥 `div`로 옮기고 `<a>`를 `layout_list_vertical`로 그려, 카드 대기가 시간 초과되고 `search_kream`이 `CrawlBlockedError`로 전체 검색을 멈춘 것이다. 같은 결과 1개 검색인 `09T3139-410`은 기존 `a.product_card`라, 어떤 조건에서 바뀌는지는 아직 모른다. 같은 날 두 번 실행 모두 이 모델에서 멈췄다. 차단은 아니었다. 안쪽 `<p>` 구조는 같아 카드 추출 JS는 그대로다. 같은 카드의 중고 링크(`/used`)는 다른 클래스라 걸리지 않는다.
- [Kream] 실측(2026-12-19, ego lite, `_search_kream_once` 직접 호출). `1BZ811-V44`가 카드 1개를 찾아 상세 검증으로 넘어갔고, `165904`는 전과 같이 14개였다.

## 2026-12-07 — 사이즈별 차익 판정과 사이즈별 최근 30일 거래량

- [결정] 사용자 결정. 거래량 기간은 최근 30일이고, 결과 형태는 기존 모델 1행을 유지하면서 `sizes` 목록을 덧붙인다. 사용자는 바로 팔지 않으므로 비교 기준은 즉시구매가(판매 입찰 최저가)다.
- [Kream·비교] `arbitrage_results.json` 행에 `sizes`(사이즈, `kream_buy_now_price`, `price_diff`, `trade_count`=30일 체결 수)와 `size_status`를 추가했다. `size_status == verified`면 구매처에 재고가 있고 Kream 즉시구매가가 있으며 차익이 `MIN_PRICE_DIFF` 이상인 같은 사이즈만 담고(차익 내림차순), 사이즈가 없으면 행을 뺀다. 행의 `kream_price`·`price_diff`는 차익 최대 사이즈 값이다. 모델 거래량 필터는 그대로다. 읽지 못한 사유(`kream_logged_out`·`kream_sizes_unreadable`·`marketplace_unreadable`·`unsupported_site`·`no_size_options`·`not_checked`)는 모델 단위 판정을 그대로 쓰고 `sizes=[]`에 사유만 표시해 결과를 잃지 않는다.
- [사용자 결정] Kream 전체 사이즈 키(구매입찰 포함)와 구매처 옵션 키가 하나도 겹치지 않으면(구매처 `95(M)`→`95`, Kream `M` 같은 표기 체계 차이) 행을 빼지 않고 모델 단위로 표시한다. `size_status="size_unmatched"`, `sizes=[]`, 최저가 `kream_price`·`is_opportunity` 기존 판정이다. 같은 표기인데 차익 사이즈만 구매처에 없으면 `verified`라 행을 뺀다.
- [Kream] `kream/sizes.py`가 상품 페이지의 `구매하기` 시트(`.select_option_picker`)에서 사이즈별 즉시구매가를, `거래 내역 더보기`가 여는 서랍(`.product-transaction-history-drawer__content`, 행은 `.market_price_table .price_body .body_list`)에서 30일 체결 수를 읽는다. 서랍 자손에는 스크롤 영역이 없어 조상 `.drawer__content`를 내린다. 날짜 칸이 `빠른배송\n26/11/04`일 수 있어 칸 끝 기준으로 찾는다. 로그인한 ego lite 프로필이 필요하고 로그아웃이면 그 청크의 사이즈 수집을 멈춘다. 로그인 상태 evaluate 실패는 판정 불가로 보고 진행한다. 사이즈 데이터는 캐시하지 않는다.
- [구매처] `common/marketplace_stock.py`가 호스트로 판별한다. 네이버·무신사는 브라우저(항목 셀렉터는 사이트별 상수), SSF SHOP은 서버 HTML(`optcd`·`statcd`, `boxindex` 있는 항목만 옵션 단)을 HTTP 한 번으로 읽는다. 나이키·아디다스·special은 `unsupported_site`다. 네이버는 URL만이 아니라 `NaverDiagnostics.check`와 같은 화면 마커(`PAGE_MARKERS_JS`, `classify_page_markers`)로 보호·로그인·보안 확인 화면을 막는다. 정규화 키는 `common/sizes.normalize_size` 한 곳이다.
- [근거] 2026-12-07 ego lite 실측. Kream 상품 184932 구매하기 시트 15개 항목(판매 물량 없으면 `구매입찰`), 대표가 272,000원이 사이즈 중 최저 즉시구매가였다. 체결 내역은 스크롤마다 약 50건씩 늘고 본문에도 최근 5건이 같은 형식으로 있어 서랍 안 행만 센다. 첫 50행 중 11행이 빠른배송 표기였다. SSF 상품 HTML은 HTTP 200으로 옵션 속성이 서버 렌더에 있음을 확인했다(1회 요청).
- [Kream] 부정 캐시 `price_gap` 판정의 Kream 가격은 사이즈 시세가 있으면 사이즈 즉시구매가 최댓값이다.
  - SUPERSEDED: 검색 카드 가격(사이즈 중 최저가)으로 `price_gap` 판정 — 비싼 사이즈로 차익이 나는 모델이 다음 날 검색에서 빠진다. 사이즈 시세가 없으면 기존 동작이다.
- [사용자 결정] Kream 로그아웃으로 사이즈를 못 읽은 모델은 그날 `price_gap`을 기록하지 않는다. 사이즈 최댓값을 몰라 카드(최저가)로 판정하면 비싼 사이즈 차익이 있는 모델이 최대 3일 검색에서 빠진다. `low_trade`와 차익 통과 시 기존 항목 삭제는 그대로이고 `kream_sizes_unreadable`은 기존 동작이다.
- [main] 청크마다 Kream 검색과 같은 `create_browser()` 안에서 `collect_size_data`를 실행한다. 단일 탭 제약 때문에 검색이 쓰던 작업 탭을 닫고 Kream 메인을 다시 연다. 읽을 상품이 없으면 브라우저를 건드리지 않는다.

## 2026-12-03 — 네이버 로그인 상태 진단을 쿠키 조회에서 화면 신호로 교체

- [네이버] `NaverDiagnostics.check()` 가 `#gnb_my_layer` 표시 여부(`authenticated_present`)를 마커 evaluate 로 읽어 `authenticated_session` 을 기록한다. 기록만 하고 수집은 계속하는 의미는 그대로다. 마커를 관측하지 못하면(evaluate 실패·timeout) False 다. 원인은 ego lite 0.6.4.28(2026-12-03 자동 업데이트)이 `Network.getCookies` 를 "Reading cookies is not allowed" 로 거부해 `check()` 가 매번 RuntimeError 를 내고 네이버 수집·전체 실행이 멈춘 것이다. 실측으로 로그아웃 상태에서 `#gnb_my_layer` 는 display:none, `#gnb_login_layer` 는 보인다. 로그인 상태에서 보인다는 것은 추정이다(개인 계정 로그인 금지로 실측 불가).
  - SUPERSEDED: NID_AUT/NID_SES 쿠키 존재로 판정 — ego lite 가 쿠키 조회를 막음.
- [네이버] 실측(2026-12-03, `main.py --mode crawl --site marketplace`). 8개 스토어 195개 수집, 진단 status 모두 success, `authenticated_session` 모두 False. smartstore(aint) 화면에도 같은 `#gnb_my_layer`(display:none)가 있음을 확인했다. 8곳 중 7곳의 진단에 `last_dom_check_exception_class=TimeoutError`가 남는다. `EgoClient.call`이 잠금 하나로 명령을 직렬화하고 `goto`가 로드 끝까지 잠금을 잡아, 이동 중 `run()`의 짧은 점검(마커 evaluate, 2초 제한)이 잠금 대기로 시간 초과되는 것으로 본다(코드 근거, 추정). 예전에는 제한 60초인 쿠키 조회가 먼저 잠금을 기다려 드러나지 않았다. 마커 스크립트 자체는 로드 후 2~6ms, 이동 중 최대 574ms였다(실측). 이동 직후 `check("navigation")`이 다시 점검하므로 수집에는 영향이 없다.
- [ego] 호출처가 없어진 `EgoPage.cookies`·`_CookieJar`·`EgoPage.context`, `space_host.mjs` 의 `cookies` op 를 삭제했다.
- [네이버] `_REASONS["authenticated_session"]`('쿠키 감지 — 중단') 항목을 삭제했다. `_REASONS` 는 `NaverAccessError`·`NaverCollectionError` 생성 때만 읽히는데 이 사유는 `_note_access` 에서 기록만 하고 `_set_block` 으로 가지 않아 읽힐 수 없었다.

## 2026-11-25 — 무신사 캠페인 수집 브랜드에 nike, ugg 추가

- [무신사] `config.MUSINSA_KREAM_BRANDS`에 `nike`, `ugg`를 더해 10개로 늘렸다. 주인이 승인했다. 코드 변경은 없고 설정값만 바뀐다.
- [무신사] 실측(2026-11-25, `MUSINSA_SALE_URL`=mujinjangsale 캠페인, `crawl_musinsa()`를 브랜드별로 직접 호출, `output/` 미사용). 기존 8개 합계는 1966개로 기준값과 같았다. 추가분은 nike 172개, ugg 2개이고 합계는 2140개다(+174개). 두 slug 모두 수집이 되어 무신사 brand slug가 맞다. ugg는 신발·할인율 30% 이상 조건에서 2개뿐이다.

## 2026-11-24 — Kream 부정 캐시에 거래량 부족·가격차 부족 사유를 추가

- [Kream] 실측(`logs/crawler_20261120.log`와 `output/20261120/*_products.json`). 검색 2611회, 모델번호 검증 통과 1786회. 그중 거래량 0이 840회, 1~99가 716회, 100 이상이 230회라 1556회(87%)가 거래량 100 미만으로 comparator에서 탈락했다. 거래량 100 이상 230개 중 220개는 판매처 최저가 기준 가격차가 5,000원 미만이었다(무신사가 최저가인 30개 중 29개). 둘 다 부정 캐시에 없어 매 실행 상세 페이지까지 다시 검색했다.
- [Kream] 부정 사유를 `NEGATIVE_TTL_DAYS` 표(사유 → 유효기간 일수)로 두고 사유 두 개를 더했다. `low_trade`는 일치한 상품의 `trade_count < MIN_TRADE_COUNT`이고 7일이다. `price_gap`은 거래량은 충분하지만 `kream_price - 판매처 최저가 < MIN_PRICE_DIFF`이고 3일이며, 항목에 `kream_price`와 `marketplace_price`(기록 시점 최저가)를 저장한다. `no_result`·`no_match`는 7일 그대로다. 둘 다 모자라면 `low_trade`가 먼저다. 파일 형식은 옛 항목(가격 필드 없음)을 그대로 읽는다. 반대로 새 캐시 파일을 옛 코드(병합 전 main)로 읽으면 알 수 없는 사유 때문에 형식 불일치로 부정 캐시 전체가 비워지므로, 병합 전에는 같은 `output/`으로 옛 코드를 실행하지 않는다.
- [Kream] `low_trade`·`price_gap` 항목은 기록 시점의 `MIN_TRADE_COUNT`·`MIN_PRICE_DIFF`를 `min_trade_count`·`min_price_diff`로 함께 저장한다. 저장된 값이 지금 config와 다르거나 필드가 없으면 유효기간 안이어도 `negative_is_fresh`가 거짓이라 다시 검색한다. 기준을 바꾼 뒤에도 옛 기준의 판정이 최대 7일(`price_gap`은 3일) 차익 모델을 가리지 않게 하려는 것이다. `no_result`·`no_match`는 기준과 무관해 저장하지 않는다. 기준값 필드만 없는 항목은 형식 불일치가 아니라 그대로 읽고 다시 검색한다. 가격·기준값 필드가 정수가 아닌 항목(문자열·bool 포함)은 형식 불일치로 파일 전체를 빈 캐시로 읽고 경고한다.
- [Kream] 거래량 문구 형식이 바뀌면 파싱이 0을 돌려줘 정상 모델이 `low_trade`로 7일간 가려질 수 있다. `record_unprofitable_models`가 한 청크의 검증 통과 결과(Kream 상품 단위) 중 `trade_count == 0` 비율이 `LOW_TRADE_ZERO_RATIO_LIMIT`(0.8)을 넘고 표본이 `LOW_TRADE_ZERO_MIN_SAMPLE`(20) 이상이면 그 청크의 `low_trade`를 모두 건너뛰고 비율·개수를 WARNING 한 줄로 남긴다. `price_gap` 기록과 통과 모델의 기존 항목 삭제는 그대로다. 근거는 `logs/` 실측이다. 검증 통과 결과의 거래량 0 비율은 날짜별 최대 48%(20261006)이고 실제 청크 경계(`청크 [i/N] Kream 수집 완료`)로 나누면 86개 청크 중 최대 76%(20261116 청크 12, 90/119)다. 한도와의 차이가 4%p라 정상 청크가 한도를 넘을 수 있다(추정). 그 경우 그 청크의 `low_trade`만 기록되지 않아 검색이 늘 뿐 모델은 가려지지 않는다.
- [Kream] 유효기간은 추정이다. 거래량 7일은 2026-08~11 로그에서 2일 이상 관측된 2447개 모델 중 거래량 100 경계를 넘나든 모델이 28개(1.1%)라는 실측에 기대지만, 관측 간격이 며칠에서 수 주까지 섞여 있어 7일 안의 변화율을 직접 잰 값은 아니다. 가격차 3일은 Kream 가격이 거래량보다 빨리 움직인다는 가정이고 근거 데이터는 없다.
- [Kream] 기록은 `main`이 청크마다 `find_arbitrage` 직후, 캐시 저장 전에 `kream/cache.py`의 `record_unprofitable_models`로 한다. 모델번호 검증을 통과한 결과(비어 있지 않은 목록)만 판정하고, 타임아웃·검증 실패·검색 못 한 모델은 기록하지 않는다. 같은 모델의 판매처 상품이 여럿이면 `lowest_prices_by_model`이 실구매가(`sale_price` 우선) 최저가를 쓴다. 차익 조건을 통과한 모델은 기록하지 않고 기존 부정 항목도 지운다. crawler의 일치 시 `drop_negative`는 검색 중에 끝나므로 이 기록이 같은 실행에서 지워지지 않는다. `main` 전체를 돌리는 회귀 테스트로 확인한다.
- [Kream] 제외는 `exclude_fresh_negative(model_names, cache, today, lowest_prices)`가 `(남은 목록, 사유별 제외 개수)`를 반환한다. `price_gap`은 지금 판매처 최저가가 기록 때 `marketplace_price`보다 낮거나 알 수 없으면 유효기간 안이어도 다시 검색한다. 로그는 `부정 캐시로 N개 제외 — no_result N개(7일), no_match N개(7일), low_trade N개(7일), price_gap N개(3일)` 한 줄이다.
  - SUPERSEDED: 단일 유효기간 `NEGATIVE_CACHE_TTL_DAYS=7`과 `부정 캐시로 N개 제외 (유효기간 7일)` 로그 — 사유마다 기간이 달라 표와 사유별 로그로 바꿨다.
- [Kream] 알 수 없는 사유 항목은 경고 한 줄을 남기고 그 항목만 건너뛴다. 건너뛴 모델은 제외하지 않고 다시 검색한다.
  - SUPERSEDED: 알 수 없는 사유가 하나라도 있으면 파일 전체를 빈 캐시로 — 항목 하나 때문에 나머지 유효 항목까지 버릴 이유가 없다. 사유가 문자열이 아닌 항목이 `frozenset` 조회에서 `TypeError`를 내던 경로도 같이 사라졌다.
- [Kream] `comparator._effective_price`·`_is_opportunity`를 `effective_price`·`is_opportunity`로 공개했다. 캐시 판정이 차익 조건과 같은 규칙을 호출해야 두 곳이 어긋나지 않는다. 둘의 일치는 임계값 경계 조합 전부에서 `find_arbitrage`와 대조하는 테스트로 고정했다.
- [Kream] 예상 절감은 추정이다. 같은 모델이 유효기간 안에 다시 검색 대상이 될 때만 효과가 있다. 2026-11-20 기준으로는 검색 2611회 중 최대 1776회(`low_trade` 1556 + `price_gap` 220, 68%)가 줄 수 있고, 일치 건은 상세 페이지 이동까지 가장 비싸다.
- [Kream] 남은 한계. 거래량 0(840회)은 카드에 거래 문구가 없는 경우와 파싱 실패를 구분하지 않고 `low_trade`가 되어 최대 7일간 다시 검색하지 않는다. 형식 변경으로 청크 대부분이 0이 되는 경우만 청크 가드가 막고, 일부 카드만 바뀌어 비율이 한도 아래면 잡지 못한다. 판매처 가격이 올라도 `price_gap`은 다시 검색하지 않고 유효기간만 기다린다. 가격 하락은 크기와 무관하게 재검색한다(하락 후에도 가격차가 모자랄 수 있다).
- [테스트] `tests/test_kream_cache.py`(전체 352개에서 402개). 기준값 변경 재검색(기준 100/5000을 50/3000·200/10000으로 바꾸면 두 모델 모두 검색 목록에 남음, 사유별 독립, 필드 없음), 거래량 0 청크 가드(80% 경계, 표본 19·20개, 빈 결과 제외, `main` 전체 연동), 판매처 가격·기준값이 문자열·bool인 로드를 더했다. 사유별 TTL은 구현 상수를 import하지 않고 숫자 7·7·7·3으로 적어 표 값이 바뀌면 깨진다. scratchpad 복사본에서 뮤테이션 24종(TTL 표 값, 가격 하락 조건 반전·경계·제거, 최저가 대신 첫·마지막 상품 가격, 정가, 기록 조건의 `MIN_TRADE_COUNT` 비교 반전·경계, 순서 오류, 기록 호출 제거 등)을 돌려 전부 테스트가 깨지는 것을 확인했다. 기준값·거래량 0 가드 변경분은 22종(기준 비교 제거·반전·필드 누락 허용, 기록 시 저장 제거, 사유 간 상수 교차, 로드 시 검증 제거, 가드 제거·비교 반전·경계·최소 표본·빈 결과 포함·`price_gap` 확대·한도 상수 변경 등)을 더 돌려 전부 깨졌다. 평가자 뮤테이션 10종도 전체 스위트로 다시 돌렸다. `main`이 모델 단위로 기록하는 변형(M6)은 청크 가드를 무력화하는데 처음에는 생존해, `main` 전체를 돌리는 연동 테스트를 더한 뒤 깨졌다. `tests/test_sequential_crawling.py`는 가격이 없는 `MagicMock` 상품을 실제 `MarketplaceProduct`로 바꿨다.

## 2026-11-24 — 무신사 캠페인 URL 은 Kream 에서 팔릴 만한 브랜드만 할인율 순으로 수집

- [무신사] `MUSINSA_SALE_URL` 경로가 `/campaign/`으로 시작하면 `crawl_musinsa`가 Kream 브랜드 할인 모드로 분기한다. 목표는 Kream 에서 팔릴 가능성이 있는 상품만 모아 Kream 검색 시간을 줄이는 것이다. 이전에는 캠페인 형식이 지원되지 않아 경고 후 `[]`를 반환했다. `/brand/{slug}`와 `/main/.../ranking` 분기는 그대로다.
- [무신사] 실측 근거(코디네이터, 2026-11-24). 캠페인 페이지에는 전체 상품 목록이 없고 브랜드 판매 순위와 기획 모듈뿐이라 캠페인 상품을 직접 긁지 않는다. 브랜드 PLP API(`_build_first_api_url`)에 `sortCode=DISCOUNT_RATE`를 주면 `saleRate` 내림차순으로 온다(adidas 첫 페이지 89, 84, 84, 81 … 65). 브랜드 전체는 adidas 4715개 등 너무 많다. 과거 로그에서 무신사 모델이 Kream 과 일치한 브랜드는 adidas, puma, vans, reebok, crocs, converse, camper, underarmour이고 모두 PLP slug 로 total 응답을 확인했다.
- [무신사] `config.MUSINSA_KREAM_BRANDS`(위 8개, 사용자가 추가·삭제)를 순서대로 수집한다. 브랜드마다 `_build_discount_sorted_brand_url`의 `sortCode=DISCOUNT_RATE` 페이지를 `_crawl_brand_products(..., min_discount_rate=config.MUSINSA_MIN_DISCOUNT_RATE)`에 넘긴다. 정렬이 내림차순이므로 `saleRate`가 기준 미만인 항목이 나오면 그 항목과 이후를 버리고 다음 페이지를 요청하지 않는다. 품절·모델코드 미추출 항목도 정렬 위치를 알려주므로 변환 전에 판정한다. 기준 이상(같은 값 포함)은 남긴다. 캠페인 URL 의 query(`store`, `tab`)는 API에 넘기지 않는다. `saleRate`가 없거나 int 가 아니면 0 으로 본다. 할인 여부를 확인할 수 없는 상품이 기준을 통과하지 않게 하려는 선택이다.
- [무신사] `MUSINSA_MIN_DISCOUNT_RATE = 30`은 과거 무신사 차익 상품이 할인 30% 이상이었다는 추정이며 검증한 값이 아니다. 브랜드 사이에만 `REQUEST_DELAY_SEC`를 쉬고, 브랜드별 완료 로그에 brand·수집 수·멈춘 할인율을 INFO 로 남긴다. 다음 주소 누락·반복·`MAX_BRAND_PAGES` 안전장치와 403/429 `CrawlBlockedError` 전파, 부분 결과 미반환은 브랜드 모드와 같다. 어느 브랜드든 실패하면 이미 받은 브랜드의 결과도 반환하지 않는다. `MUSINSA_KREAM_BRANDS`가 비면 경고 후 `[]`다.
- [무신사] 캠페인 모드 PLP 요청에 `category=config.MUSINSA_KREAM_CATEGORY`("103", 신발)를 붙인다. `_build_discount_sorted_brand_url`만 바뀌며 brand/ranking 모드 URL 은 그대로다. 근거(코디네이터 실측, 2026-11-24). 카테고리 없이 8개 브랜드를 받으면 상품 3653개(고유 모델 3608)로 예전(약 600)의 6배이고 앞쪽은 1만원대 의류·양말이었다. 과거 무신사 차익 7건은 모두 신발이다. PLP query `category=103`을 주면 신발만 오며(adidas 4712→1477) `categoryCode`는 무시된다. 신발만이면 2282개(고유 2242), 86초다.
- [무신사] 알려진 한계. 정렬 파라미터가 실제로 적용된다는 전제에 기대므로, 응답이 정렬되지 않으면 첫 항목에서 멈춰 적게 수집된다. 이 변경은 네트워크 없이 테스트했고 실제 무신사 응답으로의 확인은 별도 실측이 필요하다.어떤 브랜드가 첫 페이지 첫 항목에서 바로 중단돼 0개가 되면 brand·첫 항목 saleRate 와 함께 WARNING 한 줄을 남겨 이 상황을 로그에서 알아볼 수 있게 했다.
- [무신사] 알려진 한계. (a) 중단 판정은 `saleRate`(정가 대비 할인율) 기준이라, 쿠폰으로만 30% 이상 할인되는 상품은 빠질 수 있다. (b) `MUSINSA_KREAM_BRANDS`에 같은 slug 를 두 번 넣으면 중복 수집된다.
- [테스트] `tests/test_musinsa_collection.py`의 `KreamBrandDiscountTests`. 브랜드마다 `sortCode`·`category=103`·`brand` 요청, 할인율 경계(30 포함·29 중단·다음 페이지 미요청), 정지 항목 뒤 항목 폐기, 품절 항목에서의 중단, `saleRate` 없음·None·문자열, 브랜드 순서 유지와 브랜드 사이 간격, 403/429 전파, 빈 브랜드 목록, 브랜드 URL 모드가 할인율로 거르지 않고 `sortCode`·`category`를 붙이지 않음, 지원하지 않는 형식 경고에 `/campaign/` 포함을 확인한다.

## 2026-11-17 — Kream 검색의 셀렉터 폴링과 고정 렌더 대기를 줄임

- [Kream] 2026-11-16 로그, 검색 2721회, Kream 단계 13.9시간. "검색 시작 → 검색 버튼 클릭 완료" 평균 8.4초(2004회, 전체 34%). ego `is_visible(timeout)`이 timeout 동안 폴링하는데, 상세 페이지에는 입력창이 없어 셀렉터 4개 × 1초를 기다리고, `SEARCH_BUTTON_SELECTORS`의 긴 `#wrap` 경로가 2초를 기다렸다. 그 경로는 2004회 중 0회 일치했고 클릭은 전부 `button.btn_search`, 입력창은 전부 `input.input_search`였다. "Enter → 렌더링 대기 완료" 평균 5.5초(전체 30%)는 고정 `_human_wait(4.0, 7.0)`이다.
- [Kream] 긴 `#wrap` 버튼 경로를 없애고 `button.btn_search`를 맨 앞에 둔다. 입력창이 이미 보이는지 확인은 `SEARCH_INPUT_ALREADY_VISIBLE_TIMEOUT_MS=0`으로 셀렉터마다 즉시 1회다. 버튼 가시성(2초)과 클릭 후 입력창(3초)은 `SEARCH_BUTTON_VISIBLE_TIMEOUT_MS`, `SEARCH_INPUT_AFTER_CLICK_TIMEOUT_MS`다.
  - SUPERSEDED: 검색 버튼은 긴 CSS 경로를 먼저 시도하고 실패하면 class 폴백 — 긴 경로는 실측 0회 일치였고 매번 2초를 썼다.
- [Kream] Enter 직전 카드 href를 `KREAM_PRODUCT_CARD_SELECTOR`로 스냅샷하고, 같은 문구 셀렉터로 결과 없음 여부(`previous_no_result`)도 스냅샷한다. 그다음 `_human_wait(1.5, 2.5)`로 사람처럼 보이는 간격을 유지하고, `RENDER_MAX_WAIT_SEC`(7초) 안에서 0.2초마다 폴링한다. 조건은 `page.evaluate("location.href")`의 keyword를 `urllib.parse.parse_qs`로 디코딩한 값이 이번 `model_name`과 같고, (`검색 결과가 없습니다`가 있으면서 직전에는 없었거나) 카드 href가 스냅샷과 다른 것이다. 현재 카드가 0개면 로딩 중으로 보고 충족하지 않는다. `+`와 `%20`은 공백이다. `page.url`은 명령(goto/click/fill/press) 응답 시점에만 갱신되는 캐시라 SPA 안에서 바뀐 주소를 반영하지 못한다. 카드가 스냅샷과 같거나 직전 결과 없음 문구가 남아 있으면 상한 뒤 기존 차단·결과 없음·카드 `SELECTOR_TIMEOUT` 흐름으로 간다. 그 경우는 정확성이 기존과 같고 느릴 뿐이다. 연속 결과 없음의 문구 판정은 최소 대기 뒤 7초 상한 다음이라 기존 4~7초 고정 대기보다 보수적이다. 로그 `렌더링 대기 완료`는 keyword, 스냅샷 카드 수, 현재 카드 수, `previous_no_result`, 조건 충족 여부를 DEBUG로 남긴다. title은 조건에서 뺐다. title까지 요구하면 title이 늦게 바뀔 때 이미 맞는 주소·카드도 상한까지 기다린다.
- [Kream] 예상 절감은 추정이다. 상세 페이지 클릭 전 대기는 입력창 약 4초와 긴 경로 2초가 빠져, 2004회 기준 약 3시간이다. 렌더 대기는 결과가 빨리 보이면 1.5~2.5초 근처로 줄고, 안 보이면 최소 대기 뒤에 폴링 상한 7초를 더 쓴 뒤 기존 흐름으로 간다. 그 최악은 기존 고정 상한 7초보다 길다.
- [테스트] `tests/test_kream_search_flow.py`. 카드가 없어 실패로 보던 기존 검색 테스트는 렌더링 대기를 패치해 상한 sleep을 타지 않는다.
- [Kream] 상세 모델번호와 검색 부정 결과를 `kream/cache.py`가 `output/kream_cache/`에 둔다. `detail_model_numbers.json`은 상세에서 모델번호를 파싱한 URL만 담고, 적중하면 goto 없이 DEBUG `상세 모델번호 캐시 사용`으로 반환한다. card.href 실측(2026-11-16 로그 2195건)은 `https://kream.co.kr/products/{id}`뿐이라 쿼리·끝 슬래시를 자르지 않는다. `search_negative.json`은 `no_result`|`no_match`와 `checked_at`을 담고 유효기간은 `NEGATIVE_CACHE_TTL_DAYS=7`(새로 등록된 상품을 놓치는 최대 기간)이다. `checked_at`부터 오늘까지 일수가 0 이상 7 미만일 때만 유효하고 미래 날짜는 만료다. `no_result`는 렌더링 조건이 충족된 `검색 결과가 없습니다` 문구 분기에서만 기록한다. 조건이 안 맞으면 주소 keyword가 이번 모델과 같아도 기록하지 않는다. 결과 없음 페이지의 추천 카드 수로 판단하지 않는다. `no_match`는 같은 조건에서 상위 후보의 모델번호를 모두 확인했고 불일치일 때만 기록한다. 상세 실패·필드 누락·카드 0개·카드 셀렉터 타임아웃·차단·예외가 있으면 기록하지 않아 다음 실행에서 다시 검색한다. 일치하면 그 모델의 부정 항목을 지운다. 파일 없음은 빈 캐시, 깨진 JSON·형식 불일치는 경고 후 빈 캐시다. 쓰기는 `write_json_atomic`만 쓴다. main은 청크 분할 전에 유효 항목을 빼고 그 목록만 검색하며 `부정 캐시로 N개 제외 (유효기간 7일)`을 남긴다. 전부 빠지면 기존 `검색할 모델 없음` 경로다. 캐시 저장은 청크 결과 저장과 같은 시점이다. 결과가 없이 바로 중단되면 차익 파일을 쓰기 전에 캐시를 저장하고 다시 올린다. 저장 실패는 경고 후 계속한다. 캐시를 끄는 옵션은 없고 초기화는 `output/kream_cache/` 삭제다. 모델번호 파싱·비교 규칙을 바꾸면 그 디렉터리를 삭제한다. 동시에 두 실행이 저장하면 나중 저장이 파일을 덮어쓴다. 파일은 깨지지 않고 기록은 덜 쌓인 쪽이 된다.

## 2026-11-16 — 임시 경로 훅은 HEAD 판정 위에만 덧붙인다

- [하네스] `_writes_to`는 HEAD와 같다. `>`·`-o`·`of=`·`open`·`tee`/`cp`가 경로를 보면 따옴표 안이어도 막는다. 최종 판정은 그 결과이거나, 리다이렉트·`-o`/`--output`·`of=`의 대상이 따옴표로 감싸진 경우, 또는 `${TMPDIR:-…}` `${TMPDIR:=…}` `${TMPDIR-…}` `${TMPDIR=…}` `${TMPDIR:+…}` `${TMPDIR+…}` `${TMPDIR:?…}` `${TMPDIR?…}` 이다. 기본값에 허용 루트 밖 임시 경로가 있으면 호출자와 무관하게 막고, 아니면 `$TMPDIR`과 같은 호출자 규칙이다. 경로 후보는 세그먼트마다 `dict.fromkeys`로 한 번만 본다. 2026-11-12에 별도 작업으로 남긴 따옴표 우회와 `${TMPDIR:-...}` 류는 여기서 막는다. HEAD가 막는지는 `tests/fixtures/block_tmp_writes_head.py`(577f2f9 고정 복사)로만 검사한다.
- [하네스] HEAD가 막던 `grep "> /tmp" file`과 커밋 메시지 안의 `>`는 그대로 막는다. 허용으로 풀지 않는다.
- [하네스] 남은 한계: `>|`, `""` 뒤에 붙은 임시 경로, `${TMPDIR%/}`·`${TMPDIR#패턴}`·`${TMPDIR/패턴/치환}`.

## 2026-11-12 — 모델코드 추출기에서 연도+브랜드 토큰 제외

- [모델명] `extract_model_names`는 전략별 후보를 `_deduplicate`한 뒤 `_drop_season_brand_tokens`로 연도 2자리+브랜드형 토큰을 뺀다. 판정은 `_SEASON_BRAND_RE`(숫자 2자리 + 대문자 1자 + 소문자 2자 이상, 그 외 문자 없음). 시즌 토큰이 없으면 후보를 그대로 둔다. strong 재판정은 시즌 토큰이 든 그룹에만 하고, 시즌 토큰이 없는 그룹은 유지한다. 시즌 그룹은 토큰을 뺀 뒤 strong이 남으면 그 부분을 남기고, 없으면 버린다. 결과가 비면 원래 후보를 유지한다. `26Paco`·`25Nike`가 해당하고, `26Pa`·`26Paco 900`·괄호 안 하이픈 코드(`OOAHH-BLACK`)는 빼지 않는다. `26PACO`·`JC1316`·`DD1391-100`·`FZ5808`·`2Y3456`은 빼지 않는다. 무신사 2026-11-12 고유 제목 중 12개만 스타일코드로 줄어든다. `marketplace_products.json`의 네이버 8개 스토어 1668 제목은 변경 0이고, brickmansion 제목(20261109·10·11)도 변경 0이다.


## 2026-11-12 — f-string 로그를 lazy %-formatting으로 바꿈

- [로깅] 제품 코드의 f-string 로그 107개를 `logger.*(포맷, 인자)`로 바꿨다. 문구는 그대로다. `{값}`는 `%s`, `{값!r}`는 `%r`, `{값:.1f}`는 `%.1f`, `{값:,}`는 `format(값, ",")`를 `%s`에 넘긴다. `time.monotonic()` 3곳과 `await page.title()` 1곳은 인자에서 한 번씩만 평가된다.
- [하네스] `tests/test_rule_logging.py`의 `MAX_FSTRING_LOG_CALLS`는 0이다. f-string 로그는 금지다.

## 2026-11-12 — TMPDIR 은 SessionStart 훅이 지정하고 루트를 만든다

- [하네스] TMPDIR 은 SessionStart 훅이 CLAUDE_ENV_FILE 로 지정하고 루트를 만든다 — 실측: settings env.TMPDIR 은 적용되지 않음(다른 변수는 적용), SessionStart export 는 Bash·tempfile 에 적용
  - SUPERSEDED: .claude/settings.json env.TMPDIR 지정 — 새 세션에서도 /var/folders 로 되돌아감
- [하네스] 같은 실측으로 아래 기존 항목의 두 미확인이 해소됐다. 훅 프로세스에는 settings env 가 전달되지 않고 TMPDIR 은 /var/folders 이며 CLAUDE_ENV_FILE 도 오지 않는다. TMPDIR 루트는 `.claude/hooks/session-tmpdir.py`의 `prepare`가 `mkdir(parents=True, exist_ok=True)`로 만든다. 루트가 없으면 Python tempfile 은 /tmp, BSD mktemp 는 /var/folders 로 조용히 바뀌던 문제가 해소된다. 루트 문자열은 `block-tmp-writes.py`의 `ALLOWED_ROOTS[0]`만 둔다.
- [하네스] `$TMPDIR`·`${TMPDIR}` 쓰기 판정은 호출자별로 가른다. snake_case 키(`tool_name`/`tool_input`)만 있는 Claude Code payload 는 SessionStart 가 Bash 의 TMPDIR 을 루트로 두므로 허용한다. camelCase 키(`toolName`/`toolInput`)가 하나라도 있거나 키가 섞이면 Grok 기준으로, 훅 프로세스 TMPDIR 이 ALLOWED_ROOTS 안일 때만 허용한다. 리터럴 `/tmp`·`/var/folders` 판정은 호출자와 무관하다.
- [하네스] 남은 한계: Grok worker 가 SessionStart·CLAUDE_ENV_FILE 을 쓰는지는 미확인이다. 따옴표로 감싼 `"$TMPDIR/x"` 와 `${TMPDIR:-...}` 우회는 그대로다(별도 작업).
- [하네스] 남은 한계: Claude 세션에서 SessionStart 가 실패하면(실행 권한 없음·훅 오류·CLAUDE_ENV_FILE 미지원) Bash TMPDIR 은 /var/folders 로 남는데 훅은 Claude payload 의 $TMPDIR 쓰기를 허용하므로 막지 못한다(수용 위험).
- [테스트] `session-tmpdir.py`의 main 은 subprocess 로 돌리지 않는다. main 이 실제 `ALLOWED_ROOTS[0]`를 만들어 CI 에서 그 경로를 건드리거나 권한 때문에 실패할 수 있어, `prepare` 단위 테스트와 루트를 임시 경로로 바꾼 in-process `main` 호출로 대체했다.


## 2026-11-12 — 시스템 임시 디렉터리 쓰기를 TMPDIR 과 훅으로 막음

- [하네스] `.claude/settings.json`의 `env.TMPDIR`은 `ALLOWED_ROOTS[0]`인 `/private/tmp/claude-501/-Users-ny-Documents-programs-resell-sniper/`다. settings env.TMPDIR 이 적용된 세션에서 Python tempfile 기본 경로는 scratchpad 루트로 간다. 훅은 `/var/folders`·`/private/var/folders` 쓰기와 명령의 `$TMPDIR`·`${TMPDIR}` 쓰기 대상을 막는다. 판정은 훅 프로세스의 `TMPDIR`을 인자로 받아, 그 값이 `ALLOWED_ROOTS` 안이면 `$TMPDIR` 쓰기를 허용한다. 읽기와 `rm`은 그대로 허용한다. 상대 경로 쓰기(`cd /tmp && echo > x`)는 여전히 문자열 휴리스틱 밖이다.
  - SUPERSEDED: 셸의 `$TMPDIR` 쓰기는 훅이 잡지 못한다 — Claude Code의 `TMPDIR`이 `/var/folders`라 평가자 tempfile 기본값이 시스템 임시 디렉터리였다
- [하네스] 훅 프로세스에 settings env 가 전달되는지는 미확인이다. 전달되지 않으면 `$TMPDIR` 쓰기가 오탐으로 차단될 수 있다.
- [하네스] TMPDIR 루트가 없으면 Python tempfile 은 /tmp, BSD mktemp 는 /var/folders 로 경고 없이 대체한다. 루트 보장은 범위 밖이다.
- [하네스] 따옴표로 감싼 `"$TMPDIR/x"` 는 기존 `"/tmp/a"` 와 같은 원인(`_writes_to` 의 `>\s*` 뒤 따옴표 미허용)으로 차단되지 않는다. `${TMPDIR:-...}` 같은 매개변수 확장은 `TMPDIR_REF_RE` 가 `$TMPDIR`·`${TMPDIR}` 만 인식해 차단되지 않는다. 둘 다 별도 작업이다.
- [하네스] Grok worker는 `.claude/settings.json`의 `env`를 읽지 않을 수 있다. 그 경우 프로세스 안 tempfile 기본 경로는 이 설정만으로 바뀌지 않는다. 명령 문자열에 적힌 `/var/folders` 쓰기와, 훅 자신의 `TMPDIR`이 scratchpad 루트가 아닐 때의 `$TMPDIR` 쓰기는 훅이 막는다.

## 2026-11-12 — 로깅 설정을 setup_logging() 한 곳으로

- [로깅] 로깅 설정은 `setup_logging()` 한 곳, 엔트리포인트에서 1회 — 규칙 준수, import 부작용(logs/ 생성) 제거. 루트 레벨은 WARNING이고 프로젝트 로거(`PROJECT_LOGGERS`)만 DEBUG다. 콘솔 핸들러는 INFO, 파일 핸들러는 DEBUG이며 포맷 상수를 공유한다. `main.py`, `chrome.py`, `diff_output.py`의 `__main__`만 호출하고, 그 세 로거 이름은 `"main"`, `"chrome"`, `"diff_output"`으로 둔다.
  - SUPERSEDED: 모듈마다 get_logger(name) 로 핸들러 부착 — import 만으로 logs/ 생성, 설정 분산

## 2026-11-12 — 남은 JSON 쓰기를 write_json_atomic으로 통합

- [저장] `naver.checkpoint.save_checkpoint`, `naver.diagnostics.NaverDiagnostics._save`, `adidas.crawler._ResponseDiagnostics.save`가 `write_json_atomic`을 쓴다. 체크포인트는 부모 디렉터리를 만든 뒤 저장하고 경로를 반환하며 기존 파일 권한을 유지한다. 네이버 진단의 `OSError`는 경고와 `diagnostic_write_error`만 남긴다. 아디다스 진단 디렉터리는 저장 전에 만들고, 저장 예외는 바깥 `except`의 경고로 남긴다. 체크포인트의 직접 `NamedTemporaryFile` 쓰기와 진단의 고정 이름 `.tmp`는 제거했다.
- [하네스] `tests/test_rule_atomic_write.py`가 제품 코드(venv, tests, .claude 제외)를 AST로 훑어 `json.dump(`와 `.write_text(json.dumps(...))`가 `common/atomic_io.py` 밖에 0개인지 검사한다. `json.dumps` 단독 호출은 허용한다.

## 2026-11-12 — --site 재수집의 네이버 빈 결과는 기존 파일 유지

- [main] `--site`로 네이버를 다시 수집해 결과가 0개이고 오늘자 파일이 있으면 덮어쓰지 않고 `기존 파일 유지`를 경고한다. `_crawl_required_site`는 `force` 인자 없이 `not products and output.exists()`만 본다. `force`가 아니면 `_crawl_site`가 오늘자 파일을 이미 스킵하므로 동작이 같다. 파일이 없으면 빈 리스트를 저장한다. `RuntimeError`는 `sys.exit(1)`, 그 외 예외는 다시 던진다. `main('full', site_keys)`는 키를 무시하고 표 전체를 기존 스킵 규칙으로 돈다. `main`은 `force = mode == "crawl" and site_keys is not None`일 때만 키를 `_select_sites`에 넘긴다.
- 빈 결과면 기존 파일 유지(선택 사이트, 그리고 --site 재수집 시 네이버).

## 2026-11-11 — 크롤러 단독 실행을 --site로 통일

- [실행] 크롤러 단독 실행은 `main.py --mode crawl --site`로 통일 — 할인율·저장 경로·원자적 쓰기 일치
  - SUPERSEDED: 크롤러별 `python -m <site>.crawler` 단독 실행 — 할인율 누락, 저장 경로 불일치, print 로그
- [main] `--site`는 `nargs="+"`이고 choices는 `SITE_CRAWLERS`의 key다. crawl 모드에서만 받으며 full·kream과 함께 주면 argparse가 종료 코드 2로 끝낸다. 중복 키는 한 번만, 입력 순서가 아니라 등록 표 순서로 `_select_sites`가 고른다. `_crawl_site(..., force=True)`는 오늘자 파일이 있어도 다시 수집해 덮어쓴다. 선택 사이트의 빈 결과는 저장하지 않아 기존 파일을 남긴다. 필수·선택 예외 규칙은 그대로다. naver·adidas·musinsa·nike·special·kream의 `__main__`과 그 블록에서만 쓰던 import를 제거했다. Kream 검색은 `--mode kream`이 대신한다.

## 2026-11-11 — STEP 1 사이트 등록 표

- [main] STEP 1의 사이트별 반복 블록을 frozen dataclass `SiteCrawler` 튜플 `SITE_CRAWLERS`로 모았다. 순서는 marketplace, adidas, musinsa, ssfshop, nike, special이다. `required`인 네이버만 빈 결과도 저장하고 `RuntimeError`에서 `sys.exit(1)`한다. `CrawlBlockedError`는 `RuntimeError`의 서브클래스라 네이버에서는 그 종료 경로를 탄다. 선택 사이트는 빈 결과를 저장하지 않고, `CrawlBlockedError`는 전파하며, 그 외 예외는 경고 후 다음 사이트로 넘어간다.
- [main] 시작 로그는 `"%s 크롤링 시작"`으로 통일하고 네이버도 출력한다. special의 빈 결과 경고도 다른 선택 사이트와 같이 `(다음 실행 시 재시도)`를 붙인다.
- [테스트] `tests/test_main_site_registry.py`가 등록 표 키와 `SITE_DISCOUNT_RATES` 키 일치, 스킵, 빈 결과, 예외, 할인율, 호출 순서를 고정한다. 표가 크롤러 함수 객체를 담으므로 테스트는 `patch("main.SITE_CRAWLERS")`로 crawl 필드를 바꾼다. STEP 1의 f-string 로그 19개를 제거해 `MAX_FSTRING_LOG_CALLS`를 107로 내렸다.

## 2026-11-11 — Kream 상세 DOM 단계의 None 반환 테스트

- [Kream] `KreamDetailModelLoadingTests`가 `_load_detail_model_number`의 미검증 None 경로를 고정한다. 셀렉터 대기 예외는 `all_text_contents`를 호출하지 않고 None을 반환한다. 텍스트 읽기 예외는 파싱을 호출하지 않고 None, 모델번호가 아닌 문단과 빈 목록도 None이며 네 경우 모두 `CrawlBlockedError`가 아니다. `page.goto`가 예외를 내도 응답 None으로 `check_response`를 통과한 뒤 DOM에서 모델번호를 반환한다.

## 2026-11-11 — JSON 결과 파일을 원자적으로 저장

- [저장] `common/atomic_io.py`의 `write_json_atomic`이 같은 디렉터리 임시 파일에 JSON(`ensure_ascii=False`, `indent=2`, UTF-8)을 쓰고 `replace`한다. 직렬화나 쓰기가 실패하면 임시 파일을 지우고 예외를 다시 던지며 기존 파일은 유지된다. 부모 디렉터리는 만들지 않는다. `main._save_json`, 차익 결과 저장, `diff_output`의 diff JSON 두 곳이 이 함수를 쓴다.
- [저장] 임시 파일은 0600으로 생기므로 replace 전에 권한을 맞춘다. 새 파일은 0o666에서 현재 umask를 뺀 값이고, 이미 있는 파일은 `stat.S_IMODE`로 그 권한을 유지한다.

## 2026-11-11 — 무신사 대기 순서 테스트, SSF 하한 미달 로그

- [무신사] 브랜드 순회가 다음 주소 반복이나 페이지 상한으로 끊길 때, 그 페이지에서는 요청 간격을 기다리지 않는다. 테스트는 예외 전 `asyncio.sleep(REQUEST_DELAY_SEC)` 횟수가 실패 페이지보다 하나 적은지 확인하고, 상한 테스트는 상한보다 하나 적은 횟수를 확인한다.
- [SSF SHOP] 수집 수가 `MIN_PRODUCTS` 미만이면 `RuntimeError` 앞에 수집 수, 하한, 종료 페이지를 lazy %-format ERROR 로그로 남긴다.

## 2026-11-11 — Kream 상세의 죽은 서버 HTML 경로 제거

- [Kream] `_load_detail_model_number`는 상세 모델번호를 `attached` DOM 텍스트에서만 읽는다. `ego/space_host.mjs`는 응답 본문을 나이키 `api.nike.com/discover/product_wall` XHR에만 담고 Document `body`는 항상 null이라, `response.text()`는 `RuntimeError("응답 본문이 없습니다.")`로 실패한다. `logs/crawler_20261109.log`의 DOM 폴백 433회, `crawler_20261110.log` 517회, `crawler_20261111.log` 309회가 모두 `error=RuntimeError`였다.
  - SUPERSEDED: 상세 서버 HTML 을 우선 파싱하고 DOM 으로 폴백 — ego lite 는 Document 본문을 넘기지 않아 서버 경로가 항상 실패했다
- [Kream] 상세가 차단 화면이면 `_load_detail_model_number`는 `CrawlBlockedError`를 올리고 `wait_for_selector`와 locator 대기를 호출하지 않는다. `KreamDetailModelLoadingTests.setUp`의 `_is_blocked_page` 거짓 패치는 그대로 두고, 그 테스트 안에서만 참으로 덮어 확인한다.

## 2026-11-11 — SSF 최소 상품 수 하한(1,000)

- [SSF SHOP] 카드 0개 페이지로 순회가 끝난 뒤 수집 수가 `MIN_PRODUCTS`(1,000) 미만이면 `RuntimeError`를 올리고 결과를 반환하지 않는다. 2026-11-11 실측은 1~41페이지에 상품이 있고 42페이지에서 카드 0개로 끝나 2,184개(162초)였으며, 하한은 그 약 46%다. `SSFSHOP_SALE_URL`이 비어 있으면 하한 검사 없이 `[]`다.
  - SUPERSEDED: 목록 영역에 카드 0개면 그때까지의 결과를 정상 완료로 반환 — 중간 점검 화면이면 일부만 저장됐다

## 2026-11-11 — 공유 훅과 개인 Claude 설정 분리

- [하네스] 훅(PreToolUse 임시 경로 차단, PostToolUse 커밋 후 push)을 추적되는 `.claude/settings.json` 으로 옮겼다. 권한 전체 허용·`dangerouslySkipPermissions`·모델 같은 개인 설정은 `.claude/settings.local.json` 에만 두고 git 추적에서 빼 `.gitignore` 에 넣었다. 저장소가 공개라서 개인 권한 설정이 노출되지 않게 하되, Orca worktree 는 커밋된 파일로 만들어지므로 훅은 계속 worker 에 적용되게 했다.
  - SUPERSEDED: 훅과 개인 설정을 함께 `.claude/settings.local.json` 에 두고 추적 — 공개 저장소에 개인 권한 설정이 올라갔다. 과거 커밋에는 그 내용이 남아 있다.

## 2026-11-11 — GitHub Actions 로 전체 테스트 실행

- [CI] `.github/workflows/tests.yml`: main push 와 PR 에서 Python 3.14 로 `requirements.txt` 를 설치하고 로컬과 같은 `PYTHONPATH=. python -m unittest discover -s tests` 를 실행한다. 저장소 규칙 검사가 다른 기기나 에이전트의 push 에서도 돈다. 깨끗한 가상환경에서 커밋된 트리만으로 214개 통과를 먼저 확인했다.

## 2026-11-11 — 반복된 실수를 저장소 규칙 검사로 고정

- [하네스] `tests/test_rule_crawler_except.py`: 크롤러 모듈의 except 가 raise 없이 break 하거나 CrawlBlockedError 를 삼키면 실패. 실제 과거 코드(9d5690a 무신사 250·307행)를 잡는 것을 확인했다.
- [하네스] `tests/test_rule_docs_sync.py`: ARCHITECTURE.md tests 트리와 SITE_DISCOUNT_RATES 표를 실제 파일·config.py 와 대조. 추가 즉시 문서의 아디다스 30%(실제 20)와 규칙 테스트 2개 누락을 잡아 함께 고쳤다.
- [하네스] `tests/test_rule_logging.py`: f-string 로그 호출 수 래칫(AST 기준 127). 9d5690a(126) 이후 cdb3c09(129)에서 늘어난 것과 같은 증가를 막는다.
- CLAUDE.md 에 "규칙과 강제 수단" 표를 두었다.

## 2026-11-11 — scratchpad 밖 임시 경로 쓰기 차단 훅 추가

- [하네스] `.claude/hooks/block-tmp-writes.py` 를 `.claude/settings.local.json` 의 `PreToolUse`(Bash·Write·Edit·MultiEdit·NotebookEdit)에 등록했다. `/tmp`·`/private/tmp` 아래이면서 이 프로젝트 scratchpad 루트 밖인 경로에 쓰는 파일 도구 호출과 셸 쓰기(`>`, `>>`, `tee`, `touch`, `mkdir`, `cp`·`mv` 목적지, `-o`, `of=`, `open(..., 'w')`)를 막는다. 읽기와 정리용 `rm`, `/tmp` 에서 scratchpad 로 가져오는 복사는 허용한다.
- Grok CLI(Orca worker)도 같은 설정 파일의 훅을 읽는 것을 실험으로 확인했으므로, 훅 하나가 Claude 세션과 worker 양쪽에 적용된다. 계기는 잘못된 scratchpad 경로에 쓴 실수 2회와 worker 가 `/tmp` 에 남긴 파일들이다.
- 한계: 셸 명령은 문자열 휴리스틱이라 `cd /tmp && echo > x` 같은 상대 경로 쓰기와 `$TMPDIR` 은 잡지 못한다.

## 2026-11-11 — SSF 파서 오류 메시지에 실제 위치 표시

- [SSF SHOP] 목록 파서의 `RuntimeError`는 마지막으로 본 godNo 대신 오류가 난 자리를 메시지에 붙인다. 목록 영역 앞·뒤, 영역 안(첫 카드 전 또는 직전 카드), 카드 안(그 카드의 godNo)이다. 목록 영역이 없다는 메시지는 위치를 붙이지 않는다. 카드가 0개인 정상 종료 로그는 `목록 영역에 카드 0개`다.

## 2026-11-11 — 무신사 브랜드 순회가 끝나지 않는 경우를 예외로 막음

- [무신사] 브랜드 순회는 방문한 `nextPageUrl`을 기억한다. 같은 주소가 다시 나오면 `RuntimeError`로 중단한다. 첫 요청 주소도 방문 집합에 넣는다. `hasNext`가 참인 채 `MAX_BRAND_PAGES`(100, 페이지당 100개라 최대 1만 개)에 도달해도 `RuntimeError`로 중단한다. 두 경우 모두 그때까지 모은 상품을 반환하지 않는다. `hasNext`가 거짓이면 상한 페이지를 포함해 정상 종료한다.

## 2026-11-10 — SSF SHOP 아디다스 코리아 상품 크롤러 추가

- [SSF SHOP] `ssfshop/crawler.py`가 `config.SSFSHOP_SALE_URL`의 ADIDAS KOREA 브랜드관 목록을 URL 그대로 수집한다. 의류·잡화·신발 전체를 포함하고 신발만 걸러내지 않는다. 목록은 서버가 렌더한 HTML이라 브라우저 없이 urllib GET으로 읽고, `currentPage`는 1부터 덮어쓰며 `#goods_container`가 비면 끝낸다.
- 중간 페이지 실패와 `MAX_PAGES`(150) 도달은 일부 결과를 반환하지 않고 예외로 올린다. HTTP 403/429는 `CrawlBlockedError`다.
- 저장 가격은 카드의 판매가(추가할인이 이미 반영된 금액)다. `SITE_DISCOUNT_RATES["ssfshop"] = 0`이라 `sale_price`는 산출하지 않는다. 이름 끝 모델코드는 `suffix_single`로 뽑는다.
- 상품명에서 모델코드가 여러 개 나오면 이름 끝의 마지막 하나만 상품으로 만든다. `3STR` 같은 3-STRIPES 약어는 Kream 검색 대상이 되지 않는다.
- `main.py` STEP 1 무신사 블록 다음에 `ssfshop_products.json` 저장을 붙였다. diff와 Kream 적재는 기존 `*_products.json` 글롭을 그대로 쓴다.
- 목록 파서는 `/>` 없는 void 태그를 스택에 넣지 않는다. 카드나 `#goods_container`가 닫히지 않으면 일부 목록 대신 `RuntimeError`를 올린다.
- `#goods_container` 안에서는 태그 이름 스택으로 짝을 검사하고, 짝이 맞지 않거나 한 카드의 이름·가격 영역이 두 번 열리면 일부 목록 대신 `RuntimeError`를 올린다.
- 컨테이너가 없는 응답, 두 번 열린 컨테이너, 컨테이너 안의 section, 짝 없는 section 끝은 일부 목록 대신 `RuntimeError`다. 컨테이너가 있고 카드가 0개일 때만 정상 종료다.

## 2026-11-09 — 무신사 수집 도중 실패 시 부분 결과를 저장하지 않음

- [무신사] 페이지 순회 도중 요청이 실패하면 예외를 전파한다. 403/429 는 CrawlBlockedError 로 파이프라인을 멈추고, 그 외 실패는 main 이 경고 후 파일을 저장하지 않아 다음 실행에서 재시도된다.
  - SUPERSEDED: 요청 실패 시 break 로 빠져나가 그때까지 모은 일부를 정상 결과로 반환 — 부분 결과가 musinsa_products.json 으로 저장되어 같은 날 재실행에서도 건너뛰었다.
- [무신사] 브랜드 응답이 `hasNext`인데 `nextPageUrl`이 비어 있으면 `RuntimeError`로 중단한다. 요청 실패 로그에 예외 내용을 남긴다.
- [무신사] 페이지 사이 요청 간격(마지막 페이지 뒤에는 쉬지 않음)을 테스트로 고정.

## 2026-11-09 — 검증용 브라우저를 ego-browser 로 통일, 브라우저 에러 규칙 추가

- [검증] 크롤러 DOM 교차 검증과 브라우저 에러 진단은 `/ego-browser` 로 한다. `.claude/rules/browser-errors.md` 가 에러 종류별 조치와 "알려진 에러 원장"을 세션마다 자동으로 불러와 같은 시도를 반복하지 않게 한다.
  - SUPERSEDED: CLAUDE.md 의 "크롤러 검증 시 Playwright MCP 활용 규칙"(MCP 설치 절차 포함) — 크롤러가 이미 ego lite 로 바뀌었고 검증 브라우저도 같은 계열로 통일했다. ARCHITECTURE.md 검증 문구도 함께 고쳤다.

## 2026-11-06 — Kream 상세의 짧은 화면은 전체 검색을 끊지 않음

- [Kream] 상세 본문을 읽지 못하거나 500자 미만이어도 차단으로 보지 않는다. `잠시 후 다시 시도` 같은 차단 문구와 HTTP 403/429만 이후 검색을 멈춘다.
  - SUPERSEDED: 본문 읽기 실패와 짧은 HTML을 접근 제한으로 보고 청크를 중단 — 상품 페이지로 넘어가는 순간에 한 번 실패해도 남은 모델 검색이 같이 끊겼다.

## 2026-11-06 — 네이버 상품 URL을 스토어 origin 기준으로 생성

- [네이버 URL] 상대 경로 상품 URL이 `clean_url`의 기본 base `https://www.naver.com`에 붙어 `www.naver.com/{스토어}/products/{id}`로 저장되었다. `page_origin(page_url)`을 추가하고 `clean_url`의 `base`를 필수 인자로 바꿨다. 카드별 파싱(`_extract_product`)과 일괄 읽기(`_product_from_card`)는 `_collect_products`가 `page.url`에서 만든 origin을 같은 인자로 받는다.
  - SUPERSEDED: `clean_url`이 `base="https://www.naver.com"`을 기본값으로 두고 크롤러가 base 없이 호출하던 방식 — 스토어 호스트가 상품 URL에 들어가지 않았다.
- 수정 후 첫 실행은 URL 변경으로 전체 상품이 diff 에서 modified 로 잡혀 Kream 전체 검색이 일어난다. 11월 10일(전체 검색일) 실행 전에 병합하면 추가 비용이 없다.
- [네이버 체크포인트] 체크포인트 `version` 을 1→2 로 올리고 상수 `CHECKPOINT_VERSION` 으로 뺐다. 수정 전 `www.naver.com` URL 이 담긴 같은 날 체크포인트가 병합 당일 재실행에서 재사용되는 것을 막는다.
  - SUPERSEDED: 체크포인트 version 1 하드코딩 3곳 — URL 생성 규칙이 identity 에 없어 규칙이 바뀌어도 옛 캐시가 유효했음
- 체크포인트가 이미 있는 날 병합하면, 그날 첫 실행에서 네이버 8개 스토어를 모두 다시 수집한다(브라우저 실행, 접근 제한 가능성). 다음 날부터는 날짜 경로가 달라 영향이 없다. 옛 version 1 파일은 아무 코드도 읽지 않으므로 지우지 않아도 된다.
- `--mode kream` 은 오늘자 `*_products.json` 을 그대로 읽으므로 이 수정의 보호를 받지 않는다. 병합 당일에는 `full` 또는 `crawl` 로 결과 파일을 다시 만든 뒤 사용한다.

## 2026-11-06 — 세일 URL 비활성 설정 정리와 테스트 기준선 복구

- [설정] 나이키·아디다스·special 세일 URL을 빈 문자열로 정의해 비활성으로 유지하고, 세 크롤러는 `config.X_SALE_URL`을 직접 읽는다. 세일이 열리면 값만 채워 다시 켠다. 테스트 기준선(106개 전체 통과)을 복구하는 과정에서 정해졌다.
  - SUPERSEDED: 세일 URL을 주석 처리해 속성 자체를 없애고 크롤러가 `getattr` 기본값으로 읽던 방식 — 속성이 없으면 테스트가 `AttributeError`로 깨지고 설정 존재 여부가 코드에서 드러나지 않아, 빈 문자열 정의와 직접 접근으로 되돌림
- [테스트] 아디다스 HTTP 테스트는 테스트 URL을 주입하고, 네이버 수집 테스트는 일괄 카드 읽기가 실패하면 카드별 조회로 가도록 fixture를 맞춘다. 일괄 읽기 성공 경로를 검증하는 테스트는 아직 없다.

## 2026-11-05 — Kream 차익 결과에 직전 날짜 대비 표시 추가

- [Kream] `kream/history_marker.py` 신설. 저장 시 오늘 이전 가장 최신 `output/YYYYMMDD/arbitrage_results.json`과 `(model_name, marketplace_site)` 키로 비교해 `previously_saved`, `price_status`(new/same/changed), changed일 때 `previous_marketplace_price`를 항목에 추가한다. `marketplace_price`만 비교하며 이전 파일은 청크 루프 전 1회만 읽는다. 같은 키의 여러 가격은 집합으로 보관해 오늘 가격이 집합에 있으면 same, 없으면 changed(이전 가격은 차이가 가장 작은 값, 동률이면 더 작은 값)로 판정한다. 이전 파일 없음은 전부 신규, JSON 오류·최상위 list 아님은 warning 후 전부 신규, 손상 레코드(dict 아님·키 누락·model_name/marketplace_site 비문자열·가격 None/bool/쉼표 문자열/비정수 float/Infinity/NaN)는 해당 건만 건너뛰고 건수를 warning으로 남긴다. 정수형 float(100.0)과 숫자 문자열("129000")은 허용한다.
- [Kream] `main.py`의 결과 파일명을 `history_marker.RESULT_FILENAME` 상수로 통일.
- [테스트] `tests/test_history_marker.py` 추가.

## 2026-11-03 — Kream 검색을 ego lite 페이지 호출로 맞춤

- [Kream] 검색 버튼이 보이는지 확인하고, 검색어는 키보드로 넣고, 상세의 `모델번호` 문단은 렌더된 텍스트에서 읽는다. 클릭을 가로막는 요소가 있으면 DOM click으로 연다.

## 2026-11-03 — ego lite는 뒤에서만 동작

- [브라우저] `open -a "ego lite"`를 빼서 크롤이 앱 창을 앞으로 가져오지 않는다.
  - SUPERSEDED: 크롤 시작 시 앱 창을 앞으로 염 — 사용자는 뒤에서 도는 쪽을 선택했다.
- [루티크] 검색 버튼은 다른 요소가 클릭을 가로막는다. 그 경우에는 버튼의 DOM click으로 검색창을 연다.

## 2026-11-03 — ego lite 창을 앞으로 염

- [브라우저] 크롤 시작 시 `open -a "ego lite"`로 이미 켜진 앱 창을 앞으로 연다. `ego-browser`는 그 앱 안의 Space에 붙고, 새 브라우저 프로세스를 만들지 않는다.

## 2026-11-03 — ego lite 소켓 수신의 UTF-8 조각

- [브라우저] Task Space 응답을 개행 단위로만 UTF-8 디코드한다. 한글이 패킷 경계에서 갈라져도 수신 스레드가 죽지 않는다.

## 2026-11-03 — 크롤링을 ego lite Task Space 로 옮김

- [브라우저] 크롤러는 ego lite 를 따로 띄우지 않는다. `ego-browser` 로 사용자의 ego lite 안에 Task Space `resell-sniper` 를 열고, 끝나면 그 Space 만 닫는다. 기본 프로필의 로그인을 쓰고 다른 탭은 건드리지 않는다.
  - SUPERSEDED: ego lite 를 `--remote-debugging-port` 와 `output/session/ego-profile` 로 새로 띄우고 전체 화면으로 키움 — 그 방식은 별도 브라우저 창이라 ego lite 의 Space 격리와 로그인 공유를 쓰지 않는다.

## 2026-11-03 — 크롤링 브라우저를 ego lite로 교체

- [브라우저] `chrome.py`는 같은 CDP 플래그로 ego lite를 띄운다. 실행 파일은 `/Applications/ego lite.app/Contents/MacOS/ego lite`이고 프로필은 `output/session/ego-profile`이다. `--enable-automation`은 넣지 않는다. ego lite는 연결 직후 페이지가 없고 일반 크기 지정을 1x1로 무시하므로, 작업 탭을 연 뒤 전체 화면으로 맞춘다.
  - SUPERSEDED: macOS 실행 파일을 Google Chrome으로 두고 `output/session/chrome-profile`을 씀 — 설치된 ego lite가 같은 디버깅 포트로 DevTools를 연다.

## 2026-11-02 — 크롤링 Chrome 창을 작업 영역에 맞춤

- [브라우저] 크롤링에 쓰는 Chrome은 실행 시 `--start-maximized`로 띄우고, 연결 직후 화면 작업 영역(`screen.avail*`) 크기로 맞춘다. 이미 떠 있는 전용 창도 같은 크기로 키운다.

## 2026-10-30 — 네이버 로그인 화면에서 대기

- [네이버] 로그인 페이지로 떨어진 문서 응답도 크롤을 끊지 않는다. `loutique` 홈이 `nidlogin.login`으로 302/307되면 Enter를 기다린 뒤 같은 공개 검색을 다시 연다.
  - SUPERSEDED: 로그인 문서 응답을 `_set_block`으로 즉시 중단 — 화면 판정만 대기로 바꾸고 응답 경로는 그대로 중단하고 있었다.

## 2026-10-30 — 자동화 표시 없는 Chrome 연결

- [브라우저] 크롤러는 Playwright가 Chrome을 직접 실행하지 않고, 전용 프로필의 일반 Chrome에 CDP로 붙는다. `--enable-automation`은 넣지 않고 `navigator.webdriver`만 숨긴다. UA·언어·플랫폼·WebGL은 실제 Chrome 값을 유지한다. 순차 실행, 작업 탭 1개, 차단 시 재시도 없음은 유지한다.
  - SUPERSEDED: Playwright `chromium.launch(channel="chrome")`로 독립 창 실행 — 자동화 플래그 때문에 브라우저가 차단되었다.
  - SUPERSEDED: 디버깅 포트와 stealth를 쓰지 않음 — 참고 저장소의 일반 Chrome 연결로 되돌리되, 임의 UA·Win32 플랫폼 위조와 쿠키 JSON 복원은 넣지 않는다.

## 2026-10-28 — 네이버 상품 주소의 기준 호스트

- [네이버 URL] `clean_url`은 카드를 연 페이지의 origin을 `base`로 받는다. 상대 경로가 `www.naver.com`으로 붙거나 인자 누락으로 파싱 오류가 되지 않는다.

## 2026-10-08 — 루티크 공개 검색 UI 경로

- [루티크 검색] 검색 URL 직접 접속은 HTTP 307으로 로그인 화면에 이동하지만 공개 스토어에서 검색창→검색→80개 보기를 사용하면 인증 쿠키 없이 동일한 디젤 검색 55개 카드가 제공됨을 Playwright MCP로 확인했다. `navigation="store_search_ui"`로 해당 UI 경로를 사용하며 검색 조건·결과 완전성을 검증한다.
  - SUPERSEDED: 모든 네이버 설정 URL을 `goto`로 직접 이동 — 루티크 검색의 직접 진입과 공개 UI 검색 동작이 달라 로그인 유도가 발생했다.
- [수집 무결성] 실제 카드 파싱 오류가 있으면 완료 캐시를 만들지 않으며 진단에 제외 사유별 수를 남긴다. 품절·모델명 없음의 정상 제외는 유지한다.

## 2026-10-07 — 네이버 보호조치 진단·비로그인 수집

- [네이버 진단] 보호조치·로그인 요구·보안 확인·관련 HTTP 제한·목록 누락·이동 오류를 구분하여 스토어별 관측 보고서를 저장한다. URL 쿼리와 인증정보를 제외하며, 제한 신호가 생기면 현재 작업과 후속 스토어를 중단한다. 네이버 내부의 보호조치 판정 사유까지 확정하지는 않는다.
  - SUPERSEDED: 목록이 15초 내 나타나지 않으면 로그인·보안 확인 후 Enter로 재개 — 일반 로딩 오류와 계정 문제를 혼동하고 개인 계정 로그인을 유도하므로 수동 입력 루프를 제거했다.
- [네이버 완료 캐시] 같은 날짜·URL·스토어 타입·모델 추출 전략의 완료 결과만 재사용한다. 중간 실패 시 완료 스토어 재방문을 줄이고 미완료 결과가 최종 상품 파일로 오인되지 않도록 별도 경로에 원자적으로 저장한다.

## 2026-10-06 — 아디다스 아울렛 상품 목록 URL 갱신

- [아디다스 URL] 공식 아울렛의 전체보기 링크 `/outlet?grid=true`로 설정을 갱신했다. `/outlet`은 캠페인 화면이며 `grid=true`가 상품 목록을 연다. 전체 카테고리 수집과 Kids 제외 조건을 유지한다.
  - SUPERSEDED: `/big_discount` 할인전 URL 사용 — 현재 실제 브라우저에서 404를 반환한다. 오늘 실행 로그에는 별도로 Akamai 메인 문서 403도 확인되어 필수 응답 차단 시 중단 정책은 유지한다.
- [검증] 전체 64개 테스트 통과. 새 URL에서 44페이지를 끝까지 수집해 Kids·중복 제외 1,796개 저장. 종료 후 독립 Playwright MCP 무작위 3개 모델·가격 정확 일치, 상품명은 기존 슬러그 정규화 계약 기준 일치로 PASS (`output/20261006/validation/adidas_validation.json`).

## 2026-09-29 — 아디다스 HTTP 오류 진단·제한된 재시도

- [아디다스] 문서 및 XHR/fetch HTTP 오류를 기록하고 실패 시 상태·본문 일부·화면을 저장한다. 접근·렌더링·페이지 진행 실패는 빈 결과와 구분해 예외로 전달하며 부분 수집 결과를 저장하지 않는다.
  - SUPERSEDED: goto 오류를 무시하고 카드 탐색 실패를 빈 목록으로 반환 — HTTP 오류가 상품 0개로 오인되는 문제를 수정했다.
- [429] 최초 문서에 한해 Retry-After를 존중해 최대 2회 재시도한다. 헤더가 없거나 잘못되면 5·10초 대기, 서버 요구 대기가 60초를 넘으면 조기 재시도 없이 중단한다. 403은 자동 재시도하지 않는다.
  - SUPERSEDED: 모든 크롤러의 접근 제한에 일률적으로 자동 재시도 금지 — 아디다스 최초 문서의 429만 유한 재시도를 허용하며 다른 크롤러 정책은 유지한다.
- [실측] `/big_discount`는 HTTP 200과 407개 목록을 제공한다. 개별 상품 보조 API `/plp-app/api/product/{code}` 및 장바구니 요청은 Akamai 403이 발생해도 목록이 렌더될 수 있어 진단만 남기며, 필수 목록 응답 실패와 구분한다. URL·공통 브라우저·프로필은 유지한다.
- [검증] 전체 64개 테스트 통과. 실제 9페이지에서 Kids 제외 371개 수집, 종료 후 독립 Playwright MCP의 무작위 3개 상품명·모델코드·가격 대조 PASS (`output/20260929/validation/adidas_validation.json`).

## 2026-09-25 — 독립 Chrome 창 복원·추가 휴식 제거

- [브라우저] 확장 없이 Python Playwright가 독립 Chrome 창을 실행·종료한다. 단일 작업 탭 제한은 유지하며 기존 Chrome 로그인은 공유하지 않는다. Node 브리지·의존성·전용 테스트를 제거했다.
  - SUPERSEDED: 2026-09-15 확장으로 기존 Chrome 연결 — 사용자 요청으로 별도 창 실행으로 복원했다.
- [대기] 네이버 스토어 전환 1~3초, Kream 추가 휴식 없음. 렌더링/입력 대기와 접근 제한 중단은 유지한다.
  - SUPERSEDED: 스토어 30~60초, Kream 검색 20~40초·상세 10~20초·20건마다 120~180초 및 청크 간 30분 휴식 — 실행 속도 변경 요청에 따라 제거했다.

## 2026-09-18 — 단일 작업 탭·순차 처리·요청 간 휴식

- [동시성] 네이버 스토어와 Kream 모델을 순차 처리하고 공통 탭 팩토리에서 작업 탭 1개를 강제한다. 브리지의 연결용 빈 탭도 제거했다.
  - SUPERSEDED: 네이버 전체 스토어 병렬 실행·Kream 2개 페이지 풀·연결용 별도 탭 — 한꺼번에 여러 탭이 열리고 요청이 겹치는 문제로 순차 처리로 전환했다.
- [휴식] 스토어 간 30~60초, Kream 검색 전 20~40초·상세 전 10~20초, 20건마다 120~180초 휴식. 목록 스크롤과 API 페이지 간격도 늘렸다.
- [접근 제한] 네이버 문서/Kream 문서·API의 403/429 및 Kream 차단·입력 실패·카드 타임아웃은 후속 요청을 중단한다. Kream 완료 모델의 차익 결과는 저장한다.
  - SUPERSEDED: 차단 후 30·60·120초 재시도 및 홈 재이동 — 접근 제한 중 추가 요청을 방지하도록 자동 재시도를 제거했다.
- [불필요 요청] 변경 상품이 없는 diff는 전체 검색으로 폴백하지 않고 종료한다.


## 2026-09-15 — 일반 Chrome 확장 연결로 전환

- [Chrome 연결] 공식 Playwright Extension과 자동 실행 Node 브리지를 통해 평소 Chrome 프로필에서 새 탭을 생성한다. 브라우저 기반 5개 크롤러 모두 공통 연결을 사용하며 `chrome.py`는 선택적 연결 점검으로 변경했다.
  - SUPERSEDED: 9222 CDP Chrome 사전 실행·별도 프로필 재사용 — 사용자가 요청한 일반 Chrome 창을 그대로 사용하기 위해 디버깅 포트 의존성을 제거했다.
  - SUPERSEDED: 별도 Playwright 브라우저·UA/Client Hints 생성·stealth 주입·쿠키 JSON 복원 — 기존 프로필 상태를 사용하며 관련 잔재는 제거했다.
- [탭 소유권] Python이 만든 작업 탭만 정리하고 사용자 탭은 보존한다. Node의 별도 연결 탭은 2026-09-18 제거했다.
- [의존성] Python Playwright와 Node playwright-core를 1.62.0으로 고정한다. 첫 확장 설치/연결 승인이 필요하며 선택적으로 로컬 환경의 확장 토큰을 사용할 수 있다.

## 2026-08-05 — Kream 검색 결과 상세 모델번호 검증

- [Kream 모델 일치] 검색 카드의 모델을 검색어로 간주하지 않고 각 후보 상세 페이지의 `모델번호`를 읽어 정규화된 전체 문자열이 일치할 때만 Kream 상품과 차익 결과에 포함한다. 상세 모델번호 누락·파싱 실패·불일치는 fail-closed로 제외하며 comparator에서도 저장 전 다시 검증한다.
  - SUPERSEDED: 검색 결과가 1~2개면 첫 번째 상품을 정확 매치로 간주하고 3개 이상이면 전부 제외 — Kream 유사 검색이 `IG5749` 검색에 실제 `IG5349` 상품을 첫 번째로 노출할 수 있어, 상위 5개 후보의 상세 모델번호 완전 일치 검증으로 교체했다.

## 2026-07-29 — 네이버 상품 건너뜀 사유 로그 세분화

- [네이버 크롤링 로그] 사이트별 파싱 완료 로그의 `건너뜀`을 `품절`·`모델명 없음`·`파싱 오류`로 나눠 집계한다. 기존 총 건너뜀 수도 유지해 수집 제외와 실제 파싱 실패를 즉시 구분할 수 있게 했다.

## 2026-07-28 — 사이트별 모델명 추출 전략 통합

- [모델명 추출] `common/model_names.py`를 공통 추출기로 추가하고 괄호·슬래시·후행·본문 코드, 숫자-only 코드, 공백 복합 SKU, 복수 대체 모델을 사이트별 전략(`bracket_first`, `slash_first`, `suffix_single`, `suffix_grouped`, `auto`)에 따라 처리한다. 시즌·사이즈·수량·용량 표기는 공통 오탐 필터로 제외한다.
  - SUPERSEDED: 무신사 모델명을 대문자+숫자 스타일코드의 마지막 값만으로 추출 — 실제 아울렛 상품의 괄호 숫자 코드, 슬래시 코드, 후행 코드, 목록용 보조번호 표기를 누락해 공통 `slash_first` 전략으로 교체했다.
- [네이버·special 연동] `config.SEARCH_URLS[*].model_strategy`와 `SPECIAL_MODEL_STRATEGY`를 추가하고, 네이버 및 special 크롤러가 추출된 복수 모델을 각각 `MarketplaceProduct`로 저장하도록 통일했다.
- [무신사 URL] `/brand/{slug}` PLP와 현재 설정된 `/main/.../ranking`을 모두 지원하며, 랭킹 API의 `link.next`를 따라 수집한다.
  - SUPERSEDED: 무신사 크롤러가 브랜드 PLP URL만 지원 — 실제 설정 URL이 아울렛 랭킹으로 바뀌어 URL 형식별 API 분기로 확장했다.
- [검증] 실제 스토어 표기의 모델코드와 `230~250MM`·`2way` 오탐 방지를 `tests/test_model_names.py`에 고정했다.

## 2026-06-24 — smart_store 품절 상품 Kream 조회 제외

- `naver/crawler.py`: `smart_store` 상품 카드에서 `품절` 오버레이 또는 `일시품절` 배송 문구를 감지하면 수집하지 않도록 `_is_sold_out_product()` 추가.
- 품절 상품은 `marketplace_products.json`에 저장되지 않으므로 Kream 검색 대상에서도 자동 제외된다. `brand_store` 타입은 기존 동작을 유지한다.

## 2026-06-20 — 무신사 브랜드 PLP API 크롤러 추가

- `musinsa/crawler.py` 신규: `config.MUSINSA_SALE_URL`에서 brand slug와 query를 추출해 `api2/dp/v2/plp/goods`를 호출하고, `pagination.nextPageUrl`의 `hmacId`를 따라 전체 페이지를 수집한다.
- 무신사 가격은 DOM 카드에 표시되는 `finalPrice`를 우선 사용하고, 모델명은 대문자+숫자 스타일코드 패턴의 마지막 값을 우선 추출한다. 품절 상품과 모델코드 미추출 상품은 제외한다.
- `config.py`: 무신사 아디다스 무진장 캠페인 URL과 `SITE_DISCOUNT_RATES["musinsa"] = 0` 추가.
- `main.py`: STEP 1에 무신사 크롤링 블록 추가 (`musinsa_products.json` 저장). diff/Kream 검색은 기존 `*_products.json` 자동 로드 경로를 재사용한다.

## 2026-05-08 — 비교 맥락 식별자 naver → marketplace 일괄 변경

- `common/models.py`: `NaverProduct` → `MarketplaceProduct` (클래스명), `ArbitrageResult` 필드 `naver_site/price/url` → `marketplace_site/price/url`
- `kream/comparator.py`: 파라미터·루프 변수·ArbitrageResult 키워드 인자 전체 marketplace 로 통일
- `main.py`: import, 변수명(`naver_output/products`→`marketplace_output/products`), 파일명(`marketplace_products.json`), `_apply_sale_price` 두 번째 인자(`"marketplace"`)
- `config.py`: `SITE_DISCOUNT_RATES["naver"]` → `["marketplace"]`
- `diff_output.py`: `KEY_CONFIG` 키 `naver_products.json` → `marketplace_products.json`
- `kream/crawler.py`, `adidas/crawler.py`, `nike/crawler.py`, `special/crawler.py`: `NaverProduct` → `MarketplaceProduct`
- `special/crawler.py`: 공통 상품 타입을 `MarketplaceProduct`로 통일하고, 모델명 추출은 현재 `common.model_names`를 사용한다.
- `naver/` 디렉터리는 실제 네이버 크롤러이므로 유지하고 공통 데이터 타입·필드명만 `marketplace` 문맥으로 변경했다.

## 2026-05-07 — sale_price 도입 — 사이트별 수동 할인율 적용 후 Kream 차익 비교에 effective price 사용

- `config.py`: `SITE_DISCOUNT_RATES` 딕셔너리 추가 (naver·adidas·nike·special 각 0%). 0이면 sale_price 미산출.
- `common/models.py`: `NaverProduct`에 `sale_price: Optional[int] = None` 필드 추가. default=None으로 과거 JSON 호환 보장.
- `main.py`: `_apply_sale_price(products, source_key)` 헬퍼 추가. STEP 1 각 크롤러 호출 직후 저장 직전 호출. naver 9개 스토어 모두 단일 "naver" 할인율 적용.
- `kream/comparator.py`: `_effective_price(p)` 헬퍼 추가. `find_arbitrage`에서 naver.price 대신 effective price 사용. ArbitrageResult.naver_price·price_diff 모두 effective price 기준으로 산출.

## 2026-05-04 — SPECIAL_SALE_URL 범용 크롤러 추가 및 Kream 검색 연동 수정

- `special/crawler.py` 신규: `config.SPECIAL_SALE_URL`에 지정된 임의 쇼핑 페이지를 CDP로 크롤링. JS 휴리스틱(li → a → leaf 조상 3단계 전략)으로 상품 카드 자동 탐지, scrollY 변화 없음 5회 연속 시 종료.
- `config.py`: `SPECIAL_SALE_URL = ""` 추가. 빈 값이면 크롤링 스킵.
- `main.py`: STEP 1에 special 크롤링 블록 추가 (`special_products.json` 저장).
- `diff_output.py` 버그 수정: `diff_date_pair`가 새 날짜에만 존재하는 `*_products.json`을 건너뛰어 Kream 검색에서 누락되는 문제 → 신규 파일의 전체 항목을 `added`로 처리해 diff 파일 생성하도록 수정.

## 2026-04-22 — 문서·코드 정합성 정리 (하네스 엔지니어링 룰 도입)

### .planning/STATE.md — Decisions 갱신
- "CDP 대신 create_browser+new_stealth_page 사용" 결정을 SUPERSEDED 처리하고 CDP 채택 결정으로 대체

### CLAUDE.md — 하네스 엔지니어링 룰 추가
- 경로 교체 시 잔재 즉시 제거, grep 0회면 삭제, 문서/코드 1:1 정합성, SUPERSEDED 포맷, 세션 종료 전 체크리스트 명문화

### CLAUDE.md — 크롤러 검증 시 Playwright MCP 활용 규칙 추가
- Evaluator 단계에서 Playwright MCP 로 대상 사이트 DOM 과 크롤링 JSON 을 교차 검증하는 절차 도입
- Firecrawl·Fetch 정적 HTML MCP 사용 금지 (SPA·Kasada·Akamai 우회 불가)
- 검증은 CDP 포트 9222 세션을 크롤러와 순차 공유, 수정된 크롤러만 대상으로 수행
- 판정 기준: PASS(모든 항목 충족) / FLAG(상품수 미달이지만 샘플 일치) / FAIL(샘플 불일치·DOM 접근 실패)
- 설치 명령: `claude mcp add playwright npx @playwright/mcp@latest`

---

## 2026-04-15 — 나이키 크롤러 Kasada 우회 및 API 인터셉트 방식 전환

### 문제 진단
- `nike/crawler.py` 가 21개 상품만 수집하는 문제 발생
- 원인: Nike가 Kasada 봇 탐지를 사용하며, Playwright 자체 Chromium을 감지해 무한스크롤 JS를 비활성화 — 초기 SSR 21개만 서빙
- 증거: 크롤러 실행 시 scrollY가 0→4569px까지 정상 이동하지만 API 호출 전혀 없음

### 해결 방법
- **Playwright Chromium → 실제 Chrome CDP 전환**: `create_browser()` 제거, `async_playwright().connect_over_cdp("http://localhost:9222")` 채택 (아디다스와 동일 방식)
- **DOM 파싱 → API 응답 인터셉트**: `page.on("response", ...)` 로 `api.nike.com/discover/product_wall` 응답을 인터셉트해 JSON 직접 파싱
- **실제 API 응답 구조 확인**: `productGroupings[*].products` (기존 가정 `productWall.products` 오류)
- **올바른 필드명 적용**: `copy.title`, `copy.subTitle`, `prices.currentPrice`, `pdpUrl.url`, `productCode`
- **Makefile 수정**: `make nike` 타겟이 `make chrome`에 의존하도록 추가

---

## 2026-04-13 — Kream 검색 버튼 폴백 + 새 창 방지

### kream/crawler.py
- `_click_search_button()`: 단일 셀렉터(`KREAM_SELECTORS["search_button"]`) → `SEARCH_BUTTON_SELECTORS` 폴백 리스트 순서 시도 (긴 CSS 경로 매칭 실패 시 fallback)
- SUPERSEDED (2026-09-18): `search_kream()`의 차단 후 홈 재이동 재시도 — 접근 제한 중 추가 요청을 막기 위해 자동 중단으로 교체했다.
  - 새 창 무한 생성 문제 해결
  - 원본 페이지가 항상 pool로 복귀되어 pool 관리 정합성 확보

---

## 2026-04-13 — kream 모드 diff 적용

### main.py
- `kream` 모드에서도 diff가 있으면 diff 기반 모델명 사용 (기존: 항상 전체 모델명 사용)
- `is_full_crawl_day or mode == "kream"` 조건에서 `mode == "kream"` 제거
- diff 없으면 기존과 동일하게 전체 모델명으로 폴백

---

## 2026-04-11 — Kream 두 번째 검색 실패 수정

### kream/crawler.py
- `_open_search_and_get_input()`: 검색 결과 페이지에서는 입력창이 이미 열려있어 버튼 클릭 시 닫혀버림  
  → 입력창 존재 여부 먼저 확인 후 없을 때만 버튼 클릭

---

## 2026-04-09 — Kream SPA 라우팅 전환 & 탐지 우회 강화

### kream/crawler.py
- Kream은 Vue SPA: `page.goto(search_url)` 시 HTML 39 bytes로 미렌더링  
  → `page.evaluate("window.location.href = url")`로 SPA 내부 라우팅 트리거
- SUPERSEDED (2026-08-05): 검색 결과 선택을 거래량 최다에서 첫 번째 상품(검색 결과 맨 왼쪽)으로 변경 — 유사 검색 오탐 때문에 상세 모델번호 완전 일치 검증으로 교체했다.
- SUPERSEDED (2026-09-18): 검색 간 8~15초 대기·차단 후 지수 백오프 — 검색 전 20~40초 및 정기 휴식·접근 제한 중단으로 교체했다.

### common/browser.py
- SUPERSEDED (2026-09-14): UA·Client Hints 생성 및 쿠키 JSON 영속화 — 기존 Chrome 프로필 재사용으로 교체하고 관련 코드를 제거했다.

### naver/parser.py
- `price` 셀렉터를 fallback 후보 리스트로 변경 (DOM 구조 변경 시 자동 전환)
