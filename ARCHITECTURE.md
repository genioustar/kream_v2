# resell-sniper 아키텍처

## 개요
네이버 쇼핑몰(브랜드스토어·스마트스토어), 아디다스 공홈, 무신사, SSF SHOP, 나이키 공홈, special URL에서 상품을 수집하고, Kream에서 동일 상품의 리셀 가격과 거래량을 조회하여 차익 거래 기회를 자동으로 탐색하는 파이프라인.

## 실행 방법

```bash
python chrome.py              # 선택: ego lite Task Space 연결 점검
python main.py                # 전체 파이프라인 (기본: full)
python main.py --mode crawl   # 전체 크롤링 (Kream 제외)
python main.py --mode kream   # Kream 검색만 (오늘자 *_products.json 사용)
python main.py --mode crawl --site adidas          # 지정 사이트만 다시 수집
python main.py --mode crawl --site nike musinsa    # 여러 사이트는 등록 표 순서
```
## 실행 흐름
```
main.py --mode full (기본)
  │
  ├── STEP 1: 전체 사이트 크롤링
  │     ├── naver/crawler.py   → output/YYYYMMDD/marketplace_products.json
  │     │     각 사이트별 순차 크롤링 (config.SEARCH_URLS)
  │     ├── adidas/crawler.py  → output/YYYYMMDD/adidas_products.json
  │     │     설정한 세일 목록 전체 수집, Kids 카테고리 제외
  │     ├── musinsa/crawler.py → output/YYYYMMDD/musinsa_products.json
  │     │     브랜드 PLP 또는 아울렛 랭킹 API 수집, 품절/모델코드 미추출 상품 제외
  │     ├── ssfshop/crawler.py → output/YYYYMMDD/ssfshop_products.json
  │     │     ADIDAS KOREA 브랜드관 전체(의류·잡화·신발), currentPage 순회
  │     ├── nike/crawler.py    → output/YYYYMMDD/nike_products.json
  │     │     세일 신발 무한스크롤 수집, Kids/주니어 키워드 제외
  │     └── special/crawler.py → output/YYYYMMDD/special_products.json
  │           SPECIAL_SALE_URL JS 휴리스틱 자동 탐지 (빈 문자열이면 비활성, 스킵)
  │     * `SITE_CRAWLERS` 순서. `--site`가 없으면 오늘자 파일이 이미 있으면 스킵
  │     * `--mode crawl --site`는 고른 키만, 오늘자 파일이 있어도 다시 수집해 덮어쓴다. 빈 결과면 기존 파일 유지(선택 사이트, 그리고 --site 재수집 시 네이버)
  │
  ├── STEP 2~3: Kream 검색 + 차익 비교 (청크 단위 처리)
  │     ├── 모델명 소스 결정
  │     │     ├── 전체 크롤 날짜(1·10·20·30일)
  │     │     │     오늘자 *_products.json 전체에서 고유 model_name 추출
  │     │     └── 그 외 날짜 (kream 모드 포함)
  │     │           diff 생성 후 모든 *_diff.json 의 added/modified 에서 model_name 추출
  │     ├── output/kream_cache 의 유효한 검색 부정 캐시를 사유별 유효기간으로 제외하고 사유별 개수를 한 줄로 남김
  │     │     (no_result·no_match·low_trade 7일, price_gap 3일. price_gap 은 판매처 최저가가 기록 때보다 내려가면 다시 검색.
  │     │      low_trade·price_gap 은 기록 때 기준값이 지금 config 와 다르거나 없으면 다시 검색)
  │     │     전부 빠지면 브라우저를 열지 않음
  │     ├── 200개 초과 시 200개씩 청크 분할 (추가 휴식 없음)
  │     └── 각 청크마다:
  │           1. kream/crawler.py 로 Kream 검색 후 상세 모델번호 완전 일치 검증
  │              (단일 탭 재사용, 검색별 상위 5개 후보, 상세 모델번호 캐시 적중 시 페이지 이동 없음)
  │           2. kream/size_flow.py 로 같은 브라우저 세션에서 사이즈 수집
  │              (모델번호 검증 통과 + 거래량 >= MIN_TRADE_COUNT 인 Kream 상품 페이지에서 사이즈별 즉시구매가·최근 30일 체결 수,
  │               Kream 즉시구매가만으로 차익 기준을 넘는 사이즈가 있는 구매처 상품만 열어 사이즈별 재고)
  │           3. kream/comparator.py 로 모델번호 재검증 + 차익 비교 (누적). 사이즈 검증됨이면 재고 있는 같은 사이즈만 사이즈 단위로 판정
  │           4. kream/cache.py 로 검증을 통과한 결과 중 차익 조건에서 탈락한 모델을 low_trade·price_gap 으로 기록
  │              (crawler 의 일치 시 삭제가 검색 중에 끝난 뒤라 같은 실행에서 지워지지 않음. 통과 모델은 기록하지 않고 기존 항목 삭제.
  │               거래량 0 이 청크 검증 결과의 80% 를 넘으면 거래량 문구 형식 변경으로 보고 그 청크의 low_trade 는 기록하지 않음)
  │           5. output/YYYYMMDD/arbitrage_results.json 즉시 저장
  │           6. output/kream_cache 저장. 일부 결과 뒤 중단이면 차익 저장과 같은 시점.
  │              결과가 없이 바로 중단이면 차익 파일 전에 캐시만 저장하고 다시 올린다. 저장 실패는 경고 후 계속
  │
  └── STEP 4: diff_output.py (전체 크롤 날짜에만 실행)
        오늘자 *_products.json 전체 diff → output/diff/YYYYMMDD_vs_YYYYMMDD/
        그 외 날짜는 STEP 2 직전에 이미 생성됨
```
## 디렉토리 구조
```
resell-sniper/
├── AGENTS.md             # 에이전트 작업 규칙
├── ARCHITECTURE.md       # 현재 코드 기준 아키텍처 문서
├── CLAUDE.md             # Claude/Codex 작업 지침
├── README.md             # 사용자용 실행 안내
├── history.md            # 주요 변경 결정 기록
├── .github/workflows/tests.yml # CI: main push·PR 에서 전체 unittest 실행(로컬과 같은 명령)
├── main.py               # 파이프라인 진입점 (--mode crawl|full|kream, crawl 전용 --site)
├── chrome.py             # ego lite Task Space 에서 webdriver 표시 점검
├── ego/
│   └── space_host.mjs    # Task Space 명령 루프
├── config.py             # 사이트 URL, 필터 상수, 전환 대기 설정
├── diff_output.py        # 날짜별 JSON 변경분 비교 도구
│
├── common/               # 공유 모듈
│   ├── atomic_io.py      # write_json_atomic() — 같은 디렉터리 임시 파일로 JSON을 원자적으로 저장
│   ├── browser.py        # create_browser() — ego lite Task Space 하나·작업 페이지 1개
│   ├── ego_session.py    # EgoClient, EgoPage — ego-browser 로컬 포트 명령
│   ├── pacing.py        # pause(), check_response(), CrawlBlockedError
│   ├── logger.py         # setup_logging() — 루트 핸들러를 한 번만 붙인다
│   ├── marketplace_stock.py # 구매처(네이버·무신사·SSF) 사이즈별 재고 읽기, 호스트 기준 디스패치
│   ├── model_names.py    # 사이트 전략별 모델명 추출·오탐 필터
│   ├── models.py         # MarketplaceProduct, KreamProduct, ArbitrageResult, SizeArbitrage, 사이즈 수집 데이터, ItemDiff, FieldChange
│   └── sizes.py          # normalize_size() — Kream·구매처 사이즈 표기 정규화
│
├── adidas/               # 아디다스 공홈 크롤러
│   ├── __init__.py
│   └── crawler.py        # crawl_adidas() — 세일 목록, HTTP 진단·MarketplaceProduct 포맷 저장
│
├── musinsa/              # 무신사 브랜드 PLP·아울렛 랭킹·캠페인(Kream 브랜드 할인) API 크롤러
│   ├── __init__.py
│   └── crawler.py        # crawl_musinsa() — 무신사 상품, MarketplaceProduct 포맷 저장
│
├── ssfshop/              # SSF SHOP 브랜드관 목록 크롤러
│   ├── __init__.py
│   └── crawler.py        # crawl_ssfshop() — ADIDAS KOREA 전체 상품, MarketplaceProduct 포맷 저장
│
├── nike/                 # 나이키 공홈 크롤러
│   ├── __init__.py
│   └── crawler.py        # crawl_nike() — 세일 신발 무한스크롤, MarketplaceProduct 포맷 저장
│
├── special/              # 범용 적응형 크롤러
│   ├── __init__.py
│   └── crawler.py        # crawl_special() — SPECIAL_SALE_URL JS 휴리스틱 자동 탐지
│
├── naver/                # 네이버 크롤러
│   ├── __init__.py
│   ├── crawler.py        # crawl_marketplace() — 사이트별 순차 크롤링
│   ├── diagnostics.py    # 비로그인 접근 상태·요청 진단과 제한 시 중단
│   ├── public_search.py  # 공개 스토어 UI 검색·조건과 완전성 검증
│   ├── checkpoint.py     # 같은 날 완료된 스토어 결과 재사용
│   └── parser.py         # 네이버 HTML 파싱
│
├── kream/                # Kream 크롤러 + 가격 비교
│   ├── __init__.py
│   ├── crawler.py        # init_kream_page(), search_kream()
│   ├── cache.py          # 상세 모델번호·검색 부정 캐시 로드·조회·기록·저장, 부정 사유 판정
│   ├── parser.py         # Kream 셀렉터, 가격·거래량·상세 모델번호 파싱/비교
│   ├── comparator.py     # find_arbitrage(), judge_sizes()
│   ├── sizes.py          # Kream 상품 페이지 사이즈별 즉시구매가·최근 30일 체결 수 읽기
│   ├── size_flow.py      # collect_size_data() — 청크의 사이즈 시세·구매처 재고 수집 흐름
│   └── history_marker.py # 직전 날짜 결과와 비교해 저장 이력·가격 변동 표시
│
├── output/               # 크롤링 결과 저장소
│   ├── YYYYMMDD/
│   │   ├── marketplace_products.json
│   │   ├── adidas_products.json
│   │   ├── musinsa_products.json
│   │   ├── ssfshop_products.json
│   │   ├── nike_products.json
│   │   ├── special_products.json
│   │   ├── arbitrage_results.json
│   │   ├── diagnostics/  # naver_<run_id>_<site>.json
│   │   ├── checkpoints/naver/ # 설정 해시별 완료 결과
│   │   └── validation/   # 독립 DOM/JSON 검증 산출물
│   ├── kream_cache/      # 날짜와 무관한 Kream 캐시. 비우려면 이 디렉터리를 삭제한다
│   │   ├── detail_model_numbers.json
│   │   └── search_negative.json
│   ├── diff/
│   │   └── YYYYMMDD_vs_YYYYMMDD/
│   │       ├── marketplace_products_diff.json
│   │       └── adidas_products_diff.json
│   └── session/
│       ├── kream_cookies.json
│       └── naver_cookies.json
│
├── logs/                 # setup_logging() 이 만드는 로그 파일
├── plans/                # 작업 계획 산출물
├── tests/
│   ├── test_atomic_io.py         # JSON 원자적 쓰기: 내용·새 파일 권한·기존 권한 유지, 실패 시 기존 파일·임시 파일 정리, 부모 디렉터리 미생성
│   ├── test_adidas_http.py       # HTTP 상태·재시도·진단의 write_json_atomic 저장·페이지 진행 회귀 테스트
│   ├── test_musinsa_collection.py # 수집 도중 실패 시 예외 전파·403/429 차단 변환·다음 주소 누락·반복 예외·브랜드 페이지 상한·페이지 사이 요청 간격, 캠페인 Kream 브랜드 할인 모드(정렬 요청·할인율 경계·중단·브랜드 순서·브랜드 사이 간격·차단 전파) 회귀 테스트
│   ├── test_sequential_crawling.py # 순차 처리·휴식·접근 제한 중단 회귀 테스트
│   ├── test_browser.py           # 독립 Chrome 실행·단일 탭·실패 정리 테스트
│   ├── test_naver_diagnostics.py # 보호·로그인·HTTP 제한·개인정보 제외·진단 저장 실패 회귀 테스트
│   ├── test_naver_checkpoint.py  # 날짜/설정별 캐시·실패 후 재개·기존 파일 권한 회귀 테스트
│   ├── test_naver_collection.py  # 파싱 실패·최종 보호 감지 시 완료 저장 방지, 상품 URL origin 회귀(카드별·일괄 경로)
│   ├── test_naver_parser.py      # page_origin·clean_url(base 필수) 회귀 테스트
│   ├── test_naver_public_search.py # 공개 검색 UI·검색 조건 검증 회귀 테스트
│   ├── test_kream_model_match.py # Kream 상세 모델번호 DOM None·goto 예외 후 계속 읽기·차단·검증·비교 회귀 테스트
│   ├── test_kream_cache.py       # Kream 상세 모델번호·검색 부정 캐시 로드·사유별 TTL·기록 조건·low_trade/price_gap 판정·가격 하락 재검색·기준값 변경 재검색·거래량 0 청크 가드·검색 목록 제외
│   ├── test_kream_search_flow.py # Kream 검색 입력 즉시 판정·버튼 셀렉터·렌더링 조건 대기
│   ├── test_kream_sizes.py       # Kream 구매하기 시트·체결 행 파싱(30일 경계 포함), 가짜 페이지로 스크롤 종료·로그아웃·차단·읽기 실패
│   ├── test_size_normalize.py    # 사이즈 표기 정규화(W255·250 (품절)·ONE SIZE·문자 사이즈·해석 불가)
│   ├── test_marketplace_stock.py # 구매처 재고 파싱(네이버·무신사 목록 텍스트, SSF 속성 픽스처)과 호스트 디스패치·차단 비삼킴
│   ├── test_size_arbitrage.py    # 사이즈 단위 판정·비검증 사유별 기존 동작·부정 캐시 최댓값 판정·수집 흐름·main 저장
│   ├── test_history_marker.py    # 직전 결과 비교 표시(new/same/changed) 회귀 테스트
│   ├── test_main_site_registry.py # STEP 1 등록 표·--site 파싱·재수집·네이버 빈 결과 유지·full은 재수집 안 함·종료 코드·__main__ 제거
│   ├── test_model_names.py       # 모델명 규칙·크롤러 변환 회귀 테스트
│   ├── test_ssfshop_collection.py # SSF SHOP 목록 파싱·페이지 순회·실패 시 중단 회귀 테스트
│   ├── test_session_tmpdir.py    # .claude/hooks/session-tmpdir.py: SessionStart TMPDIR export·루트 보장
│   ├── test_tmp_write_guard.py   # .claude/hooks/block-tmp-writes.py: scratchpad 밖 임시 경로 쓰기 차단 회귀 테스트
│   ├── test_rule_atomic_write.py # 저장소 규칙: JSON 파일은 common/atomic_io.write_json_atomic 으로만 쓴다
│   ├── test_rule_crawler_except.py # 저장소 규칙: 크롤러 except 에서 raise 없이 break 금지, CrawlBlockedError 삼킴 금지
│   ├── test_rule_docs_sync.py    # 저장소 규칙: 이 tests 트리와 SITE_DISCOUNT_RATES 표가 실제 파일·config.py 와 일치
│   ├── test_logger.py            # setup_logging 포맷·멱등·DEBUG 파일/서드파티 INFO 필터·임시 로그 디렉터리·subprocess import 시 핸들러 0·mkdir 0회
│   ├── test_rule_logging.py      # 저장소 규칙: f-string 로그 금지, setup_logging() 이 __main__ 첫 문장, PROJECT_LOGGERS 정합성, dictConfig·fileConfig 금지
│   └── fixtures/
│       ├── block_tmp_writes_head.py  # 577f2f9 훅 고정 복사. 수정 금지. HEAD 판정 오라클
│       └── ssf_good_options.html     # SSF 상품 HTML 옵션 영역 발췌(일반·floatLi 중복, 스크립트 템플릿, 합성 품절 값)

├── requirements.txt
└── venv/
```

## 주요 모듈 설명

### main.py
- `--mode crawl` — STEP 1만 실행 (모든 사이트 크롤링 후 저장). `--site`가 없으면 오늘자 파일이 있는 사이트는 건너뛴다.
- `--site KEY [KEY ...]` — crawl 전용. choices는 `SITE_CRAWLERS`의 key다. 고른 키만 등록 표 순서로 한 번씩 실행하고, 오늘자 파일이 있어도 다시 수집해 원자적으로 덮어쓴다. 중복 키는 한 번이다. 빈 결과면 기존 파일 유지(선택 사이트, 그리고 --site 재수집 시 네이버). full·kream과 함께 주면 `parser.error`로 종료 코드 2다.
- 청크마다 `iter_kream_results` 다음 같은 `create_browser()` 안에서 `kream.size_flow.collect_size_data`로 `SizeData`를 채우고, `find_arbitrage(..., size_data)`와 `record_unprofitable_models(..., size_data.kream_sizes)`에 넘긴다. `sizes`는 `asdict`로 JSON 직렬화한다.
- `--mode full` — STEP 1~4 전체 실행 (기본값)
- `--mode kream` — STEP 2~3만 실행 (오늘자 `*_products.json` 로드 후 Kream 검색)
- `main(mode, site_keys=None)` — `force = mode == "crawl" and site_keys is not None`. 그 다음 `selected = _select_sites(site_keys if force else None)`으로 항상 고른다. crawl이 아니면 `site_keys`를 넘겨도 `None`으로 표 전체를 실행하고 재수집하지 않는다.
- `_build_parser()` — `--mode`와 `--site`를 담은 ArgumentParser. `--site`의 choices는 `SITE_CRAWLERS`의 key다.
- `parse_args(argv=None)` — `argv`가 없으면 `sys.argv`를 파싱한다. `--site`가 crawl이 아닌 모드와 함께 있으면 `parser.error`로 종료 코드 2다.
- `__main__`은 `setup_logging()`을 한 번 호출한 뒤 `parse_args()`로 인자를 파싱한다. 로거 이름은 `"main"`이다.
- `SiteCrawler` — frozen dataclass. `key`(파일명·`SITE_DISCOUNT_RATES` 키), `label`(로그 표시명), `crawl`(비동기 크롤러), `required`(필수 여부).
- `SITE_CRAWLERS` — STEP 1 등록 표. 순서: marketplace(네이버, 필수), adidas, musinsa, ssfshop, nike, special. 키 집합은 `SITE_DISCOUNT_RATES`와 같다.
- `_select_sites(site_keys)` — `None`이면 등록 표 전체. 키 목록이면 중복을 빼고 표 순서로 반환한다. `main`은 force일 때만 키 목록을 넘긴다.
- `_crawl_site(site, output_dir, *, force=False)` — `force`가 거짓이고 오늘자 `{key}_products.json`이 있으면 크롤러를 호출하지 않는다. `force`가 참이면 파일이 있어도 수집한다. 그 다음 `required`에 따라 아래 함수를 호출한다. `force`는 넘기지 않는다.
- `_crawl_required_site(site, output)` — 시작 로그 후 수집한다. 결과가 비어 있고 오늘자 파일이 있으면(= `--site` 재수집) 덮어쓰지 않고 `기존 파일 유지` 경고를 남긴다. 파일이 없으면 빈 리스트도 저장한다. `force`가 아니면 오늘자 파일이 있을 때 `_crawl_site`가 먼저 스킵하므로 이 조건은 재수집에서만 만난다. `RuntimeError`는 오류 로그 후 `sys.exit(1)`. `CrawlBlockedError`는 `RuntimeError`의 서브클래스라 이 경로로 종료한다. 그 외 예외는 `{key}_products.json 저장 실패` 로그 후 다시 던진다.
- `_crawl_optional_site(site, output)` — 시작 로그 후 수집한다. 빈 결과면 저장하지 않고 `(다음 실행 시 재시도)` 경고를 남긴다. `CrawlBlockedError`는 그대로 다시 던지고, 그 외 예외는 경고 후 다음 사이트로 넘어간다.
- 시작 로그는 `"%s 크롤링 시작"`이다. 스킵·저장·실패 문구의 표시명은 `label`이다.
- `_load_all_products(output_dir)` — 오늘자 디렉토리의 모든 `*_products.json` 자동 감지·합산 로드
- `_load_products_json(path)` — 단일 `*_products.json` → `MarketplaceProduct` 리스트 복원
- `_apply_sale_price(products, source_key)` — STEP 1 각 크롤러 결과에 `config.SITE_DISCOUNT_RATES[source_key]` 할인율을 적용해 `sale_price` 부여. 0%면 sale_price=None 유지
- `_extract_models_from_diff(diff_path)` — diff 파일의 added/modified 항목에서 model_name 추출
- `_describe_excluded(excluded_by_reason)` — `exclude_fresh_negative`가 센 사유별 제외 개수를 `사유 N개(유효기간일)` 목록 한 줄로 만든다. `부정 캐시로 N개 제외 — no_result 0개(7일), no_match 0개(7일), low_trade 0개(7일), price_gap 0개(3일)` 로그에 쓴다.
- Kream 단계 시작: `lowest_prices_by_model(all_products)`로 모델별 판매처 최저가를 한 번 만들어 제외 판정과 청크별 기록에 같이 쓴다. 청크마다 `find_arbitrage` 바로 뒤, `_save_kream_cache` 앞에서 `record_unprofitable_models`를 호출한다.
- `KREAM_CHUNK_SIZE = 200` — 청크 분할 기준 (모델 수가 이를 초과하면 분할)
- STEP 2~3 모델명 소스: 전체 크롤 날짜(1·10·20·30일)는 `*_products.json` 전체, 그 외 날짜는 `*_diff.json` 전체
- 검색할 모델이 없으면 브라우저를 열지 않는다. diff에 변경이 없으면 전체 모델 검색으로 폴백하지 않는다.
- Kream 중단 시 완료된 모델의 차익 결과를 저장한 뒤 예외로 종료한다. 완료 모델이 하나도 없으면 기존 결과 파일을 덮어쓰지 않는다.
- 청크 처리: 모델 수 > 200이면 200개씩 분할, 각 청크 완료 후 `arbitrage_results.json` 저장, 추가 휴식 없이 다음 청크 진행
- `_save_json`과 차익 결과 저장은 `write_json_atomic`을 쓴다. 쓰기가 실패하면 기존 파일은 유지된다.
- 청크 루프 전 `load_previous_price_map(output_dir)`를 1회 호출해 직전 결과를 로드하고, 저장 시 각 항목에 `mark_result()`로 표시를 붙인다.

### common/atomic_io.py
- `write_json_atomic(path, payload)` — `payload`를 `ensure_ascii=False`, `indent=2`, UTF-8 JSON으로 `path`에 쓴다. 임시 파일은 `path`와 같은 디렉터리(`TEMP_SUFFIX = ".tmp"`)에 만들고 성공 시 `replace`한다. 임시 파일은 0600으로 만들어지므로 replace 전에 권한을 맞춘다. 새 파일은 `DEFAULT_FILE_MODE`(0o666)에서 현재 umask를 뺀 값이고, 이미 있는 파일은 `stat.S_IMODE`로 기존 권한을 유지한다. 실패하면 임시 파일을 지우고 예외를 다시 던지며 기존 파일은 그대로 둔다. 부모 디렉터리는 만들지 않는다.
- 호출: `main._save_json`, `main`의 차익 결과 저장, `diff_output.diff_date_pair`의 diff JSON 저장, `naver.checkpoint.save_checkpoint`, `naver.diagnostics.NaverDiagnostics._save`, `adidas.crawler._ResponseDiagnostics.save`.

### common/browser.py
- `create_browser()` — 사용자의 ego lite 안에서 Task Space `resell-sniper` 를 연다. 별도 프로필과 디버깅 포트로 브라우저를 띄우지 않는다.
- `_CrawlerTabs.new_page()` — 그 Space 의 작업 페이지 1개만 연다. 기존 작업 페이지를 닫으면 다음 페이지를 연다.
- 연결이 끝나면 그 Task Space 만 닫는다. ego lite 앱과 사용자의 다른 Space 는 닫지 않는다.
- Space 는 기본 프로필을 쓴다. 쿠키는 그 프로필을 따르는 ego lite 로그인과 같다. 사용자의 다른 탭은 이 Space 로 옮기지 않는다.

### common/ego_session.py
- `EgoClient` — `ego-browser nodejs` 로 `ego/space_host.mjs` 를 실행한다. Python 이 연 로컬 포트로 명령과 응답을 주고받는다.
- `EgoPage` — 크롤러가 쓰던 페이지 호출을 Task Space 페이지로 전달한다. 키보드 입력, 보이는 요소 확인, `p:has-text()` 텍스트 읽기를 포함한다. 응답 이벤트는 Network 기록을 그대로 넘긴다. Nike 상품 목록 응답만 본문을 가져온다.

### common/pacing.py
- `pause(min_seconds, max_seconds, reason)` — 범위를 검사하고 지정된 구간의 대기 시간을 로그로 남긴 후 쉰다.
- `check_response(response)` — Kream 홈·상세 응답의 HTTP 403/429를 `CrawlBlockedError`로 전달한다. 네이버는 전용 진단 모듈로 처리한다.
- `CrawlBlockedError` — 후속 요청과 자동 재시도를 중단할 접근 제한 예외.

### common/logger.py
- `LOG_FORMAT` — `[%(asctime)s] %(levelname)-8s %(name)s (%(filename)s:%(lineno)d) - %(message)s`. datefmt는 지정하지 않는다. 콘솔·파일 핸들러가 같은 Formatter를 쓴다.
- `PROJECT_LOGGERS` — DEBUG로 둘 로거 이름. `main`, `chrome`, `diff_output`, `common`, `naver`, `kream`, `adidas`, `musinsa`, `nike`, `special`, `ssfshop`.
- `setup_logging(log_dir=None)` — 루트 로거 레벨을 WARNING으로 두고 `PROJECT_LOGGERS`를 DEBUG로 둔다. 루트에 콘솔 핸들러(INFO)와 파일 핸들러(DEBUG, `logs/crawler_YYYYMMDD.log`, UTF-8)를 한 번만 붙인다. 이미 붙였으면 핸들러를 늘리지 않는다. `log_dir`이 없으면 저장소 `logs/`를 만들고, 있으면 그 디렉터리에 쓴다. `logs/`는 여기서만 만든다.
- 호출: `main.py`, `chrome.py`, `diff_output.py`의 `__main__`에서 1회. 다른 모듈은 `logging.getLogger(__name__)`만 쓰고, 위 세 파일은 로거 이름을 `"main"`, `"chrome"`, `"diff_output"`으로 고정한다.

### chrome.py
- `check_connection()` — Task Space 에서 `about:blank` 를 열고 `navigator.webdriver === true` 가 아닌지 확인한 뒤 그 Space 를 닫는다.
- `__main__`은 `setup_logging()`을 한 번 호출한 뒤 `main()`을 실행한다. 로거 이름은 `"chrome"`이다.

### nike/crawler.py
- `crawl_nike()` — 나이키 세일 신발 페이지 크롤링. **독립 Chrome 창 실행** (`create_browser()`). URL 출처: `config.NIKE_SALE_URL` 직접 읽기. 빈 문자열이면 비활성, 즉시 [] 반환. redirect 감지 키워드는 URL path 마지막 segment에서 자동 추출.
- `_collect_via_api(page, target_count=100)` — 스크롤로 Nike JS가 `product_wall` API 호출을 유도하고 `page.on("response", ...)` 로 JSON 응답을 인터셉트해 수집. scrollY 변화 없음 NO_CHANGE_LIMIT(6)회 연속이면 종료
- `_parse_api_product(item, crawled_at)` — API 응답 항목을 `MarketplaceProduct` 로 변환. 필드: `copy.title`, `copy.subTitle`, `prices.currentPrice`, `pdpUrl.url`, `productCode`
- `_extract_model_name(card_text, href)` — `_parse_api_product` 내 폴백. 스타일코드(CN8490-002) 우선, href 세그먼트 2순위, 첫 줄 3순위
- `_should_exclude(card_text, subtitle)` — EXCLUDE_KEYWORDS("kids", "어린이", "유아", "주니어") 포함 여부 검사
- 저장 포맷: `MarketplaceProduct` (site_name="nike") → `output/YYYYMMDD/nike_products.json`

### special/crawler.py
- `crawl_special()` — `config.SPECIAL_SALE_URL` 을 직접 읽어 JS 휴리스틱으로 크롤링. **독립 Chrome 창 실행** (`create_browser()`). 빈 문자열이면 비활성, 즉시 [] 반환. Chrome 실행 실패 시 오류를 전달한다.
- `SPECIAL_MODEL_STRATEGY`가 지원 목록에 없으면 브라우저 연결 전에 `ValueError`로 설정 오류를 알린다.
- `_JS_EXTRACT` — 3단계 휴리스틱으로 상품 카드 자동 탐지하는 JS 문자열
  - 전략 1: `<li>` 요소 중 img + a[href] + 가격패턴 모두 포함한 것
  - 전략 2: `<a[href]>` 요소 자체에 img + 가격패턴 포함한 것
  - 전략 3: 가격 텍스트 leaf 요소에서 위로 올라가며 형제 2개 이상인 조상 탐색
- `_to_marketplace_products(card, crawled_at, model_strategy)` — `SPECIAL_MODEL_STRATEGY`로 상품명 모델 후보를 모두 변환. 상품명에서 못 찾은 경우 영문이 포함된 URL code만 단일 후보로 폴백.
- 스크롤: `SCROLL_STEP_PX=800`, `SCROLL_STEP_DELAY_MS=1500`, scrollY 변화 없음 `NO_CHANGE_LIMIT(5)`회 연속 시 종료. `(URL, model_name)` 키로 중복 제거.
- 저장 포맷: `MarketplaceProduct` (site_name="special") → `output/YYYYMMDD/special_products.json`

### musinsa/crawler.py
- `crawl_musinsa()` — `config.MUSINSA_SALE_URL` 형식에 따라 캠페인(Kream 브랜드 할인), main 랭킹, 브랜드 PLP 크롤러로 이 순서로 분기. URL 미설정/빈 값이면 즉시 [] 반환. 어느 형식도 아니면 경고 후 [].
- `_extract_brand_slug(page_url)` — `/brand/{brand}/...` URL에서 브랜드 slug 추출.
- `_is_campaign_url(page_url)` — 경로가 `/campaign/`으로 시작하는 URL 판별.
- `_is_ranking_url(page_url)` — `/main/.../ranking` URL 판별.
- `_build_discount_sorted_brand_url(brand)` — `https://www.musinsa.com/brand/{brand}/products?sortCode=DISCOUNT_RATE`. 첫 API URL은 `_build_first_api_url`이 이 query를 보존해 만든다.
- `_build_referer(page_url, brand)` — 캠페인 URL을 API Referer용 `/brand/{brand}/products?...` 형태로 정규화.
- `_build_first_api_url(page_url, brand, page_size)` — 사용자 URL의 query(`gf`, `sortCode` 등)를 보존하고 `brand`, `page=1`, `size=100`, `caller=FLAGSHIP`을 붙여 첫 API URL 생성.
- `_build_ranking_api_url(page_url)` — 랭킹 페이지 query를 `client.musinsa.com/api/home/web/v5/pans/ranking` URL로 변환.
- `_fetch_json(url, referer)` / `_fetch_json_async(url, referer)` — stdlib urllib 요청을 `asyncio.to_thread`로 실행. `HTTPError`는 `common.pacing.check_response`를 거쳐 403/429는 `CrawlBlockedError`로 바뀌고, 다른 HTTP 오류는 원래 예외 그대로 전파.
- `_resolve_price(item)` — DOM 카드 가격과 일치하는 `finalPrice` 우선, 없으면 `couponPrice`, `price` 순으로 폴백.
- `_resolve_sale_rate(item)` — PLP 항목의 `saleRate`(%). 없거나 int가 아니면 0.
- `_build_marketplace_products(...)` — 두 API의 공통 필드를 `slash_first` 모델 전략으로 변환하며 품절·모델코드 미추출 상품 제외.
- `_to_marketplace_products(item, crawled_at)` / `_to_ranking_marketplace_products(item, crawled_at)` — 브랜드 PLP/랭킹 API 항목을 공통 변환기로 전달.
- `_extract_ranking_items(data)` — 랭킹 API `MULTICOLUMN` 모듈의 `PRODUCT_COLUMN` 항목 평탄화.
- `_crawl_brand_products(sale_url, crawled_at, min_discount_rate=None)` — 브랜드 PLP `pagination.nextPageUrl`의 `hmacId`를 따라 페이지를 수집한다. 안전 상한은 `MAX_BRAND_PAGES = 100`. `min_discount_rate`가 있으면 목록이 할인율 내림차순이라는 전제로, 품절·모델코드 미추출 항목을 포함해 `saleRate`가 그 값 미만인 항목이 나오는 순간 그 항목과 이후를 버리고 다음 페이지를 요청하지 않는다. 완료 로그에 brand와 멈춘 할인율을 남긴다.
- `_crawl_kream_brand_discount_products(crawled_at)` — `config.MUSINSA_KREAM_BRANDS` 순서대로 `_crawl_brand_products(_build_discount_sorted_brand_url(brand), ..., min_discount_rate=config.MUSINSA_MIN_DISCOUNT_RATE)`를 호출해(URL에 `sortCode=DISCOUNT_RATE`와 `category=config.MUSINSA_KREAM_CATEGORY`가 붙는다) 결과를 이어 붙인다. 브랜드 사이에만 `REQUEST_DELAY_SEC` 대기. 브랜드 목록이 비면 경고 후 []. 캠페인 URL의 query는 API에 넘기지 않는다.
- `_crawl_ranking_products(sale_url, crawled_at)` — 랭킹 API `link.next`를 따라 최대 20페이지 수집.
- 수집 도중 요청이 실패하면 예외가 그대로 전파되며 부분 결과를 반환하지 않는다(403/429는 `CrawlBlockedError`로 파이프라인 중단, 그 외는 main이 경고 후 파일을 저장하지 않음). 랭킹의 API 항목 없음은 정상 종료로 그때까지 수집한 결과를 반환한다.
- 브랜드 페이지네이션: 1페이지 응답의 `pagination.nextPageUrl`을 그대로 따라간다. 2페이지 이후 API는 `hmacId`가 필요하므로 page 번호를 직접 조립하지 않는다.
- `pagination.hasNext`가 참인데 `nextPageUrl`이 비어 있으면(None, 빈 문자열) `RuntimeError`를 던지고 부분 결과를 반환하지 않는다. `hasNext`가 거짓이면 정상 종료한다.
- 다음 주소가 반복되거나 `MAX_BRAND_PAGES`에 닿고도 `hasNext`면 예외, 부분 결과 미반환. 첫 요청 주소도 방문 집합에 들어간다. `hasNext`가 거짓이면 상한 페이지를 포함해 정상 종료한다.
- 캠페인 모드(`/campaign/...`): 캠페인 페이지에는 전체 상품 목록이 없어 URL을 긁지 않고 `MUSINSA_KREAM_BRANDS`의 브랜드 PLP를 `sortCode=DISCOUNT_RATE`·`category=103`(신발만)으로 받는다. 할인율 `MUSINSA_MIN_DISCOUNT_RATE`(%) 이상은 포함, 미만이 나오면 그 브랜드를 멈추고 다음 브랜드로 간다. 브랜드 안 안전장치(다음 주소 누락·반복, `MAX_BRAND_PAGES`)와 403/429 전파, 부분 결과 미반환은 브랜드 URL 모드와 같다. 어느 브랜드든 요청이 실패하면 예외가 전파되고 이미 받은 브랜드의 결과도 반환하지 않는다.
  - 첫 페이지 첫 항목에서 바로 중단돼 0개가 되면 브랜드·첫 항목 saleRate 와 함께 WARNING 을 남긴다(정렬 미적용 또는 할인 상품 없음 의심).
  - 알려진 한계 1: 중단 판정은 `saleRate`(정가 대비 할인율) 기준이라, 쿠폰으로만 30% 이상 할인되는 상품은 빠질 수 있다.
  - 알려진 한계 2: `MUSINSA_KREAM_BRANDS`에 같은 slug 를 두 번 넣으면 중복 수집된다.
- 저장 포맷: `MarketplaceProduct` (site_name="musinsa") → `output/YYYYMMDD/musinsa_products.json`

### ssfshop/crawler.py
- `crawl_ssfshop()` — `config.SSFSHOP_SALE_URL`을 직접 읽어 ADIDAS KOREA 브랜드관 목록을 수집한다. URL이 비어 있으면 즉시 `[]`. 경로의 첫 세그먼트가 브랜드관 slug다.
- 순회: 쿼리의 `currentPage`는 무시하고 1페이지부터 덮어쓴다. 한 페이지의 상품 영역은 `<section id="goods_container">` 안의 `li.god-item`만이다. 컨테이너가 있고 카드가 0개면 종료한다. 컨테이너가 없으면 예외다. 페이지 요청 사이에만 `pause(2.5, 4.5, "SSF SHOP 다음 목록 페이지 요청 전 대기")`를 호출하고, 빈 페이지 뒤에는 쉬지 않는다. 안전 상한은 `MAX_PAGES = 150`. 정상 종료 후 수집 수가 `MIN_PRODUCTS`(1,000) 미만이면 `RuntimeError`이고 일부 결과를 반환하지 않는다.
- 실패: `HTTPError`는 `check_response`로 넘긴다. 403/429는 `CrawlBlockedError`, 그 외 HTTP 오류·타임아웃은 그대로 전파한다. 중간 페이지 실패, 컨테이너가 없는 페이지, 상한까지 카드가 남아 있으면 일부 결과를 반환하지 않고 예외를 올린다. `SSFSHOP_SALE_URL`이 비어 있으면 하한 검사 전에 `[]`. 첫 페이지가 카드 0개로 끝나면 하한 미달로 예외다.
- 가격: 카드 가격 칸의 `판매가` 숫자만 저장한다. 원가·할인율은 쓰지 않는다. 판매가에는 추가할인이 이미 반영되어 있고 `SITE_DISCOUNT_RATES["ssfshop"] = 0`이라 `sale_price`는 산출하지 않는다.
- 카드 변환: 상품명은 공백을 정리한 `<span class="name">`이다. 모델코드는 `suffix_single`로 뽑는다. 모델코드가 여러 개 나오면 이름 끝의 마지막 하나만 쓴다. 상세 URL은 `https://www.ssfshop.com/{slug}/{godNo}/good`(`view-godno`, 추적 쿼리 없음). `(url, model_name)`으로 중복을 제거한다. 이름·판매가·모델코드·godNo가 없으면 debug 로그 후 건너뛴다.
- 호출 경로: `_brand_slug`, `_page_url`, `_detail_url`, `_fetch_html`/`_fetch_html_async`, `_GoodsListParser`, `_open_container`, `_note_section_end`, `_location`, `_raise_if_unclosed`, `_parse_cards`, `_normalize_text`, `_products_from_card`, `_sale_price`.
- 목록 파서는 `#goods_container`가 `section`으로 한 번 열리는 것만 컨테이너로 본다. 컨테이너 안에서만 태그 이름 스택으로 짝을 검사한다. 끝 태그가 스택 맨 위와 다르면 `RuntimeError`다. `HTML_VOID_ELEMENTS`의 void 요소는 스택에 넣지 않는다. 컨테이너 안 `<section>` 시작은 예외다. 컨테이너가 없거나 두 번 열리면 예외다. 문서의 section 깊이가 0 아래로 내려가면 짝 없는 `</section>`으로 예외다. 파싱이 끝났는데 컨테이너가 열린 채여도 예외다. 예외 메시지는 오류 위치(목록 영역 앞·뒤, 영역 안 카드 밖, 카드 godNo)를 담는다. 목록 영역이 없다는 메시지는 위치를 붙이지 않는다. 한 카드에서 이름 span 또는 가격 span 캡처가 두 번 열리면 예외다. 컨테이너가 있고 카드가 0개일 때만 정상 종료하며, 그때 로그는 `목록 영역에 카드 0개`다. 컨테이너 밖의 section 시작·끝만 깊이로 세고, 그 외 컨테이너 밖 태그는 검사하지 않는다.
- 저장 포맷: `MarketplaceProduct` (site_name="ssfshop") → `output/YYYYMMDD/ssfshop_products.json`

### adidas/crawler.py
- `crawl_adidas()` — `config.ADIDAS_SALE_URL` 을 직접 읽어 세일 목록을 독립 Chrome에서 수집한다. 빈 문자열이면 비활성(`[]`), 접근·렌더링·페이지 진행 실패는 예외로 구분하며 부분 수집 결과를 반환하지 않는다. Kids와 중복 모델코드를 제외한다.
- `_navigate(page, sale_url, diagnostics)` — 문서 응답 상태를 확인한다. 문서 429만 최대 2회 재시도하며 `_retry_delay(retry_after, attempt)`로 Retry-After 초/HTTP-date 또는 5·10초 대기를 적용한다. 서버 지정 대기가 `MAX_RETRY_WAIT_SEC=60`을 초과하면 일찍 재시도하지 않고 중단한다. `MAX_RATE_LIMIT_RETRIES=2`.
- `_raise_http_error(status, url, retry_after)` — 상태별 안내를 포함한 예외. 403과 재시도 불가/소진 429는 `CrawlBlockedError`로 파이프라인에도 전파한다.
- `_ResponseDiagnostics` — `on_response()`로 문서 상태와 document/XHR/fetch HTTP 오류를 기록한다. `check()`는 메인 문서 및 adidas.co.kr 하위 호스트의 `/api/` 상품·PLP·검색 경로 실패를 전달한다. 실측한 개별 상품 보조 경로 `/plp-app/api/product/{code}`와 장바구니·분석 요청은 진단 전용이며 목록 DOM으로 수집한다. `save(error)`는 진단 디렉터리를 만든 뒤 `write_json_atomic`으로 `output/YYYYMMDD/diagnostics/adidas_HHMMSS_ffffff.json`을 저장하고 화면 PNG를 남긴다. 저장 예외는 경고만 남긴다. URL·상태·Retry-After·본문 일부만 저장하며 쿠키/인증 헤더는 저장하지 않는다. 닫힌 페이지에서도 가능한 JSON 진단을 유지한다.
- `_find_card_selector(page, diagnostics)` — `CARD_SELECTORS`를 공통 15초 한도에서 탐지한다. HTTP 오류를 중간 확인하며 카드가 없으면 수집 실패를 보고한다.
- `_extract_products(page, card_selector, seen_codes)` — DOM 카드의 상품명·코드·세일가·Kids 여부를 추출한다. 상품명은 링크 경로를 디코딩하고 하이픈을 공백으로 바꾼다.
- 다음 버튼이 없거나 비활성화면 종료한다. 필터 전 상품 링크 목록으로 동일 페이지 반복과 빈 페이지를 감지한다. 설정 URL과 다른 경로로 리다이렉트되면 실패로 처리한다.
- 저장 포맷: `MarketplaceProduct` → `output/YYYYMMDD/adidas_products.json`. 공통 브라우저·개인 로그인·프로필 운용은 변경하지 않는다.

### common/model_names.py
- `MODEL_STRATEGIES` — `auto`, `bracket_first`, `slash_first`, `suffix_single`, `suffix_grouped` 허용 전략.
- `extract_model_names(product_name, strategy)` — 괄호·슬래시·후행·본문 후보를 전략 순서대로 평가하고 복수 모델명을 반환.
- 전략 선택: 괄호 중심 스토어는 `bracket_first`, 본문 마지막 `/ CODE`가 주류면 `slash_first`, 마지막 단일 코드는 `suffix_single`, 공백 복합 SKU는 `suffix_grouped`, 혼합 표기는 `auto`. 괄호 안 `/`는 복수 모델로 유지한다.
- 공통 오탐 필터: 시즌·연도(`26SS`, `2026 FW`, `2026-27`), 수량·팩·설명(`3P`, `2way`), 용량·사이즈(`11L`, `230~250MM`), 성별·등급(`D`, `GS`), 독립 영문 색상명 제외.
- `_drop_season_brand_tokens` — 단계 후보를 `_deduplicate`한 직후, `_SEASON_BRAND_RE`(숫자 2자리+대문자 1자+소문자 2자 이상, 그 외 문자 없음. 예: `26Paco`, `25Nike`) 토큰을 뺀다. 시즌 토큰이 없으면 후보를 그대로 둔다. strong 재판정(`_token_kind(..., allow_letter_hyphen=False) == "strong"`)은 시즌 토큰이 든 그룹에만 한다. 그 그룹은 토큰을 뺀 뒤 strong이 남으면 남은 부분을 남기고, 없으면 버린다. 시즌 토큰이 없는 그룹은 그대로 둔다. 결과가 비면 원래 후보를 유지한다. `26Paco 900`·`26Pa`·`OOAHH-BLACK`은 시즌 토큰이 아니거나 strong이 남지 않아 그대로다.
- 문맥 허용: 5자리 이상 숫자-only 코드, 숫자 선두/하이픈 코드, 괄호 안 영문-only 하이픈 코드, `suffix_grouped`의 공백 복합 SKU 및 영문-only 중간 세그먼트.
- 대문자/소문자는 판정 시에만 정규화하고 반환값은 원문을 보존한다.

### naver/parser.py
- `SELECTORS` — 스토어 타입별 CSS 셀렉터 딕셔너리. `price` 키는 fallback 후보 리스트(list[str])로 관리
- `get_selectors(store_type)` — 스토어 타입에 맞는 셀렉터 딕셔너리 반환
- `parse_price(price_str)` — 가격 문자열에서 숫자 추출
- `page_origin(page_url)` — scheme과 netloc이 있으면 `scheme://netloc`을 반환하고, 없으면 `page_url`을 그대로 반환한다.
- `clean_url(raw_url, base)` — 상대 URL을 절대 URL로 변환한다. `base`는 필수 인자이며 기본값이 없다. 빈 값이면 None, `http`로 시작하면 그대로, `//`로 시작하면 `https:`를 붙이고, `/`로 시작하면 base 끝의 `/`를 뺀 뒤 경로를 붙인다. 그 외는 그대로 반환한다.

### naver/crawler.py
- `_is_sold_out_product(item, store_type)` — `smart_store` 카드에서 `품절` 오버레이 또는 `일시품절` 배송 문구를 감지하면 수집 대상에서 제외한다. 제외된 상품은 `marketplace_products.json`에 저장되지 않아 Kream 조회 대상에서도 빠진다.
- 네이버는 `create_browser()`로 독립 Chrome 창을 열고 사이트마다 작업 탭을 순차 생성한다. 기존 Chrome 로그인 상태는 공유하지 않는다.
- `_wait_for_product_list(page, item_selector, site_name, diagnostics)` — 상품 목록을 15초간 기다린다. 로그인·보안 확인 화면이면 종료하지 않고 Enter를 기다린 뒤 30초간 목록을 다시 확인한다. `q`는 그 스토어를 중단한다. 네트워크 오류와 목록 타임아웃은 후속 스토어를 중단한다.
- `_scroll_to_bottom(page, item_selector, diagnostics)` — 매 스크롤과 대기 중 접근 상태를 감시한다. 스크롤 간 3.5초 대기, 최대 30회, 카드 수가 3회 연속 같으면 종료한다.
- `_extract_product(item, selectors, site_name, store_type, model_strategy, crawled_at, origin)` — 단일 상품 카드 파싱. 성공 시 상품 목록과 `None`을, 건너뛸 때는 빈 목록과 `품절`·`모델명 없음`·`파싱 오류` 중 하나를 반환한다. 사이트 전략으로 모델명을 복수 변환한다. 상품 링크는 `clean_url(href, origin)`이다.
- `_product_from_card(card, site_name, model_strategy, crawled_at, origin)` — 일괄로 읽은 카드 dict를 같은 규칙으로 상품으로 변환한다. 상품 링크는 `clean_url(href, origin)`이다.
- `_collect_products(page, selectors, site_name, store_type, model_strategy, crawled_at, total_count, diagnostics)` — 카드 전체를 한 번에 읽고, 실패하면 카드별로 다시 읽는다. 두 경로 모두 수집 시작 시점의 `page_origin(page.url)`을 `origin`으로 넘긴다.
- `_crawl_site(context, site_info, run_id=None)` — 기본 `direct`는 `domcontentloaded`로 이동하며, `navigation="store_search_ui"`는 공개 홈의 검색 UI를 사용한다. 목록·스크롤·파싱·최종 반환까지 진단으로 감시한다. 설정 오류를 검증하고 성공/실패 보고서와 진단 예외를 보존한다. 품절·모델명 없음은 정상 제외이며 실제 파싱 오류가 있으면 완료 캐시를 만들지 않도록 실패 처리한다.
- `crawl_marketplace()` — config.SEARCH_URLS를 단일 작업 탭으로 순차 처리한다. 같은 날 완료 캐시를 우선 읽고 모두 있으면 브라우저 실행도 생략한다. 실제 네트워크 수집 사이에만 1~3초 쉬며 정상 종료한 스토어만 캐시에 저장한다. 수집 실패·접근 제한 시 후속 스토어를 열지 않는다. 빈 설정은 [] 반환, URL 누락 항목은 건너뛴다.

### naver/diagnostics.py
- `safe_url(url)` — 기록할 URL에서 쿼리·fragment·사용자 인증정보를 제외한다.
- `classify_access(...)` — 정확한 보호조치/로그인 URL 또는 화면의 강한 신호와 로그인 상태 화면 신호(`authenticated`)로 접근 상태를 분류한다. 일반 로그인 링크는 신호로 사용하지 않는다.
- `PAGE_MARKERS_JS` / `classify_page_markers(url, markers)` — 화면의 계정 보호·로그인·보안 확인·로그인 상태 신호를 읽는 JS와 그 결과를 `(사유, authenticated)`로 판정하는 함수. `NaverDiagnostics.check`와 `common/marketplace_stock.py`의 네이버 재고 확인이 함께 쓴다.
- `NaverAccessError` / `NaverCollectionError` — 진단 코드와 보고서 경로를 포함한 접근 제한/수집 실패 예외. 계정 보호는 `CrawlBlockedError` 계열로 자동 재시도하지 않는다.
- `NaverDiagnostics` — 네이버 document/XHR/fetch의 요청·HTTP 상태·실패 수와 안전한 이벤트를 수집한다. 주 문서와 알려진 상품 목록 API의 403/429, 계정 보호는 중단 신호다. 로그인·보안 확인은 `pause_reason`만 남기고 수집을 유지한다. 로그인 상태 화면 신호(`#gnb_my_layer` 표시, 추정)는 `authenticated_session` 으로 기록만 한다. 광고·개인화 보조 응답은 진단만 남긴다. `attach()`로 감시 시작, `check()`/`run()`으로 접근 상태를 점검하고 중단 신호면 작업을 취소, `finish()`로 결과 저장, `close()`로 리스너 정리.
- `authenticated_session` 은 `check()` 마커 evaluate(2초 timeout)의 `authenticated_present` 관측값이며 관측하지 못하면 False 다. ego lite 0.6.4.28 이 쿠키 조회를 거부해 쿠키는 읽지 않는다. 응답 본문·헤더·쿠키 값·입력값·페이지 제목·HTML·스크린샷은 저장하지 않는다. 진단은 디렉터리를 만든 뒤 `write_json_atomic`으로 `output/YYYYMMDD/diagnostics/naver_<run_id>_<site>.json`에 저장한다. `OSError`는 경고와 `diagnostic_write_error`만 남기고 원래 제한 오류를 덮어쓰지 않는다. 내부 서버 판정 사유를 확정하는 기능은 아니다.

### naver/checkpoint.py
- `CHECKPOINT_VERSION` — 완료 캐시 형식 버전. 현재 값은 2. 경로 해시(identity)와 저장 JSON의 `version`에 함께 기록한다. 상품 URL 생성 규칙처럼 저장 형식이 바뀌면 올려, 이전 형식의 같은 날 파일은 조회하지 않고 내용의 버전이 달라도 복원하지 않는다.
- `load_checkpoint(site_info)` — 날짜와 URL(검색 조건 포함)·스토어명·타입·모델 추출 전략·접속 방식·`CHECKPOINT_VERSION`의 해시가 일치하는 완료 결과만 복원한다. 버전이 다르거나 손상·불완전·다른 날짜 상품·스키마 오류는 재사용하지 않는다.
- `save_checkpoint(site_info, products)` — 부모 디렉터리를 만든 뒤 `write_json_atomic`으로 `output/YYYYMMDD/checkpoints/naver/<hash>.json`에 `version=CHECKPOINT_VERSION`을 저장하고 그 경로를 반환한다. 이미 있는 파일의 권한은 유지한다. 최종 상품 파일과 분리하여 부분 결과가 Kream 입력으로 섞이지 않게 한다. 할인율은 기존 main.py 최종 저장 단계에서 적용한다.

### naver/public_search.py
- `navigate_public_search(page, url, diagnostics, timeout_ms)` — 공개 홈에서 검색창을 열고 설정 URL의 검색어와 페이지 크기를 UI로 적용한다. 정확도순·이미지형·첫 페이지와 지원 페이지 크기만 허용하고, 검색 결과 제목·최종 URL·총수·카드 수를 검증한다. 홈 문서가 로그인 페이지로 떨어지면 중단하지 않고 Enter를 기다린 뒤 홈 이동을 다시 한다. 비공개 API 호출은 하지 않는다.

### common/models.py
| 클래스 | 설명 |
|---|---|
| `MarketplaceProduct` | 공통 상품 포맷 (site_name, product_name, model_name, price, url, crawled_at, sale_price) — 네이버·아디다스·무신사 등 모든 소스 공유. sale_price는 SITE_DISCOUNT_RATES 할인 적용가, 미적용 시 None |
| `KreamProduct` | 상세 페이지 모델번호 검증을 통과한 Kream 상품 (실제 model_name, kream_name, kream_price, trade_count, kream_url) |
| `ArbitrageResult` | 차익 거래 결과 (양쪽 가격, 가격차, 거래량, URL, 체크 시각) + `sizes: list[SizeArbitrage]`, `size_status: str`. 기본값은 `[]`·`not_checked`. `size_status` 상수는 `SIZE_STATUS_*`: `verified`, `not_checked`, `kream_logged_out`, `kream_sizes_unreadable`, `marketplace_unreadable`, `unsupported_site`, `no_size_options`, `size_unmatched` |
| `SizeArbitrage` | 차익이 나는 사이즈 하나 (`size`, `kream_buy_now_price`, `price_diff`, `trade_count`=최근 30일 체결 수). 정수 그대로 저장한다 |
| `KreamSizePrice` / `KreamSizeData` | Kream 사이즈 시세. `buy_now_price`는 구매입찰뿐이면 None, `trade_count_30d`는 사이즈별 체결 수. `KreamSizeData.status`가 `verified`일 때만 `sizes`가 의미 있다 |
| `MarketplaceStock` | 구매처 상품의 사이즈별 재고 (`status`, `in_stock: {정규화 사이즈: 재고 여부}`) |
| `SizeData` | 한 청크의 수집 결과. `kream_sizes`는 `kream_url`, `stock`은 구매처 상품 url이 키 |
| `ItemDiff` / `FieldChange` | diff_output.py 전용 변경 추적 모델 |

### kream/crawler.py
- `init_kream_page(context)` — 기존 Chrome 세션에 새 탭 생성 후 메인 페이지 1회 방문
- `search_kream(model_name, page, *, cache=None)` — 추가 휴식 없이 한 번만 시도한다. 차단/입력 실패/카드 대기 타임아웃은 후속 요청을 중단한다. 캐시를 이번 검색에 넘긴다.
- `iter_kream_results(model_names, context, *, cache=None)` — 탭 하나를 생성해 모든 모델 검색에 재사용한다. 추가 정기 휴식 없이 완료한 `(모델명, 결과)`를 순차 반환한다. `main`이 넘긴 캐시를 그대로 전달한다.
- `_record_kream_response(page, response)` / `_raise_if_kream_limited(page)` — Kream 도메인의 문서·XHR·fetch HTTP 403/429를 기억해 후속 검색·상세 요청 전에 중단한다. 타사 리소스 오류는 제외한다.
- `_open_search_and_get_input(page)` — 입력창이 이미 보이면 버튼 없이 반환한다. 이 확인은 `SEARCH_INPUT_ALREADY_VISIBLE_TIMEOUT_MS=0`으로 셀렉터마다 즉시 1회다. 없으면 `SEARCH_BUTTON_SELECTORS`(첫 항목 `button.btn_search`, 다음 `button.header-search-button`)를 `SEARCH_BUTTON_VISIBLE_TIMEOUT_MS`(2초) 동안 확인해 클릭하고, `SEARCH_INPUT_AFTER_CLICK_TIMEOUT_MS`(3초) 동안 입력창을 찾는다.
- `_search_keyword(url)` — `keyword` 쿼리를 `urllib.parse.parse_qs`로 디코딩한다. `+`와 `%20`은 공백이다.
- `_product_card_hrefs(page)` — `KREAM_PRODUCT_CARD_SELECTOR`로 현재 카드 href 목록을 읽는다. Enter 직전에 스냅샷하고, 렌더링 판정에서 다시 읽는다.
- `_location_href(page)` — `page.evaluate("location.href")`. `page.url`은 명령(goto/click/fill/press) 응답 시점에만 갱신되는 캐시라 SPA 안에서 바뀐 주소를 반영하지 못한다.
- `_search_results_rendered(page, model_name, previous_hrefs, previous_no_result)` — 실제 주소의 keyword가 이번 `model_name`과 같고, (`검색 결과가 없습니다`가 있으면서 직전에는 없었거나) 카드 href가 Enter 직전 스냅샷과 다르면 True. 현재 카드가 없으면 로딩 중으로 보고 충족하지 않는다. title은 조건에 넣지 않는다. 카드 목록이 스냅샷과 같거나 직전 결과 없음 문구가 남아 있으면 상한까지 기다린 뒤 기존 흐름으로 간다.
- `_wait_for_search_render(page, model_name, previous_hrefs, previous_no_result)` — Enter 뒤 `_human_wait(RENDER_MIN_WAIT_MIN_SEC, RENDER_MIN_WAIT_MAX_SEC)`=(1.5, 2.5)로 사람처럼 보이는 간격을 둔 다음, `RENDER_MAX_WAIT_SEC`(7초) 안에서 `RENDER_POLL_INTERVAL_SEC`(0.2초)마다 `_search_results_rendered`를 본다. 시각과 간격은 `_monotonic`·`_poll_sleep`이다. 맞으면 True, 상한이면 False.
- `_search_kream_once(model_name, page, *, cache=None)` — 검색 입력 → 타이핑 → 카드 href와 결과 없음 문구 스냅샷 → Enter → `_wait_for_search_render` → 차단 페이지 감지 → 결과 없음 감지 → 카드 셀렉터 대기(`SELECTOR_TIMEOUT`) → 결과 파싱. 렌더링 조건이 상한까지 안 맞아도 차단·결과 없음·카드 대기는 그대로다. 연속 결과 없음의 문구 판정은 최소 대기 뒤 7초 상한 다음이라 기존 4~7초 고정 대기보다 늦다. DEBUG 로그 `렌더링 대기 완료`에 판정에 쓴 keyword, 스냅샷 카드 수, 현재 카드 수, `previous_no_result`, 조건 충족 여부를 남긴다. 카드 대기 시각도 `_monotonic`이다. 반환은 `list[KreamProduct]` 또는 중단용 `None`이다. `검색 결과가 없습니다` 문구 분기에서만, 렌더링 조건이 충족됐을 때만 부정 캐시 `no_result`를 기록한다. 조건이 안 맞으면 주소 keyword가 이번 모델과 같아도 기록하지 않는다. 결과 없음 페이지의 추천 카드 수로 기록하지 않는다. 카드 0개 경고·카드 셀렉터 타임아웃·차단·`None`은 기록하지 않는다. 카드 검증에는 `allow_negative=rendered`를 넘긴다.
- `_load_detail_model_number(page, product_url, *, cache=None)` — 캐시에 같은 URL이 있으면 `page.goto` 없이 모델번호를 반환하고 DEBUG `상세 모델번호 캐시 사용`을 남긴다. 없으면 Playwright 세션으로 후보 상세 URL을 열고, 반응형 중복 요소 중 첫 hidden 노드에 막히지 않도록 `attached` DOM 텍스트에서 `모델번호`를 읽는다. 파싱에 성공한 때만 캐시에 넣는다. 없거나 실패하면 `None`을 반환해 fail-closed 처리하고 캐시에 넣지 않는다.
- `_find_verified_kream_product(model_name, cards_data, page, *, cache=None, allow_negative=False)` — 검색 결과 상위 `MAX_RESULTS=5`개 상세를 순서대로 확인하고 실제 모델번호가 검색어와 완전 일치하는 첫 상품만 반환한다. 일치하면 그 모델명의 부정 캐시를 지운다. `allow_negative`가 True이고 상위 후보 전부의 모델번호를 확인했고 하나도 맞지 않으면 `no_match`를 기록한다. 기본값은 False다. 상세 확인 실패·필드 누락·예외가 하나라도 있으면 기록하지 않는다. `CrawlBlockedError`는 그대로 올린다.
- 검색 결과 수로 정확도를 추정하지 않는다. 상세 모델번호 검증을 통과하지 못한 후보는 KreamProduct와 차익 결과에 저장하지 않는다.
- 상세 이동 전 추가 휴식과 자동 재시도 없음. 차단은 HTTP 403/429와 차단 문구로만 판단한다. 본문을 읽지 못하거나 짧은 화면은 그 상품의 모델번호 확인으로 넘긴다.

### kream/cache.py
- `KREAM_CACHE_DIR_NAME` — `kream_cache`. 캐시 디렉터리는 `output/kream_cache/`다. 날짜 폴더 밖에 둔다.
- `NEGATIVE_TTL_DAYS` — 부정 사유 → 유효기간 일수 표이고 사유 목록의 단일 출처다. `no_result`·`no_match` 7일(`SEARCH_MISS_TTL_DAYS`, 새로 등록된 상품을 놓치는 최대 기간), `low_trade` 7일(`LOW_TRADE_TTL_DAYS`, 거래량은 며칠 사이 `MIN_TRADE_COUNT`를 넘기 어렵다는 추정), `price_gap` 3일(`PRICE_GAP_TTL_DAYS`, Kream 가격이 거래량보다 빨리 움직인다는 추정). `checked_at`부터 오늘까지 일수가 0 이상 TTL 미만이면 유효하고 미래 날짜(음수 일수)와 TTL 이상은 만료다.
- `DETAIL_CACHE_FILENAME` / `NEGATIVE_CACHE_FILENAME` — `detail_model_numbers.json` `{상품 URL: 모델번호}`, `search_negative.json` `{모델명: {"checked_at": "YYYY-MM-DD", "reason": 사유}}`. 사유는 `no_result` | `no_match` | `low_trade` | `price_gap`이고, `price_gap` 항목만 기록 당시 `kream_price`·`marketplace_price`(정수)를 더 가진다. `low_trade`는 기록 시점 `MIN_TRADE_COUNT`를 `min_trade_count`(`LOW_TRADE_CRITERION_FIELD`)에, `price_gap`은 `MIN_PRICE_DIFF`를 `min_price_diff`(`PRICE_GAP_CRITERION_FIELD`)에 정수로 저장한다. `no_result`·`no_match`는 기준과 무관해 저장하지 않는다. 가격 필드가 없는 옛 `no_result`·`no_match` 파일은 그대로 읽는다.
- `detail_cache_key(product_url)` — 캐시 키. `card.href` 실측(`logs/crawler_20261116.log` 2195건)은 `https://kream.co.kr/products/{id}`뿐이라 쿼리·끝 슬래시를 자르지 않는다.
- `KreamCache(directory)` — `load()`는 파일이 없으면 빈 캐시, JSON이 깨졌거나 형식이 다르면(필드 집합·날짜·가격·기준값 정수 불일치. 판매처 가격이 문자열·bool인 `price_gap` 항목도 여기 든다) 경고 후 그 파일만 빈 캐시로 시작해 모델을 다시 검색한다. 기준값 필드가 없는 `low_trade`·`price_gap` 항목은 형식 불일치가 아니고 그대로 읽되 `negative_is_fresh`가 거짓이다. 알 수 없는 사유 항목만은 파일 전체를 버리지 않고 경고 한 줄을 남긴 뒤 그 항목만 건너뛰어 제외하지 않는다. `detail_model` / `remember_detail_model` / `remember_negative(model_name, reason, checked_on, *, kream_price=None, marketplace_price=None)` / `drop_negative` / `negative_is_fresh(model_name, today, lowest_price=None)`. `remember_negative`는 `price_gap`에만 두 가격을 요구하고 다른 사유에 가격을 주면 `ValueError`다. `low_trade`·`price_gap`은 호출 시점의 `MIN_TRADE_COUNT`·`MIN_PRICE_DIFF`를 항목에 함께 저장한다. `negative_is_fresh`는 사유별 TTL을 따르고, `low_trade`·`price_gap`은 저장된 기준값이 지금 `MIN_TRADE_COUNT`·`MIN_PRICE_DIFF`와 다르거나 없으면 유효기간 안이어도 거짓이다(기준이 바뀌면 옛 판정이 차익 모델을 가릴 수 있어서다). `price_gap`은 현재 판매처 최저가가 기록 때 `marketplace_price`보다 낮거나 모르면(`None`)에도 거짓이다. `save()`는 디렉터리를 만든 뒤 두 파일을 `write_json_atomic`으로 쓴다. 저장 실패는 호출한 `main._save_kream_cache`가 경고만 남기고 파이프라인을 계속한다.
- `lowest_prices_by_model(products)` — 모델명(앞뒤 공백 제거)별 판매처 최저 실구매가(`comparator.effective_price`). 여러 판매처 상품이 있어도 최저가 하나다.
- `exclude_fresh_negative(model_names, cache, today, lowest_prices)` — 유효한 부정 캐시 모델명을 검색 목록에서 빼고 `(남은 목록, 사유별 제외 개수)`를 반환한다. 순서는 유지하고 개수는 `NEGATIVE_TTL_DAYS`의 모든 사유를 키로 가진다. `lowest_prices`에 없는 모델은 `price_gap`을 믿지 않고 다시 검색한다. `main`이 그 결과를 청크 분할 전에 검색 대상으로 쓰고 사유별 개수를 한 줄로 남긴다. 남은 목록이 비면 기존 `검색할 모델 없음` 경로로 브라우저를 열지 않는다.
- `judge_unprofitable(kream_products, lowest_price, kream_sizes=None)` — 모델번호 검증을 통과한 Kream 상품(1개 이상)을 판매처 최저가와 비교하는 순수 함수. `record_unprofitable_models`는 Kream 사이즈 수집이 `kream_logged_out`인 상품이 있는 모델의 `price_gap`을 기록하지 않는다(그날은 최저가 판정이라 비싼 사이즈 차익을 가릴 수 있다). `low_trade`와 차익 통과 시 기존 항목 삭제는 그대로다. `kream_sizes_unreadable`은 기존 동작이다. Kream 가격은 사이즈 시세(`{kream_url: KreamSizeData}`)가 `verified`이고 즉시구매가가 있으면 그 최댓값이다(검색 카드의 최저가로 판정하면 비싼 사이즈로 차익이 나는 모델이 다음 날 검색에서 빠진다). 없으면 카드 가격이다. 하나라도 `comparator.is_opportunity`를 통과하면 `None`이다. 통과가 없고 거래량(`MIN_TRADE_COUNT`)이 충분한 상품도 없으면 `low_trade`, 있으면 `price_gap`이다. 둘 다 모자라면 `low_trade`가 먼저다. `price_gap`은 거래량이 충분한 상품 중 Kream 가격이 가장 높은 쪽의 `kream_price`와 `lowest_price`를 `NegativeVerdict`에 담는다.
- `record_unprofitable_models(cache, kream_products_map, lowest_prices, today, kream_sizes=None)` — 청크마다 `find_arbitrage` 직후, 캐시 저장 전에 `main`이 호출한다. 검증 통과 결과(비어 있지 않은 목록)만 판정한다. 빈 결과(결과 없음·불일치)는 crawler가 이미 기록했으니 건드리지 않고, 검색 못 한 모델은 맵에 없어 기록되지 않는다. 차익 조건을 통과한 모델은 기록하지 않고 기존 부정 항목을 지운다. 판매처 가격이 없는 모델은 경고 후 건너뛴다. 한 청크의 검증 통과 결과(Kream 상품 단위, 20개 이상 `LOW_TRADE_ZERO_MIN_SAMPLE`) 중 `trade_count == 0` 비율이 `LOW_TRADE_ZERO_RATIO_LIMIT`(0.8)을 넘으면 거래량 문구 형식이 바뀌어 0으로 잘못 읽은 것으로 보고 그 청크의 `low_trade`를 하나도 기록하지 않고 WARNING 한 줄(비율, 개수)을 남긴다. `price_gap` 기록과 통과 모델의 기존 항목 삭제는 그대로이고, 그 청크의 기존 `low_trade` 항목도 건드리지 않는다. 한도 근거는 logs 실측 거래량 0 비율의 날짜별 최대 48%·청크별 최대 76%이고, 오탐해도 검색이 늘 뿐 모델을 가리지 않는다. crawler의 일치 시 `drop_negative`는 검색 중에 끝나므로 이 기록이 같은 실행에서 지워지지 않는다. 청크마다 `부정 캐시 기록 — low_trade N개, price_gap N개, 차익 조건 통과 N개`를 INFO로 남긴다.
- 캐시를 끄는 실행 옵션은 없다. 비우려면 `output/kream_cache/`를 삭제한다. 모델번호 파싱·비교 규칙을 바꾸면 `output/kream_cache/`를 삭제한다.
- 새 캐시 파일을 옛 코드(병합 전 main)로 읽으면 형식 불일치로 부정 캐시 전체가 비워진다. 병합 전에는 같은 `output/`으로 옛 코드를 실행하지 않는다.
- 같은 캐시 디렉터리를 두 실행이 동시에 저장하면 나중 저장이 파일을 덮어쓴다. 파일은 깨지지 않고, 기록은 덜 쌓인 쪽이 된다.

### common/sizes.py
- `normalize_size(raw)` — Kream `W255`·`255`, 구매처 `250 (품절)`·`240 ... 4개 남음`을 `"255"`·`"250"`·`"240"` 키로 바꾼다. 첫 비어 있지 않은 줄의 앞부분만 본다. 의류 문자 사이즈(XS~XXXL, 2XL~5XL)는 대문자, `ONE SIZE`는 `ONE_SIZE_KEY`, 해석 불가는 None. 정규화 키가 정확히 같을 때만 같은 사이즈로 매칭한다.

### common/marketplace_stock.py
- `marketplace_site(url)` — URL 호스트로 `naver`(`*.naver.com`)·`musinsa`·`ssfshop`을 판별한다. 그 밖과 URL 없음은 None.
- `read_marketplace_stock(page, product)` — `_STOCK_READERS` 표로 사이트별 읽기 함수를 부른다. 지원하지 않는 사이트는 `unsupported_site`, 읽기 실패는 `marketplace_unreadable`, 옵션 없음은 `no_size_options`. 읽기 전에 `SITE_DELAY_*` 범위로 쉰다. `CrawlBlockedError`는 삼키지 않는다.
- 네이버·무신사는 브라우저로 상품 페이지를 열고(`domcontentloaded`, 이동 예외는 본문을 확인해 계속, 403/429는 중단) 옵션 목록 항목 텍스트를 `stock_from_option_texts`로 해석한다(`(품절)`이면 재고 없음). 네이버는 `사이즈` 버튼만 있으면 누르고, `색상`·`컬러` 단이 같이 있으면 `unsupported_site`다. 네이버 페이지를 열면 `PAGE_MARKERS_JS`와 `classify_page_markers`로 주소와 본문(보호 문구·캡차·로그인 입력)을 함께 보고, 계정 보호·로그인·보안 확인이면 `CrawlBlockedError`로 중단한다. 항목 셀렉터는 사이트별 상수다(`NAVER_OPTION_ITEM_SELECTOR`, 무신사는 `.static-dropdown-menu div[class*="SelectOptionItemContainer"]`). 무신사 항목 텍스트는 `230 (품절)\n재입고 알림` 형태라 첫 줄로 사이즈를, `(품절)` 포함 여부로 재고를 판정한다. 무신사는 `선택 목록 열기` 버튼이 0개면 `no_size_options`, 2개 이상이면 `unsupported_site`다.
- SSF SHOP은 서버 렌더 HTML에 옵션 속성이 있어(2026-12-07 실측) `ssfshop.crawler._fetch_html_async`로 HTTP 한 번만 읽고 `parse_ssf_options`로 해석한다. `li.select-item a.select-value[optcd][statcd]`를 `optcd`로 합치고(일반·floatLi 중복), `statcd == SALE_PROGRS`만 재고 있음이다. `boxIndex` 속성이 있는 항목만 옵션 단으로 세고(배송 방법 항목은 속성이 없다), 단이 둘 이상이면 `unsupported_site`다. 403/429는 `check_response`가 `CrawlBlockedError`로 바꾼다.
- 나이키·아디다스·special 등은 `unsupported_site`다.

### kream/sizes.py
- `read_kream_sizes(page, kream_url, today)` — 상품 페이지를 열어 차단(HTTP 403/429·차단 문구)이면 `CrawlBlockedError`, 상단 링크가 `로그인`이거나 `구매하기`가 `/login`으로 이동하면 `KreamLoggedOutError`를 올린다. 그 밖의 읽기 실패는 `kream_sizes_unreadable` 결과로 돌려준다. 순서는 `구매하기` 클릭 → `.select_option_picker` 항목 읽기 → `a[aria-label="닫기"]` → `거래 내역 더보기` 클릭 → 서랍(`.product-transaction-history-drawer__content`, 바텀시트 아님) 안 `.market_price_table .price_body .body_list` 체결 행 읽기다. 판매·구매 입찰 표도 같은 형식이지만 세 번째 칸이 수량이라 `YY/MM/DD` 날짜 필터가 거른다. 본문에도 최근 5건이 같은 형식으로 있어 가장 나중에 열린 서랍 안의 행만 센다. 서랍 자손에는 스크롤 영역이 없어 자손을 먼저 보고 없으면 조상(`.drawer__content`)에서 overflow auto/scroll 이면서 내용이 넘치는 첫 요소를 내린다. 가장 오래된 행이 기간 시작일보다 이전이면 멈추고, 증가가 없어도(재대기 1회 뒤 INFO, 이력의 끝) 멈추고, `MAX_TRADE_SCROLLS`(12)에서 멈추며 WARNING을 남긴다.
- `parse_buy_now_options(texts)` — `{정규화 사이즈: 즉시구매가 또는 None(구매입찰)}`. 해석 못 한 항목이 하나라도 있으면 None(화면 형식 변경으로 보고 읽기 실패 처리). `count_recent_trades(rows, today, window_days)` — 기간 안 사이즈별 체결 수. 기간 시작일은 `today - KREAM_SIZE_TRADE_WINDOW_DAYS`이고 정확히 그날 체결도 포함한다. 날짜는 `YY/MM/DD`이고 칸 끝에 오며, `빠른배송\n26/11/04`처럼 앞에 배송 표시가 붙을 수 있어 끝 기준으로 찾는다(JS는 행의 날짜 칸에 날짜만 담아 돌려준다). 행 칸 수는 `TRADE_ROW_CELLS`를 JS에 인자로 넘긴다. 로그인 상태 evaluate가 실패하면 판정 불가로 보고 진행한다(로그아웃이면 구매하기 뒤 `/login` 이동이 잡는다). 스크롤 영역을 못 찾았거나 스크롤 상한에 닿으면 WARNING을 남기고, 한 번 더 기다려도 행이 늘지 않으면 이력의 끝으로 보고 INFO만 남긴다.
- 사이즈 데이터는 캐시하지 않는다. 가격·재고는 매 실행 새로 읽는다.

### kream/size_flow.py
- `collect_size_data(context, kream_products_map, marketplace_products, size_data, today=None)` — 읽을 상품이 없으면 브라우저를 건드리지 않는다. 있으면 검색이 쓰던 작업 탭을 `context.close_work_page()`로 닫고 `init_kream_page`로 다시 열어(Kream 메인 1회) 탭 하나로 이어간다. 1) 모델번호 검증을 통과했고 `trade_count >= MIN_TRADE_COUNT`이며 같은 모델의 구매처 상품이 있는 Kream 상품마다 `read_kream_sizes`. 로그아웃이면 WARNING 한 번, 남은 상품을 `kream_logged_out`으로 표시하고 멈춘다. 2) `size_price_candidates`가 비지 않은(즉시구매가만으로 차익 기준을 넘는 사이즈가 있는) 구매처 상품만 `read_marketplace_stock`. 결과는 `size_data`에 채우고, `CrawlBlockedError`로 중단돼도 그때까지 읽은 값은 남는다.

### kream/parser.py
- `KREAM_PRODUCT_CARD_SELECTOR` — 검색 카드 `<a>` 셀렉터. 기존 카드(`a.product_card`)와 일부 검색에서 쓰이는 카드(`.product_card > a.layout_list_vertical`)를 함께 잡는다. `KREAM_SELECTORS["search_results"]`, Enter 직전 href 스냅샷, 카드 추출이 같은 문자열을 쓴다.
- `KREAM_SELECTORS` — 검색 카드와 상세 `모델번호` 문단 셀렉터
- `parse_kream_model_number(text)` — `모델번호 {값}` 문단에서 실제 모델번호 추출
- `normalize_model_number(model_number)` — NFKC·대소문자·공백/구분자 표기를 비교용으로 정규화
- `model_numbers_match(expected, actual)` — 정규화된 두 모델번호의 전체 문자열 일치 여부 판정. 부분 문자열은 허용하지 않는다.
- `parse_kream_price()` / `parse_trade_count()` — 검색 카드 가격·거래량 문자열 파싱

### kream/comparator.py
- `effective_price(p)` — MarketplaceProduct의 sale_price가 있으면 그것을, 없으면 price를 반환. `kream/cache.py`의 판매처 최저가도 이 함수를 쓴다.
- `is_opportunity(marketplace_price, kream_price, trade_count)` — 거래량·가격차 필터 판정. `kream/cache.py`의 `judge_unprofitable`이 같은 판정을 써 차익 조건과 부정 기록이 어긋나지 않는다.
- `size_price_candidates(marketplace_price, kream_sizes)` — 재고와 무관하게 즉시구매가가 있고 차익이 `MIN_PRICE_DIFF` 이상인 사이즈. 구매처 상품을 열지 정할 때와 판정이 같은 규칙을 쓴다.
- `judge_sizes(marketplace, kream, size_data)` — `(size_status, 차익 사이즈 목록, 구매처에 없는 사이즈 수)`. Kream 사이즈가 `verified`이고 구매처 재고도 `verified`일 때만 재고 있음 ∩ 즉시구매가 있음 ∩ 차익 `MIN_PRICE_DIFF` 이상인 사이즈를 `price_diff` 내림차순으로 돌려준다. 읽지 못한 사유는 그 값을, 사이즈 수집 결과가 없거나 필요한 구매처 재고를 읽지 않았으면 `not_checked`, 구매처 URL이 없으면 `unsupported_site`다. Kream 전체 사이즈 키(구매입찰 포함)와 구매처 옵션 키의 교집합이 비면(표기 체계 차이, 예: 구매처 `95(M)`→`95`, Kream `M`) `size_unmatched`이고 목록은 비어 있다. 같은 표기인데 차익 사이즈만 구매처에 없으면 `verified`라 행이 빠진다. 교집합이 있으면 사이즈 판정이다.
- `find_arbitrage(marketplace_products, kream_products_map, size_data=None)` — 가격·거래량 필터 전에 마켓 상품 모델번호와 Kream 상세 모델번호를 다시 완전 일치 비교한다. 가격 기준은 `effective_price(marketplace)`다. `verified`면 모델 거래량(`MIN_TRADE_COUNT`)과 `sizes`가 있어야 통과하고(사이즈가 비면 행을 뺀다) 행의 `kream_price`·`price_diff`는 차익 최대 사이즈 값이다. `size_unmatched`를 포함한 그 외 상태는 `price_diff = kream_price - effective_price` 모델 단위 판정 그대로(최저가 `kream_price`, `is_opportunity`)이고 `sizes=[]`에 `size_status`로 사유만 표시한다. 사이즈 키 불일치(가격 기준은 넘지만 구매처 옵션에 없는 Kream 사이즈) 수는 INFO 한 줄로 요약한다.

### kream/history_marker.py
- `find_previous_result_path(output_dir)` — 오늘 폴더(`output_dir.name`) 이전의 `YYYYMMDD` 폴더 중 `arbitrage_results.json`이 실제 존재하는 가장 최신 파일 경로. 없으면 `None`
- `load_previous_price_map(output_dir)` — 직전 결과를 `{(model_name, marketplace_site): {marketplace_price, ...}}`로 변환. 같은 키의 여러 가격은 집합에 모두 보관. 파일 없음은 정상(빈 맵), JSON 오류·최상위 list 아님은 warning 후 빈 맵(전부 신규), 손상 레코드(dict 아님·키 누락·model_name/marketplace_site 가 문자열 아님·가격이 None·bool·쉼표 문자열·비정수 float·Infinity/NaN)는 해당 건만 건너뛰고 건수를 warning 1회로 남김
- `select_closest_previous_price(previous_prices, today_price)` — 이전 가격 집합에서 오늘 가격과 차이가 가장 작은 값(동률이면 더 작은 가격)
- `mark_result(result, previous_prices)` — 결과 dict 한 건에 아래 필드를 추가한다. `kream_price`는 비교하지 않는다.
  - `previously_saved` (bool) — 이전 파일에 같은 키가 있으면 true
  - `price_status` — `new`(키 없음) | `same`(오늘 가격이 이전 가격 집합에 포함) | `changed`(미포함)
  - `previous_marketplace_price` (int) — `changed`일 때만 추가, 가장 가까운 이전 가격

### diff_output.py
- `KEY_CONFIG` — 파일별 복합 비교 키 (명시 등록 파일)
- `DEFAULT_PRODUCTS_KEY = ("model_name", "site_name")` — `*_products.json` 미등록 파일 자동 적용 (신규 소스 추가 시 별도 등록 불필요)
- `compute_diff()` — added / modified 항목만 저장 (removed 제외)
- `diff_date_pair()` — 두 날짜 디렉토리의 `*_products.json` 전체 비교. diff JSON은 `write_json_atomic`으로 저장한다.
- `__main__`은 `setup_logging()`을 한 번 호출한 뒤 `main()`을 실행한다. 로거 이름은 `"diff_output"`이다.

### config.py
| 상수 | 기본값 | 설명 |
|---|---|---|
| `SEARCH_URLS` | 8개 사이트 | 네이버 크롤링 대상. 각 항목의 `model_strategy`로 사이트별 표기 규칙 선언 |
| `MIN_TRADE_COUNT` | 100 | Kream 거래량 최솟값 |
| `MIN_PRICE_DIFF` | 5,000 | 차익 최솟값 (원) |
| `KREAM_SIZE_TRADE_WINDOW_DAYS` | 30 | 사이즈별 체결 수를 세는 기간(일) |
| `SITE_DELAY_MIN_SEC` / `SITE_DELAY_MAX_SEC` | 1 / 3 | 네이버 스토어 전환 대기(초) |




| `OUTPUT_DIR` | "output" | 결과 저장 루트 디렉토리 |
| `NIKE_SALE_URL` | `""` | 나이키 성인 세일 신발 URL. 빈 문자열이면 비활성, 크롤러는 `config.NIKE_SALE_URL` 을 직접 읽음. 예시: `https://www.nike.com/kr/w/clearance-shoes-3yaepzy7ok` |
| `ADIDAS_SALE_URL` | `""` | 아디다스 세일 목록 URL. 빈 문자열이면 비활성, 크롤러는 `config.ADIDAS_SALE_URL` 을 직접 읽음. 예시: `https://www.adidas.co.kr/outlet?grid=true` (공식 아울렛 전체보기, grid=true 필수). 의류·신발·용품 포함, Kids 제외 |
| `MUSINSA_SALE_URL` | musinsa.com/main/outlet/ranking?...categoryCode=107002 | 무신사 아울렛 신발 랭킹 URL. `/brand/{slug}` URL도 지원. `/campaign/...` URL이면 아래 두 상수로 Kream 브랜드 할인 모드 |
| `MUSINSA_KREAM_BRANDS` | adidas, puma, vans, reebok, crocs, converse, camper, underarmour, nike, ugg | 캠페인 모드에서 수집할 브랜드 slug 튜플. 과거 로그에서 Kream과 모델이 일치한 브랜드이며 순서대로 수집 |
| `MUSINSA_MIN_DISCOUNT_RATE` | 30 | 캠페인 모드 할인율 하한(%). 이 값 이상만 수집하고 미만이 나오면 그 브랜드 수집을 멈춘다. 과거 차익 상품이 30% 이상이었다는 추정값 |
| `MUSINSA_KREAM_CATEGORY` | 103 | 캠페인 모드 PLP API query `category`로 넘기는 무신사 신발 카테고리 코드. 과거 차익 7건이 모두 신발이고, 의류·양말까지 받으면 8개 브랜드 수집이 약 600개에서 3653개로 6배가 된다(2026-11-24 실측, 신발만 2282개·86초). `categoryCode`는 API가 무시한다 |
| `SSFSHOP_SALE_URL` | ssfshop.com/ADIDAS-KOREA/main?...brandShopNo=BDMA29AKU | SSF SHOP ADIDAS KOREA 브랜드관 전체(의류·잡화·신발). 빈 문자열이면 비활성, 크롤러는 `config.SSFSHOP_SALE_URL`을 직접 읽음. `currentPage`는 1부터 덮어씀 |
| `SPECIAL_SALE_URL` | `""` | 범용 적응형 크롤러 대상 URL. 빈 문자열이면 비활성, 크롤러는 `config.SPECIAL_SALE_URL` 을 직접 읽음. 예시: `https://brand.naver.com/adidas/shoppingstory/detail?id=5002700579` |
| `SPECIAL_MODEL_STRATEGY` | "auto" | special 상품명 모델 추출 전략 |
| `SITE_DISCOUNT_RATES` | marketplace 0%, adidas 20%, musinsa 0%, nike 0%, special 0%, ssfshop 0% | 소스 크롤러별 수동 할인율 (%). 0이면 sale_price 미산출 |

### .claude/hooks/block-tmp-writes.py
- PreToolUse 훅 `main`. scratchpad(`ALLOWED_ROOTS`) 밖 `/tmp`·`/var/folders` 쓰기와, 호출자에게 허용되지 않은 `$TMPDIR`·`${TMPDIR}`·`${TMPDIR:-기본값}` 쓰기를 막는다. 파싱에 실패하면 통과한다.
- `caller_kind`는 snake_case 키만 있으면 Claude, 아니면 Grok이다. `tmpdir_write_allowed` 는 Claude 를 허용하고, Grok 은 훅 환경 `TMPDIR` 이 `ALLOWED_ROOTS` 안일 때만 허용한다. 리터럴 경로와 파일 쓰기 도구(`file_path`·`path` 등)는 호출자와 무관하다.
- `_writes_to`는 HEAD 판정이다. 따옴표 안이어도 `>`·`-o`·`of=`·`open`·`tee`/`cp` 뒤에 경로가 있으면 막는다. `_blocked_command_path`는 그 판정에, 따옴표로 감싼 리다이렉트·`-o`/`--output`·`of=` 대상과 `${TMPDIR:-기본값}` 류를 더한다. 경로 후보는 세그먼트마다 `dict.fromkeys`로 한 번만 본다. HEAD가 막는지는 `tests/fixtures/block_tmp_writes_head.py`를 importlib로 불러 검사한다. 그 파일은 577f2f9 훅의 고정 복사다.
- `HEAD_TMPDIR_REF_RE`는 `$TMPDIR`·`${TMPDIR}` 만 본다. `TMPDIR_DEFAULT_OP` 는 `:-` `:=` `-` `=` `:+` `+` `:?` `?` 다. 기본값에 허용 루트 밖 `/tmp`·`/var/folders` 가 있으면 호출자와 무관하게 막는다.
- `tee`·`touch`·`mkdir` 은 따옴표를 벗긴 인자 전체를, `cp`·`mv`·`install`·`rsync`·`ln` 은 마지막 목적지를 본다. 읽기와 `rm`, 임시 경로에서 scratchpad 로 가져오는 복사는 허용한다.

## 새 크롤링 소스 추가 방법

1. `{소스명}/crawler.py` 생성 — `crawl_{소스명}()` 구현, `MarketplaceProduct` 포맷으로 반환
2. `SITE_CRAWLERS`에 `SiteCrawler`를 추가하고 `config.SITE_DISCOUNT_RATES`에 같은 키를 넣는다. 저장 파일은 `{key}_products.json`
3. 나머지(Kream 검색 대상 포함·diff 생성·차익 비교)는 자동 처리됨

**참고:** Phase 1 에서 추가된 `nike/crawler.py` 가 이 패턴의 실제 사례이다.

## 브라우저 세션 운용
- ego lite 와 `ego-browser` 가 준비된 뒤 `pip install -r requirements.txt`로 의존성을 설치한다. `python main.py`는 사용자의 ego lite 안에 Task Space `resell-sniper` 를 연다. `python chrome.py`는 그 Space 에서 webdriver 표시를 확인한 뒤 Space 를 닫는다.
- 네이버·Kream·나이키·아디다스·special은 공통 창 팩토리를 사용한다. 무신사는 HTTP API, SSF SHOP은 서버 렌더링 HTML GET을 사용한다.
- Chrome 확장·Node 의존성·연결 승인 없이 동작하며 기존 사용자 창은 건드리지 않는다. 네이버 로그인·보안 확인 화면에서는 열린 Chrome에서 확인한 뒤 Enter로 수집을 이어간다. 계정 보호와 HTTP 403/429는 종료한다.
- 네이버 스토어 전환 대기는 1~3초다. Kream 검색·상세·정기·청크 휴식은 없으며 기존 렌더링/입력 대기는 유지한다.
- 단일 프로세스 작업 탭은 최대 1개다. 여러 파이프라인을 동시에 실행하지 않는다. 차단 감지 시 후속 요청을 중단하며 차단 방지를 보장하지 않는다. 아디다스 최초 문서의 429에 한해 위의 제한된 재시도 정책을 적용한다.
- 검증: Python 단위 테스트, `python chrome.py`로 `navigator.webdriver` 점검. 실제 사이트 DOM/JSON 교차검증은 크롤러 종료 후 확장 없는 ego-browser(`/ego-browser`)로 수행한다.
