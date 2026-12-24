# -*- coding: utf-8 -*-
"""EffectSubtitleWatchPlus 的纯逻辑与契约测试。"""

import sys
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

# 必须在导入插件前放好宿主桩：pytest 会把插件目录放进 sys.path，
# 而插件目录里的 version.py 会遮蔽宿主同名模块。
_STUB_HOST = Path(__file__).parent / "_stub_host"
_PLUGIN_PARENT = Path(__file__).parent.parent.parent
if str(_STUB_HOST) not in sys.path:
    sys.path.insert(0, str(_STUB_HOST))
if str(_PLUGIN_PARENT) not in sys.path:
    sys.path.append(str(_PLUGIN_PARENT))

import effectsubtitlewatchplus as module  # noqa: E402
from effectsubtitlewatchplus import (  # noqa: E402
    DEFAULT_CONFIG,
    EffectSubtitleWatchPlus,
    _build_recent,
    _classify,
    _compose_display,
    _fileitem_size,
    _fingerprint,
    _format_size,
    _group_candidates,
    _is_due,
    _meta_specs,
    _normalize_effect,
    _normalize_title,
    _next_due_at,
    _parse_site_ids,
    _parse_state_time,
    _parse_title,
    _promo_text,
    _prune_seen,
    _same_version,
    _season_episode_text,
    _seed_text,
    _short,
    _split_terms,
    _to_count,
)


@pytest.fixture(autouse=True)
def _disable_host_meta(monkeypatch: pytest.MonkeyPatch) -> None:
    """避免测试环境加载宿主解析器，固定走正则兜底分支。"""
    monkeypatch.setattr(module, "MetaInfo", None)


def _item(site_id: int, name: str, title: str, size: int, pri: int = 1, **kwargs):
    """构造一条候选字典。"""
    payload = {
        "site_id": site_id,
        "site_name": name,
        "pri": pri,
        "title": title,
        "description": kwargs.get("description", ""),
        "size": size,
        "pubdate": kwargs.get("pubdate", "2026-10-08 21:55:37"),
        "page_url": kwargs.get("page_url", f"https://example.com/{site_id}"),
        "labels": kwargs.get("labels", ["特效"]),
        "category": kwargs.get("category", "电影"),
        "seeders": kwargs.get("seeders", 0),
        "peers": kwargs.get("peers", 0),
        "download_factor": kwargs.get("download_factor", None),
        "upload_factor": kwargs.get("upload_factor", None),
        "volume": kwargs.get("volume", ""),
        "free_diff": kwargs.get("free_diff", ""),
        "hr": kwargs.get("hr", False),
    }
    return payload


def test_split_terms_dedupes() -> None:
    """关键词按中英文逗号、分号、换行拆分并去重。"""
    assert _split_terms("特效，中字;特效\n4K") == ["特效", "中字", "4K"]
    assert _split_terms(None) == []


def test_fingerprint_requires_same_size() -> None:
    """严格指纹要求标题与字节大小都一致。"""
    first = _fingerprint("Zodiac 2007 2160p-CHD", 56221121905)
    same = _fingerprint("zodiac.2007.2160p-CHD", 56221121905)
    other_size = _fingerprint("Zodiac 2007 2160p-CHD", 56221121906)
    assert first == same
    assert first != other_size


def test_normalize_title_collapses_punctuation() -> None:
    """标题规范化去掉扩展名并把标点压成单空格。"""
    assert _normalize_title("Moana.2026.WEB-DL.mkv") == "moana 2026 web dl"
    assert _normalize_title("  ") == ""


def test_format_size_units() -> None:
    """大小按字节换算为 GB / TB。"""
    assert _format_size(1024 ** 3) == "1.0 GB"
    assert _format_size(0) == "未知"
    assert _format_size("bad") == "未知"


def test_parse_site_ids_ignores_invalid() -> None:
    """站点 ID 解析忽略非法项并去重。"""
    assert _parse_site_ids("14, 9,abc, 14") == [14, 9]
    assert _parse_site_ids("") == []


def test_parse_site_ids_accepts_multi_select_list() -> None:
    """多选框提交的列表同样能解析，0 与非法项被丢弃。"""
    assert _parse_site_ids([14, "9", 0, "abc", 14]) == [14, 9]
    assert _parse_site_ids([]) == []
    assert _parse_site_ids(None) == []


def test_compose_display_formats_year_and_season() -> None:
    """中文名后接年份与季集号，拿不到中文名时退回原标题。"""
    assert _compose_display("空中监狱", 1997, "", "Con Air 1997") == "空中监狱（1997）"
    assert _compose_display("某剧", 2026, "S01E03", "raw") == "某剧（2026） S01E03"
    assert _compose_display("", 1997, "", "Con Air") == "Con Air"
    assert _compose_display(None, None, "", "raw") == "raw"


def test_season_episode_text_formats_meta() -> None:
    """季集号格式化为 SxxExx，缺失时返回空串。"""

    class _WithSeason:
        """带季集的替身。"""

        begin_season = 1
        begin_episode = 3

    class _Empty:
        """无季集的替身。"""

        begin_season = None
        begin_episode = None

    assert _season_episode_text(_WithSeason()) == "S01E03"
    assert _season_episode_text(_Empty()) == ""


def test_parse_title_team_fallbacks() -> None:
    """制作组按尾部、@、字幕组括号依次兜底。"""
    assert _parse_title("Zodiac 2007 2160p x265 10bit-CHD")["team"] == "CHD"
    assert _parse_title("The Jungle Book 2016 7.1-greyfeeling@SGNB")["team"] == "greyfeeling@SGNB"
    assert _parse_title("The Hunting Wives H.265-DepWeb")["team"] == "DepWeb"
    assert _parse_title("【中文注释+特效 蒙太奇字幕组】Sentimental.Value")["team"] == "蒙太奇字幕组"
    assert _parse_title("危机13小时 4K UHD原盘 简英双语特效中文")["team"] == ""


def test_parse_title_quality_fallback() -> None:
    """解析器缺失时用正则兜底画质。"""
    assert _parse_title("Moana 2026 2160p TrueHD7.1")["quality"] == "2160p"


def test_meta_specs_dedupes_bit_depth() -> None:
    """宿主把位深并入 video_encode 时，编码字段不再重复显示位深。"""
    class _FakeMeta:
        resource_team = "CHD"
        resource_type = "BluRay REMUX"
        resource_effect = None
        resource_pix = "2160p"
        video_encode = "x264 10bit"
        video_bit = "10bit"
        audio_encode = "DTS-HD MA 5.1"
        web_source = None
        fps = None
        edition = "BluRay REMUX"

    specs = _meta_specs(_FakeMeta())
    assert specs["bit"] == ""
    assert specs["video"] == "x264 10bit"
    assert specs["quality"] == "2160p BluRay REMUX"


def test_normalize_effect_unifies_dv() -> None:
    """DV 与 DoVi 统一写法并去重。"""
    assert _normalize_effect("DV HDR10") == "DoVi HDR10"
    assert _normalize_effect("DoVi DV") == "DoVi"


def test_parse_title_extracts_version_and_specs() -> None:
    """版本（IMAX/巨幕）、来源、平台、编码、音轨与位深都要解析出来。"""
    parsed = _parse_title("Oppenheimer.2023.IMAX.2160p.WEB-DL.NF.x265.DDP5.1.Atmos-CHD")
    assert parsed["version"] == "IMAX"
    assert parsed["source"] == "WEB-DL"
    assert parsed["web"] == "Netflix"
    assert parsed["pix"] == "2160p"
    assert parsed["video"] == "x265"
    assert parsed["audio"] == "DDP 5.1 Atmos"

    remux = _parse_title("Dune.2024.2160p.BluRay.REMUX.x264.10bit.DTS-HD.MA.5.1-ADE")
    assert remux["source"] == "BluRay REMUX"
    assert remux["video"] == "x264"
    assert remux["bit"] == "10bit"
    assert remux["audio"] == "DTS-HD MA 5.1"
    assert remux["web"] == ""

    china = _parse_title("奥本海默.2023.巨幕版.2160p.WEB-DL.H265.DV.DDP5.1-CMCT")
    assert china["version"] == "IMAX"
    assert china["effect"] == "DoVi"


def test_same_version_matches_identical_specs() -> None:
    """分辨率与来源一致、特效/编码不冲突时判为同一版本。"""
    hit = _parse_title("Resident Evil 2026 GER BluRay 2160p DoVi HDR10 x265 10bit-CHD")
    lib = _parse_title("Resident Evil 2026 GER BluRay 2160p DoVi HDR10 x265 10bit-CHD")
    assert _same_version(hit, lib) is True


def test_same_version_differs_on_resolution_or_source() -> None:
    """分辨率或来源不同时判为不同版本（保留洗版机会）。"""
    hit = _parse_title("Moana 2026 2160p WEB-DL x265")
    lib_1080p = _parse_title("Moana 2026 1080p WEB-DL x265")
    lib_bluray = _parse_title("Moana 2026 2160p BluRay x265")
    assert _same_version(hit, lib_1080p) is False
    assert _same_version(hit, lib_bluray) is False


def test_same_version_requires_detected_resolution_and_source() -> None:
    """任一侧识别不到分辨率或来源时不得判为同一版本，避免误隐藏。"""
    hit = _parse_title("Moana 2026 2160p WEB-DL x265")
    bare = _parse_title("Moana 2026")
    assert _same_version(hit, bare) is False
    assert _same_version(bare, bare) is False


def test_notify_specs_include_version_source_and_codec() -> None:
    """通知规格行要带版本、来源平台、编码、音轨与大小。"""
    plugin = EffectSubtitleWatchPlus()
    plugin._notify_enabled = True
    plugin._max_items = 10
    grouped = _group_candidates(
        [
            _item(
                14,
                "站点甲",
                "Oppenheimer.2023.IMAX.2160p.WEB-DL.NF.x265.DDP5.1.Atmos-CHD",
                100,
                labels=[],
                page_url="https://a/1",
            )
        ]
    )
    entry = next(iter(grouped.values()))
    plugin._notify_new([entry], [], 0)
    text = plugin.messages[0]["text"]
    assert "版本：IMAX" in text
    assert "来源：WEB-DL（Netflix）" in text
    assert "画质：2160p" in text
    assert "编码：x265" in text
    assert "音轨：DDP 5.1 Atmos" in text
    assert "大小：" in text


def test_build_recent_includes_spec_line() -> None:
    """详情页最近命中同样保留规格行。"""
    grouped = _group_candidates(
        [_item(14, "站点甲", "Oppenheimer.2023.IMAX.2160p.WEB-DL.NF.x265-CHD", 100, labels=[])]
    )
    entry = next(iter(grouped.values()))
    recent = _build_recent({entry["fp"]: entry}, {})
    assert "版本：IMAX" in recent[0]["spec"]
    assert "来源：WEB-DL（Netflix）" in recent[0]["spec"]


def test_promo_text_variants() -> None:
    """促销按倍率与站点文本生成：免费、50%、倍率与剩余时间。"""
    assert _promo_text({"download_factor": 0}) == "免费"
    assert _promo_text({"download_factor": 0.5}) == "50%"
    assert _promo_text({"download_factor": 0, "upload_factor": 2}) == "免费 2X"
    assert _promo_text({"volume": "免费", "free_diff": "2天"}) == "免费（剩 2天）"
    assert _promo_text({}) == ""
    assert _to_count("12") == 12
    assert _to_count(None) == 0


def test_group_keeps_best_promo_and_seeders() -> None:
    """跨站合并取最优惠促销与最大做种数，并保留 HR 标记。"""
    grouped = _group_candidates(
        [
            _item(14, "站点甲", "Moana 2026 2160p", 100, seeders=3, download_factor=0.5, hr=True),
            _item(9, "站点乙", "Moana 2026 2160p", 100, pri=2, seeders=42, download_factor=0),
        ]
    )
    entry = next(iter(grouped.values()))
    assert entry["promo"] == "免费"
    assert entry["seeders"] == 42
    assert entry["hr"] is True
    assert _seed_text(entry) == "做种 42·下载 0"


def test_notify_includes_promo_seeders_and_hr() -> None:
    """通知里要带促销、做种/下载人数与 HR 标记。"""
    plugin = EffectSubtitleWatchPlus()
    plugin._notify_enabled = True
    plugin._max_items = 10
    grouped = _group_candidates(
        [
            _item(
                14,
                "站点甲",
                "Moana 2026 2160p",
                100,
                labels=[],
                seeders=12,
                peers=3,
                download_factor=0,
                free_diff="1天23时",
                hr=True,
            )
        ]
    )
    entry = next(iter(grouped.values()))
    plugin._notify_new([entry], [], 0)
    text = plugin.messages[0]["text"]
    assert "促销：免费（剩 1天23时）" in text
    assert "做种 12·下载 3" in text
    assert "HR" in text


def test_group_candidates_merges_cross_site() -> None:
    """同标题同大小的跨站资源合并为一条，链接取优先级最高站。"""
    grouped = _group_candidates(
        [
            _item(14, "站点甲", "Moana 2026 2160p", 100, pri=1, page_url="https://a/1"),
            _item(9, "站点乙", "Moana 2026 2160p", 100, pri=2, page_url="https://b/1"),
        ]
    )
    assert len(grouped) == 1
    entry = next(iter(grouped.values()))
    assert [site["id"] for site in entry["sites"]] == [14, 9]
    assert entry["link"] == "https://a/1"


def test_group_candidates_keeps_different_size_apart() -> None:
    """大小不同视为不同资源。"""
    grouped = _group_candidates(
        [
            _item(14, "站点甲", "Moana 2026 2160p", 100),
            _item(9, "站点乙", "Moana 2026 2160p", 101),
        ]
    )
    assert len(grouped) == 2


def test_classify_new_item() -> None:
    """未记录过的指纹判定为新增。"""
    grouped = _group_candidates([_item(14, "站点甲", "Moana 2026 2160p", 100)])
    new_items, new_site_items = _classify(grouped, {"items": {}}, True)
    assert len(new_items) == 1
    assert new_site_items == []


def test_classify_new_site_for_known_item() -> None:
    """老资源出现在新站点时可单独提示。"""
    grouped = _group_candidates(
        [
            _item(14, "站点甲", "Moana 2026 2160p", 100),
            _item(9, "站点乙", "Moana 2026 2160p", 100),
        ]
    )
    fingerprint = next(iter(grouped))
    state = {"items": {fingerprint: {"sites": {"14": {"name": "站点甲"}}}}}
    new_items, new_site_items = _classify(grouped, state, True)
    assert new_items == []
    assert len(new_site_items) == 1
    assert [site["id"] for site in new_site_items[0]["new_sites"]] == [9]
    _, muted = _classify(grouped, state, False)
    assert muted == []


def test_prune_seen_removes_expired() -> None:
    """超过保留期的记录被清理。"""
    old = (datetime.now() - timedelta(days=40)).isoformat(timespec="seconds")
    fresh = datetime.now().isoformat(timespec="seconds")
    kept = _prune_seen({"old": {"last": old}, "new": {"last": fresh}})
    assert list(kept) == ["new"]


def test_prune_seen_caps_limit() -> None:
    """超过上限时按最后时间保留最新记录。"""
    now = datetime.now()
    items = {
        f"k{index}": {"last": (now - timedelta(minutes=index)).isoformat(timespec="seconds")}
        for index in range(10)
    }
    kept = _prune_seen(items, keep_days=30, limit=3)
    assert len(kept) == 3
    assert "k0" in kept


def test_filter_candidates_rules() -> None:
    """过滤按分类、关键词、排除词、大小与站内重复生效。"""
    plugin = EffectSubtitleWatchPlus()
    plugin._keywords = ["特效"]
    plugin._exclude_words = ["求片"]
    plugin._match_scope = "all"
    candidates = [
        _item(14, "站点甲", "Moana 2026 2160p 特效字幕", 100),
        _item(14, "站点甲", "Moana 2026 2160p 特效字幕", 100),
        _item(14, "站点甲", "求片：特效字幕", 100),
        _item(14, "站点甲", "特效字幕 音乐现场", 100, category="音乐"),
        _item(14, "站点甲", "特效字幕 零字节", 0),
        _item(14, "站点甲", "普通中字", 100, labels=["中字"]),
    ]
    filtered = plugin._filter_candidates(candidates)
    assert [item["title"] for item in filtered] == ["Moana 2026 2160p 特效字幕"]


def test_filter_scope_title_labels_ignores_description_only() -> None:
    """默认范围只看标题与标签，副标题里的“特效”不会命中。"""
    plugin = EffectSubtitleWatchPlus()
    plugin._keywords = ["特效"]
    plugin._exclude_words = []
    plugin._match_scope = "title_labels"
    candidates = [
        _item(14, "站点甲", "Zodiac 2007 2160p BluRay", 100, description="国配简繁双语六特效字幕", labels=[]),
        _item(14, "站点甲", "Zodiac 2007 2160p BluRay", 101, description="", labels=["特效"]),
        _item(14, "站点甲", "Zodiac 2007 2160p 特效字幕", 102, description="", labels=[]),
    ]
    filtered = plugin._filter_candidates(candidates)
    assert [item["size"] for item in filtered] == [101, 102]


def test_filter_scope_all_includes_description() -> None:
    """范围选“全部字段”时，副标题命中同样算数。"""
    plugin = EffectSubtitleWatchPlus()
    plugin._keywords = ["特效"]
    plugin._exclude_words = []
    plugin._match_scope = "all"
    candidates = [
        _item(14, "站点甲", "Zodiac 2007 2160p BluRay", 100, description="国配简繁双语六特效字幕", labels=[]),
    ]
    assert len(plugin._filter_candidates(candidates)) == 1


def test_filter_scope_title_only_skips_labels() -> None:
    """范围选“仅标题”时，只有标题里的关键词算命中。"""
    plugin = EffectSubtitleWatchPlus()
    plugin._keywords = ["特效"]
    plugin._exclude_words = []
    plugin._match_scope = "title_only"
    candidates = [
        _item(14, "站点甲", "Zodiac 2007 2160p BluRay", 100, description="", labels=["特效"]),
        _item(14, "站点甲", "Zodiac 2007 2160p 特效字幕", 101, description="", labels=[]),
    ]
    filtered = plugin._filter_candidates(candidates)
    assert [item["size"] for item in filtered] == [101]


def test_apply_baseline_records_items() -> None:
    """首次运行把现有资源写入去重表并标记基线完成。"""
    plugin = EffectSubtitleWatchPlus()
    grouped = _group_candidates([_item(14, "站点甲", "Moana 2026 2160p", 100)])
    state = {"items": {}}
    plugin._apply_baseline(state, grouped, datetime.now())
    assert state["baseline_done"] is True
    assert len(state["items"]) == 1


def test_form_matches_default_config() -> None:
    """表单默认值与配置键一一对应，且只使用基础组件。"""
    plugin = EffectSubtitleWatchPlus()
    form, defaults = plugin.get_form()
    assert set(defaults) == set(DEFAULT_CONFIG)

    models: list[str] = []

    def walk(nodes) -> None:
        """递归收集表单里的 model 键。"""
        for node in nodes or []:
            props = node.get("props") or {}
            if props.get("model"):
                models.append(str(props["model"]))
            walk(node.get("content"))

    walk(form)
    assert set(models) <= set(DEFAULT_CONFIG)
    assert "run_once" in models
    assert "sites" in models


def test_get_page_handles_empty_state() -> None:
    """没有运行记录时详情页仍返回可渲染文本块。"""
    plugin = EffectSubtitleWatchPlus()
    plugin._state = {"items": {}, "recent": [], "baseline_done": False}
    page = plugin.get_page()
    assert page and page[0]["component"] == "VAlert"


def test_get_page_renders_spec_with_legacy_fallback() -> None:
    """详情页优先渲染规格行，旧状态没有 spec 时回退到画质。"""
    plugin = EffectSubtitleWatchPlus()
    plugin._state = {
        "items": {},
        "baseline_done": True,
        "last_run": "2026-12-12 10:00:00",
        "recent": [
            {
                "title": "沙丘2（2024）",
                "team": "ADE",
                "quality": "2160p WEB-DL",
                "spec": "版本：IMAX ｜ 来源：WEB-DL（Netflix）",
                "size": "50.0 GB",
                "pubdate": "2026-12-12",
                "sites": ["高清杜比"],
                "link": "",
                "raw": "",
            },
            {
                "title": "旧记录",
                "team": "CHD",
                "quality": "2160p BluRay",
                "size": "10.0 GB",
                "pubdate": "2026-01-01",
                "sites": ["观众"],
                "link": "",
                "raw": "",
            },
        ],
    }
    def _collect_text(node):
        """递归收集页面 JSON 里的所有 text 字段，便于断言渲染内容。"""
        if isinstance(node, dict):
            parts = []
            if isinstance(node.get("text"), str):
                parts.append(node["text"])
            for value in node.values():
                parts.extend(_collect_text(value))
            return parts
        if isinstance(node, list):
            parts = []
            for item in node:
                parts.extend(_collect_text(item))
            return parts
        return []

    text = "\n".join(_collect_text(plugin.get_page() or []))
    assert "版本：IMAX ｜ 来源：WEB-DL（Netflix）" in text
    assert "画质：2160p BluRay" in text


def test_notify_new_includes_team_and_sites() -> None:
    """新增通知里必须带制作组与来源站点。"""
    plugin = EffectSubtitleWatchPlus()
    plugin._notify_enabled = True
    plugin._max_items = 10
    grouped = _group_candidates(
        [
            _item(14, "站点甲", "Moana 2026 2160p TrueHD7.1-DepWeb", 100, labels=[], page_url="https://a/1"),
            _item(9, "站点乙", "Moana 2026 2160p TrueHD7.1-DepWeb", 100, pri=2, labels=[], page_url="https://b/1"),
        ]
    )
    entry = next(iter(grouped.values()))
    plugin._notify_new([entry], [], 0)
    assert len(plugin.messages) == 1
    message = plugin.messages[0]
    assert "发现 1 条新资源" in message["title"]
    assert "制作组：DepWeb" in message["text"]
    assert "站点甲、站点乙" in message["text"]
    assert message["link"] == "https://a/1"


def test_notify_new_respects_max_items_and_tail_note() -> None:
    """超过单次上限时只列前 N 条并提示剩余数量。"""
    plugin = EffectSubtitleWatchPlus()
    plugin._notify_enabled = True
    plugin._max_items = 2
    candidates = [
        _item(14, "站点甲", f"Moana 2026 2160p 第{index}版", 100 + index, labels=[])
        for index in range(4)
    ]
    entries = list(_group_candidates(candidates).values())
    plugin._notify_new(entries, [], 2)
    assert len(plugin.messages) == 1
    assert "还有 2 条未展示" in plugin.messages[0]["text"]


def test_notify_uses_chinese_display_name() -> None:
    """通知标题行用识别后的中文名，而不是英文原名。"""
    plugin = EffectSubtitleWatchPlus()
    plugin._notify_enabled = True
    plugin._max_items = 10
    grouped = _group_candidates(
        [_item(14, "站点甲", "Con Air 1997 2160p TrueHD", 100, labels=[], page_url="https://a/1")]
    )
    entry = next(iter(grouped.values()))
    entry["display"] = "空中监狱（1997）"
    plugin._notify_new([entry], [], 0)
    text = plugin.messages[0]["text"]
    assert "空中监狱（1997）" in text
    assert "制作组" in text


def test_fill_names_caches_and_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    """识别结果写进缓存，命中缓存后不再请求，且受单轮上限约束。"""
    plugin = EffectSubtitleWatchPlus()
    calls: list[str] = []

    def fake(title: str) -> dict:
        """记录调用并返回一个中文名与媒体身份。"""
        calls.append(title)
        return {
            "display": f"中文名{len(calls)}",
            "media_source": "themoviedb",
            "media_id": str(len(calls)),
            "year": 2026,
        }

    monkeypatch.setattr(plugin, "_recognize_media", fake)
    grouped = _group_candidates(
        [_item(14, "站点甲", f"Movie {index} 2026 2160p", 100 + index, labels=[]) for index in range(4)]
    )
    state: dict = {"items": {}, "names": {}}
    assert plugin._fill_names(state, grouped, limit=2) == 2
    assert len(calls) == 2
    assert len(state["names"]) == 2
    assert len(state["identities"]) == 2
    assert plugin._fill_names(state, grouped, limit=5) == 2
    assert len(calls) == 4
    assert plugin._fill_names(state, grouped, limit=5) == 0


def test_fill_names_backfills_identity_for_named_entries(monkeypatch: pytest.MonkeyPatch) -> None:
    """升级前只有中文名、缺媒体身份的旧条目会被回补身份，且回补后不再重复请求。"""
    plugin = EffectSubtitleWatchPlus()

    def fake(title: str) -> dict:
        return {"display": "中文名", "media_source": "themoviedb", "media_id": "562", "year": 1988}

    monkeypatch.setattr(plugin, "_recognize_media", fake)
    grouped = _group_candidates([_item(14, "站点甲", "Die Hard 1988 2160p", 100, labels=[])])
    entry = next(iter(grouped.values()))
    # 模拟升级前的状态：有 names、无 identities
    state: dict = {"items": {}, "names": {entry["fp"]: "虎胆龙威（1988）"}}
    assert plugin._fill_names(state, grouped, limit=5) == 1
    assert state["identities"][entry["fp"]]["media_id"] == "562"
    assert plugin._fill_names(state, grouped, limit=5) == 0


def test_fill_names_recognizes_priority_first(monkeypatch: pytest.MonkeyPatch) -> None:
    """上限不足时优先识别即将推送的那条。"""
    plugin = EffectSubtitleWatchPlus()
    seen: list[str] = []

    def fake(title: str) -> dict:
        """记录识别顺序。"""
        seen.append(title)
        return {"display": "中文名", "media_source": "themoviedb", "media_id": "1", "year": 2026}

    monkeypatch.setattr(plugin, "_recognize_media", fake)
    grouped = _group_candidates(
        [
            _item(14, "站点甲", "Old Movie 2020 2160p", 100, pubdate="2020-01-01", labels=[]),
            _item(14, "站点甲", "New Movie 2026 2160p", 101, pubdate="2026-01-01", labels=[]),
        ]
    )
    old_entry = next(entry for entry in grouped.values() if "Old" in str(entry["title"]))
    plugin._fill_names(
        {"items": {}, "names": {}}, grouped, priority_fps=[old_entry["fp"]], limit=1
    )
    assert seen == [old_entry["title"]]


def test_decorate_and_prune_names() -> None:
    """中文名写到条目上，去重表里没有的缓存会被清掉。"""
    plugin = EffectSubtitleWatchPlus()
    grouped = _group_candidates([_item(14, "站点甲", "Con Air 1997 2160p", 100, labels=[])])
    entry = next(iter(grouped.values()))
    state = {"items": {entry["fp"]: {"last": "2026-11-26T00:00:00"}}, "names": {entry["fp"]: "空中监狱（1997）", "stale": "旧名"}}
    plugin._decorate_names(state, grouped)
    assert entry["display"] == "空中监狱（1997）"
    plugin._prune_names(state)
    assert list(state["names"]) == [entry["fp"]]


def test_build_recent_uses_chinese_name() -> None:
    """详情页最近列表显示中文名，并保留原名备查。"""
    plugin = EffectSubtitleWatchPlus()
    grouped = _group_candidates([_item(14, "站点甲", "Con Air 1997 2160p", 100, labels=[])])
    fingerprint = next(iter(grouped))
    recent = _build_recent(grouped, {fingerprint: "空中监狱（1997）"})
    assert recent[0]["title"] == "空中监狱（1997）"
    assert recent[0]["raw"].startswith("Con Air")
    del plugin


def test_form_uses_multi_select_for_sites(monkeypatch: pytest.MonkeyPatch) -> None:
    """站点改成多选框，默认空列表表示全部站点。"""
    plugin = EffectSubtitleWatchPlus()
    monkeypatch.setattr(
        plugin, "_site_options", lambda: [{"title": "站点甲", "value": 14}, {"title": "站点乙", "value": 9}]
    )
    form, defaults = plugin.get_form()
    assert defaults["sites"] == []
    assert DEFAULT_CONFIG["match_scope"] == "all"

    found: list[dict] = []

    def walk(nodes) -> None:
        """递归查找 sites 字段。"""
        for node in nodes or []:
            props = node.get("props") or {}
            if props.get("model") == "sites":
                found.append(props)
            walk(node.get("content"))

    walk(form)
    assert len(found) == 1
    assert found[0]["multiple"] is True
    assert [item["value"] for item in found[0]["items"]] == [14, 9]


def test_build_recent_limits_and_formats() -> None:
    """最近列表按发布时间倒序并限制条数。"""
    candidates = [
        _item(14, "站点甲", f"Moana 2026 2160p 第{index}版", 100 + index, pubdate=f"2026-10-{index + 1:02d}")
        for index in range(25)
    ]
    recent = _build_recent(_group_candidates(candidates))
    assert len(recent) == 20
    assert recent[0]["pubdate"] == "2026-10-25"


def test_short_truncates_long_text() -> None:
    """长文本按字符数截断并补省略号。"""
    assert _short("a" * 80, 10).endswith("…")
    assert len(_short("a" * 80, 10)) == 10


def test_parse_state_time_handles_missing_and_bad_values() -> None:
    """状态时间解析对空值与非法文本返回 None，正常 ISO 时间可还原。"""
    assert _parse_state_time(None) is None
    assert _parse_state_time("") is None
    assert _parse_state_time("not-a-time") is None
    assert _parse_state_time("2026-11-27T06:30:07") == datetime(2026, 11, 27, 6, 30, 7)


def test_is_due_without_record_or_with_clock_rollback() -> None:
    """没有运行记录或记录时间在将来时，心跳应立即放行。"""
    now = datetime(2026, 11, 27, 12, 0, 0)
    assert _is_due(None, 360, now) is True
    assert _is_due("", 360, now) is True
    assert _is_due("2026-11-27T18:00:00", 360, now) is True


def test_is_due_respects_configured_interval() -> None:
    """未到检查间隔不放行，超过间隔才放行。"""
    now = datetime(2026, 11, 27, 12, 0, 0)
    assert _is_due("2026-11-27T06:30:00", 360, now) is False
    assert _is_due("2026-11-27T05:59:00", 360, now) is True
    assert _is_due("2026-11-27T11:30:00", 30, now) is True
    assert _is_due("2026-11-27T11:31:00", 30, now) is False


def test_next_due_at_adds_interval() -> None:
    """下次到期时间等价于上次运行加检查间隔；无记录返回 None。"""
    assert _next_due_at(None, 360) is None
    assert _next_due_at("2026-11-27T06:30:00", 360) == datetime(2026, 11, 27, 12, 30, 0)


def test_get_service_registers_minute_tick() -> None:
    """启用后注册分钟级心跳，停用时不下发任何服务。"""
    plugin = EffectSubtitleWatchPlus()
    plugin._interval_minutes = 360
    plugin._enabled = False
    assert plugin.get_service() == []

    plugin._enabled = True
    services = plugin.get_service()
    assert len(services) == 1
    assert services[0]["id"] == "EffectSubtitleWatchPlus"
    assert "*/5" in str(services[0]["trigger"])
    assert services[0]["func"] == plugin._tick


def test_tick_only_starts_round_when_due(monkeypatch: pytest.MonkeyPatch) -> None:
    """心跳在未到期时静默跳过，到期或无锚点时启动一轮定时检查。"""
    plugin = EffectSubtitleWatchPlus()
    plugin._enabled = True
    plugin._interval_minutes = 360
    started: list[str] = []
    monkeypatch.setattr(plugin, "_start_round", lambda trigger: started.append(trigger))

    plugin._next_check_at = datetime.now() + timedelta(minutes=5)
    plugin._tick()
    assert started == []

    plugin._next_check_at = datetime.now() - timedelta(seconds=1)
    plugin._tick()
    assert started == ["定时"]

    plugin._next_check_at = None
    plugin._tick()
    assert started == ["定时", "定时"]

    plugin._enabled = False
    plugin._next_check_at = None
    plugin._tick()
    assert started == ["定时", "定时"]


def test_init_plugin_restores_anchor_from_state() -> None:
    """重载后按持久化的上次运行时间恢复锚点，已过期则立即可跑。"""
    plugin = EffectSubtitleWatchPlus()
    plugin.save_data("state", {"items": {}, "last_run": "2026-11-27T06:30:07", "baseline_done": True})
    plugin.init_plugin({"enabled": True, "interval_minutes": 360})
    assert plugin._next_check_at == datetime(2026, 11, 27, 12, 30, 7)
    assert _is_due(plugin._state.get("last_run"), 360, datetime(2026, 11, 27, 15, 0, 0)) is True


def test_round_advances_anchor_even_on_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    """一轮结束（含异常）都把锚点推进一个间隔，避免失败后每 5 分钟重试。"""
    plugin = EffectSubtitleWatchPlus()
    plugin._interval_minutes = 360
    monkeypatch.setattr(plugin, "_run_round", lambda trigger: None)
    before = datetime.now()
    plugin._round_with_lock("定时")
    assert plugin._next_check_at is not None
    assert plugin._next_check_at >= before + timedelta(minutes=359, seconds=59)

    def _boom(trigger: str) -> None:
        """模拟本轮执行抛错。"""
        raise RuntimeError(trigger)

    monkeypatch.setattr(plugin, "_run_round", _boom)
    plugin._next_check_at = None
    plugin._round_with_lock("定时")
    assert plugin._next_check_at is not None


def test_get_page_shows_next_check() -> None:
    """详情页展示下次检查时间，便于确认调度是否被重置。"""
    plugin = EffectSubtitleWatchPlus()
    plugin._enabled = True
    plugin._interval_minutes = 360
    plugin._state = {"items": {}, "recent": [], "baseline_done": True, "last_run": "2026-11-27T06:30:07"}
    plugin._next_check_at = None
    page = plugin.get_page()
    assert "下次检查：2026-11-27 12:30" in page[0]["props"]["text"]


def test_notify_new_builds_structured_content_without_detail_link() -> None:
    """新增通知发送结构化内容：展开块含原始种子名，纯文本保持原样。"""
    plugin = EffectSubtitleWatchPlus()
    plugin._notify_enabled = True
    plugin._max_items = 5
    grouped = _group_candidates(
        [
            _item(14, "站点甲", "Moana 2026 2160p TrueHD7.1-DepWeb", 100, labels=[], page_url="https://a/1"),
            _item(9, "站点乙", "Moana 2026 2160p TrueHD7.1-DepWeb", 100, pri=2, labels=[], page_url="https://b/1"),
        ]
    )
    entry = next(iter(grouped.values()))
    entry["display"] = "海洋奇缘（2026）"
    plugin._notify_new([entry], [], 0)
    message = plugin.messages[0]
    assert message["notice_type"] == "new_items"
    content = message["rich_content"]
    assert content.title == "🎯 特效字幕 · 1 条新资源"
    block_titles = [block.title for block in content.blocks if block.title]
    assert any("海洋奇缘（2026）" in title for title in block_titles)
    block_texts = "\n".join(block.text or "" for block in content.blocks)
    assert "原始种子名：Moana 2026 2160p TrueHD7.1-DepWeb" in block_texts
    assert "查看详情" not in block_texts
    assert "rich_message" not in message
    assert "海洋奇缘（2026）" in message["text"]


def test_notify_baseline_and_new_sites_use_declared_types() -> None:
    """基线、新增站点通知分别带对应通知类型与结构化内容。"""
    plugin = EffectSubtitleWatchPlus()
    plugin._notify_enabled = True
    plugin._keywords = ["特效"]
    plugin._interval_minutes = 360
    plugin._notify_baseline(3)
    baseline = plugin.messages[-1]
    assert baseline["notice_type"] == "baseline"
    assert baseline["rich_content"].fields[0].value == "特效"
    assert baseline["rich_content"].fields[1].value == "360 分钟"

    grouped = _group_candidates(
        [_item(14, "站点甲", "Moana 2026 2160p TrueHD7.1-DepWeb", 100, labels=[], page_url="https://a/1")]
    )
    entry = next(iter(grouped.values()))
    entry["display"] = "海洋奇缘（2026）"
    entry["new_sites"] = [{"name": "站点乙"}]
    plugin._notify_new([], [entry], 0)
    message = plugin.messages[-1]
    assert message["notice_type"] == "new_sites"
    block_texts = "\n".join(block.text or "" for block in message["rich_content"].blocks)
    assert "新增站点：站点乙" in block_texts


def test_get_notification_types_declares_samples() -> None:
    """通知类型声明为纯静态并带完整样本。"""
    types = EffectSubtitleWatchPlus.get_notification_types()
    assert [item.type for item in types] == ["baseline", "new_items", "new_sites"]
    for item in types:
        assert item.sample is not None
        assert item.sample.content is not None
        assert item.sample.title


def test_strip_detail_link_only_for_own_notifications() -> None:
    """发送前只清除本插件通知的详情链接，其他通知保持原样。"""
    plugin = EffectSubtitleWatchPlus()
    own = SimpleNamespace(title="【特效字幕监控Plus】发现 1 条新资源", link="https://mp/1")
    plugin._strip_detail_link(message=own)
    assert own.link is None
    other = SimpleNamespace(title="其它通知", link="https://mp/1")
    plugin._strip_detail_link(message=other)
    assert other.link == "https://mp/1"


def test_to_candidate_captures_download_fields() -> None:
    """归一化时补存种子下载链接与站点鉴权字段。"""
    site = {"id": 7, "name": "站点甲", "pri": 1}
    row = SimpleNamespace(
        title="Moana 2026 2160p TrueHD7.1-DepWeb",
        description="",
        size=1234567890,
        pubdate="2026-10-08 21:55:37",
        page_url="https://example.com/detail/1",
        enclosure="https://example.com/download.php?id=1",
        site_cookie="uid=1; passkey=abc",
        site_ua="Mozilla/5.0",
        site_proxy=False,
        site_downloader="transmission",
        labels=["特效"],
        category="电影",
        seeders=10,
        peers=2,
        downloadvolumefactor=0,
        uploadvolumefactor=1,
        volume_factor="",
        freedate_diff="",
        hit_and_run=False,
    )
    candidate = EffectSubtitleWatchPlus._to_candidate(site, row)
    assert candidate["enclosure"] == "https://example.com/download.php?id=1"
    assert candidate["site_cookie"] == "uid=1; passkey=abc"
    assert candidate["site_ua"] == "Mozilla/5.0"
    assert candidate["site_proxy"] is False
    assert candidate["site_downloader"] == "transmission"


def test_group_candidates_carries_download_fields() -> None:
    """分组时把下载所需的种子链接、站点 Cookie 与分类透传到条目。"""
    a = _item(7, "站点甲", "Moana 2026 2160p TrueHD7.1-DepWeb", 100, page_url="https://a/1")
    a["enclosure"] = "https://a/dl/1"
    a["site_cookie"] = "ck1"
    a["site_ua"] = "ua1"
    a["site_proxy"] = False
    b = _item(8, "站点乙", "Moana 2026 2160p TrueHD7.1-DepWeb", 100, pri=2, page_url="https://b/1")
    b["enclosure"] = "https://b/dl/1"
    b["site_cookie"] = "ck2"
    b["site_ua"] = "ua2"
    b["site_proxy"] = False
    grouped = _group_candidates([a, b])
    assert len(grouped) == 1
    entry = next(iter(grouped.values()))
    # 优先级最高的站点（pri=1 的站点甲）的链接与鉴权信息被采用
    assert entry["enclosure"] == "https://a/dl/1"
    assert entry["site_cookie"] == "ck1"
    assert entry["category"] == "电影"
    assert entry["download_site"] == 7


def test_build_recent_includes_download_fields() -> None:
    """详情页数据源（recent）带上指纹、种子链接与原始标题，供下载按钮使用。"""
    item = _item(7, "站点甲", "Moana 2026 2160p TrueHD7.1-DepWeb", 100, page_url="https://a/1")
    item["enclosure"] = "https://a/dl/1"
    item["site_cookie"] = "ck1"
    item["site_ua"] = "ua1"
    item["site_proxy"] = False
    grouped = _group_candidates([item])
    recent = _build_recent(grouped, {})
    assert len(recent) == 1
    entry = recent[0]
    assert entry["fp"]
    assert entry["enclosure"] == "https://a/dl/1"
    assert entry["site_cookie"] == "ck1"
    assert entry["raw_title"] == "Moana 2026 2160p TrueHD7.1-DepWeb"
    assert entry["download_site"] == 7


def test_entry_links_builds_detail_links() -> None:
    """为有详情页链接的资源生成通知链接，缺链接的跳过。"""
    links = module._entry_links(
        [
            {"display": "沙丘2", "title": "Dune 2", "link": "https://a/1"},
            {"display": "无名", "title": "Noname", "link": ""},
        ]
    )
    assert len(links) == 1
    assert links[0].label.startswith("1.")
    assert links[0].url == "https://a/1"


def test_get_api_declares_download_route() -> None:
    """下载接口声明为带 bearer 鉴权的 GET 路由。"""
    plugin = EffectSubtitleWatchPlus()
    apis = plugin.get_api()
    assert len(apis) == 2
    download = next(api for api in apis if api["path"] == "/download")
    assert download["auth"] == "bear"
    assert download["methods"] == ["GET"]
    delete = next(api for api in apis if api["path"] == "/delete")
    assert delete["auth"] == "bear"
    assert delete["methods"] == ["GET"]


def test_api_download_rejects_missing_enclosure() -> None:
    """资源缺种子下载链接时拒绝下载并给出原因。"""
    plugin = EffectSubtitleWatchPlus()
    plugin._state = {"recent": [{"fp": "abc|1", "title": "X", "enclosure": ""}]}
    result = plugin.api_download(fp="abc|1")
    assert result["success"] is False
    assert "种子下载链接" in result["message"]


def test_api_download_not_found() -> None:
    """按不存在的指纹下载时返回未找到。"""
    plugin = EffectSubtitleWatchPlus()
    plugin._state = {"recent": []}
    result = plugin.api_download(fp="missing")
    assert result["success"] is False
    assert result["message"] == "未找到该资源"


def _install_fake_download_chain(monkeypatch: pytest.MonkeyPatch) -> dict:
    """注入假的下载/媒体链模块，捕获传给 download_single 的上下文。"""
    import sys as _sys
    from types import ModuleType

    captured: dict = {}

    class _DownloadChain:
        def download_single(self, context, username=None, return_detail=False, **kwargs):
            captured["context"] = context
            captured["username"] = username
            captured["return_detail"] = return_detail
            result = captured.get("result")
            if result is not None:
                return result
            return ("hash123", None) if return_detail else "hash123"

    class _MediaChain:
        def recognize_by_meta(self, meta, mtype=None, **kwargs):
            return SimpleNamespace(type=mtype, title="Resident Evil", tmdb_id=123)

    def _MetaInfo(title=None, subtitle=None, mtype=None, **kwargs):
        return SimpleNamespace(title=title, type=mtype)

    def _mkmod(name: str, attrs: dict):
        mod = ModuleType(name)
        for key, value in attrs.items():
            setattr(mod, key, value)
        return mod

    for pkg in ("app.chain", "app.domain"):
        monkeypatch.setitem(_sys.modules, pkg, ModuleType(pkg))
    monkeypatch.setitem(
        _sys.modules, "app.chain.download",
        _mkmod("app.chain.download", {"DownloadChain": _DownloadChain}),
    )
    monkeypatch.setitem(
        _sys.modules, "app.chain.media",
        _mkmod("app.chain.media", {"MediaChain": _MediaChain}),
    )
    monkeypatch.setitem(
        _sys.modules, "app.domain.context",
        _mkmod("app.domain.context", {
            "Context": lambda **kw: SimpleNamespace(**kw),
            "MediaInfo": lambda **kw: SimpleNamespace(**kw),
            "TorrentInfo": lambda **kw: SimpleNamespace(**kw),
        }),
    )
    monkeypatch.setitem(
        _sys.modules, "app.domain.metainfo",
        _mkmod("app.domain.metainfo", {"MetaInfo": _MetaInfo}),
    )
    return captured


def test_api_download_builds_context_with_meta_info(monkeypatch: pytest.MonkeyPatch) -> None:
    """下载时必须带上 meta_info，且返回下载器确认的 hash。"""
    captured = _install_fake_download_chain(monkeypatch)
    plugin = EffectSubtitleWatchPlus()
    plugin._state = {
        "recent": [{
            "fp": "abc|1",
            "raw_title": "Resident Evil 2026 1080p",
            "title": "生化危机",
            "enclosure": "https://site/download.php?id=1",
            "site_cookie": "cookie=1",
            "site_ua": "ua",
            "site_proxy": False,
            "category": "电影",
            "download_site": 1,
            "download_site_name": "站点",
            "size_bytes": 100,
            "seeders": 5,
            "link": "https://site/details.php?id=1",
        }]
    }
    result = plugin.api_download(fp="abc|1")
    assert result["success"] is True
    assert result["data"]["hash"] == "hash123"
    context = captured["context"]
    assert context.meta_info is not None
    assert context.media_info is not None
    assert context.torrent_info.enclosure == "https://site/download.php?id=1"
    assert captured["return_detail"] is True


def test_api_download_reports_failure_when_chain_returns_none(monkeypatch: pytest.MonkeyPatch) -> None:
    """下载链未确认（返回空）时不得伪装成功，必须返回失败与原因。"""
    captured = _install_fake_download_chain(monkeypatch)
    captured["result"] = (None, "下载上下文缺少媒体、元数据或种子信息")
    plugin = EffectSubtitleWatchPlus()
    plugin._state = {
        "recent": [{
            "fp": "abc|1",
            "raw_title": "Resident Evil 2026 1080p",
            "title": "生化危机",
            "enclosure": "https://site/download.php?id=1",
            "site_cookie": "cookie=1",
            "site_ua": "ua",
            "site_proxy": False,
            "category": "电影",
            "download_site": 1,
            "download_site_name": "站点",
            "size_bytes": 100,
            "seeders": 5,
            "link": "https://site/details.php?id=1",
        }]
    }
    result = plugin.api_download(fp="abc|1")
    assert result["success"] is False
    assert "下载上下文缺少媒体" in result["message"]


def test_api_download_marks_downloading(monkeypatch: pytest.MonkeyPatch) -> None:
    """下载成功后在状态里记录“下载中”标记，供详情页表格展示。"""
    _install_fake_download_chain(monkeypatch)
    plugin = EffectSubtitleWatchPlus()
    plugin._state = {
        "recent": [{
            "fp": "abc|1",
            "raw_title": "Resident Evil 2026 1080p",
            "title": "生化危机",
            "enclosure": "https://site/download.php?id=1",
            "site_cookie": "cookie=1",
            "site_ua": "ua",
            "site_proxy": False,
            "category": "电影",
            "download_site": 1,
            "download_site_name": "站点",
            "size_bytes": 100,
            "seeders": 5,
            "link": "https://site/details.php?id=1",
        }]
    }
    result = plugin.api_download(fp="abc|1")
    assert result["success"] is True
    assert plugin._state["downloading"]["abc|1"]["hash"] == "hash123"


def _history_row(rid: int, dest: str = "/lib/Movie (2020).mkv", **kwargs):
    """构造一条整理历史 ORM 记录桩。"""
    defaults = dict(
        id=rid,
        status=True,
        title="Movie",
        year="2020",
        dest=dest,
        dest_storage="local",
        dest_fileitem={"path": dest, "storage": "local", "type": "file"},
        src="/dl/Movie.mkv",
        src_storage="local",
        src_fileitem={"path": "/dl/Movie.mkv", "storage": "local", "type": "file"},
        mode="copy",
        download_hash="hash1",
        downloader="qB",
    )
    defaults.update(kwargs)
    return SimpleNamespace(**defaults)


def _install_fake_library_stack(
    monkeypatch: pytest.MonkeyPatch, rows=None, captured: dict | None = None
) -> dict:
    """注入整理历史 / 存储 / 下载 / 文件项桩，捕获删除调用。"""
    import sys as _sys
    from types import ModuleType

    captured = captured if captured is not None else {}
    rows = rows if rows is not None else []

    def _mkmod(name: str, attrs: dict):
        mod = ModuleType(name)
        for key, value in attrs.items():
            setattr(mod, key, value)
        return mod

    for pkg in ("app", "app.db", "app.db.oper", "app.schemas", "app.chain"):
        if pkg not in _sys.modules:
            monkeypatch.setitem(_sys.modules, pkg, ModuleType(pkg))

    class _TransferHistoryOper:
        def __init__(self) -> None:
            captured.setdefault("deleted", [])
        def get_by(self, mtype=None, media_source=None, media_id=None, **kwargs):
            return list(rows)
        def delete(self, historyid: int) -> None:
            captured["deleted"].append(historyid)

    class _StorageChain:
        def delete_media_file(self, fileitem, delete_self=True) -> bool:
            captured.setdefault("deleted_media", []).append(fileitem)
            return True
        def delete_file(self, fileitem) -> bool:
            captured.setdefault("deleted_files", []).append(fileitem)
            return True

    class _DownloadChain:
        def remove_downloading(self, hash_str: str, name=None) -> bool:
            captured.setdefault("removed", []).append((hash_str, name))
            return True
        def downloading(self):
            return captured.get("active_tasks", [])

    def _FileItem(**kwargs):
        return SimpleNamespace(**kwargs)

    monkeypatch.setitem(
        _sys.modules, "app.db.oper.transferhistory",
        _mkmod("app.db.oper.transferhistory", {"TransferHistoryOper": _TransferHistoryOper}),
    )
    monkeypatch.setitem(
        _sys.modules, "app.chain.storage",
        _mkmod("app.chain.storage", {"StorageChain": _StorageChain}),
    )
    monkeypatch.setitem(
        _sys.modules, "app.chain.download",
        _mkmod("app.chain.download", {"DownloadChain": _DownloadChain}),
    )
    monkeypatch.setitem(
        _sys.modules, "app.schemas.file",
        _mkmod("app.schemas.file", {"FileItem": _FileItem}),
    )
    return captured


def test_library_versions_lists_movie_records(monkeypatch: pytest.MonkeyPatch) -> None:
    """电影命中时按媒体身份列出库内已整理的成功版本。"""
    _install_fake_library_stack(monkeypatch, rows=[_history_row(1)])
    plugin = EffectSubtitleWatchPlus()
    entry = {"category": "电影", "media_source": "themoviedb", "media_id": "27205"}
    versions = plugin._library_versions(entry)
    assert len(versions) == 1
    assert versions[0]["id"] == 1
    assert versions[0]["dest"] == "/lib/Movie (2020).mkv"
    assert versions[0]["download_hash"] == "hash1"


def test_library_versions_skips_tv(monkeypatch: pytest.MonkeyPatch) -> None:
    """电视剧不参与库内旧版清理。"""
    _install_fake_library_stack(monkeypatch, rows=[_history_row(1)])
    plugin = EffectSubtitleWatchPlus()
    entry = {"category": "电视剧", "media_source": "themoviedb", "media_id": "1"}
    assert plugin._library_versions(entry) == []


def test_library_versions_skips_missing_identity(monkeypatch: pytest.MonkeyPatch) -> None:
    """没有媒体来源或原生 ID 时不查询库内记录。"""
    _install_fake_library_stack(monkeypatch, rows=[_history_row(1)])
    plugin = EffectSubtitleWatchPlus()
    entry = {"category": "电影", "media_source": "", "media_id": ""}
    assert plugin._library_versions(entry) == []


def test_library_versions_filters_failed_and_empty_dest(monkeypatch: pytest.MonkeyPatch) -> None:
    """只保留成功且带目标路径的整理记录。"""
    rows = [
        _history_row(1, "/lib/ok.mkv"),
        _history_row(2, "/lib/fail.mkv", status=False),
        _history_row(3, ""),
    ]
    _install_fake_library_stack(monkeypatch, rows=rows)
    plugin = EffectSubtitleWatchPlus()
    entry = {"category": "电影", "media_source": "themoviedb", "media_id": "27205"}
    assert [v["id"] for v in plugin._library_versions(entry)] == [1]


def test_library_versions_includes_parsed_specs(monkeypatch: pytest.MonkeyPatch) -> None:
    """库内记录应带上从源/目标路径解析出的版本规格，供同版本过滤比对。"""
    _install_fake_library_stack(
        monkeypatch,
        rows=[
            _history_row(
                1,
                dest="/lib/Resident Evil 2026 GER BluRay 2160p DoVi HDR10 x265 10bit-CHD.mkv",
                src="/dl/Resident Evil 2026 GER BluRay 2160p DoVi HDR10 x265 10bit-CHD.mkv",
            )
        ],
    )
    plugin = EffectSubtitleWatchPlus()
    entry = {"category": "电影", "media_source": "themoviedb", "media_id": "1423191"}
    versions = plugin._library_versions(entry)
    assert versions[0]["specs"]["pix"] == "2160p"
    assert versions[0]["specs"]["source"] == "BluRay"


def test_get_page_filters_same_version_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    """库里已有同一版本时，该行从“最近命中”表里被过滤掉。"""
    _install_fake_library_stack(
        monkeypatch,
        rows=[
            _history_row(
                1,
                dest="/lib/Resident Evil 2026 GER BluRay 2160p DoVi HDR10 x265 10bit-CHD.mkv",
                src="/dl/Resident Evil 2026 GER BluRay 2160p DoVi HDR10 x265 10bit-CHD.mkv",
            )
        ],
    )
    plugin = EffectSubtitleWatchPlus()
    plugin._state = {
        "items": {},
        "baseline_done": True,
        "recent": [{
            "fp": "abc|1",
            "title": "生化危机：爆发夜（2026）",
            "raw_title": "Resident Evil 2026 GER BluRay 2160p DoVi HDR10 x265 10bit-CHD",
            "spec": "2160p ｜ 编码：x265 10bit",
            "size": "18.7 GB",
            "size_bytes": 0,
            "seeders": 0,
            "seed_text": "0/0",
            "pubdate": "2026-12-22",
            "sites": ["站点甲"],
            "link": "",
            "category": "电影",
            "media_source": "themoviedb",
            "media_id": "1423191",
        }]
    }

    def _collect_text(node):
        if isinstance(node, dict):
            parts = []
            if isinstance(node.get("text"), str):
                parts.append(node["text"])
            for value in node.values():
                parts.extend(_collect_text(value))
            return parts
        if isinstance(node, list):
            parts = []
            for item in node:
                parts.extend(_collect_text(item))
            return parts
        return []

    text = "\n".join(_collect_text(plugin.get_page() or []))
    assert "生化危机：爆发夜" not in text


def test_api_delete_two_click_flow(monkeypatch: pytest.MonkeyPatch) -> None:
    """首次点击列清单并锁定，二次点击才真正删除并清空锁定。"""
    captured = _install_fake_library_stack(monkeypatch, rows=[_history_row(1)])
    plugin = EffectSubtitleWatchPlus()
    plugin._state = {
        "recent": [{
            "fp": "abc|1",
            "title": "Movie",
            "category": "电影",
            "media_source": "themoviedb",
            "media_id": "27205",
        }]
    }
    first = plugin.api_delete(fp="abc|1")
    assert first["success"] is True
    # 前端严格校验三字段信封：顶层必须恰好是 success/message/data，多一个键（如 armed）都会报“服务器返回了无效响应”
    assert set(first.keys()) == {"success", "message", "data"}
    assert "已锁定删除" in first["message"]
    assert "确认删除" in first["message"]
    # 首次点击只回传展示字段，不得把 fileitem 原始 JSON 塞进响应
    assert first["data"] and first["data"][0]["dest"] == "/lib/Movie (2020).mkv"
    assert "dest_fileitem" not in first["data"][0]
    assert "src_fileitem" not in first["data"][0]
    assert "abc|1" in plugin._delete_armed
    assert captured.get("deleted", []) == []

    second = plugin.api_delete(fp="abc|1", confirm="confirm")
    assert second["success"] is True
    assert captured["deleted"] == [1]
    assert captured["deleted_media"]
    assert captured["removed"] == [("hash1", "qB")]
    assert "abc|1" not in plugin._delete_armed


def test_api_delete_no_records(monkeypatch: pytest.MonkeyPatch) -> None:
    """库内没有旧版本时直接拒绝删除。"""
    _install_fake_library_stack(monkeypatch, rows=[])
    plugin = EffectSubtitleWatchPlus()
    plugin._state = {
        "recent": [{
            "fp": "abc|1",
            "category": "电影",
            "media_source": "themoviedb",
            "media_id": "1",
        }]
    }
    result = plugin.api_delete(fp="abc|1")
    assert result["success"] is False
    assert "旧版本" in result["message"]


def test_get_page_shows_confirm_button_when_armed(monkeypatch: pytest.MonkeyPatch) -> None:
    """首击「删旧版」后宿主自动刷新页面，该行按钮应变成「确认删除？」持续可见。"""
    _install_fake_library_stack(monkeypatch, rows=[_history_row(1)])
    plugin = EffectSubtitleWatchPlus()
    plugin._state = {
        "items": {},
        "baseline_done": True,
        "recent": [{
            "fp": "abc|1",
            "title": "Movie（2020）",
            "raw_title": "Movie 2020 BluRay 1080p x264",
            "spec": "1080p",
            "size": "2.0 GB",
            "size_bytes": 0,
            "seeders": 0,
            "seed_text": "0/0",
            "pubdate": "2026-12-22",
            "sites": ["站点甲"],
            "link": "",
            "category": "电影",
            "media_source": "themoviedb",
            "media_id": "27205",
        }]
    }

    def _collect_text(node):
        if isinstance(node, dict):
            parts = []
            if isinstance(node.get("text"), str):
                parts.append(node["text"])
            for value in node.values():
                parts.extend(_collect_text(value))
            return parts
        if isinstance(node, list):
            parts = []
            for item in node:
                parts.extend(_collect_text(item))
            return parts
        return []

    # 未锁定时显示「删旧版」
    text = "\n".join(_collect_text(plugin.get_page() or []))
    assert "删旧版" in text
    assert "确认删除？" not in text

    # 首击锁定后，刷新页面应显示「确认删除？」按钮和将删除的清单
    plugin.api_delete(fp="abc|1")
    text = "\n".join(_collect_text(plugin.get_page() or []))
    assert "确认删除？" in text
    assert "删旧版" not in text
    assert "将删除以下" in text
    assert "/lib/Movie (2020).mkv" in text


def test_is_armed_expires(monkeypatch: pytest.MonkeyPatch) -> None:
    """锁定超过窗口期后应视为未锁定，并清理过期令牌。"""
    import time

    plugin = EffectSubtitleWatchPlus()
    plugin._delete_armed["abc|1"] = time.time() - 999
    assert plugin._is_armed("abc|1") is False
    assert "abc|1" not in plugin._delete_armed

    plugin._delete_armed["abc|1"] = time.time()
    assert plugin._is_armed("abc|1") is True


def test_fileitem_size_parses_dict_and_json_string() -> None:
    """从 fileitem 提取大小，兼容 dict 与 JSON 字符串，缺省/非法返回 None。"""
    assert _fileitem_size({"size": 1439648353}) == 1439648353
    assert _fileitem_size('{"size": 1508878730}') == 1508878730
    assert _fileitem_size({"size": 0}) is None
    assert _fileitem_size({}) is None
    assert _fileitem_size(None) is None
    assert _fileitem_size("not-json") is None


def test_library_versions_includes_size(monkeypatch: pytest.MonkeyPatch) -> None:
    """库内旧版本记录应带文件大小（优先 dest_fileitem，其次 src_fileitem）。"""
    _install_fake_library_stack(
        monkeypatch,
        rows=[
            _history_row(
                1,
                dest_fileitem={"path": "/lib/Movie (2020).mkv", "storage": "local", "type": "file", "size": 2147483648},
            )
        ],
    )
    plugin = EffectSubtitleWatchPlus()
    entry = {"category": "电影", "media_source": "themoviedb", "media_id": "27205"}
    versions = plugin._library_versions(entry)
    assert versions[0]["size"] == 2147483648


def test_get_page_shows_version_size(monkeypatch: pytest.MonkeyPatch) -> None:
    """「库内旧版」列与锁定后的确认清单都应带文件大小。"""
    _install_fake_library_stack(
        monkeypatch,
        rows=[
            _history_row(
                1,
                dest_fileitem={"path": "/lib/Movie (2020).mkv", "storage": "local", "type": "file", "size": 3221225472},
            )
        ],
    )
    plugin = EffectSubtitleWatchPlus()
    plugin._state = {
        "items": {},
        "baseline_done": True,
        "recent": [{
            "fp": "abc|1",
            "title": "Movie（2020）",
            "raw_title": "Movie 2020 BluRay 1080p x264",
            "spec": "1080p",
            "size": "2.0 GB",
            "size_bytes": 0,
            "seeders": 0,
            "seed_text": "0/0",
            "pubdate": "2026-12-22",
            "sites": ["站点甲"],
            "link": "",
            "category": "电影",
            "media_source": "themoviedb",
            "media_id": "27205",
        }]
    }

    def _collect_text(node):
        if isinstance(node, dict):
            parts = []
            if isinstance(node.get("text"), str):
                parts.append(node["text"])
            for value in node.values():
                parts.extend(_collect_text(value))
            return parts
        if isinstance(node, list):
            parts = []
            for item in node:
                parts.extend(_collect_text(item))
            return parts
        return []

    # 未锁定时「库内旧版」列显示大小
    text = "\n".join(_collect_text(plugin.get_page() or []))
    assert "3.0 GB" in text

    # 锁定后的确认清单也显示大小
    plugin.api_delete(fp="abc|1")
    text = "\n".join(_collect_text(plugin.get_page() or []))
    assert "3.0 GB" in text
    assert "/lib/Movie (2020).mkv" in text


def _page_text(page) -> str:
    """递归收集 JSON 页面节点里的所有文本，便于断言。"""
    def _walk(node):
        if isinstance(node, dict):
            parts = []
            if isinstance(node.get("text"), str):
                parts.append(node["text"])
            for value in node.values():
                parts.extend(_walk(value))
            return parts
        if isinstance(node, list):
            parts = []
            for item in node:
                parts.extend(_walk(item))
            return parts
        return []

    return "\n".join(_walk(page or []))


def _movie_recent_state(downloading=None) -> dict:
    state = {
        "items": {},
        "baseline_done": True,
        "recent": [{
            "fp": "abc|1",
            "title": "Movie（2020）",
            "raw_title": "Movie 2020 BluRay 1080p x264",
            "spec": "1080p",
            "size": "2.0 GB",
            "size_bytes": 0,
            "seeders": 0,
            "seed_text": "0/0",
            "pubdate": "2026-12-22",
            "sites": ["站点甲"],
            "link": "",
            "category": "电影",
            "media_source": "themoviedb",
            "media_id": "27205",
        }]
    }
    if downloading:
        state["downloading"] = downloading
    return state


def test_active_download_hashes_parses_tasks(monkeypatch: pytest.MonkeyPatch) -> None:
    """从下载器任务列表里提取活跃 hash，兼容对象与字典。"""
    captured = _install_fake_library_stack(monkeypatch, rows=[])
    captured["active_tasks"] = [SimpleNamespace(hash="hashA"), {"hash": "hashB"}]
    plugin = EffectSubtitleWatchPlus()
    assert plugin._active_download_hashes() == {"hashA", "hashB"}


def test_active_download_hashes_returns_none_on_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """查询下载器失败时返回 None（未知），不抛异常。"""
    _install_fake_library_stack(monkeypatch, rows=[])
    dl = sys.modules["app.chain.download"]

    class _Broken:
        def downloading(self):
            raise RuntimeError("boom")

    monkeypatch.setattr(dl, "DownloadChain", _Broken)
    plugin = EffectSubtitleWatchPlus()
    assert plugin._active_download_hashes() is None


def test_get_page_shows_downloading_marker_when_active(monkeypatch: pytest.MonkeyPatch) -> None:
    """下载任务仍在下载器活跃列表时显示「下载中」。"""
    captured = _install_fake_library_stack(monkeypatch, rows=[])
    captured["active_tasks"] = [SimpleNamespace(hash="hash123")]
    plugin = EffectSubtitleWatchPlus()
    plugin._state = _movie_recent_state({"abc|1": {"hash": "hash123", "at": "2026-12-24T00:00:00"}})
    assert "下载中" in _page_text(plugin.get_page())


def test_get_page_hides_downloading_marker_when_finished(monkeypatch: pytest.MonkeyPatch) -> None:
    """下载任务已不在下载器活跃列表时，不再显示「下载中」，并清理状态。"""
    captured = _install_fake_library_stack(monkeypatch, rows=[])
    captured["active_tasks"] = []
    plugin = EffectSubtitleWatchPlus()
    plugin._state = _movie_recent_state({"abc|1": {"hash": "hash123", "at": "2026-12-24T00:00:00"}})
    assert "下载中" not in _page_text(plugin.get_page())
    assert "abc|1" not in plugin._state["downloading"]


def test_library_versions_parses_specs_from_dir_path(monkeypatch: pytest.MonkeyPatch) -> None:
    """源路径是目录（末尾带 /）时，也要能解析出目录名里的版本规格。"""
    _install_fake_library_stack(
        monkeypatch,
        rows=[
            _history_row(
                1,
                dest="/lib/铁血战士 (1987)/",
                src="/dl/Predator.1987.V2.2160p.UHD.BluRay.HEVC.DTS-HD.MA.5.1@guoren/",
            )
        ],
    )
    plugin = EffectSubtitleWatchPlus()
    entry = {"category": "电影", "media_source": "themoviedb", "media_id": "106"}
    versions = plugin._library_versions(entry)
    assert versions[0]["specs"]["pix"] == "2160p"
    assert versions[0]["specs"]["source"] == "UHD BluRay"


def test_get_page_filters_same_version_dir_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    """库内整理记录的源路径是目录（末尾带 /）时，同版本命中仍应被过滤掉。"""
    _install_fake_library_stack(
        monkeypatch,
        rows=[
            _history_row(
                1,
                dest="/lib/铁血战士 (1987)/",
                src="/dl/Predator.1987.V2.2160p.UHD.BluRay.HEVC.DTS-HD.MA.5.1@guoren/",
            )
        ],
    )
    plugin = EffectSubtitleWatchPlus()
    plugin._state = {
        "items": {},
        "baseline_done": True,
        "recent": [{
            "fp": "predator 1987 v2 2160p uhd bluray hevc dts hd ma 5 1 guoren|63941325619",
            "title": "铁血战士（1987）",
            "raw_title": "Predator 1987 V2 2160p UHD BluRay HEVC DTS-HD MA 5.1@guoren",
            "spec": "2160p",
            "size": "60.0 GB",
            "size_bytes": 0,
            "seeders": 0,
            "seed_text": "0/0",
            "pubdate": "2026-12-22",
            "sites": ["站点甲"],
            "link": "",
            "category": "电影",
            "media_source": "themoviedb",
            "media_id": "106",
        }]
    }
    text = _page_text(plugin.get_page())
    assert "铁血战士" not in text


def test_get_page_shows_recent_limit_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    """详情页「最近命中」表应展示缓存上限（RECENT_LIMIT）条，而不是硬编码 10 条。"""
    _install_fake_library_stack(monkeypatch, rows=[])
    plugin = EffectSubtitleWatchPlus()
    recent = [
        {
            "fp": f"fp{i}|{i}",
            "title": f"影片{i}号（2020）",
            "raw_title": f"Movie {i} 2020 BluRay 1080p x264",
            "spec": "1080p",
            "size": "2.0 GB",
            "size_bytes": 0,
            "seeders": 0,
            "seed_text": "0/0",
            "pubdate": f"2026-12-{i:02d}",
            "sites": ["站点甲"],
            "link": "",
            "category": "电影",
            "media_source": "themoviedb",
            "media_id": str(1000 + i),
        }
        for i in range(1, 21)
    ]
    plugin._state = {"items": {}, "baseline_done": True, "recent": recent}
    text = _page_text(plugin.get_page())
    assert "影片1号" in text
    assert "影片20号" in text  # 第 20 条也应展示，不再被截断到 10 条
