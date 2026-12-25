"""自动翻页的共享触发条件。"""

from textual.dom import DOMNode
from textual.widget import Widget


def near_bottom(view: Widget) -> bool:
    """距底部不足半个视口（按终端行数，长标题/正文折行也算在内）。"""
    height = view.scrollable_content_region.height
    return height > 0 and view.max_scroll_y - view.scroll_y <= max(1, height // 2)


def worker_busy(node: DOMNode, *groups: str) -> bool:
    """计入已排队但尚未启动的 worker，防止连续滚动重复发起同一页。"""
    return any(w.node is node and w.group in groups and not w.is_finished for w in node.workers)
