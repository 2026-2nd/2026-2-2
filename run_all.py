"""저장소의 분석 전체를 순서대로 실행한다.

    python run_all.py                 # 기본: 테스트 → 탐색적 분석 → 모델 비교 → 노선 후보 → 지도 그림
    python run_all.py --list          # 단계 목록만 보기
    python run_all.py --only train    # 한 단계만 (키는 --list 참고, 쉼표로 여러 개)
    python run_all.py --from-raw data/raw/<합성데이터>.zip   # 원본 ZIP 부터 집계 파일을 다시 만든 뒤 전체 실행

data/processed/, data/map/ 이 저장소에 있으므로 기본 실행에는 원본이 필요 없다.
각 단계는 저장소 맨 위 폴더를 기준으로 실행되며, 한 단계가 실패하면 거기서 멈춘다.
"""
import argparse
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PY = sys.executable                                  # 지금 실행 중인 파이썬 (가상환경이면 그 파이썬)

# (키, 설명, 명령) — 기본 실행 순서
STEPS = [
    ('test', '테스트 (데이터·분할·누수 점검)', [PY, '-m', 'unittest', 'discover', '-s', 'tests', '-v']),
    ('eda', '탐색적 분석 그래프 fig01 ~ fig05', [PY, 'src/eda_figures.py']),
    ('train', '세 모델 비교·최종 모델 선택 fig06 ~ fig11, model_scores.csv', [PY, 'src/train_models.py']),
    ('routes', '신규 직결 노선 후보와 노선 축 fig12 ~ fig13, 후보·축 CSV', [PY, 'src/recommend_routes.py']),
    ('maps', '배경 지도 위 동선·노선 후보 그림 fig14 ~ fig15 (인터넷이 없으면 배경 없이)', [PY, 'src/plot_flow_maps.py']),
]
# 원본 ZIP 부터 다시 만들 때 앞에 붙는 단계 (ZIP 경로는 --from-raw 로 받음)
RAW_STEPS = [
    ('aggregate', '원본 ZIP → data/processed/ 집계', [PY, 'src/aggregate_raw.py', '<ZIP>', 'data/processed']),
    ('match', '역 좌표 매칭', [PY, 'src/match_stations.py', 'data/processed', 'data/raw']),
    ('mapdata', '지도용 집계 → data/map/', [PY, 'src/build_map_data.py', 'data/processed', 'data/map']),
]


def main():
    ap = argparse.ArgumentParser(description='분석 전체 실행')
    ap.add_argument('--list', action='store_true', help='단계 목록만 출력')
    ap.add_argument('--only', help='실행할 단계 키 (쉼표로 여러 개)')
    ap.add_argument('--from-raw', metavar='ZIP', help='원본 합성데이터 ZIP 경로. 주면 집계부터 다시 만듦')
    args = ap.parse_args()

    steps = list(STEPS)
    if args.from_raw:
        steps = [(k, d, [args.from_raw if c == '<ZIP>' else c for c in cmd]) for k, d, cmd in RAW_STEPS] + steps

    if args.list:
        for key, desc, cmd in RAW_STEPS + STEPS:
            print(f'{key:10s} {desc}\n{"":10s} {" ".join(c if c != PY else "python" for c in cmd)}')
        return
    if args.only:
        keys = [k.strip() for k in args.only.split(',')]
        known = {k for k, _, _ in RAW_STEPS + STEPS}
        unknown = [k for k in keys if k not in known]
        if unknown:
            sys.exit(f'모르는 단계: {unknown}. python run_all.py --list 로 확인하세요.')
        steps = [s for s in steps if s[0] in keys]

    start = time.time()
    for key, desc, cmd in steps:
        print(f'\n===== [{key}] {desc}', flush=True)
        t = time.time()
        code = subprocess.call(cmd, cwd=ROOT)
        if code != 0:
            sys.exit(f'\n[{key}] 단계에서 실패했습니다 (종료 코드 {code}).')
        print(f'----- [{key}] 끝 ({time.time() - t:.0f}초)', flush=True)
    print(f'\n전체 완료 ({time.time() - start:.0f}초). 결과: results/, results/figures/')


if __name__ == '__main__':
    main()
