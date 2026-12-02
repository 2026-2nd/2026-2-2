# 지하철 출퇴근 동선의 이동 수요 예측과 신규 노선 후보 추천

> 2026-2학기 기계학습기초 2팀입니다.

아주대학교 2026년 2학기 **기계학습기초** 팀 프로젝트(2팀)입니다. 지하철 이용 기록을 출발역 → 도착역 × 승차 시각별로 모아 지도 위에 쌓고, **처음 보는 동선(역 쌍)의 승차 시각별 이동 건수를 예측하는 회귀 모델**을 만든 뒤, 예측 수요가 많은데 환승·우회로 오래 걸리는 구간을 신규 직결 노선 후보로 추천합니다.

> 주제 변경: 처음 제안서(2026-11-03, [`docs/Team2_proposal_2026-11-03_airbnb.pdf`](docs/Team2_proposal_2026-11-03_airbnb.pdf))의 주제는 Airbnb 숙소 가격 예측이었으며, 이후 지하철 동선 수요 예측으로 바꾸었습니다. 바뀐 주제의 제안서는 [`docs/Team2_proposal.docx`](docs/Team2_proposal.docx) 입니다.

**바로가기**: [실행 환경](#6-실행-환경) · [실행 방법](#7-실행-방법) · [결과 사이트](#결과-사이트-로컬) · [데이터 상세](data/README.md) · [판단 기록](docs/DECISIONS.md) · [그래프](results/figures)

## 1. 프로젝트 개요

| 항목 | 내용 |
| --- | --- |
| 문제 유형 | 지도학습 회귀 |
| 한 행 | 출발역 → 도착역 × 승차 시각(07·08·09·17·18·19시) |
| 타깃 | 그 동선의 이동 건수(66일 합). 학습은 `log1p(건수)`, 지표는 건수로 되돌려 계산 |
| 특성 | 14개 (아래 3절) |
| 표본 | 99,255행, 동선 28,013개, 역(장소) 544개 |
| 비교 모델 | 선형 회귀(기준), 랜덤 포레스트, 히스토그램 기반 그레이디언트 부스팅 |
| 평가 지표 | MAE, RMSE, R² (건수 척도), R² (로그 척도) |
| 활용 | 예측 수요 × 직결 시 줄어드는 시간으로 신규 직결 구간 순위 → k-평균으로 노선 축 묶기 |

```text
원본 300만 건 → 동선×시각 집계 → 역 좌표 매칭 → 특성 14개 → 동선 단위 train/val/test
  → 회귀 3종 비교(검증 세트로 하이퍼파라미터) → 최종 모델 test 평가
  → 예측 수요 × 절약 시간 → 신규 직결 후보 300개 → k-평균 노선 축
```

## 2. 데이터

| 데이터 | 출처(URL) | 다운로드 날짜 | 라이선스 |
| --- | --- | --- | --- |
| ① 서울교통공사_합성데이터_평일 출퇴근 시간대 지하철 승하차 이용패턴_20260831 (ZIP, 2026년 6·7·8월 CSV 3개, 3,000,000행) | https://www.data.go.kr/data/15168172/fileData.do | 2026-11-30 | 이용허락범위 제한 없음 |
| ② 전국도시철도역사정보표준데이터 (`전체_도시철도역사정보_20260630.xlsx`, 2026-06-30 기준) | https://www.data.go.kr/data/15013205/standard.do (파일: https://data.kric.go.kr/rips/M_01_01/detail.do?id=32) | 2026-11-30 | 이용허락범위 제한 없음 |

- **관측 기간**: 2026-06-01(월) ~ 2026-08-31(월) 평일 66일(6월 22일, 7월 23일, 8월 21일, 주말 제외). 승차 시각은 출근 07:00 ~ 09:55, 퇴근 17:00 ~ 19:55 이며 5분 단위로 기록되어 있습니다.
- **출처 상세**: ① 제공 서울교통공사 데이터팀, 공공데이터포털 등록 2026-09-28, CSV 3개를 담은 ZIP. ② 제공 국가철도공단(철도데이터포털), 파일 `전체_도시철도역사정보_20260630.xlsx`.
- **개인정보 없음**: 합성데이터는 원본의 통계적 특성으로 새로 만든 데이터로, 실제 개인의 이용 내역이 들어 있지 않습니다. 원본 열은 이용일자, 요일, 승차시각, 승차호선, 승차역, 하차호선, 하차역, 이동시간_분, 누적거리, 시간대구분입니다.
- **저장소에 올린 데이터**: `data/` 에 ② 엑셀에서 뽑은 역 좌표(`raw/`)와, ①·②를 집계·매칭한 결과(`processed/`, `map/`)를 올렸습니다. 분석 스크립트는 이 파일만 읽으므로 저장소만 받으면 바로 실행됩니다. 원본 ZIP(약 34MB)과 엑셀은 위 출처 URL에서 받을 수 있습니다. 파일별 행·열 수와 열 설명은 [`data/README.md`](data/README.md) 에 있습니다.

| 파일 | 내용 | 만드는 방법 |
| --- | --- | --- |
| `data/raw/kric_stations.csv` | ② 엑셀의 역번호, 역사명, 노선명, 역위도, 역경도, 운영기관명 (1,099행) | 엑셀에서 6개 열을 CSV로 저장 |
| `data/processed/od_hour.csv` | 승차역·하차역·승차 시각(시)별 건수, 이동시간 합, 누적거리 합 (109,558행) | `src/aggregate_raw.py` |
| `data/processed/stations_in_trips.csv` | 데이터에 나온 역 639개 (호선, 역명) | `src/aggregate_raw.py` |
| `data/processed/daily_counts.csv` | 일별 건수 (66일) | `src/aggregate_raw.py` |
| `data/processed/stations_matched.csv` | 역 639개의 위도·경도 | `src/match_stations.py` |
| `data/map/*.csv` | 시간대별 상위 동선, 역별 승하차, 노선 연결선 (지도용) | `src/build_map_data.py` |

- **쓰지 않는 값**: 원본의 시간대구분 열은 승차 시각으로 알 수 있어 저장하지 않습니다. 처음에 이동시간 분산용으로 집계했던 이동시간 제곱 합(`sum_min2`)은 모델·분석에 쓰지 않아 집계에서 뺐습니다.
- **역 좌표 매칭**: 괄호 속 부기명을 떼고 역명으로 맞추어 639개 모두 매칭했습니다. 수동 보정 3건 — 양평(5호선과 경의중앙선은 다른 역), 양원(역사정보 파일의 좌표가 경북 봉화의 다른 양원역으로 들어가 있어 근삿값 입력), 서해구청(역사정보의 서구청).
- **데이터 특이점**: 일별 건수에서 6/3(지방선거일), 7/17, 8/10, 8/17은 다른 날보다 크게 적습니다. 66일을 합친 값을 쓰므로 영향은 작습니다.

## 3. 방법

### 특성 14개

| 특성 | 뜻 |
| --- | --- |
| `hour`, `is_morning` | 승차 시각, 출근 시간대 여부 |
| `dist_km` | 두 역 사이 직선거리 |
| `same_line` | 두 역이 같은 노선에 있으면 1 |
| `o_n_lines`, `d_n_lines` | 출발역·도착역을 지나는 노선 수 |
| `o_board_other`, `d_alight_other` | 같은 시각 출발역에서 다른 곳으로 간 건수, 도착역에 다른 곳에서 온 건수 (자기 동선 몫은 빼서 타깃 누수 방지) |
| `o_cbd_km`, `d_cbd_km` | 강남·시청·여의도 중 가장 가까운 도심까지 거리 |
| `o_lat`, `o_lon`, `d_lat`, `d_lon` | 위치 |

### 실험 설계

> 분석 단위, 특성, 분할 방식, 하이퍼파라미터 범위, 노선 후보 기준값처럼 분석자가 정한 것은 [`docs/DECISIONS.md`](docs/DECISIONS.md) 의 **판단 기록**(12곳)에 무엇을 왜 그렇게 정했는지와 그 한계를 적었습니다. 절 번호는 `src/` 스크립트의 주석·출력에 붙은 번호와 같습니다.

- **분할**: 동선 이름 목록을 `train_test_split(random_state=42)` 으로 나눔. 테스트 20 %, 남은 것의 20 % 가 검증 세트. 같은 동선이 두 세트에 걸치지 않아 「처음 보는 동선」을 평가합니다.
- **모델**: 세 모델 모두 같은 분할과 같은 지표를 씁니다.
  - 선형 회귀: `StandardScaler` + `LinearRegression`
  - 랜덤 포레스트: 트리 100개, `max_depth` 4 ~ 24 중 검증 세트로 선택
  - 히스토그램 기반 그레이디언트 부스팅: `learning_rate` 0.05·0.1 × `max_iter` 100 ~ 1600 중 검증 세트로 선택
- **최종 모델 선택**: 검증 세트의 R²(로그)가 가장 높은 모델을 고르고, 테스트 세트는 마지막에 한 번만 평가했습니다.
- **해석**: 학습 곡선(훈련 동선 10 ~ 100 %), `permutation_importance`.
- **신규 노선 후보**:
  - `절약 시간 = 평균 이동시간 − 직선거리 / 기준 속도`. 기준 속도는 같은 노선 동선 중 빠른 쪽 25 % 의 속도로, 0.37 km/분입니다.
  - `점수 = 예측 수요 × 절약 시간`. A→B 와 B→A 는 한 구간으로 합쳤습니다.
  - 환승이 필요하고 3km 이상인 구간 중 상위 300개를 `KMeans` 로 묶고, k 는 엘보우와 Kneedle 식으로 골랐습니다.

## 4. 결과

> numpy 2.5.3, pandas 3.0.5, scikit-learn 1.9.1, matplotlib 3.11.2 에서 처음부터 두 번 실행해 같은 값을 얻었습니다. 다른 버전에서는 소수점 아래가 조금 다를 수 있습니다.

### 모델 비교 (테스트 세트 = 처음 보는 동선 5,603개, 19,935행)

| 모델 | 고른 하이퍼파라미터 | MAE (건) | RMSE (건) | R² | R² (로그) |
| --- | --- | ---: | ---: | ---: | ---: |
| 선형 회귀 | – | 19.60 | 42.47 | 0.430 | 0.403 |
| 랜덤 포레스트 | max_depth=24 | 13.60 | 29.30 | 0.729 | 0.633 |
| **히스토그램 기반 부스팅** | learning_rate=0.1, max_iter=1600 | **11.47** | **23.68** | **0.823** | **0.701** |

- **선형 회귀**: 훈련(0.390)과 검증(0.401) 점수가 둘 다 낮아 과소적합입니다. 훈련 데이터를 늘려도 그대로라 특성 사이의 비선형 관계를 담지 못합니다.
- **랜덤 포레스트**: `max_depth` 16 이후 검증 점수가 0.62 ~ 0.63 에서 멈추고 훈련 점수만 오릅니다. 깊이를 키울수록 과대적합이 커집니다.
- **부스팅**: 트리를 늘릴수록 검증 점수가 계속 조금씩 올라 탐색 범위 끝(1600)이 선택되었습니다. 훈련 0.887, 검증 0.704 로 과대적합이 있지만, 학습 곡선에서 훈련 동선을 늘릴수록 검증 점수가 계속 오릅니다(0.50 → 0.70).
- **중요한 특성**: `same_line`(환승 필요 여부), `d_alight_other`(도착역 규모), `o_board_other`(출발역 규모), `dist_km` 순입니다. 역 규모와 거리로 수요를 설명하는 중력 모형과 같은 구조입니다.

### 신규 직결 노선 축 (k = 6, 66일 동안 줄어드는 총 이동시간 순서)

| 대표 구간 | 묶인 구간 수 | 예측 이용 (건, 66일 합) | 평균 절약 시간 (분) |
| --- | ---: | ---: | ---: |
| 서울역 – 강남 | 75 | 24,205 | 13.8 |
| 성수 – 천호 | 63 | 21,059 | 11.3 |
| 까치산 – 가산디지털단지 | 38 | 15,650 | 10.6 |
| 신림 – 서울역 | 41 | 17,947 | 8.8 |
| 성수 – 상봉 | 45 | 13,886 | 11.3 |
| 홍대입구 – 명동 | 38 | 13,417 | 11.2 |

### 그래프 (`results/figures/`, 15개)

`fig01` ~ `fig05` 는 `src/eda_figures.py`, `fig06` ~ `fig11` 은 `src/train_models.py`, `fig12` · `fig13` 은 `src/recommend_routes.py`, `fig14` · `fig15` 는 `src/plot_flow_maps.py` 가 저장합니다.

| 파일 | 내용 |
| --- | --- |
| `fig01_hourly_trips.png` | 승차 시각별 이용 건수 |
| `fig02_daily_trips.png` | 일별 이용 건수 |
| `fig03_target_dist.png` | 타깃 분포와 log1p 변환 |
| `fig04_distance_vs_trips.png` | 거리와 이동 건수 |
| `fig05_feature_corr.png` | 특성 상관계수 |
| `fig06_rf_max_depth.png` | 랜덤 포레스트 `max_depth` 별 훈련·검증 점수 |
| `fig07_hgb_lr_iter.png` | 부스팅 학습률·트리 수별 훈련·검증 점수 |
| `fig08_model_compare_test.png` | 세 모델의 테스트 지표 |
| `fig09_pred_vs_actual.png` | 예측값과 실제값 |
| `fig10_learning_curve.png` | 학습 곡선 |
| `fig11_permutation_importance.png` | 순열 중요도 |
| `fig12_kmeans_elbow.png` | k-평균 엘보우 |
| `fig13_new_route_corridors.png` | 신규 노선 축 지도 |
| `fig14_flow_map_by_hour.png` | 시각별 상위 100개 동선 지도 (07 ~ 19시 6칸) |
| `fig15_new_route_corridors_map.png` | 신규 노선 후보 300개와 노선 축 지도 (fig13 을 배경 지도 위에) |

### 시간대별 동선 지도

- `fig14_flow_map_by_hour.png`: 시각마다 이동이 많은 상위 100개 동선을 지도에 그린 그림입니다. 선이 굵을수록 건수가 많습니다(출근 파랑, 퇴근 주황).
- `fig15_new_route_corridors_map.png`: `src/recommend_routes.py` 가 구한 신규 노선 후보와 노선 축을 지도에 그린 그림입니다. 굵은 선이 축의 대표 구간입니다.
- **배경 지도**: `python src/plot_flow_maps.py` 를 인터넷이 되는 곳에서 실행하면 CARTO(OpenStreetMap 기반) 배경 지도 타일을 받아 깔고, 받은 타일은 `data/map/tile_cache/` 에 저장해 다음부터 다시 씁니다(저장소에는 올리지 않음). 인터넷이 없거나 `--no-basemap` 을 주면 배경 대신 회색 노선 골격 위에 그립니다. 좌표는 웹 지도와 같은 메르카토르 방식으로 바꿔 그려 배경과 어긋나지 않습니다.
- 회색 노선선은 같은 노선 역들을 가장 짧게 잇는 선(최소신장트리)으로 그린 근사입니다. 실제 선로가 아니며, 시각화에만 쓰고 모델에는 쓰지 않습니다.

### 결과 사이트 (로컬)

내 컴퓨터에서 웹 사이트를 띄워 결과를 지도 위에서 직접 볼 수 있습니다. 추가 설치 없이 파이썬 표준 라이브러리만 씁니다.

```bash
python src/serve_site.py          # 브라우저에서 http://localhost:8000/site/ 가 열림
python src/serve_site.py --lan    # 같은 와이파이의 휴대폰 등에서 http://<내 컴퓨터 IP>:8000/site/ 로 접속
```

| 화면 | 내용 |
| --- | --- |
| 배경 지도 | 오른쪽 위 ▦ 버튼으로 밝은 지도(CARTO) → 기본 지도(OpenStreetMap) → 배경 없음 순서로 바꿈 |
| 상위 동선 | 승차 시각(전체, 07 ~ 19시)별 이동이 많은 동선. 선 굵기 = 건수, 선에 마우스를 올리면 건수·평균 시간 |
| 역 승하차 | 시각별 역마다 승차·하차 인원. 파랑 = 출발이 많은 역, 주황 = 도착이 많은 역 |
| 신규 노선 후보 | `src/recommend_routes.py`(12 · 13절)의 후보 300개를 노선 축 색으로. 예측 이용·실제 건수·절약 시간·점수 |
| 왼쪽 표 | 모델 비교(테스트 세트), 노선 축 요약 |

- 읽는 파일: `data/map/*.csv`, `results/*.csv`. `python run_all.py` 로 다시 실행하면 새로고침만으로 반영됩니다.
- 배경 지도(CARTO·OpenStreetMap)는 인터넷이 있을 때 브라우저가 받아 깝니다. 밝은 지도를 못 받으면 기본 지도로 바꿔 받고, 둘 다 안 되면 노선 골격 위에 그대로 그려집니다.
- 서버는 `site/`, `data/map/`, `results/` 폴더만 보여 주고 나머지는 막습니다. `--lan` 은 같은 네트워크의 누구나 접속할 수 있으니 공용 와이파이에서는 쓰지 마세요.
- `site/index.html` 을 파일로 바로 열면 데이터를 읽지 못합니다(브라우저 보안). 꼭 위 명령으로 여세요.

## 5. 저장소 구성

```text
2026-2-2/
├── README.md
├── requirements.txt          # 라이브러리 버전 고정
├── run_all.py                # 전체 실행 (테스트 → 탐색적 분석 → 모델 비교 → 노선 후보 → 지도 그림)
├── .gitignore                # 원본 ZIP·엑셀, 캐시, 가상환경 제외
├── .github/
│   └── pull_request_template.md    # PR 작성 양식
├── data/
│   ├── README.md             # 데이터 출처·파일·열 설명
│   ├── raw/
│   │   └── kric_stations.csv       # ② 엑셀에서 뽑은 역 좌표 (1,099행)
│   ├── processed/            # 집계·매칭 결과 → 분석 입력
│   │   ├── od_hour.csv             # 동선 × 승차 시각별 건수 (109,558행)
│   │   ├── stations_in_trips.csv   # 데이터에 나온 역 639개
│   │   ├── stations_matched.csv    # 역 639개의 위도·경도
│   │   └── daily_counts.csv        # 일별 건수 (66일)
│   └── map/                  # 지도용 집계 → src/plot_flow_maps.py, site/ 입력
│       ├── flows_top.csv           # 시간대별 상위 500개 동선
│       ├── station_hour.csv        # 시간대별 역 승하차
│       ├── hourly_totals.csv       # 시각별 전체 건수
│       └── network_edges.csv       # 노선별 역 연결선
├── src/
│   ├── aggregate_raw.py      # (원본 처리) 원본 ZIP → data/processed/ 집계
│   ├── match_stations.py     # (원본 처리) 역 좌표 매칭
│   ├── build_map_data.py     # (원본 처리) 지도용 CSV → data/map/
│   ├── features.py           # 1 · 3 · 4 · 5절: 데이터 읽기, 특성 14개, 동선 단위 분할, 평가 함수
│   ├── eda_figures.py        # 2절: 탐색적 분석 (fig01 ~ fig05)
│   ├── train_models.py       # 6 ~ 11절: 세 모델 비교, 최종 모델, 학습 곡선, 중요도 (fig06 ~ fig11)
│   ├── recommend_routes.py   # 12 · 13절: 신규 직결 노선 후보와 노선 축 (fig12, fig13)
│   ├── plot_flow_maps.py     # 배경 지도 위 동선·노선 후보 그림 (fig14, fig15)
│   └── serve_site.py         # 결과 사이트 로컬 서버
├── tests/
│   └── test_pipeline.py      # 데이터·특성·분할·누수·평가 함수 테스트 (11개)
├── site/index.html           # 결과 사이트 (지도·표)
├── results/
│   ├── figures/              # 그래프 15개
│   ├── model_scores.csv      # 모델 × 세트 지표
│   ├── best_model.json       # 최종 모델 이름과 하이퍼파라미터
│   ├── new_route_candidates.csv
│   └── new_route_corridors.csv
└── docs/
    ├── DECISIONS.md                           # 판단 기록 (무엇을 왜 그렇게 정했는지와 한계)
    ├── Team2_proposal.docx                    # 제안서 (주제 변경본)
    └── Team2_proposal_2026-11-03_airbnb.pdf   # 처음 제안서 (Airbnb 주제)
```

## 6. 실행 환경

| 항목 | 버전 |
| --- | --- |
| Python | **3.12** |
| numpy | 2.5.3 |
| pandas | 3.0.5 |
| scikit-learn | 1.9.1 |
| matplotlib | 3.11.2 |
| networkx | 3.7 (지도용 노선선에만 사용) |

- `requirements.txt` 에 위 버전을 고정했습니다. 고정한 라이브러리는 모두 Python 3.12 를 지원합니다.
- 결과 숫자는 위 라이브러리 버전으로 처음부터 두 번 실행해 같은 값을 얻었습니다.
- 네트워크 연결·외부 인증키·GPU 가 필요 없습니다(지도 그림의 배경 타일만 인터넷이 있을 때 받음). `python run_all.py` 전체 실행은 CPU 2코어에서 약 3 ~ 4분입니다.
- 편집기는 무엇이든 됩니다. 모든 단계를 터미널의 `python` 명령으로 실행합니다.
- 난수 seed 는 모두 42 입니다(`train_test_split`, 모델, `KMeans`, 표본 추출, 학습 곡선의 동선 섞기).

## 7. 실행 방법

### 설치 (저장소 맨 위 폴더에서)

```bash
git clone https://github.com/2026-2nd/2026-2-2.git
cd 2026-2-2

# Windows
py -3.12 -m venv .venv
.venv\Scripts\activate
# macOS / Linux
python3.12 -m venv .venv
source .venv/bin/activate

pip install -r requirements.txt
```

### 전체 실행

```bash
python run_all.py
```

아래 다섯 단계를 차례로 실행합니다. 한 단계가 실패하면 거기서 멈춥니다. `python run_all.py --list` 로 단계를 보고, `--only train,routes` 처럼 일부만 실행할 수 있습니다.

| 키 | 명령 | 하는 일 | 출력 |
| --- | --- | --- | --- |
| `test` | `python -m unittest discover -s tests -v` | 데이터·특성·분할·누수·평가 함수 점검 (11개) | 화면 |
| `eda` | `python src/eda_figures.py` | 탐색적 분석 | fig01 ~ fig05 |
| `train` | `python src/train_models.py` | 세 모델 학습·튜닝, 최종 모델 선택, 테스트 세트 평가, 학습 곡선, 중요도 (약 3분) | `results/model_scores.csv`, `results/best_model.json`, fig06 ~ fig11 |
| `routes` | `python src/recommend_routes.py` | 신규 직결 노선 후보와 노선 축 | `results/new_route_candidates.csv`, `results/new_route_corridors.csv`, fig12, fig13 |
| `maps` | `python src/plot_flow_maps.py` | 배경 지도 위 동선·노선 후보 그림 (인터넷이 없으면 배경 없이) | fig14, fig15 |

- `data/processed/` 와 `data/map/` 이 저장소에 있으므로 원본 없이도 바로 실행됩니다.
- 정상 실행 확인: `train` 단계의 테스트 R² 가 부스팅 0.823, `routes` 단계의 기준 속도가 0.37 km/분, k 가 6 이면 README 의 결과와 같습니다.

### 결과 사이트

```bash
python src/serve_site.py          # http://localhost:8000/site/
```

### (선택) 원본부터 다시 만들기

① 합성데이터 ZIP 을 `data/raw/` 에 두고, ② 엑셀의 6개 열을 `data/raw/kric_stations.csv` 로 저장한 뒤 실행합니다.

```bash
python run_all.py --from-raw data/raw/<합성데이터>.zip
# 단계별로 실행할 때
python src/aggregate_raw.py data/raw/<합성데이터>.zip data/processed
python src/match_stations.py data/processed data/raw
python src/build_map_data.py data/processed data/map
```

## 8. 한계

- 합성데이터라 실제 이용과 다를 수 있고, 평일 출퇴근 시간대(07 ~ 09시, 17 ~ 19시)와 지하철만 담고 있습니다.
- 데이터에 한 번이라도 나온 동선(28,013개)만 학습했습니다. 이동이 0건인 역 쌍은 데이터에 없어 예측 대상에서 빠집니다.
- 기준 속도(0.37 km/분)와 3km 하한은 분석자가 정한 가정입니다. 건설 비용·선로 여건, 새 노선이 생겼을 때 늘어날 수요는 반영하지 않습니다.
- 동선은 방향(A → B, B → A)을 구분해 나눴기 때문에 테스트 동선의 약 53 % 는 반대 방향 동선이 훈련·검증 쪽에 있습니다. 반대 방향 수요가 비슷하다면 테스트 점수가 조금 좋게 나왔을 수 있습니다.
- 부스팅의 최적 트리 수가 탐색 범위 끝(1600)이라 트리를 더 늘리면 검증 점수가 조금 더 오를 수 있습니다.

## 9. 팀 운영

| 구분 | 내용 |
| --- | --- |
| 팀원 | 이승진(개인사정으로 불참), 김승범, 이형준 |
| 담당교수 | 한승현 |

처음에는 3명이 나누어 맡기로 했으나, 이승진 팀원이 개인사정으로 불참하게 되어 김승범, 이형준 2명이 전 과정을 함께 진행합니다.

| 단계 | 담당 |
| --- | --- |
| 데이터 수집·전처리 | 김승범 |
| EDA | 김승범 |
| 모델 학습 | 김승범 |
| 검증 및 테스트 | 김승범, 이형준 (공동) |

### 저장소 운영

- 작업은 `feature` 브랜치에서 하고 PR로 `main`에 병합합니다.

### 커밋 메시지 규칙

[Conventional Commits](https://www.conventionalcommits.org/ko/v1.0.0/) 형식을 따릅니다.

```text
<타입>: <요약>
```

| 타입 | 용도 | 예시 |
| --- | --- | --- |
| `feat` | 새 기능, 모델, 분석 코드 추가 | `feat: 부스팅 회귀 모델 추가` |
| `fix` | 버그 수정 | `fix: 역 좌표 매칭 오류 수정` |
| `docs` | README 등 문서 수정 | `docs: README에 실행 방법 추가` |
| `data` | 데이터 처리, 전처리 결과 변경 | `data: 동선×시각 집계 갱신` |
| `refactor` | 동작은 그대로 두고 코드 구조 개선 | `refactor: 특성 생성 함수 정리` |
| `test` | 검증, 테스트 코드 추가·수정 | `test: 테스트셋 평가 추가` |
| `chore` | 설정, 패키지, 폴더 구조 등 기타 작업 | `chore: requirements.txt 추가` |

- 요약은 50자 이내로, 무엇을 했는지 짧게 씁니다. 끝에 마침표를 찍지 않습니다.
- 한 커밋에는 한 가지 변경만 담습니다.
- 자세한 설명이 필요하면 한 줄을 비우고 본문에 씁니다.

## 10. 생성형 AI 사용 내역

생성형 AI(Claude)를 전처리·모델 코드, 지도 페이지, README 작성에 사용했습니다. 사용 목적, 범위, 수정 내용은 최종 보고서에 기재합니다.
