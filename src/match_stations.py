"""합성데이터 역명(호선|역명)을 철도데이터포털 역사정보 위경도와 매칭한다.

목적
    합성데이터에는 역 이름만 있고 좌표가 없다. 지도에 그리고 거리·도심 거리 특성을 만들려면
    역마다 위도·경도가 필요하므로, 전국도시철도역사정보표준데이터(2026-06-30 기준)와 역 이름으로 맞춘다.

사용법 (저장소 맨 위 폴더에서)
    python src/match_stations.py data/processed data/raw

입력
    data/processed/stations_in_trips.csv  합성데이터에 나온 역 639개 (idx, line, name)   ← aggregate_raw.py 가 만듦
    data/raw/kric_stations.csv            역사정보 엑셀에서 6개 열(역번호, 역사명, 노선명, 역위도, 역경도, 운영기관명)을 저장한 CSV

출력
    data/processed/stations_matched.csv   (idx, line, name, key, lat, lon)  639행

확인할 값
    「매칭: 639 / 639」 가 출력되고 그 아래 매칭 안 된 역 목록이 비어 있으면 정상
"""
import re, sys          # re: 정규표현식(괄호 부기명 지우기), sys: 명령줄 인자
import pandas as pd

PROC = sys.argv[1] if len(sys.argv) > 1 else "data/processed"   # 집계 파일 폴더 (역 목록을 읽고 결과를 씀)
RAW = sys.argv[2] if len(sys.argv) > 2 else "data/raw"          # 원본 폴더 (역사정보 CSV 를 읽음)


# ── 1. 역 이름 정규화 ───────────────────────────────────────────────
def norm(s: str) -> str:
    """역 이름을 비교하기 쉽게 정리한다.

    두 자료의 표기가 조금씩 달라(예: "강변(동서울터미널)" 과 "강변", "서울역" 과 "서울")
    그대로 비교하면 매칭이 안 되므로, 같은 규칙으로 정리한 이름(key)끼리 비교한다.

    예
        "강변(동서울터미널)" → "강변",  "서울역" → "서울"
    """
    s = str(s).strip()                     # 앞뒤 공백 제거 (str() 은 결측값 NaN 이 섞여도 오류 없이 처리하려고)
    s = re.sub(r"\(.*?\)", "", s)          # 괄호 부기명 제거. .*? 는 가장 짧게 맞춤 → 괄호가 두 개여도 각각 지움
    s = s.replace("·", ".").replace(" ", "")   # 가운뎃점은 마침표로 통일, 띄어쓰기 제거
    if s.endswith("역") and len(s) > 2:    # 끝의 "역" 제거. 단 두 글자 이름은 "역" 까지가 이름일 수 있어 유지
        s = s[:-1]
    return s


# ── 2. 두 자료 읽기 ─────────────────────────────────────────────────
trips = pd.read_csv(f"{PROC}/stations_in_trips.csv")      # 합성데이터에 나온 역 639개
# 역사정보 CSV: 엑셀에서 6개 열만 뽑아 저장한 파일 (역명에 쉼표가 있는 행은 큰따옴표로 감싸 저장됨)
#   열 이름을 영어로 바꾸고, 운영기관명은 쓰지 않으므로 버림
kric = pd.read_csv(f"{RAW}/kric_stations.csv", dtype=str)        # dtype=str: 역번호 "0326" 의 앞자리 0 을 지키려고 글자로 읽음
kric.columns = ["code", "name", "line", "lat", "lon", "operator"]
kric = kric[["code", "name", "line", "lat", "lon"]]
kric["lat"] = pd.to_numeric(kric.lat, errors="coerce"); kric["lon"] = pd.to_numeric(kric.lon, errors="coerce")
kric = kric.dropna(subset=["lat", "lon"])                # 좌표가 없는 행 제거
kric = kric[(kric.lat > 33) & (kric.lat < 39)]           # 한국 범위(위도 33 ~ 39도)를 벗어난 잘못된 좌표 제거
kric["key"] = kric["name"].map(norm)                      # 비교용 이름

# ── 3. 수도권 역만 남기고 이름별 좌표 ───────────────────────────────
# 같은 이름이 여러 지역에 있을 수 있으므로(예: 수도권 밖 동명역) 수도권 범위로 제한
#   위도 36.7 ~ 38.3, 경도 126.3 ~ 127.9 ≈ 천안·춘천·인천 공항을 포함하는 사각형
metro = kric[(kric.lat.between(36.7, 38.3)) & (kric.lon.between(126.3, 127.9))]
# 이름(key)별 평균 좌표. 환승역은 노선마다 좌표가 조금씩 달라 평균을 대표 좌표로 씀
by_name = metro.groupby("key")[["lat", "lon"]].mean()   # 이름별 좌표 (환승역은 노선별 좌표의 평균)

# ── 4. 이름으로 매칭 + 수동 보정 3건 ────────────────────────────────
trips["key"] = trips["name"].map(norm)                   # 합성데이터 역 이름도 같은 규칙으로 정리
manual = {  # 표기 차이 수동 보정 (정리해도 이름이 다른 경우)
    "서해구청": "서구청",      # 인천2호선 서구청역의 합성데이터 표기
}
trips["key"] = trips["key"].replace(manual)
# 왼쪽 조인(how="left"): 합성데이터 역 639개는 모두 남기고, 좌표를 찾은 역에만 lat·lon 을 붙임
#   right_index=True → by_name 의 인덱스(key)와 trips 의 key 열을 맞춤
out = trips.merge(by_name, left_on="key", right_index=True, how="left")   # 이름으로 좌표 붙이기
# 역사정보 파일에서 좌표가 다른 동명역(경북 봉화 양원역)으로 들어가 있어 수동 입력 (중랑구 경의중앙선 양원역, 지도 기준 근삿값)
fix = {"양원": (37.6066, 127.1079)}
for k, (la, lo) in fix.items():
    out.loc[out.key == k, ["lat", "lon"]] = (la, lo)     # key 가 "양원" 인 행의 lat·lon 두 칸을 한 번에 바꿈
# 이름이 같지만 위치가 크게 다른 역(양평: 5호선 영등포구 vs 경의중앙선 양평군)은 노선으로 구분
#   위의 이름별 평균을 그대로 쓰면 두 역의 중간(엉뚱한 곳)이 되므로, 노선이 같은 역사정보 행의 좌표로 덮어씀
#   (합성데이터 호선 이름, 역사정보 노선 이름) 짝: 합성데이터는 "중앙선", 역사정보는 "경의중앙선" 으로 표기
for trip_line, kric_line in [("5호선", "5호선"), ("중앙선", "경의중앙선")]:
    ref = metro[(metro.key == "양평") & (metro.line == kric_line)][["lat", "lon"]].iloc[0]   # 해당 노선 양평역 첫 행
    out.loc[(out.key == "양평") & (out.line == trip_line), ["lat", "lon"]] = (ref.lat, ref.lon)

# ── 5. 결과 확인과 저장 ─────────────────────────────────────────────
miss = out[out.lat.isna()]                                # 매칭 안 된 역 (좌표가 여전히 NaN)
print("매칭:", out.lat.notna().sum(), "/", len(out))      # 639 / 639 이어야 함
print(miss[["idx", "line", "name", "key"]].to_string())   # 매칭 안 된 역 목록 (비어 있어야 함)
out.to_csv(f"{PROC}/stations_matched.csv", index=False)
