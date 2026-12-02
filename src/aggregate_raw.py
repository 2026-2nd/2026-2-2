"""원본 합성데이터(ZIP 안의 월별 CSV 3개)를 지도·모델용 집계 파일로 줄인다.

목적
    원본은 한 행 = 한 사람의 한 번 이동(300만 행)이라 그대로 쓰기엔 크다.
    「승차역 → 하차역 × 승차 시각(시)」 단위로 묶어 건수와 합계만 남기면
    약 11만 행으로 줄어들고, 이후 분석·지도 스크립트는 이 집계 파일만 읽는다.

사용법 (저장소 맨 위 폴더에서)
    python src/aggregate_raw.py data/raw/<합성데이터>.zip data/processed

입력 (원본 CSV 의 열)
    이용일자, 요일, 승차시각, 승차호선, 승차역, 하차호선, 하차역, 이동시간_분, 누적거리, 시간대구분

출력
    data/processed/stations_in_trips.csv  (idx, line, name)                    역 639개
    data/processed/od_hour.csv            (a, b, hour, n, sum_min, sum_dist)   109,558행
    data/processed/daily_counts.csv       (date, dow, n)                        66일

쓰지 않는 원본 열
    시간대구분(출근/퇴근) → 승차 시각(시)으로 알 수 있어 따로 저장하지 않음

확인할 값
    「행 수: 3000000」, 「역: 639 OD×시간: 109558」 이 출력되면 정상
"""
import io, os, sys, zipfile   # io: 메모리 속 파일, zipfile: ZIP 안의 CSV 읽기
import pandas as pd           # 표(데이터프레임) 다루기

# ── 0. 입력·출력 경로 ───────────────────────────────────────────────
# 명령줄 인자: sys.argv[0] 은 스크립트 이름, [1] = 원본 ZIP(또는 CSV 폴더), [2] = 출력 폴더
# 출력 폴더를 주지 않으면 기본값 data/processed 를 쓴다
src, out = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "data/processed")
os.makedirs(out, exist_ok=True)   # 출력 폴더가 없으면 만듦 (이미 있으면 그대로 둠)


# ── 1. 원본 CSV 읽기 ────────────────────────────────────────────────
def frames():
    """원본 CSV 를 하나씩 데이터프레임으로 돌려준다 (ZIP 이든 폴더든).

    반환
        월별 CSV 하나에 해당하는 데이터프레임을 차례로 돌려주는 제너레이터.
        yield 를 쓰면 세 파일을 한꺼번에 메모리에 올리지 않고 하나씩 넘길 수 있다.
    """
    if zipfile.is_zipfile(src):                        # 인자가 ZIP 파일이면 압축을 풀지 않고 바로 읽음
        with zipfile.ZipFile(src) as z:
            for n in sorted(z.namelist()):            # 파일 이름순 정렬 → 6월, 7월, 8월 순서
                if n.lower().endswith(".csv"):        # CSV 가 아닌 파일(설명서 등)은 건너뜀
                    # z.read(n) 은 바이트 → io.BytesIO 로 감싸 파일처럼 pandas 에 넘김
                    yield pd.read_csv(io.BytesIO(z.read(n)), encoding="utf-8")
    else:                                             # 인자가 폴더면 폴더 안의 CSV 를 읽음
        for n in sorted(os.listdir(src)):
            if n.lower().endswith(".csv"):
                yield pd.read_csv(os.path.join(src, n), encoding="utf-8")


df = pd.concat(frames(), ignore_index=True)           # 세 달을 위아래로 이어 한 표로 (행 번호는 새로 매김)
print("행 수:", len(df))                              # 3,000,000 이어야 함 (6월 1,049,691 + 7월 1,057,386 + 8월 892,923)

# ── 2. 역 번호 매기기 ───────────────────────────────────────────────
# 역 이름을 "호선|역명" 으로 만든다. 같은 역명이라도 호선이 다르면 다른 역으로 본다
# (예: "1호선|서울역" 과 "4호선|서울역"). 환승역을 한 장소로 묶는 일은 src/features.py 에서 따로 함
df["from"] = df["승차호선"] + "|" + df["승차역"]
df["to"] = df["하차호선"] + "|" + df["하차역"]
# 역 번호는 데이터에 처음 나온 순서(승차역, 하차역 순)
#   df[["from", "to"]].to_numpy().ravel() → [행1 승차, 행1 하차, 행2 승차, …] 한 줄로 펼침
#   pd.unique → 처음 나온 순서를 지키며 중복 제거 (set 은 순서가 바뀌므로 쓰지 않음)
order = pd.unique(df[["from", "to"]].to_numpy().ravel())
idx = {k: i for i, k in enumerate(order)}              # 역 이름 → 번호 (0, 1, 2, …) 사전
# 역 목록 표: 번호, 호선, 역명. split("|", 1) 의 1 은 「첫 번째 | 에서만 자름」
st = pd.DataFrame({"idx": range(len(order)), "line": [k.split("|")[0] for k in order],
                   "name": [k.split("|", 1)[1] for k in order]})
st.to_csv(f"{out}/stations_in_trips.csv", index=False)   # 역 목록 저장 (639행). index=False: 행 번호는 저장하지 않음

# ── 3. 동선 × 시각으로 묶기 ─────────────────────────────────────────
df["a"] = df["from"].map(idx); df["b"] = df["to"].map(idx)   # 승차역 번호 a, 하차역 번호 b (긴 문자열 대신 정수로)
df["hour"] = df["승차시각"].str[:2].astype(int)          # "08:30:00" → 앞 두 글자 "08" → 정수 8 (5분 단위 → 시 단위)
# 승차역 · 하차역 · 시각이 같은 행을 묶어 건수와 합계를 구함
#   agg(새 열 이름=(원래 열, 계산 방법)) 형식. "size" 는 행 수, "sum" 은 합
#   평균 대신 합을 저장하는 이유: 나중에 여러 행(예: 호선만 다른 역)을 다시 합칠 때
#   합은 그대로 더하면 되지만 평균은 건수로 가중해야 해서 번거롭다
od = (df.groupby(["a", "b", "hour"])
        .agg(n=("이동시간_분", "size"),                  # 건수 = 이 동선·시각의 이동 횟수 (66일 합) → 모델의 타깃
             sum_min=("이동시간_분", "sum"),             # 이동시간 합(분) → 평균 이동시간 = sum_min / n
             sum_dist=("누적거리", "sum"))               # 누적거리 합(m) → 평균 이동거리 = sum_dist / n
        .reset_index())                                  # 묶음 기준(a, b, hour)을 다시 일반 열로
od.to_csv(f"{out}/od_hour.csv", index=False)             # 109,558행

# ── 4. 날짜별 건수 ──────────────────────────────────────────────────
# 날짜별 건수 (공휴일 등 특이한 날 확인용). src/eda_figures.py 의 일별 그래프(fig02)에 쓰임
#   groupby(...).size() → 날짜·요일마다 행 수, rename("n") → 열 이름을 n 으로
#   rename(columns=...) → 한글 열 이름을 영어로 바꿔 저장
df.groupby(["이용일자", "요일"]).size().rename("n").reset_index() \
  .rename(columns={"이용일자": "date", "요일": "dow"}).to_csv(f"{out}/daily_counts.csv", index=False)
print("역:", len(st), "OD×시간:", len(od))               # 역: 639 OD×시간: 109558
