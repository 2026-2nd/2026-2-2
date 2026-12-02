"""6 ~ 11절: 세 회귀 모델을 같은 분할·같은 지표로 비교하고 최종 모델을 고른다.

    6절  기준 모델 — StandardScaler + LinearRegression
    7절  랜덤 포레스트 — 검증 세트로 max_depth 고르기               → fig06
    8절  히스토그램 기반 부스팅 — learning_rate × max_iter 고르기   → fig07
    9절  세 모델 비교, 최종 모델 선택, 테스트 세트 한 번 평가        → fig08, fig09
    10절 학습 곡선 (훈련 동선 10 ~ 100 %)                           → fig10
    11절 순열 중요도 (테스트 세트 1만 행)                           → fig11

출력
    results/model_scores.csv  모델 × 세트(sub·val·test)의 MAE, RMSE, R², R²(로그) 9행
    results/best_model.json   최종 모델 이름과 고른 하이퍼파라미터 (recommend_routes.py 가 읽음)
    results/figures/fig06 ~ fig11

판단의 이유는 docs/DECISIONS.md 5 · 7 · 8 · 9 · 11절에 있다.
랜덤 포레스트 반복 때문에 CPU 2코어에서 몇 분 걸린다.

실행
    python src/train_models.py
"""
import json

import matplotlib
matplotlib.use('Agg')                               # 창을 띄우지 않고 파일로만 저장
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LinearRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from features import FEATURES, FIG, RESULTS, SEED, evaluate, load_dataset, split_by_route

DEPTH_LIST = [4, 8, 12, 16, 20, 24]                 # 7절: 시험할 트리 최대 깊이
RATE_LIST = [0.05, 0.1]                             # 8절: 학습률
ITER_LIST = [100, 200, 400, 800, 1600]              # 8절: 트리 수 (두 배씩)


def save(name):
    """현재 그림을 results/figures/ 에 저장하고 닫는다."""
    plt.savefig(FIG / name, dpi=150, bbox_inches='tight')
    plt.close()
    print('  저장:', name)


def make_random_forest(depth):
    """7 · 9절의 랜덤 포레스트 설정. 트리 100개, 잎 최소 5개, seed 42."""
    return RandomForestRegressor(n_estimators=100, max_depth=depth, min_samples_leaf=5,
                                 n_jobs=-1, random_state=SEED)


def make_boosting(rate, n_iter):
    """8 · 9절의 히스토그램 기반 부스팅 설정."""
    return HistGradientBoostingRegressor(learning_rate=rate, max_iter=n_iter, random_state=SEED)


def make_model(name, params):
    """best_model.json 의 이름과 하이퍼파라미터로 같은 설정의 새 모델을 만든다 (recommend_routes.py 에서 사용)."""
    if name == 'LinearRegression':
        return make_pipeline(StandardScaler(), LinearRegression())
    if name == 'RandomForest':
        return make_random_forest(params['max_depth'])
    return make_boosting(params['learning_rate'], params['max_iter'])


def main():
    FIG.mkdir(parents=True, exist_ok=True)
    df, places, P, st = load_dataset()
    sub, val, test, sub_pairs, val_pairs, test_pairs = split_by_route(df)
    sub_input, sub_target = sub[FEATURES], sub['y']      # 입력 = 특성 14개, 타깃 = log1p(건수)
    val_input, val_target = val[FEATURES], val['y']
    test_input, test_target = test[FEATURES], test['y']
    print('행 수', len(sub), len(val), len(test), '/ 동선 수', len(sub_pairs), len(val_pairs), len(test_pairs))

    # ---- 6절: 기준 모델 — 표준화 + 선형 회귀 ----
    #   StandardScaler 의 평균·표준편차는 훈련 세트로만 계산되고 검증·테스트에는 그대로 적용됨
    print('\n[6] 선형 회귀')
    lr = make_pipeline(StandardScaler(), LinearRegression())
    lr.fit(sub_input, sub_target)
    print('  sub', {k: round(v, 3) for k, v in evaluate(lr, sub_input, sub_target).items()})
    print('  val', {k: round(v, 3) for k, v in evaluate(lr, val_input, val_target).items()})
    # 훈련 점수도 낮다 = 모델이 너무 단순해 훈련 데이터조차 못 맞춤 (과소적합)

    # ---- 7절: 랜덤 포레스트 — 검증 세트로 max_depth 고르기 ----
    print('\n[7] 랜덤 포레스트 max_depth (sub R2_log, val R2_log)')
    rf_train_score, rf_val_score = [], []
    for depth in DEPTH_LIST:
        rf = make_random_forest(depth)
        rf.fit(sub_input, sub_target)
        rf_train_score.append(rf.score(sub_input, sub_target))   # score = 로그 척도 R²
        rf_val_score.append(rf.score(val_input, val_target))
        print(' ', depth, round(rf_train_score[-1], 4), round(rf_val_score[-1], 4))
    plt.plot(DEPTH_LIST, rf_train_score, marker='o', label='sub (train)')
    plt.plot(DEPTH_LIST, rf_val_score, marker='o', label='val')
    plt.xlabel('max_depth')
    plt.ylabel('R^2 (log scale)')
    plt.legend()
    save('fig06_rf_max_depth.png')
    best_depth = DEPTH_LIST[int(np.argmax(rf_val_score))]   # 검증 점수가 가장 높은 깊이
    print('  고른 max_depth', best_depth)

    # ---- 8절: 히스토그램 기반 부스팅 — 학습률 × 트리 수 ----
    print('\n[8] 부스팅 learning_rate × max_iter (sub R2_log, val R2_log)')
    hgb_results = []
    for rate in RATE_LIST:
        for n_iter in ITER_LIST:
            hgb = make_boosting(rate, n_iter)
            hgb.fit(sub_input, sub_target)
            hgb_results.append([rate, n_iter, hgb.score(sub_input, sub_target), hgb.score(val_input, val_target)])
            print(' ', rate, n_iter, round(hgb_results[-1][2], 4), round(hgb_results[-1][3], 4))
    hgb_results = pd.DataFrame(hgb_results, columns=['learning_rate', 'max_iter', 'train', 'val'])
    for rate, part in hgb_results.groupby('learning_rate'):      # 점선 = 훈련, 실선 = 검증
        plt.plot(part['max_iter'], part['train'], '--o', label=f'sub, lr={rate}')
        plt.plot(part['max_iter'], part['val'], '-o', label=f'val, lr={rate}')
    plt.xlabel('max_iter')
    plt.ylabel('R^2 (log scale)')
    plt.legend()
    save('fig07_hgb_lr_iter.png')
    best_hgb = hgb_results.loc[hgb_results['val'].idxmax()]     # 검증 점수가 가장 높은 조합
    best_rate, best_iter = float(best_hgb['learning_rate']), int(best_hgb['max_iter'])
    print('  고른 조합 learning_rate', best_rate, 'max_iter', best_iter)

    # ---- 9절: 세 모델 비교와 테스트 세트 ----
    print('\n[9] 세 모델 비교')
    models = {
        'LinearRegression': lr,
        'RandomForest': make_random_forest(best_depth),
        'HistGradientBoosting': make_boosting(best_rate, best_iter),
    }
    params = {'LinearRegression': {}, 'RandomForest': {'max_depth': best_depth},
              'HistGradientBoosting': {'learning_rate': best_rate, 'max_iter': best_iter}}
    rows = []                                            # 모델 × 세트마다 지표 한 줄 (3 × 3 = 9줄)
    for name, model in models.items():
        model.fit(sub_input, sub_target)                 # 세 모델 모두 같은 훈련 세트로 (공정한 비교)
        for split, x, y in [('sub', sub_input, sub_target), ('val', val_input, val_target),
                            ('test', test_input, test_target)]:
            rows.append({'model': name, 'split': split, **evaluate(model, x, y)})
    scores = pd.DataFrame(rows)
    print(scores.round(3).to_string())

    # 최종 모델은 검증 세트 점수로 고른다 (테스트 점수로 고르면 테스트 세트가 선택에 쓰여 버림)
    best_name = scores[scores['split'] == 'val'].set_index('model')['R2_log'].idxmax()
    best_model = models[best_name]
    print('  최종 모델:', best_name)

    test_scores = scores[scores['split'] == 'test'].set_index('model')
    fig, axs = plt.subplots(1, 3, figsize=(12, 3.5))
    for ax, metric in zip(axs, ['MAE', 'RMSE', 'R2_log']):      # MAE·RMSE 는 낮을수록, R² 는 높을수록 좋음
        ax.bar(['Linear', 'RF', 'HGB'], test_scores[metric])   # models 사전에 넣은 순서와 같음
        ax.set_title('test ' + metric)
    save('fig08_model_compare_test.png')

    # 최종 모델의 예측값과 실제값
    test_pred = best_model.predict(test_input)
    plt.scatter(test_target, test_pred, s=2, alpha=0.2)
    plt.plot([0, 7.5], [0, 7.5], color='red')            # 빨간 대각선 = 완벽한 예측
    plt.xlabel('actual log1p(trips)')
    plt.ylabel('predicted log1p(trips)')
    save('fig09_pred_vs_actual.png')
    resid = pd.DataFrame({'hour': test['hour'], 'abs_resid': np.abs(test_target - test_pred)})
    print('  시각별 평균 절댓값 잔차 (로그 척도)')
    print(resid.groupby('hour')['abs_resid'].mean().round(3).to_string())

    # ---- 10절: 학습 곡선 (훈련 동선의 일부만 써서 다시 훈련) ----
    print('\n[10] 학습 곡선 (sub R2_log, val R2_log)')
    ratios = [0.1, 0.25, 0.5, 0.75, 1.0]
    rng = np.random.default_rng(SEED)
    shuffled = rng.permutation(sub_pairs)                # 훈련 동선 순서를 섞어 둠
    for name in ['LinearRegression', best_name]:         # 기준 모델과 최종 모델
        tr_scores, va_scores = [], []
        for r in ratios:
            # 행이 아니라 동선을 잘라야 「동선 단위」 원칙이 유지됨
            part = sub[sub['pair'].isin(shuffled[:int(len(shuffled) * r)])]
            m = clone(models[name]).fit(part[FEATURES], part['y'])
            tr_scores.append(m.score(part[FEATURES], part['y']))
            va_scores.append(m.score(val_input, val_target))
        print(' ', name, np.round(tr_scores, 3), np.round(va_scores, 3))
        plt.plot(ratios, tr_scores, '--o', label=name + ' sub')
        plt.plot(ratios, va_scores, '-o', label=name + ' val')
    plt.xlabel('fraction of training pairs')
    plt.ylabel('R^2 (log scale)')
    plt.legend()
    save('fig10_learning_curve.png')

    # ---- 11절: 순열 중요도 (테스트 세트 1만 행) ----
    print('\n[11] 순열 중요도')
    part = test.sample(10000, random_state=SEED)         # 계산 시간을 줄이려고 1만 행만
    result = permutation_importance(best_model, part[FEATURES], part['y'], n_repeats=5,
                                    random_state=SEED, n_jobs=-1)
    importance = pd.Series(result.importances_mean, index=FEATURES).sort_values()
    print(importance[::-1].round(4).to_string())         # 큰 순서로 출력
    plt.barh(importance.index, importance.values)
    plt.xlabel('decrease in R^2 when shuffled')
    save('fig11_permutation_importance.png')

    # ---- 결과 저장 ----
    RESULTS.mkdir(parents=True, exist_ok=True)
    scores.to_csv(RESULTS / 'model_scores.csv', index=False)
    with open(RESULTS / 'best_model.json', 'w', encoding='utf-8') as f:
        json.dump({'model': best_name, 'params': params[best_name]}, f, ensure_ascii=False, indent=2)
    print('\n저장: results/model_scores.csv, results/best_model.json')


if __name__ == '__main__':
    main()
