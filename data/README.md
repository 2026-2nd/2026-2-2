# 데이터 안내

이 폴더에는 원본 데이터에서 뽑은 파일과, 원본을 집계해 만든 파일이 들어 있습니다. 분석 스크립트(`src/features.py`)는 `processed/` 만 읽으므로 원본을 받지 않아도 바로 실행됩니다.

## 1. 출처

| 데이터 | 제공 | URL | 데이터 시기 | 다운로드 날짜 | 라이선스 |
| --- | --- | --- | --- | --- | --- |
| ① 서울교통공사_합성데이터_평일 출퇴근 시간대 지하철 승하차 이용패턴_20260831 (ZIP, 월별 CSV 3개, 3,000,000행) | 서울교통공사 데이터팀 (공공데이터포털 등록 2026-09-28) | https://www.data.go.kr/data/15168172/fileData.do | 2026-06-01 ~ 08-31 평일 66일, 출근 07:00 ~ 09:55·퇴근 17:00 ~ 19:55 | 2026-11-30 | 이용허락범위 제한 없음 |
| ② 전국도시철도역사정보표준데이터 (`전체_도시철도역사정보_20260630.xlsx`) | 국가철도공단 (철도데이터포털) | https://www.data.go.kr/data/15013205/standard.do | 2026-06-30 기준 | 2026-11-30 | 이용허락범위 제한 없음 |

- **개인정보 없음**: ①은 원본의 통계적 특성으로 새로 만든 합성데이터라 실제 개인의 이용 내역이 없습니다. ②는 역 위치 정보입니다.
- ②의 기준일(6/30)이 ①의 관측 기간 안에 있어 역 목록·좌표의 시점이 맞습니다.

## 2. 폴더 구조

```text
data/
├── raw/          # 원본에서 뽑은 파일 (원본 ZIP·엑셀은 용량 때문에 올리지 않음, .gitignore)
├── processed/    # 원본을 집계·매칭한 파일 → 분석 입력
└── map/          # 시간대별 동선 지도용 집계 → src/plot_flow_maps.py, site/ 입력
```

## 3. 파일

| 파일 | 행 × 열 | 내용 | 만드는 방법 |
| --- | ---: | --- | --- |
| `raw/kric_stations.csv` | 1,099 × 6 | ② 엑셀에서 역번호, 역사명, 노선명, 역위도, 역경도, 운영기관명 6개 열만 저장 | 엑셀에서 6개 열을 CSV(UTF-8)로 저장 |
| `processed/od_hour.csv` | 109,558 × 6 | 승차역 `a` · 하차역 `b` · 승차 시각 `hour`(시)별 건수 `n`, 이동시간 합 `sum_min`(분), 누적거리 합 `sum_dist`(m) | `src/aggregate_raw.py` |
| `processed/stations_in_trips.csv` | 639 × 3 | ①에 나온 역 (`idx`, 호선 `line`, 역명 `name`) | `src/aggregate_raw.py` |
| `processed/daily_counts.csv` | 66 × 3 | 날짜 `date` · 요일 `dow` 별 건수 `n` | `src/aggregate_raw.py` |
| `processed/stations_matched.csv` | 639 × 6 | 역마다 정규화한 이름 `key` 와 위도 `lat`·경도 `lon` | `src/match_stations.py` |
| `map/flows_top.csv` | 3,500 × 12 | 시간대(6개 시각 + 전체)별 건수 상위 500개 동선 | `src/build_map_data.py` |
| `map/station_hour.csv` | 3,384 × 8 | 시간대별 장소마다 승차·하차 인원 | `src/build_map_data.py` |
| `map/hourly_totals.csv` | 6 × 3 | 시각별 전체 건수 | `src/build_map_data.py` |
| `map/network_edges.csv` | 601 × 6 | 노선별 역 연결선 (역 좌표의 최소신장트리, 시각화용 근사) | `src/build_map_data.py` |

- `od_hour.csv` 의 `n` 을 모두 더하면 3,000,000 (원본 행 수)입니다.
- 평균은 저장하지 않고 합만 저장합니다. 여러 행을 다시 합칠 때 합은 그대로 더하면 되기 때문입니다. 평균 이동시간 = `sum_min / n`.

## 4. 원본 열 중 쓰지 않는 것

| 원본 열 / 집계 값 | 쓰지 않는 이유 |
| --- | --- |
| 시간대구분(출근/퇴근) | 승차 시각(시)으로 알 수 있어 따로 저장하지 않음 (`is_morning` 특성으로 대신함) |
| 이동시간 제곱 합(`sum_min2`) | 이동시간의 분산을 구하려고 처음에 집계했으나 모델·분석에 쓰지 않아 집계에서 뺌 |

## 5. 원본부터 다시 만들기

```bash
# ① ZIP 을 data/raw/ 에 두고, ② 엑셀의 6개 열을 data/raw/kric_stations.csv 로 저장한 뒤
python src/aggregate_raw.py data/raw/<합성데이터>.zip data/processed   # 행 수: 3000000, 역: 639 OD×시간: 109558
python src/match_stations.py data/processed data/raw                    # 매칭: 639 / 639
python src/build_map_data.py data/processed data/map                    # 총 이용 건수: 3000000
```

### 역 좌표 매칭 규칙

- 괄호 속 부기명과 끝의 「역」 을 떼고 역명으로 맞추어 639개 모두 매칭했습니다.
- 수동 보정 3건
  - 양평: 5호선(영등포구)과 경의중앙선(양평군)은 다른 역이라 노선으로 구분
  - 양원: ② 파일의 좌표가 경북 봉화의 다른 양원역으로 들어가 있어 중랑구 양원역의 근삿값 입력
  - 서해구청: ②의 「서구청」 과 같은 역
- 같은 이름의 환승역(예: 1호선·4호선 서울역)은 `src/features.py` 에서 한 장소로 묶어 544개 장소가 됩니다.

### 데이터 특이점

- 일별 건수에서 6/3(지방선거일), 7/17, 8/10, 8/17(광복절 대체공휴일)은 중앙값의 60 % 보다 적습니다. 66일을 합친 값을 쓰므로 영향은 작습니다.
