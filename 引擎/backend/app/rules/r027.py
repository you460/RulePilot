from .f05_shapes import evaluate_views

QUOTE = "指定包装正视图中须同时有圆标和方标，且圆标中心位于方标中心左侧。上下排列但横坐标相同不符合。"


def classify(page):
    # Bbox center in a single original page's coordinate system.
    circles = [i.source.bbox for i in page.icons if i.kind in {"ring","disk","inscribed"}]
    squares = [i.source.bbox for i in page.icons if i.kind == "square"]
    if len(circles) == len(squares) == 1:
        circle, square = circles[0], squares[0]
        if circle[0]+circle[2] < square[0]+square[2] - 1e-12:
            return "pass", "circle_left", "圆标中心横坐标小于方标中心横坐标。"
        return "reject", "circle_not_left", "圆标中心与方标中心同列或位于其右方。"
    if page.complete and (not circles or not squares):
        return "reject", "pair_missing", "完整正视图缺少圆标或方标。"
    return "ambiguous", "pair_unconfirmed", "无法唯一定位同一视图内的目标图标对。"


def evaluate(task, facts):
    return evaluate_views(task,facts,"R027",QUOTE,classify)


def readiness():
    if evaluate(dict(rule_id="R027",rule_version="3.0",metadata={},materials=[]),[])["label"] != "ambiguous":
        raise ValueError("R027 probe failed")
