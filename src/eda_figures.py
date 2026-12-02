"""2절 탐색적 분석: 그래프 fig01 ~ fig05 를 results/figures/ 에 저장한다.

    fig01 승차 시각별 이용 건수      fig02 일별 이용 건수
    fig03 타깃 분포와 log1p 변환     fig04 거리와 이동 건수
    fig05 특성 14개 + 타깃의 상관계수

판단의 이유(특이한 날을 빼지 않은 이유, 타깃 변환)는 docs/DECISIONS.md 2절에 있다.

실행
    python src/eda_figures.py
"""
import matplotlib
matplotlib.use('Agg')                               # 창을 띄우지 않고 파일로만 저장 (터미널에서도 실행됨)
import matplotlib.pyplot as plt
import pandas as pd

from features import DATA, FEATURES, FIG, SEED, load_dataset


def save(name):
    """현재 그림을 results/figures/ 에 저장하고 닫는다."""
    plt.savefig(FIG / name, dpi=150, bbox_inches='tight')
    plt.close()
    print('  저장:', name)


def main():
    FIG.mkdir(parents=True, exist_ok=True)
    df, places, P, st = load_dataset()

    # ---- 승차 시각별 이용 건수 (출근은 08시, 퇴근은 18시가 가장 많음) ----
    hourly = df.groupby('hour')['trips'].sum()
    print('시각별 건수 합', int(hourly.sum()), '(원본 행 수 3,000,000 과 같아야 함)')
    plt.bar(hourly.index.astype(str), hourly.values)    # 시각을 글자로 바꿔 막대 사이 빈칸 없이 그림
    plt.xlabel('boarding hour')
    plt.ylabel('trips')
    save('fig01_hourly_trips.png')

    # ---- 일별 이용 건수 ----
    daily = pd.read_csv(DATA / 'daily_counts.csv')      # 날짜별 이용 건수 (66일)
    plt.figure(figsize=(10, 3))
    plt.plot(pd.to_datetime(daily['date']), daily['n'], marker='o', markersize=3)
    plt.xlabel('date')
    plt.ylabel('trips per day')
    save('fig02_daily_trips.png')
    # 중앙값의 60 % 보다 적은 날 = 공휴일이나 특이한 날 → 6/3, 7/17, 8/10, 8/17. 66일을 합쳐 쓰므로 제외하지 않음
    low = daily[daily['n'] < daily['n'].median() * 0.6]
    print('이용이 크게 적은 날', ', '.join(low['date']))

    # ---- 타깃 분포와 log1p 변환 (중앙값 16, 평균 30.2, 최댓값 1,573) ----
    print(df['trips'].describe().round(1).to_string())
    fig, axs = plt.subplots(1, 2, figsize=(10, 3.5))
    axs[0].hist(df['trips'], bins=80)                   # 원래 건수 → 왼쪽에 몰리고 오른쪽 꼬리가 긺
    axs[0].set_xlabel('trips')
    axs[1].hist(df['y'], bins=50)                       # 변환한 타깃 → 고르게 퍼짐
    axs[1].set_xlabel('log1p(trips)')
    save('fig03_target_dist.png')

    # ---- 거리와 이동 건수 ----
    sample = df.sample(5000, random_state=SEED)         # 점이 너무 많으면 겹쳐서 안 보이므로 5,000행만
    plt.scatter(sample['dist_km'], sample['y'], s=3, alpha=0.3)
    plt.xlabel('straight distance (km)')
    plt.ylabel('log1p(trips)')
    plt.xlim(0, 40)                                     # 40km 넘는 동선은 드물어 잘라서 봄
    save('fig04_distance_vs_trips.png')

    # ---- 특성끼리의 상관계수 (직선 관계만 봄 → 11절 순열 중요도와 비교) ----
    corr = df[FEATURES + ['y']].corr()                  # 피어슨 상관계수 행렬 (15 × 15)
    print('타깃과의 상관계수')
    print(corr['y'].round(2).sort_values().to_string())
    plt.figure(figsize=(7, 6))
    plt.imshow(corr, cmap='coolwarm', vmin=-1, vmax=1)
    plt.xticks(range(len(corr)), corr.columns, rotation=90)
    plt.yticks(range(len(corr)), corr.columns)
    plt.colorbar()
    save('fig05_feature_corr.png')


if __name__ == '__main__':
    main()
