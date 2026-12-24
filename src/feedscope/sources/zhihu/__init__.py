"""知乎源（zhihu）：热榜 / 推荐 / 关注 三个信息流 + 问题详情。

包内分层（全项目统一的源模板）：
- fetch.py  取数层：全部数据走免签 API（常驻通道页签的页面 fetch，带 x-zse-93
  版本头解锁 v4），不加载任何内容页面
- parse.py  解析层：API JSON -> 统一模型，纯函数可测
- __init__.py 编排层：Source 的能力声明（词汇表/登录）与 open_* 分派

知乎 2026 起在登录墙后：通道页签撞墙由 URL 复检成 LoginRequired。
"""

from __future__ import annotations

import logging
import re
from typing import ClassVar

from feedscope.core.i18n import t
from feedscope.core.models import DetailDoc, FeedItem
from feedscope.core.registry import register
from feedscope.core.source import (
    DetailLoader,
    FeedLoader,
    Source,
    SourceError,
)
from feedscope.sources.zhihu.fetch import (
    _ANSWERS_FEEDS_TOP,
    FOLLOW_API,
    HOT_API,
    RECOMMEND_API,
    ZhihuApiFeedLoader,
    ZhihuQuestionLoader,
    fetch_hot_list,
    open_question,
)
from feedscope.sources.zhihu.parse import _parse_answer

logger = logging.getLogger(__name__)

# 各流的 (API URL, referer)：URL 逐字照抄页面自己发的首请求；referer 是页面
# 发该请求时所在的页面（fetch referrer 选项指定）。热榜页是 SSR、页面不发
# 列表请求（热榜走 www 网关的 v3 孪生门，全源流量统一 www 域），referer 借对应页面 URL。
_FEED_CTX = {
    "hot": (HOT_API, "https://www.zhihu.com/hot"),
    "recommend": (RECOMMEND_API, "https://www.zhihu.com/"),
    "follow": (FOLLOW_API, "https://www.zhihu.com/follow"),
}


@register
class ZhihuSource(Source):
    source_id = "zhihu"
    label = "sources.zhihu.label"
    supports_detail = True
    supports_comments = True  # 详情屏 Enter 进楼层选择 -> 回答的评论层（按需抓取）
    feeds: list[str] = ["hot", "recommend", "follow"]
    feed_labels: dict[str, str] = {
        "hot": "sources.zhihu.feeds.hot",
        "recommend": "sources.zhihu.feeds.recommend",
        "follow": "sources.zhihu.feeds.follow",
    }
    # 推荐/关注卡带正文时原地阅读；仅有摘要的 answer_link 走原文链接。
    detail_kinds = frozenset({"", "question", "answer"})
    detail_unit_label = "units.answer"
    login_url = "https://www.zhihu.com/signin"  # 2026 起热榜/信息流都在登录墙后
    login_cookie = "z_c0"  # feedscope login 扫码后写入 profile 的判登 cookie
    logout_cookies: ClassVar[list[str]] = ["z_c0"]  # 登出清掉判登 cookie

    # ---- 信息流 ----

    async def open_feed(self, name: str) -> FeedLoader:
        label = self.label_of(name)
        url, referer = _FEED_CTX[name]
        if name == "hot":
            return self.static_feed(await fetch_hot_list(referer), label)
        # 推荐/关注走游标 API：首批在通道页签里创建并判登，0 条守卫与 hn/x 同路
        return await self.first_batch(ZhihuApiFeedLoader(url, referer), label)

    # ---- 问题详情 ----

    async def open_detail(self, item: FeedItem) -> DetailLoader:
        m = re.search(r"question/(\d+)", item.url or "")
        if not m:
            raise SourceError(t("errors.zhihu_no_question_id", label=t("sources.zhihu.label")))
        qid = m.group(1)
        if item.kind in {"answer", "answer_link"}:
            match = re.fullmatch(r"answer/([0-9]+)", item.id)
            if (not match or not item.extra.get("content")
                    or item.url != f"https://www.zhihu.com/question/{qid}/{item.id}"):
                raise SourceError(t("errors.zhihu_answer_unavailable"))
            target = {**item.extra, "id": match.group(1), "author": {"name": item.meta}}
            answer = _parse_answer(target, qid)
            doc = DetailDoc(title=item.title, answers=[answer])
            # 用卡片回答初始化已读到的楼层，首批和后续页都沿用同一套 URL 去重。
            referer = f"https://www.zhihu.com/question/{qid}"
            loader = ZhihuQuestionLoader(doc, _ANSWERS_FEEDS_TOP.format(qid=qid), referer, qid)
            try:
                await loader.load_more()
            except SourceError:
                # 卡片本身仍可阅读；游标保留在首页，Ctrl+N 可重试其他回答。
                logger.debug("同题回答首页加载失败", exc_info=True)
            return loader
        return await open_question(qid)
