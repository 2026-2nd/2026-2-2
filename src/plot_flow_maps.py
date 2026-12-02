"""시간대별 상위 동선(fig14)과 신규 노선 후보(fig15)를 배경 지도 위에 그린다.

목적
    보고서·발표에 바로 쓸 수 있는 정적 지도 그림을 만든다.
    배경 지도는 CARTO(OpenStreetMap 기반) 타일을 인터넷에서 받아 깔고, 한 번 받은 타일은 저장해 두고 다시 쓴다.
    인터넷이 없거나 --no-basemap 을 주면 배경 없이 노선 골격(근사) 위에 그린다.
    (같은 내용을 확대·이동하며 보려면 src/serve_site.py 로 결과 사이트를 띄운다)

사용법 (저장소 맨 위 폴더에서)
    python src/plot_flow_maps.py                 # 배경 지도 포함
    python src/plot_flow_maps.py --no-basemap    # 배경 없이 (인터넷 불필요)

입력
    data/map/flows_top.csv              시간대별 상위 동선 (src/build_map_data.py)
    data/map/network_edges.csv          노선별 역 연결선 (배경 없을 때의 골격)
    results/new_route_candidates.csv    신규 노선 후보 300개와 노선 축 번호 (src/recommend_routes.py)
출력
    results/figures/fig14_flow_map_by_hour.png       07 ~ 19시 6칸 동선 지도
    results/figures/fig15_new_route_corridors_map.png 노선 축별 후보 구간 지도
    data/map/tile_cache/                             받은 배경 타일 (저장소에는 올리지 않음)

좌표 계산
    웹 지도와 같은 웹 메르카토르 좌표로 바꿔 그린다. 위도·경도를 그대로 쓰면 배경 타일과 조금씩 어긋나기 때문.
"""
import argparse, io, math, os, sys, urllib.request
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")              # 화면 없이 파일로만 저장 (터미널·서버에서도 실행되도록)
import matplotlib.pyplot as plt
import matplotlib.image as mpimg

EXTENT = (126.75, 127.25, 37.40, 37.72)   # 그릴 범위: 경도 최소·최대, 위도 최소·최대 (서울 도심권)
TILE_URLS = [                             # 앞의 주소에서 못 받으면 다음 주소로
    "https://a.basemaps.cartocdn.com/light_all/{z}/{x}/{y}.png",   # 밝은 지도 (데이터 선이 잘 보임)
    "https://tile.openstreetmap.org/{z}/{x}/{y}.png",               # 기본 OpenStreetMap
]
CREDIT = "Basemap © OpenStreetMap contributors © CARTO"


# ── 1. 좌표 변환 ────────────────────────────────────────────────────
def merc(lon, lat, z):
    """위도·경도 → 확대 단계 z 의 웹 메르카토르 픽셀 좌표 (x 는 오른쪽, y 는 아래로 커짐)."""
    n = 256 * 2 ** z
    lat = np.clip(lat, -85, 85)
    s = np.sin(np.radians(lat))
    return (np.asarray(lon) + 180) / 360 * n, (0.5 - np.log((1 + s) / (1 - s)) / (4 * np.pi)) * n


# ── 2. 배경 타일 받기 ───────────────────────────────────────────────
def get_tile(z, x, y, cache, urls):
    """타일 한 장을 돌려준다. 저장해 둔 파일이 있으면 그것을, 없으면 인터넷에서 받아 저장."""
    path = os.path.join(cache, f"{z}_{x}_{y}.png")
    if not os.path.exists(path):
        for u in urls:
            try:
                req = urllib.request.Request(u.format(z=z, x=x, y=y),
                                             headers={"User-Agent": "2026-2-2 ML class project (static figure)"})
                data = urllib.request.urlopen(req, timeout=10).read()
                os.makedirs(cache, exist_ok=True)
                with open(path, "wb") as f:
                    f.write(data)
                break
            except Exception:
                continue
        else:
            return None                                          # 어느 주소에서도 못 받음
    return mpimg.imread(path, format="png")


def basemap(z, cache, urls):
    """그릴 범위를 덮는 타일을 한 장의 그림으로 이어 붙여 (그림, 픽셀 범위) 를 돌려준다."""
    x0, y1 = merc(EXTENT[0], EXTENT[2], z)                      # 왼쪽 아래
    x1, y0 = merc(EXTENT[1], EXTENT[3], z)                      # 오른쪽 위
    tx = range(int(x0 // 256), int(x1 // 256) + 1)
    ty = range(int(y0 // 256), int(y1 // 256) + 1)
    rows = []
    for y in ty:
        row = []
        for x in tx:
            t = get_tile(z, x, y, cache, urls)
            if t is None:
                return None
            row.append(t[:, :, :3])                              # 투명도 채널은 버리고 RGB 만
        rows.append(np.hstack(row))
    img = np.vstack(rows)
    return img, (tx[0] * 256, (tx[-1] + 1) * 256, (ty[-1] + 1) * 256, ty[0] * 256)   # imshow extent (왼, 오, 아래, 위)


# ── 3. 그리기 도우미 ────────────────────────────────────────────────
def setup_ax(ax, bg, edges, z):
    """배경(타일 또는 노선 골격)을 깔고 범위·비율을 맞춘다."""
    if bg is not None:
        ax.imshow(bg[0], extent=bg[1], interpolation="bilinear", zorder=0)
    else:                                                        # 배경이 없으면 노선 골격(회색)
        x1, y1 = merc(edges.lon1.values, edges.lat1.values, z)
        x2, y2 = merc(edges.lon2.values, edges.lat2.values, z)
        for a, b, c, d in zip(x1, y1, x2, y2):
            ax.plot([a, c], [b, d], color="lightgray", linewidth=0.6, zorder=1)
    xa, yb = merc(EXTENT[0], EXTENT[2], z); xb, ya = merc(EXTENT[1], EXTENT[3], z)
    ax.set_xlim(xa, xb); ax.set_ylim(yb, ya)                     # y 는 아래로 커지므로 위아래를 뒤집어 지정
    ax.set_aspect("equal")                                       # 메르카토르 픽셀은 가로·세로 길이 비율이 같음
    ax.set_xticks([]); ax.set_yticks([])


def main():
    ap = argparse.ArgumentParser(description="배경 지도 위에 동선·노선 후보 그림을 그립니다.")
    ap.add_argument("--map", default="data/map", help="지도용 집계 폴더")
    ap.add_argument("--results", default="results", help="분석 결과 폴더 (src/recommend_routes.py 출력)")
    ap.add_argument("--out", default="results/figures", help="그림 저장 폴더")
    ap.add_argument("--no-basemap", action="store_true", help="배경 지도 없이 그림 (인터넷 불필요)")
    ap.add_argument("--zoom", type=int, default=12, help="배경 타일 확대 단계 (기본 12)")
    ap.add_argument("--tile-url", default=None, help="다른 타일 주소 형식, 예: https://.../{z}/{x}/{y}.png")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    z = args.zoom

    flows = pd.read_csv(f"{args.map}/flows_top.csv")
    edges = pd.read_csv(f"{args.map}/network_edges.csv")
    cand = pd.read_csv(f"{args.results}/new_route_candidates.csv")

    bg = None
    if not args.no_basemap:
        urls = [args.tile_url] if args.tile_url else TILE_URLS
        bg = basemap(z, os.path.join(args.map, "tile_cache"), urls)
        print("배경 지도:", "적용" if bg is not None else "받지 못해 노선 골격으로 대신함 (인터넷 연결 확인)")
    credit = CREDIT if bg is not None else "Gray lines: approximate line skeleton (not actual tracks)"

    # ── fig14: 시간대별 상위 동선 (2행 3열) ─────────────────────────
    hours, TOP = ["07시", "08시", "09시", "17시", "18시", "19시"], 100
    vmax = flows[flows["hour"].isin(hours)]["trips"].max()      # 여섯 칸의 선 굵기를 같은 기준으로
    fig, axs = plt.subplots(2, 3, figsize=(15, 10))
    for ax, h in zip(axs.ravel(), hours):
        setup_ax(ax, bg, edges, z)
        part = flows[(flows["hour"] == h) & (flows["rank"] <= TOP)].sort_values("trips")   # 작은 것부터 → 큰 선이 위
        color = "#2f6fb3" if int(h[:2]) < 12 else "#d9822b"      # 출근 파랑, 퇴근 주황
        fx, fy = merc(part.from_lon.values, part.from_lat.values, z)
        tx, ty = merc(part.to_lon.values, part.to_lat.values, z)
        for a, b, c, d, t in zip(fx, fy, tx, ty, part.trips.values):
            ax.plot([a, c], [b, d], color=color, alpha=0.6, linewidth=0.4 + 4.0 * t / vmax,
                    solid_capstyle="round", zorder=2)
        ax.scatter(tx, ty, s=6, color="black", zorder=3)          # 도착역
        ax.set_title(f"{h[:2]}h  top {len(part)} flows (total {part['trips'].sum():,} trips)", fontsize=10)
    fig.suptitle("Top origin-destination flows by boarding hour (66 weekdays, Jun-Aug 2026)", fontsize=12)
    axs[-1, -1].text(0.99, 0.01, credit, transform=axs[-1, -1].transAxes, ha="right", va="bottom",
                     fontsize=6.5, color="dimgray", backgroundcolor=(1, 1, 1, 0.7))   # 출처 표시 (오른쪽 아래 칸)
    fig.tight_layout()
    p14 = f"{args.out}/fig14_flow_map_by_hour.png"
    fig.savefig(p14, dpi=150, bbox_inches="tight"); plt.close(fig)

    # ── fig15: 신규 노선 후보와 노선 축 ─────────────────────────────
    palette = plt.cm.tab10.colors
    fig, ax = plt.subplots(figsize=(10, 8.5))
    setup_ax(ax, bg, edges, z)
    smax = cand["score"].max()
    for c, part in cand.groupby("corridor"):
        ax_, ay = merc(part.a_lon.values, part.a_lat.values, z)
        bx, by = merc(part.b_lon.values, part.b_lat.values, z)
        for a, b, cc, d, s in zip(ax_, ay, bx, by, part.score.values):
            ax.plot([a, cc], [b, d], color=palette[c % 10], alpha=0.45, linewidth=0.5 + 3.0 * s / smax, zorder=2)
        top = part.loc[part["score"].idxmax()]                   # 축의 대표 구간 = 점수가 가장 큰 구간
        (tx1, ty1), (tx2, ty2) = merc(top.a_lon, top.a_lat, z), merc(top.b_lon, top.b_lat, z)
        ax.plot([tx1, tx2], [ty1, ty2], color=palette[c % 10], linewidth=4, zorder=3,
                label=f"axis {c}: {len(part)} segments")
        ax.scatter([tx1, tx2], [ty1, ty2], s=28, color=palette[c % 10], edgecolor="white", zorder=4)
    ax.set_title("New direct-route candidates (top 300) grouped into corridors by k-means", fontsize=11)
    ax.legend(loc="lower left", fontsize=8, framealpha=0.9)
    ax.text(0.99, 0.01, credit, transform=ax.transAxes, ha="right", va="bottom",
            fontsize=7, color="dimgray", backgroundcolor=(1, 1, 1, 0.7))                  # 출처 표시
    p15 = f"{args.out}/fig15_new_route_corridors_map.png"
    fig.savefig(p15, dpi=150, bbox_inches="tight"); plt.close(fig)
    print("saved", p14); print("saved", p15)


if __name__ == "__main__":
    main()
