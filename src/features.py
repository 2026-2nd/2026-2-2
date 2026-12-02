"""데이터 읽기 → 장소 묶기 → 특성 14개 → 동선 단위 분할 → 평가 함수.

다른 스크립트(eda_figures.py, train_models.py, recommend_routes.py)가 이 파일의 함수를 불러 쓴다.
판단의 이유는 docs/DECISIONS.md 의 1 · 3 · 4 · 5절에 있다.

입력
    data/processed/od_hour.csv          (src/aggregate_raw.py 가 만든 승차역 × 하차역 × 시각별 집계, 109,558행)
    data/processed/stations_matched.csv (src/match_stations.py 가 만든 역 639개의 좌표)

단독 실행
    python src/features.py
    → 역 639, 장소 544, 행 99,255, 특성 14개(결측 0), 세 세트의 행·동선 수와 겹침 0 을 출력한다.
"""
from pathlib import Path

import numpy as np                # 배열 계산 (log1p, 거리 계산 등)
import pandas as pd               # 표(데이터프레임) 다루기
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split

ROOT = Path(__file__).resolve().parents[1]           # 저장소 맨 위 폴더 (어디서 실행해도 경로가 맞음)
DATA = ROOT / 'data' / 'processed'                   # 집계·매칭 결과 (입력)
RESULTS = ROOT / 'results'                           # 지표·후보 CSV (출력)
FIG = RESULTS / 'figures'                            # 그래프 (출력, fig01 ~ fig13)
SEED = 42                                            # 모든 난수의 seed

# 특성 14개 (3절). 순서도 모델 입력 순서로 고정
FEATURES = ['hour', 'is_morning', 'dist_km', 'same_line', 'o_n_lines', 'd_n_lines',
            'o_board_other', 'd_alight_other', 'o_cbd_km', 'd_cbd_km',
            'o_lat', 'o_lon', 'd_lat', 'd_lon']

# 데이터의 호선 이름은 운영 구간 이름이라(경부선, 경인선 …) 실제로 타는 노선 단위로 묶는다
#   예: 경부선·경인선·경원선은 모두 승객 입장에서는 「1호선」
#   데이터의 호선 이름 38개 → 묶은 뒤 23개
LINE_GROUP = {'경부선': '1호선', '경인선': '1호선', '경원선': '1호선',
              '과천선': '4호선', '안산선': '4호선', '진접선': '4호선', '일산선': '3호선',
              '인천7호선': '7호선', '별내선(구리도시공사)': '8호선', '별내선(남양주도시공사)': '8호선',
              '9호선2단계': '9호선', '분당선': '수인분당선', '수인선': '수인분당선',
              '경기철도': '신분당선', '새서울철도': '신분당선', '경의선': '경의중앙선', '중앙선': '경의중앙선',
              '소사원시선': '서해선', '공항철도1호선': '공항철도'}

# 도심 세 곳의 좌표. 장소마다 가장 가까운 도심까지의 거리(km)를 구한다
CBD = {'강남': (37.4979, 127.0276), '시청': (37.5657, 126.9769), '여의도': (37.5216, 126.9242)}


def haversine(lat1, lon1, lat2, lon2):
    """두 지점(위도·경도) 사이의 지구 표면 거리(km). 하버사인 공식.

    위도·경도는 각도라서 그대로 빼면 거리가 아니다. 지구를 반지름 6371km 의 구로 보고
    두 점 사이의 대원(가장 짧은 곡선) 거리를 구한다. 넘파이 배열을 넣으면 행마다 한 번에 계산됨.
    """
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))   # 도 → 라디안 (삼각함수는 라디안을 받음)
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * np.arcsin(np.sqrt(a))          # 6371 = 지구 반지름(km)


def load_dataset():
    """1절 + 3절: 집계 파일을 읽어 장소 단위로 묶고 특성 14개와 타깃 y 를 만든다.

    돌려주는 값
        df     : 출발 장소 o → 도착 장소 d × 시각 hour 한 행 (99,255행). 특성 14개, trips, y=log1p(trips) 포함
        places : 장소 544개의 대표 이름·좌표·노선 수·도심 거리 (장소 이름이 열 place)
        P      : places 를 장소 이름으로 찾을 수 있게 인덱스를 지정한 표
        st     : 역 639개 (장소 place, 노선 묶음 line_group 열이 추가됨)
    """
    od = pd.read_csv(DATA / 'od_hour.csv')              # 승차역 a, 하차역 b, 시각 hour 별 건수 n 등
    st = pd.read_csv(DATA / 'stations_matched.csv')     # 역 번호 idx 별 호선, 역명, 위도·경도

    # 같은 이름의 역(예: 1호선 시청, 2호선 시청)은 한 장소(place)로 본다. key 는 괄호를 뗀 역 이름
    #   → 환승역을 하나로 묶어야 「시청 → 강남」 처럼 사람이 생각하는 동선 단위가 됨
    st['place'] = st['key']
    # 양평은 이름만 같고 위치가 다른 두 역(5호선 영등포구, 경의중앙선 양평군)이라 따로 구분
    st.loc[(st['key'] == '양평') & (st['line'] == '중앙선'), 'place'] = '양평(경의중앙선)'

    idx_to_place = st.set_index('idx')['place']         # 역 번호 → 장소 이름 대응표
    od['o'] = od['a'].map(idx_to_place)                 # 출발 장소(origin)
    od['d'] = od['b'].map(idx_to_place)                 # 도착 장소(destination)
    od = od[od['o'] != od['d']]                         # 같은 장소에서 타고 내린 행은 제외 (이 데이터에서는 0건)

    # 출발 장소 · 도착 장소 · 시각이 같은 행을 하나로 합친다 (호선만 다른 행들이 합쳐짐)
    #   합(sum)으로 합치므로 건수와 이동시간 합은 그대로 보존됨
    df = od.groupby(['o', 'd', 'hour']).agg(trips=('n', 'sum'),            # 이동 건수 합 = 타깃 (66일 동안의 합)
                                            sum_min=('sum_min', 'sum')     # 이동시간(분) 합
                                            ).reset_index()
    df['avg_min'] = df['sum_min'] / df['trips']         # 1회 평균 이동시간(분) (recommend_routes.py 의 절약 시간 계산에 씀)
    # 타깃: log(1 + 건수). 건수는 대부분 작고 일부만 매우 커서 로그로 바꿔 큰 값 몇 개에 끌려가지 않게 함
    df['y'] = np.log1p(df['trips'])

    # ---- 3절: 장소별 정보 ----
    st['line_group'] = st['line'].replace(LINE_GROUP)   # 표에 없는 호선은 이름 그대로
    # 장소별 대표 이름(가장 짧은 표기), 좌표(평균), 지나는 노선 수 (같은 노선 묶음은 1개로 셈)
    places = st.groupby('place').agg(name=('name', lambda s: min(s, key=len)),
                                     lat=('lat', 'mean'), lon=('lon', 'mean'),
                                     n_lines=('line_group', 'nunique')).reset_index()
    # 도심 3곳까지의 거리를 각각 계산 → 3 × 544 배열 → axis=0 으로 열마다 최솟값
    places['cbd_km'] = np.min([haversine(places['lat'], places['lon'], la, lo) for la, lo in CBD.values()], axis=0)
    P = places.set_index('place')                        # 장소 이름으로 찾기 쉽게 인덱스 지정
    lines_of = st.groupby('place')['line_group'].apply(set)   # 장소별 지나는 노선 집합

    # ---- 3절: 동선별 특성 ----
    for side in ['o', 'd']:                              # 출발(o)·도착(d) 장소의 정보를 각 행에 붙임
        df[side + '_lat'] = df[side].map(P['lat'])
        df[side + '_lon'] = df[side].map(P['lon'])
        df[side + '_n_lines'] = df[side].map(P['n_lines'])
        df[side + '_cbd_km'] = df[side].map(P['cbd_km'])
    df['dist_km'] = haversine(df['o_lat'], df['o_lon'], df['d_lat'], df['d_lon'])    # 직선거리 (실제 선로 거리가 아님)
    # 두 장소가 같은 노선을 하나라도 공유하면 1 (환승 없이 갈 수 있음). 전체의 약 43 % 가 1
    #   주의: 1호선 인천 방면과 수원 방면처럼 같은 노선이라도 갈림길 때문에 환승이 필요한 경우도 1 로 셈
    df['same_line'] = [int(len(lines_of[a] & lines_of[b]) > 0) for a, b in zip(df['o'], df['d'])]
    df['is_morning'] = (df['hour'] < 12).astype(int)    # 출근 시간대면 1
    # 출발역의 같은 시각 전체 승차 - 이 동선의 건수 = 다른 곳으로 간 건수
    #   빼지 않으면 「출발역 승차 합계」 안에 정답(이 동선 건수)이 들어 있어 점수가 부풀려짐 = 타깃 누수
    df['o_board_other'] = df.groupby(['o', 'hour'])['trips'].transform('sum') - df['trips']
    # 도착역의 같은 시각 전체 하차 - 이 동선의 건수 = 다른 곳에서 온 건수
    df['d_alight_other'] = df.groupby(['d', 'hour'])['trips'].transform('sum') - df['trips']
    df['pair'] = df['o'] + '→' + df['d']                # 동선 이름 (예: 신림→강남). 방향이 다르면 다른 동선
    return df, places, P, st


def split_by_route(df):
    """4절: 동선 이름 목록을 나눠 훈련(sub)·검증·테스트 세트를 만든다.

    행이 아니라 동선 이름을 나눈다 → 같은 동선의 다른 시각이 훈련·테스트에 갈라지지 않음
    테스트 20 %, 남은 것의 20 % 가 검증 → 훈련 64 % · 검증 16 % · 테스트 20 % (동선 수 기준)

    돌려주는 값
        sub, val, test         : 세 세트의 행 (데이터프레임)
        sub_pairs, val_pairs, test_pairs : 세 세트의 동선 이름 배열
    """
    pairs = df['pair'].unique()                          # 동선 목록 (중복 없음, 28,013개)
    train_pairs, test_pairs = train_test_split(pairs, test_size=0.2, random_state=SEED)       # 테스트 20 %
    sub_pairs, val_pairs = train_test_split(train_pairs, test_size=0.2, random_state=SEED)   # 남은 것의 20 % 검증
    sub = df[df['pair'].isin(sub_pairs)]                 # 훈련 세트
    val = df[df['pair'].isin(val_pairs)]                 # 검증 세트 (하이퍼파라미터 고르기)
    test = df[df['pair'].isin(test_pairs)]               # 테스트 세트 (마지막에 한 번만)
    return sub, val, test, sub_pairs, val_pairs, test_pairs


def evaluate(model, inputs, target):
    """5절: 학습한 모델로 예측하고 MAE, RMSE, R², R²(로그) 를 사전으로 돌려준다.

    매개변수
        model  : fit 이 끝난 모델 (log1p(건수) 를 예측하도록 훈련됨)
        inputs : 특성 14개 데이터프레임
        target : log1p(건수) 정답
    """
    pred_log = model.predict(inputs)                 # 모델은 log1p(건수)를 예측
    true = np.expm1(target)                          # 실제 건수로 되돌리기 (expm1 = log1p 의 역함수)
    pred = np.expm1(np.clip(pred_log, 0, None))      # 예측도 건수로. 음수 예측은 0 으로 자름
    return {'MAE': mean_absolute_error(true, pred),           # 평균 절댓값 오차 (건)
            'RMSE': np.sqrt(mean_squared_error(true, pred)),  # 평균 제곱근 오차 (건). 크게 틀린 행에 더 큰 벌점
            'R2': r2_score(true, pred),                       # 건수 척도의 결정계수
            'R2_log': r2_score(target, pred_log)}             # 로그 척도의 결정계수 = model.score 와 같은 값


if __name__ == '__main__':
    df, places, P, st = load_dataset()
    print('역', len(st), '장소', st['place'].nunique(), '행', len(df))          # 639 544 99255
    print('특성', len(FEATURES), '결측', int(df[FEATURES].isna().sum().sum()))  # 14 0
    sub, val, test, sub_pairs, val_pairs, test_pairs = split_by_route(df)
    print('행 수  ', len(sub), len(val), len(test))                             # 63496 15824 19935
    print('동선 수', len(sub_pairs), len(val_pairs), len(test_pairs))           # 17928 4482 5603
    print('겹침   ', len(set(sub_pairs) & set(test_pairs)), len(set(val_pairs) & set(test_pairs)))   # 0 0
