"""지도용 집계 파일을 만든다.

목적
    site/index.html(결과 사이트)과 src/plot_flow_maps.py 가 읽을 작은 CSV 들을 만든다.
    모델(src/train_models.py)과는 별개이며, 여기서 만든 파일은 시각화에만 쓴다.

사용법 (저장소 맨 위 폴더에서)
    python src/build_map_data.py data/processed data/map

입력 (data/processed/)
  od_hour.csv           승차역 idx, 하차역 idx, 승차 시각(시), 건수, 이동시간 합, 누적거리 합
  stations_matched.csv  역 idx -> 호선, 역명, 위경도
출력 (data/map/)
  flows_top.csv         시간대별 상위 동선 (역 단위, 호선 통합)
  station_hour.csv      시간대별 역별 승차/하차 인원
  hourly_totals.csv     시간대별 전체 이용 건수
  network_edges.csv     노선별 역 연결선 (역 좌표의 최소신장트리로 근사)

확인할 값
    「총 이용 건수: 3000000」 이 출력되면 입력이 맞음
"""
import os, sys
import numpy as np
import pandas as pd
import networkx as nx   # 지도에 노선선을 그리기 위한 최소신장트리 계산에만 사용 (모델에는 쓰지 않음)

RAW = sys.argv[1] if len(sys.argv) > 1 else "data/processed"   # 입력 폴더
OUT = sys.argv[2] if len(sys.argv) > 2 else "data/map"         # 출력 폴더
TOP_N = 500                                              # 시간대마다 남길 상위 동선 수 (지도에 다 그리면 너무 빽빽함)
os.makedirs(OUT, exist_ok=True)

st = pd.read_csv(f"{RAW}/stations_matched.csv")          # 역 639개의 호선·이름·좌표
od = pd.read_csv(f"{RAW}/od_hour.csv")                   # 승차역 × 하차역 × 시각별 건수
print("총 이용 건수:", od.n.sum())                       # 3,000,000 확인

# ── 0. 역 → 장소(환승역 하나로) ─────────────────────────────────────
# 같은 이름(정규화 키)의 역은 환승역 하나로 묶는다. 양평처럼 동명이역은 호선별로 구분
#   src/features.py 의 1절과 같은 규칙 → 지도와 모델이 같은 장소 544개를 씀
st["place"] = st["key"]
st.loc[(st.key == "양평") & (st.line == "중앙선"), "place"] = "양평(경의중앙선)"
place = (st.groupby("place")
           .agg(name=("name", lambda s: min(s, key=len)),   # 대표 이름 = 가장 짧은 표기 ("서울역" 과 "서울" 중 "서울")
                lat=("lat", "mean"), lon=("lon", "mean"),   # 좌표 = 노선별 좌표의 평균
                lines=("line", lambda s: "·".join(sorted(set(s)))))   # 지나는 호선 목록 (예: "1호선·4호선")
           .reset_index())
idx2place = st.set_index("idx")["place"]                 # 역 번호 → 장소
od["from"] = od.a.map(idx2place)                         # 승차역 번호를 장소 이름으로
od["to"] = od.b.map(idx2place)                           # 하차역 번호를 장소 이름으로

HOURS = sorted(od.hour.unique())                         # [7, 8, 9, 17, 18, 19]
def label(h): return f"{h:02d}시"                        # 8 → "08시" (02d = 두 자리, 빈자리는 0)

# ── 1) 시간대별 상위 동선 ───────────────────────────────────────────
# 장소 단위로 다시 묶음: 호선만 다른 행(예: 1호선 서울역 → 2호선 강남, 4호선 서울역 → 2호선 강남)이 한 동선으로 합쳐짐
g = (od.groupby(["hour", "from", "to"])
       .agg(trips=("n", "sum"), sum_min=("sum_min", "sum"), sum_dist=("sum_dist", "sum"))
       .reset_index())
same = g[g["from"] == g["to"]].trips.sum()               # 같은 장소에서 타고 내린 건수 (이 데이터에서는 0건, 다른 데이터를 넣을 때를 대비한 확인)
print("같은 역 승하차(제외):", same)
g = g[g["from"] != g["to"]]                              # 출발 = 도착인 동선은 지도에 그릴 수 없어 제외
# 모든 시각을 합친 「전체」 동선도 만든다. hour = -1 을 「전체」 표시로 씀 (실제 시각과 겹치지 않는 값)
allh = g.groupby(["from", "to"])[["trips", "sum_min", "sum_dist"]].sum().reset_index()   # 모든 시각 합
allh["hour"] = -1                                        # -1 = "전체"
frames = []                                              # 시각마다 상위 TOP_N 개를 담을 목록
for h, part in pd.concat([g, allh]).groupby("hour"):     # 시각마다(전체 포함) 건수 상위 TOP_N 개
    part = part.sort_values("trips", ascending=False).head(TOP_N).copy()   # .copy(): 잘라낸 표를 수정해도 경고가 나지 않게
    part["rank"] = np.arange(1, len(part) + 1)           # 순위 1, 2, 3, …
    frames.append(part)
flows = pd.concat(frames)                                # 7개 시간대(6개 시각 + 전체) × 최대 500행
flows["avg_min"] = (flows.sum_min / flows.trips).round(1)           # 평균 이동시간(분) = 합 ÷ 건수
flows["avg_km"] = (flows.sum_dist / flows.trips / 1000).round(1)    # 평균 이동거리(km) = 합(m) ÷ 건수 ÷ 1000
P = place.set_index("place")                             # 장소 이름으로 찾는 표
for side in ["from", "to"]:                              # 출발·도착 이름과 좌표 붙이기
    flows[f"{side}_name"] = flows[side].map(P["name"])
    flows[f"{side}_lat"] = flows[side].map(P["lat"]).round(6)   # 소수점 6자리 ≈ 0.1m, 파일 크기를 줄임
    flows[f"{side}_lon"] = flows[side].map(P["lon"]).round(6)
flows["hour"] = flows.hour.map(lambda h: "전체" if h == -1 else label(h))   # 숫자 시각을 표시용 글자로
flows["id"] = flows["hour"] + ":" + flows["rank"].astype(str)       # 행 이름 (예: "08시:1"), 지도 페이지에서 행을 구분하는 키
flows = flows[["id", "hour", "rank", "from_name", "to_name", "trips", "avg_min", "avg_km",
               "from_lat", "from_lon", "to_lat", "to_lon"]]          # 필요한 열만, 이 순서로
flows.to_csv(f"{OUT}/flows_top.csv", index=False)

# ── 2) 시간대별 역별 승차/하차 ──────────────────────────────────────
b = od.groupby(["hour", "from"]).n.sum().rename("boardings")       # 승차 인원 = 그 장소에서 출발한 건수
a = od.groupby(["hour", "to"]).n.sum().rename("alightings")        # 하차 인원 = 그 장소에 도착한 건수
b.index.names = a.index.names = ["hour", "place"]                  # 두 표의 인덱스 이름을 맞춰야 옆으로 붙일 수 있음
sh = pd.concat([b, a], axis=1).fillna(0).astype(int).reset_index() # 옆으로 붙임. 한쪽만 있는 역은 0
tot = sh.groupby("place")[["boardings", "alightings"]].sum().reset_index(); tot["hour"] = -1   # 전체 시각 합
sh = pd.concat([sh, tot])                                # 시각별 행 + 전체 행
sh = sh.merge(place, on="place")                         # 이름·좌표·호선 목록 붙이기
sh["hour"] = sh.hour.map(lambda h: "전체" if h == -1 else label(h))
sh["id"] = sh["hour"] + ":" + sh["place"]                # 행 이름 (예: "08시:강남")
sh = sh[["id", "hour", "name", "lines", "lat", "lon", "boardings", "alightings"]]
sh["lat"] = sh.lat.round(6); sh["lon"] = sh.lon.round(6)
sh.to_csv(f"{OUT}/station_hour.csv", index=False)

# ── 3) 시간대별 합계 ────────────────────────────────────────────────
ht = od.groupby("hour").n.sum().reset_index()            # 시각마다 전체 건수 (6행)
ht["band"] = np.where(ht.hour < 12, "출근", "퇴근")       # 12시 이전 = 출근, 이후 = 퇴근
ht["hour"] = ht.hour.map(label)
ht.rename(columns={"n": "trips"}).to_csv(f"{OUT}/hourly_totals.csv", index=False)

# ── 4) 노선 연결선(근사): 각 호선에 속한 역들의 좌표로 최소신장트리 ──
# 실제 선로 좌표가 없으므로, 같은 호선의 역들을 「전체 길이가 가장 짧게」 잇는 선으로 노선 모양을 흉내 낸다.
# 시각화용 근사일 뿐이며 순환선(2호선)은 고리 한 곳이 끊겨 보일 수 있다.
def hav(p, q):
    """두 점 (위도, 경도) 사이 거리(km), 하버사인 공식. src/features.py 의 haversine 과 같은 계산."""
    la1, lo1, la2, lo2 = map(np.radians, [p[0], p[1], q[0], q[1]])   # 도 → 라디안
    d = np.sin((la2 - la1) / 2) ** 2 + np.cos(la1) * np.cos(la2) * np.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * np.arcsin(np.sqrt(d))              # 6371 = 지구 반지름(km)
edges = []                                               # [호선, 위도1, 경도1, 위도2, 경도2] 목록
for line, part in st.groupby("line"):                    # 호선마다
    pts = part.groupby("place")[["lat", "lon"]].mean()   # 그 호선이 지나는 장소들의 좌표
    if len(pts) < 2: continue                            # 역이 하나면 선을 그릴 수 없음
    G = nx.Graph()                                       # 역끼리 모두 잇고 거리를 무게로 (완전 그래프)
    names = list(pts.index)
    for i in range(len(names)):                          # 모든 역 쌍 (i < j) 에 선을 하나씩
        for j in range(i + 1, len(names)):
            G.add_edge(names[i], names[j], w=hav(pts.loc[names[i]].values, pts.loc[names[j]].values))
    # 모든 역을 가장 짧은 총거리로 잇는 선들만 남김 = 실제 노선 모양과 비슷한 골격
    for u, v in nx.minimum_spanning_tree(G, weight="w").edges():
        edges.append([line, round(P.loc[u, "lat"], 6), round(P.loc[u, "lon"], 6),
                      round(P.loc[v, "lat"], 6), round(P.loc[v, "lon"], 6)])
ne = pd.DataFrame(edges, columns=["line", "lat1", "lon1", "lat2", "lon2"])
ne.insert(0, "id", np.arange(len(ne)))                   # 맨 앞에 행 번호 열 추가
ne.to_csv(f"{OUT}/network_edges.csv", index=False)

for f in os.listdir(OUT):                                # 만든 파일의 크기와 행 수 확인
    print(f, os.path.getsize(f"{OUT}/{f}") // 1024, "KB", len(pd.read_csv(f"{OUT}/{f}")), "rows")
