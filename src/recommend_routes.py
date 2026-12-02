"""12 · 13절: 최종 모델의 예측 수요로 신규 직결 노선 후보를 고르고, k-평균으로 노선 축으로 묶는다.

    12절 후보 고르기
        1) 최종 모델로 모든 동선의 시각별 수요를 예측해 6개 시각의 합 pred_trips(66일 합)를 구함
        2) saving_min = 평균 이동시간 − 직선거리 / 기준 속도 (기준 속도 = 환승 없는 동선 중 빠른 쪽 25 % 의 속도)
        3) score = pred_trips × saving_min (66일 동안 줄어드는 총 이동시간, 인·분)
        4) A → B 와 B → A 를 한 구간으로 합침
        5) 환승이 필요한(same_line = 0) 3km 이상 구간 중 점수 상위 300개
    13절 노선 축으로 묶기
        후보 300개를 양 끝 역 위도·경도 4개로 표준화 → KMeans, k = 2 ~ 12 중 Kneedle 식으로 고름   → fig12, fig13

입력
    results/best_model.json (train_models.py 가 저장한 최종 모델 이름과 하이퍼파라미터)
    → 같은 설정·같은 seed 로 훈련 세트에 다시 훈련하므로 train_models.py 의 최종 모델과 예측이 같다.
출력
    results/new_route_candidates.csv  후보 구간 300개 (corridor 열 = 노선 축 번호)
    results/new_route_corridors.csv   노선 축 요약 (k 행)
    results/figures/fig12, fig13

판단의 이유(기준 속도, 3km 하한, 상위 300개, k)는 docs/DECISIONS.md 12 · 13절에 있다.

실행
    python src/recommend_routes.py      (train_models.py 를 먼저 실행)
"""
import json
import sys

import matplotlib
matplotlib.use('Agg')                               # 창을 띄우지 않고 파일로만 저장
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler

from features import FEATURES, FIG, RESULTS, SEED, load_dataset, split_by_route
from train_models import make_model

MIN_DIST_KM = 3                                     # 이보다 가까운 구간은 후보에서 뺌
N_CANDIDATES = 300                                  # 후보 구간 수
K_RANGE = np.arange(2, 13)                          # 시험할 노선 축 수 2 ~ 12


def save(name):
    """현재 그림을 results/figures/ 에 저장하고 닫는다."""
    plt.savefig(FIG / name, dpi=150, bbox_inches='tight')
    plt.close()
    print('  저장:', name)


def main():
    FIG.mkdir(parents=True, exist_ok=True)
    best_path = RESULTS / 'best_model.json'
    if not best_path.exists():
        sys.exit('results/best_model.json 이 없습니다. 먼저 python src/train_models.py 를 실행하세요.')
    best = json.loads(best_path.read_text(encoding='utf-8'))

    df, places, P, st = load_dataset()
    sub, val, test, sub_pairs, val_pairs, test_pairs = split_by_route(df)
    best_model = make_model(best['model'], best['params'])
    best_model.fit(sub[FEATURES], sub['y'])              # train_models.py 의 최종 모델과 같은 설정·데이터·seed
    print('최종 모델', best['model'], best['params'])

    # ---- 12절: 후보 동선 점수 ----
    # 1) 모든 행의 수요를 최종 모델로 예측해 건수로 되돌림 (훈련·검증·테스트 동선 모두)
    df['pred_trips'] = np.expm1(np.clip(best_model.predict(df[FEATURES]), 0, None))
    # 2) 시각을 합쳐 동선(출발 → 도착) 단위로. 시각마다 같은 값인 열은 'first' 로 하나만
    route = df.groupby(['o', 'd']).agg(pred_trips=('pred_trips', 'sum'), trips=('trips', 'sum'),
                                       sum_min=('sum_min', 'sum'), dist_km=('dist_km', 'first'),
                                       same_line=('same_line', 'first'),
                                       o_lat=('o_lat', 'first'), o_lon=('o_lon', 'first'),
                                       d_lat=('d_lat', 'first'), d_lon=('d_lon', 'first')).reset_index()
    route['avg_min'] = route['sum_min'] / route['trips']         # 지금 걸리는 평균 시간(분)
    route['speed'] = route['dist_km'] / route['avg_min']         # 직선거리 기준 속도(km/분)
    # 3) 기준 속도 = 환승 없는 동선 가운데 빠른 쪽 25 % 의 속도 (직결 노선이 생기면 낼 수 있는 속도로 가정)
    ref_speed = route.loc[route['same_line'] == 1, 'speed'].quantile(0.75)
    # 4) 직결 시 1회에 줄일 수 있는 시간 (음수는 0: 이미 충분히 빠른 동선)
    route['saving_min'] = (route['avg_min'] - route['dist_km'] / ref_speed).clip(lower=0)
    route['score'] = route['pred_trips'] * route['saving_min']   # 66일 동안 줄어드는 총 이동시간(인·분)
    print('기준 속도 (km/분):', round(ref_speed, 3))             # 약 0.37 km/분 ≈ 시속 22km

    # 5) 노선은 양방향이므로 A → B 와 B → A 를 한 구간으로. 서쪽(경도가 작은) 역을 a 로
    west_first = route['o_lon'] <= route['d_lon']
    route['a'] = np.where(west_first, route['o'], route['d'])
    route['b'] = np.where(west_first, route['d'], route['o'])
    seg = route.groupby(['a', 'b']).agg(pred_trips=('pred_trips', 'sum'), trips=('trips', 'sum'),
                                        score=('score', 'sum'), dist_km=('dist_km', 'first'),
                                        same_line=('same_line', 'first')).reset_index()
    seg['saving_min'] = seg['score'] / seg['pred_trips']         # 이용 건수로 가중한 평균 절약 시간
    for side in ['a', 'b']:                                      # 양 끝 역의 이름과 좌표
        seg[side + '_name'] = seg[side].map(P['name'])
        seg[side + '_lat'] = seg[side].map(P['lat'])
        seg[side + '_lon'] = seg[side].map(P['lon'])

    # 6) 환승이 필요하고 3km 이상인 구간 중 점수 상위 300개
    cand = (seg[(seg['same_line'] == 0) & (seg['dist_km'] >= MIN_DIST_KM)]
            .sort_values('score', ascending=False).head(N_CANDIDATES).copy())
    print('전체 구간', len(seg), '/ 후보', len(cand))
    print(cand[['a_name', 'b_name', 'pred_trips', 'trips', 'dist_km', 'saving_min', 'score']]
          .head(10).round(1).to_string(index=False))

    # ---- 13절: 엘보우 방법으로 k 고르기 ----
    coords = cand[['a_lat', 'a_lon', 'b_lat', 'b_lon']]          # 구간의 양 끝 좌표 네 개
    coords_scaled = StandardScaler().fit_transform(coords)       # k-평균은 거리를 쓰므로 스케일을 맞춤
    inertia = []
    for k in K_RANGE:
        km = KMeans(n_clusters=k, random_state=SEED)
        km.fit(coords_scaled)
        inertia.append(km.inertia_)
    plt.plot(K_RANGE, inertia, marker='o')
    plt.xlabel('k')
    plt.ylabel('inertia')
    save('fig12_kmeans_elbow.png')
    # Kneedle: k 와 이너셔를 0 ~ 1 로 정규화하고 (1 - 이너셔) - k 가 가장 큰 곳 = 꺾이는 곳
    f = np.array(inertia)
    x_n = (K_RANGE - K_RANGE.min()) / (K_RANGE.max() - K_RANGE.min())
    y_n = (f - f.min()) / (f.max() - f.min())
    best_k = int(K_RANGE[np.argmax((1 - y_n) - x_n)])
    print('고른 k =', best_k)

    # ---- 13절: 노선 축마다 대표 구간과 총점 ----
    km = KMeans(n_clusters=best_k, random_state=SEED)
    cand['corridor'] = km.fit_predict(coords_scaled)             # 후보 구간마다 노선 축 번호
    summary = []
    for c, part in cand.groupby('corridor'):
        top = part.loc[part['score'].idxmax()]                   # 축 안에서 점수가 가장 큰 구간 = 대표
        summary.append({'corridor': c, 'end_1': top['a_name'], 'end_2': top['b_name'], 'n_segments': len(part),
                        'pred_trips': part['pred_trips'].sum(),
                        'saved_person_min': part['score'].sum(),
                        'avg_saving_min': np.average(part['saving_min'], weights=part['pred_trips'])})
    summary = pd.DataFrame(summary).sort_values('saved_person_min', ascending=False)
    print(summary.round(1).to_string(index=False))

    plt.figure(figsize=(8, 7))
    plt.scatter(places['lon'], places['lat'], s=3, color='lightgray')      # 모든 역을 회색 점으로 (배경)
    for c, part in cand.groupby('corridor'):
        color = plt.cm.tab10(c % 10)
        for _, r in part.iterrows():                                        # 후보 구간은 가는 선
            plt.plot([r['a_lon'], r['b_lon']], [r['a_lat'], r['b_lat']], color=color, alpha=0.3, linewidth=0.8)
        top = part.loc[part['score'].idxmax()]                              # 대표 구간은 굵은 선
        plt.plot([top['a_lon'], top['b_lon']], [top['a_lat'], top['b_lat']], color=color, linewidth=3,
                 label=f'axis {c}')
    plt.xlim(126.75, 127.25)                                                # 서울 도심권
    plt.ylim(37.40, 37.72)
    plt.gca().set_aspect(1 / np.cos(np.radians(37.55)))  # 위도 37.5도에서 경도·위도 1도의 실제 길이 비율
    plt.legend()
    plt.xlabel('longitude')
    plt.ylabel('latitude')
    save('fig13_new_route_corridors.png')

    # ---- 결과 저장 ----
    cand.to_csv(RESULTS / 'new_route_candidates.csv', index=False)
    summary.to_csv(RESULTS / 'new_route_corridors.csv', index=False)
    print('저장: results/new_route_candidates.csv, results/new_route_corridors.csv')


if __name__ == '__main__':
    main()
