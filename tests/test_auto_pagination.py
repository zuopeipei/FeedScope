"""自动分页的离线交互验收，含慢请求、失败、空页和窗口重排。"""

import asyncio

import pytest
from conftest import settle
from test_tui_smoke import StubCommentsLoader, StubDetailLoader, StubFeedLoader, StubSource, _item
from textual.events import MouseScrollDown
from textual.widgets import Input, ListView

from feedscope.core.models import FeedItem
from feedscope.core.source import StaticFeedLoader
from feedscope.ui.app import FeedScopeApp
from feedscope.ui.screens.answer import AnswerScreen
from feedscope.ui.screens.detail import DetailScreen


@pytest.fixture()
def stub_registry(monkeypatch):
    monkeypatch.setattr("feedscope.core.registry._REGISTRY", {StubSource.source_id: StubSource})


class ControlledFeedLoader(StubFeedLoader):
    def __init__(self) -> None:
        super().__init__([_item(i, "topic", "1回复") for i in range(18)], [])
        self.calls = 0
        self.release = asyncio.Event()

    async def load_more(self) -> list[FeedItem]:
        self.calls += 1
        if self.calls == 1:
            await self.release.wait()
            # 触发列表列宽变化，旧行整批重建。
            batch = [_item(i, "topic", "很长很长的作者名称 @handle") for i in range(18, 28)]
        elif self.calls == 2:
            raise RuntimeError("模拟加载失败")
        elif self.calls == 3:
            return []
        else:
            batch = [_item(i, "topic", "1回复") for i in range(28, 32)]
            self._done = True
        self.items.extend(batch)
        return batch


def _top_row(view: ListView) -> int:
    return next(i for i, row in enumerate(view.children) if row.virtual_region.bottom > view.scroll_y)


def test_feed_auto_more_preserves_position_and_retries(stub_registry, monkeypatch) -> None:
    async def flow() -> None:
        loader = ControlledFeedLoader()

        async def open_feed(self, name):
            return loader

        monkeypatch.setattr(StubSource, "open_feed", open_feed)
        app = FeedScopeApp()
        async with app.run_test(size=(78, 18)) as pilot:
            view = app.query_one("#feed", ListView)
            assert await settle(pilot, lambda: len(view.children) == 18 and view.max_scroll_y > 0)
            half = view.scrollable_content_region.height // 2
            view.scroll_to(y=view.max_scroll_y - half - 1, animate=False)
            await pilot.pause()
            assert loader.calls == 0, "半屏阈值之前不预取"

            view.scroll_to(y=view.max_scroll_y - half, animate=False)
            assert await settle(pilot, lambda: loader.calls == 1)
            assert "加载更多" in app.sub_title
            # 请求期间继续滚动及手动加载，复用在途请求。
            await pilot.press("end", "ctrl+n", "ctrl+n")
            assert loader.calls == 1
            assert await settle(pilot, lambda: view.scroll_y == view.max_scroll_y)
            top, index = _top_row(view), view.index
            loader.release.set()
            assert await settle(pilot, lambda: len(view.children) == 28 and view.scroll_y > 0)
            assert _top_row(view) == top and view.index == index

            # 第二页失败后自动暂停；空页同样暂停，Ctrl+N 可再次重试。
            view.scroll_end(animate=False)
            assert await settle(pilot, lambda: "加载更多失败" in app.sub_title)
            await pilot.press("end", "pagedown", "down")
            assert loader.calls == 2
            await pilot.press("ctrl+n")
            assert await settle(pilot, lambda: "这轮没拉到新内容" in app.sub_title)
            await pilot.press("end", "pagedown")
            assert loader.calls == 3
            await pilot.press("ctrl+n")
            assert await settle(pilot, lambda: len(view.children) == 32 and "没有更多了" in app.sub_title)
            await pilot.press("end", "ctrl+n")
            assert loader.calls == 4 and len(view.children) == 32

    asyncio.run(flow())


def test_reading_auto_more_with_resize_and_repeat_keys(stub_registry, monkeypatch) -> None:
    async def flow() -> None:
        release = asyncio.Event()
        calls = 0
        load_more = StubDetailLoader.load_more

        async def delayed_more(self):
            nonlocal calls
            calls += 1
            await release.wait()
            return await load_more(self)

        monkeypatch.setattr(StubDetailLoader, "load_more", delayed_more)
        app = FeedScopeApp()
        async with app.run_test(size=(100, 24)) as pilot:
            assert await settle(pilot, lambda: len(app.main.items) == 3)
            await pilot.press("enter")
            detail = app.screen
            assert isinstance(detail, DetailScreen)
            assert await settle(pilot, lambda: detail._rendered and detail._body_scroll().max_scroll_y > 0)
            body = detail._body_scroll()
            half = body.scrollable_content_region.height // 2
            body.scroll_to(y=body.max_scroll_y - half - 1, animate=False)
            await pilot.pause()
            assert calls == 0
            body.scroll_to(y=body.max_scroll_y - half, animate=False)
            assert await settle(pilot, lambda: calls == 1 and len(detail.query(".more-loading")) == 1)
            await pilot.press("ctrl+n", "end", "ctrl+n")
            await pilot.resize_terminal(72, 24)
            await pilot.pause(0.25)
            assert calls == 1
            release.set()
            assert await settle(pilot, lambda: detail._rendered_width == 72 and len(detail.query(".floor-head")) == 5)
            assert len(detail.query(".tail-eof")) == 1
            assert len(detail.query(".more-loading")) == 0
            await pilot.press("end", "ctrl+n")
            assert calls == 1

    asyncio.run(flow())


def test_short_feed_and_comment_pages_auto_more_and_retry(stub_registry, monkeypatch) -> None:
    async def flow() -> None:
        calls = 0
        original = StubCommentsLoader.load_more

        async def flaky_more(self):
            nonlocal calls
            calls += 1
            if calls == 1:
                raise RuntimeError("评论网络中断")
            if calls == 2:
                return []
            return await original(self)

        monkeypatch.setattr(StubCommentsLoader, "load_more", flaky_more)
        app = FeedScopeApp()
        async with app.run_test(size=(160, 60)) as pilot:
            view = app.query_one("#feed", ListView)
            assert await settle(pilot, lambda: len(view.children) == 3)
            assert view.max_scroll_y == 0
            await pilot.press("down", "down")
            assert await settle(pilot, lambda: len(view.children) == 5)
            assert view.index == 2, "不足一屏的列表也可用方向键继续翻页"
            await pilot.press("up", "up", "enter")
            assert await settle(pilot, lambda: isinstance(app.screen, DetailScreen) and app.screen._rendered)
            await pilot.press("enter")
            answer = app.screen
            assert isinstance(answer, AnswerScreen)
            assert await settle(pilot, lambda: len(answer.query(".floor-head")) == 3)
            body = answer._body_scroll()
            assert body.max_scroll_y == 0
            body.post_message(MouseScrollDown(body, 1, 1, 0, 1, 0, False, False, False))
            assert await settle(pilot, lambda: len(answer.query(".tail-hint")) == 1 and "失败" in str(answer.query_one(".tail-hint").content))
            await pilot.press("down", "pagedown", "end")
            assert calls == 1
            await pilot.press("ctrl+n")
            assert await settle(pilot, lambda: len(answer.query(".tail-hint")) == 1 and "没有新" in str(answer.query_one(".tail-hint").content))
            await pilot.press("down", "end")
            assert calls == 2
            await pilot.press("ctrl+n")
            assert await settle(pilot, lambda: len(answer.query(".floor-head")) == 4)
            await pilot.press("down")
            assert await settle(pilot, lambda: len(answer.query(".tail-eof")) == 1)
            await pilot.press("down", "ctrl+n")
            assert calls == 4

    asyncio.run(flow())


def test_feed_auto_more_background_and_switch(stub_registry, monkeypatch) -> None:
    async def flow() -> None:
        loader = ControlledFeedLoader()

        async def open_feed(self, name):
            return loader if name == "one" else StaticFeedLoader([_item(100)])

        monkeypatch.setattr(StubSource, "open_feed", open_feed)
        app = FeedScopeApp()
        async with app.run_test(size=(78, 18)) as pilot:
            view = app.query_one("#feed", ListView)
            assert await settle(pilot, lambda: len(view.children) == 18)
            view.scroll_end(animate=False)
            assert await settle(pilot, lambda: loader.calls == 1)
            await pilot.press("enter")
            detail = app.screen
            assert isinstance(detail, DetailScreen)
            assert await settle(pilot, lambda: detail._rendered)
            title = app.sub_title
            loader.release.set()
            assert await settle(pilot, lambda: len(view.children) == 28)
            assert app.sub_title == title
            await pilot.press("escape")
            assert await settle(pilot, lambda: app.sub_title.startswith("28 条"))
            await pilot.press("left", "down", "enter")
            assert await settle(pilot, lambda: len(view.children) == 1 and app.main.current_feed == "two")
            assert app.main.items[0].id == "i100"
            await pilot.press("down", "ctrl+n")
            assert len(app.main.items) == 1 and loader.calls == 1

    asyncio.run(flow())


def test_filtered_list_auto_more_does_not_add_unmatched_rows(stub_registry) -> None:
    async def flow() -> None:
        app = FeedScopeApp()
        async with app.run_test(size=(90, 36)) as pilot:
            view = app.query_one("#feed", ListView)
            assert await settle(pilot, lambda: len(view.children) == 3)
            await pilot.press("/")
            assert await settle(pilot, lambda: len(app.screen.query("#input-line")) == 1)
            app.screen.query_one("#input-line", Input).value = "第1条"
            await pilot.press("enter")
            assert await settle(pilot, lambda: len(view.children) == 1)
            await pilot.press("down")
            assert await settle(pilot, lambda: len(app.main.items) == 5)
            assert len(view.children) == 1 and view.index == 0
            assert app.main.current_item().id == "i1"
            await pilot.press("down")
            assert await settle(pilot, lambda: "没有更多了" in app.sub_title)

    asyncio.run(flow())


def test_feed_initial_failure_can_retry_with_ctrl_n(stub_registry, monkeypatch) -> None:
    async def flow() -> None:
        calls = 0
        open_feed = StubSource.open_feed

        async def flaky_feed(self, name):
            nonlocal calls
            calls += 1
            if calls == 1:
                raise RuntimeError("首载失败")
            return await open_feed(self, name)

        monkeypatch.setattr(StubSource, "open_feed", flaky_feed)
        app = FeedScopeApp()
        async with app.run_test(size=(90, 36)) as pilot:
            assert await settle(pilot, lambda: app.sub_title == "加载失败")
            await pilot.press("ctrl+n")
            assert await settle(pilot, lambda: len(app.main.items) == 3)
            assert calls == 2

    asyncio.run(flow())


def test_switch_feed_discards_late_auto_page(stub_registry, monkeypatch) -> None:
    async def flow() -> None:
        loader = ControlledFeedLoader()
        canceled = asyncio.Event()
        late = asyncio.Event()
        returned = asyncio.Event()

        async def load_more():
            loader.calls += 1
            try:
                await loader.release.wait()
            except asyncio.CancelledError:
                # 模拟底层无法立即撤回的请求，切流后才返回旧页数据。
                canceled.set()
                while not late.is_set():
                    try:
                        await late.wait()
                    except asyncio.CancelledError:
                        continue
            batch = [_item(99, "topic")]
            loader.items.extend(batch)
            returned.set()
            return batch

        async def open_feed(self, name):
            return loader if name == "one" else StaticFeedLoader([_item(100)])

        monkeypatch.setattr(loader, "load_more", load_more)
        monkeypatch.setattr(StubSource, "open_feed", open_feed)
        app = FeedScopeApp()
        async with app.run_test(size=(78, 18)) as pilot:
            view = app.query_one("#feed", ListView)
            assert await settle(pilot, lambda: len(view.children) == 18)
            view.scroll_end(animate=False)
            assert await settle(pilot, lambda: loader.calls == 1)
            await pilot.press("left", "down", "enter")
            assert await settle(pilot, lambda: canceled.is_set() and len(view.children) == 1)
            late.set()
            assert await settle(pilot, returned.is_set)
            assert [it.id for it in app.main.items] == ["i100"]
            assert len(view.children) == 1
            assert loader.calls == 1

    asyncio.run(flow())
