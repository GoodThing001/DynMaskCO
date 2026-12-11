"""Draw the complete Chinese frozen V2 framework using route-node examples."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, Polygon, Rectangle

OUTPUT = Path(__file__).resolve().parent / "DynMaskCO-CC/02_论文图/01_方法框架"
INK, MUTED, EDGE = "#25323A", "#4D606B", "#83949E"
BLUE, TEAL, ORANGE = "#22546F", "#22665E", "#A85A29"
PALE_BLUE, PALE_TEAL = "#EEF5F8", "#EEF6F4"


def draw():
    plt.rcParams.update({"font.family": ["Microsoft YaHei", "DejaVu Sans"], "pdf.fonttype": 42})
    fig = plt.figure(figsize=(14, 10))
    ax = fig.add_axes([.018, .019, .964, .962], xlim=(0, 133), ylim=(0, 95), frameon=False)
    ax.set_aspect("equal")
    ax.axis("off")

    def text(x, y, label, *, size=11, color=INK, weight="normal", ha="center", **kwargs):
        return ax.text(x, y, label, fontsize=size, color=color, fontweight=weight,
                       ha=ha, va="center", linespacing=1.38, **kwargs)

    def rectangle(x, y, w, h, *, fill="white", color=EDGE, lw=.8, rounded=False):
        options = dict(facecolor=fill, edgecolor=color, linewidth=lw)
        box = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=.65", **options) if rounded \
            else Rectangle((x, y), w, h, **options)
        ax.add_patch(box)

    def arrow(start, end, *, color=INK):
        ax.add_patch(FancyArrowPatch(start, end, arrowstyle="-|>", mutation_scale=12, color=color,
                                    linewidth=1, shrinkA=0, shrinkB=0, zorder=2))

    def line(points, *, color=INK, lw=1):
        ax.plot(*zip(*points), color=color, linewidth=lw, solid_capstyle="butt", zorder=2)

    def panel(y, h, name, note):
        rectangle(5, y, 123, h, color="#A8B5BC")
        rectangle(5.04, y+h-4.4, 122.92, 4.35, fill=PALE_BLUE, color=PALE_BLUE, lw=0)
        text(6.8, y+h-2.22, name, size=15, color=TEAL, weight="bold", ha="left")
        text(126.2, y+h-2.22, note, size=10.4, color=MUTED, ha="right")

    def block(x, y, w, h, title, detail, *, fill=PALE_BLUE, boundary=EDGE, title_size=13, detail_size=10.3):
        rectangle(x, y, w, h, fill=fill, color=boundary, rounded=True)
        text(x+w/2, y+h*.73, title, size=title_size, weight="bold", color=BLUE)
        text(x+w/2, y+h*.35, detail, size=detail_size)

    def node(x, y, n, *, selected=False, radius=1.08):
        if n == 0:
            patch = Rectangle((x-radius, y-radius), 2*radius, 2*radius,
                              facecolor="#EBEFF1", edgecolor=MUTED, linewidth=.85, zorder=4)
        else:
            patch = Circle((x, y), radius, facecolor="white" if selected else PALE_BLUE,
                           edgecolor=ORANGE if selected else BLUE, linewidth=1.05,
                           linestyle=(0, (3, 2)) if selected else "-", zorder=4)
        ax.add_patch(patch)
        text(x, y, str(n), size=9.8, zorder=5)

    def route(mid, y, values, *, step=2.67, highlight=(), joins=True, gaps=()):
        xs = [mid+(i-(len(values)-1)/2)*step for i in range(len(values))]
        if joins:
            line([(xs[0], y), (xs[-1], y)], color=EDGE, lw=.85)
        for i, (x, value) in enumerate(zip(xs, values)):
            node(x, y, value, selected=i in highlight)
        for i in gaps:
            x = (xs[i]+xs[i+1])/2
            line([(x, y-1.48), (x, y+1.48)], color=ORANGE, lw=1.05)

    text(5, 92.1, "DynMaskCO-CC 冻结 V2 完整模型框架", size=22, weight="bold", ha="left")
    text(5, 88.65, "静态多车冷链配送｜100、500 与 1,000 客", size=11.7, color=MUTED, ha="left")
    block(5, 77.7, 25, 8.7, "原始冷链实例", "仓库、订单需求与服务时窗\n行驶距离与车辆约束")
    block(34, 77.7, 29, 8.7, "启动计时并建模", "建立行驶与冷链评价模型\n道路实例读取有向行驶时间")
    block(67, 77.7, 61, 8.7, "统一严格冷链计价",
          "净效益＝品质折算交付价值－里程费用－制冷费用\n核验容量、时窗、回仓、最低品质、全覆盖与适用车数上限",
          fill=PALE_TEAL, boundary="#72968E")
    arrow((30, 82.05), (34, 82.05))
    arrow((63, 82.05), (67, 82.05))
    arrow((97.5, 77.7), (97.5, 75.25))

    panel(54.5, 20.75, "（a）从原始订单构造经济首解", "逐客构造，直至覆盖全部订单")
    for x, title in [(20, "按时窗紧迫度排客户"), (48, "按绕行增量筛插位"),
                     (77, "严格计价选择插位"), (109, "形成首个可行车队")]:
        text(x, 67.8, title, size=12.3)
    route(20, 62.35, [3, 5, 6], step=3.5, highlight=(0,), joins=False)
    route(48, 62.35, [0, 1, 2, 0], step=3.22, gaps=(0, 1, 2))
    route(77, 63.85, [0, 1, 3, 2, 0], step=2.7)
    route(77, 60.8, [0, 3, 0], step=2.7)
    route(109, 63.85, [0, 1, 3, 2, 0], step=2.93)
    route(109, 60.8, [0, 4, 5, 6, 0], step=2.93)
    for left, right in [(27.2, 39.5), (56.8, 67.7), (86.6, 98.9)]:
        arrow((left, 62.35), (right, 62.35), color=BLUE)
    text(20, 57.15, "优先处理更紧迫的订单", size=10.4, color=MUTED)
    text(48, 57.15, "取至多 12 个已有路线插位", size=10.4, color=MUTED)
    text(77, 57.15, "已有线路插入与单车出发择优", size=10.4, color=MUTED)
    text(109, 57.15, "道路限车按需合并路线并修复", size=10.4, color=MUTED)
    line([(109, 54.5), (109, 53.3), (19.6, 53.3)])
    arrow((19.6, 53.3), (19.6, 52.1))

    panel(25.4, 26.7, "（b）严格经济精修与停滞重构", "路线增量计价复用与严格后悔值修复")
    for x, title in [(19.6, "当前搜索车队"), (49.2, "局部经济精修"), (79, "可行局部移动")]:
        text(x, 45.5, title, size=12.25)
    route(19.6, 41.9, [0, 1, 3, 2, 0])
    route(19.6, 38.75, [0, 4, 5, 6, 0])
    text(49.2, 40.25, "每客考察 16 个近邻\n重定位、交换与重连", size=11)
    route(79, 41.9, [0, 1, 3, 0])
    route(79, 38.75, [0, 4, 2, 5, 6, 0])
    arrow((27.1, 40.35), (36.5, 40.35), color=BLUE)
    arrow((61.9, 40.35), (69, 40.35), color=BLUE)
    arrow((87.6, 40.35), (96.6, 40.35), color=BLUE)
    line([(49.2, 37.35), (49.2, 36), (18.6, 36)])
    arrow((18.6, 36), (18.6, 34.25))
    text(33.4, 36.8, "未找到局部改进", size=9.55, color=MUTED)

    text(19.6, 32.95, "从历史最好车队移除一组客户", size=11.35)
    route(18.8, 29.2, [0, 1, 3, 2, 0], highlight=(2,))
    text(47.9, 33, "按规模选择移除集合", size=11.5)
    text(47.9, 29.2, "百客 4–10 客｜中大规模空间 18 客", size=10.2, color=MUTED)
    arrow((27.1, 29.3), (34.55, 29.3), color=BLUE)
    arrow((61.6, 29.3), (65.9, 29.3), color=BLUE)
    text(79, 33, "严格后悔值重插", size=11.6)
    text(79, 29.15, "复用未改路线的最优两档插位计价\n仅重算受影响路线", size=10.3, color=MUTED)
    arrow((92.1, 29.3), (96.6, 29.3), color=BLUE)
    block(96.6, 27.3, 29.25, 18.3, "严格评价与状态更新",
          "预算内可行候选进入搜索状态\n净效益改善才更新历史最好\n截断时保留已有可行解",
          fill=PALE_TEAL, boundary="#72968E", title_size=12.6, detail_size=10.3)

    panel(8.05, 15.05, "（c）预算控制与结果输出", "固定 60 秒从原始实例计时")
    block(8.25, 10.15, 45.25, 7.45, "规模配方与停机规则",
          "百客约 30 秒另启最近邻\n中大规模自适应另测，60–180 秒", title_size=11.4, detail_size=9.9)
    gate = Polygon([(61.3, 13.75), (71.15, 17.9), (81, 13.75), (71.15, 9.6)], closed=True,
                   facecolor="white", edgecolor=EDGE, linewidth=.95, zorder=3)
    ax.add_patch(gate)
    text(71.15, 13.75, "继续搜索？", size=11.1, weight="bold", zorder=4)
    line([(111.2, 27.3), (111.2, 24.32), (71.15, 24.32)])
    arrow((71.15, 24.32), (71.15, 17.9))
    arrow((53.5, 13.75), (61.3, 13.75), color=BLUE)
    arrow((81, 13.75), (88.35, 13.75), color=BLUE)
    text(84.65, 15.35, "否", size=10.1, color=MUTED)
    block(88.35, 10.15, 37.4, 7.45, "独立复算后返回",
          "预算内最好车队、净效益与首解时间\n无严格可行解时记录相应状态", title_size=11.8, detail_size=9.95,
          fill=PALE_TEAL, boundary="#72968E")
    line([(71.15, 9.6), (71.15, 6.65), (3.15, 6.65), (3.15, 40.35)], color=TEAL, lw=.9)
    arrow((3.15, 40.35), (11.8, 40.35), color=TEAL)
    text(73.05, 7.4, "是", size=9.8, color=TEAL)

    node(6.35, 2.65, 0, radius=.82)
    text(8.1, 2.65, "仓库", size=10, ha="left")
    node(17.75, 2.65, 1, radius=.82)
    text(19.55, 2.65, "客户", size=10, ha="left")
    node(29.1, 2.65, 3, selected=True, radius=.82)
    text(30.95, 2.65, "待插或待移除客户", size=10, ha="left")
    line([(49.8, 1.82), (49.8, 3.48)], color=ORANGE)
    text(51.4, 2.65, "候选插位", size=10, ha="left")
    text(128, 2.65, "客户编号与路线为机制示意", size=10, color=MUTED, ha="right")

    OUTPUT.mkdir(parents=True, exist_ok=True)
    for extension in ("pdf", "png"):
        fig.savefig(OUTPUT / f"DynMaskCO-CC冻结V2完整框架_中文.{extension}",
                    dpi=320, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    draw()
