# -*- coding: utf-8 -*-
"""知枢工作台全链路离线回归测试套件（不污染生产库）。"""
import json
import os
import tempfile
import threading
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from khub import adapters, config, pipeline, weaver
from khub.adapters.base import FetchResult
from khub.adapters.wechat_web import _extract_wechat_mp
from khub.schema import Record, Segment
from khub.store import Store


def test_adapters_and_extract():
    raw = (
        "7.25 复制打开抖音，看看【测试作品】https://v.douyin.com/iYabc123/ \n"
        "【B站干货】 https://b23.tv/xyz987\n"
        "小红书分享 http://xhslink.com/a/test111\n"
        "知乎专栏 https://zhuanlan.zhihu.com/p/654321\n"
        "公众号 https://mp.weixin.qq.com/s/abcdefg\n"
        "YouTube https://youtu.be/dQw4w9WgXcQ"
    )
    srcs = adapters.extract_sources(raw)
    assert len(srcs) == 6, f"expected 6 urls, got {srcs}"
    names = [adapters.pick(s).name for s in srcs]
    assert names == ["douyin", "bilibili", "xiaohongshu", "zhihu", "web", "youtube"], names

    # 微信公众号正文提取测试
    wx_html = '''
    <html><head><meta property="og:title" content="深度学习脱水指南"/></head>
    <body><a id="js_name">认知实验室</a>
    <div id="js_content"><p>第一段核心干货内容，信息密度很高。</p><p>第二段实操方法拆解步骤说明。</p></div>
    <script>var footer = 1;</script></body></html>
    '''
    title, author, body = _extract_wechat_mp(wx_html)
    assert title == "深度学习脱水指南"
    assert author == "认知实验室"
    assert "第一段核心干货" in body and "footer" not in body
    print("  [OK] 五大来源路由、分享口令清洗与公众号正文抽取")


def test_store_dehydrator_and_workbench():
    with tempfile.TemporaryDirectory() as td:
        old_data = config.DATA_DIR
        try:
            dbp = Path(td) / "test.db"
            st = Store(db_path=dbp, auto_migrate_legacy=False)

            # 1) 写入高密、低密两条记录，验证过滤与中文子串检索
            r_high = Record(
                record_id="bilibili_BV1test00001",
                platform="bilibili",
                platform_id="BV1test00001",
                title="如何用第一性原理拆解开源工具源码",
                author="测试UP主",
                status="text",
                density_score=86,
                density_tier="high",
                content_type="tool_project",
                horizon_dim="depth",
                one_liner="三步读懂任意 GitHub 项目主干数据流",
                category="AI与编程",
                tags=["开源工具", "源码阅读"],
                summary="讲解如何先抓数据结构再看入口。",
                key_points=["先看 Schema", "再追主干调用链"],
                workbench_state="inbox",
                transcript="今天我们用第一性原理拆解复杂的开源项目架构，拒绝盲目从头读代码。",
                segments=[Segment(0.0, 5.2, "今天我们用第一性原理拆解复杂的开源项目架构")],
            )
            r_low = Record(
                record_id="douyin_999",
                platform="douyin",
                platform_id="999",
                title="纯卡点BGM炫酷转场",
                status="no_content",
                density_score=5,
                density_tier="low",
                noise_reason="纯音乐无实质内容",
                transcript="",
            )
            st.upsert(r_high, write_md=False)
            st.upsert(r_low, write_md=False)

            curated = st.list_records(exclude_low=True)
            assert len(curated) == 1 and curated[0].record_id == "bilibili_BV1test00001"

            hits = st.search("第一性原理")
            assert len(hits) == 1 and hits[0]["record_id"] == "bilibili_BV1test00001"

            # 2) 验证步骤勾选与交付物保存
            sid = st.add_action_step("bilibili_BV1test00001", "克隆目标仓库并画数据流图")
            assert sid > 0
            toggled = st.toggle_action_step(sid, True)
            assert toggled["status"] == "done"

            deliv = st.save_deliverable(
                "bilibili_BV1test00001", "evaluate", "测试工具评估单", "## 结论\n值得投入使用"
            )
            assert deliv["id"] > 0 and Path(deliv["md_path"]).is_file()
            try:
                Path(deliv["md_path"]).unlink()
            except Exception:
                pass

            # 3) 验证队列幂等与恢复
            j1, reused1 = st.enqueue("ingest", {"input": "BV1test00001"}, idem="k1")
            j2, reused2 = st.enqueue("ingest", {"input": "BV1test00001"}, idem="k1")
            assert j1 == j2 and not reused1 and reused2
            claimed = st.claim_job()
            assert claimed["id"] == j1 and claimed["status"] == "running"
            assert st.recover_stale_jobs() == 1

            # 4) 验证本地文档抓取入库不误删原文件
            sample_md = Path(td) / "笔记测试.md"
            sample_md.write_text("# 跨学科思维模型\n物理学中的熵增与组织管理类比分析，提供跨界方法论。", encoding="utf-8")
            rec_local = pipeline.ingest_one(str(sample_md), store=st, do_dehydrate=False)
            assert rec_local.status == "text" and sample_md.is_file()

            # 5) 专题聚类检查
            r_high2 = Record(
                record_id="wechat_002",
                platform="wechat",
                platform_id="002",
                title="开源项目选型的五个工程指标",
                status="text",
                density_score=79,
                density_tier="high",
                category="AI与编程",
                tags=["开源工具"],
                transcript="选型开源工具的五个关键指标。",
            )
            st.upsert(r_high2, write_md=False)
            clusters = weaver.build_topic_clusters(st, min_items=2)
            assert any(c["name"] == "AI与编程" for c in clusters["clusters"])
            st.con.close()
        finally:
            config.DATA_DIR = old_data
    print("  [OK] 存储检索、脱水过滤、工作台步骤/交付物、队列幂等与专题聚合")


def test_http_api():
    from khub import server
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.KHubHandler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    try:
        base = f"http://127.0.0.1:{port}"
        ping = json.loads(urllib.request.urlopen(base + "/api/ping", timeout=5).read().decode("utf-8"))
        assert ping["ok"] is True

        html = urllib.request.urlopen(base + "/", timeout=5).read().decode("utf-8")
        assert "知枢工作台" in html and "落地工作台" in html

        summ = json.loads(urllib.request.urlopen(base + "/api/summary", timeout=5).read().decode("utf-8"))
        assert "stats" in summ and summ["stats"]["total_records"] >= 0
    finally:
        httpd.shutdown()
        httpd.server_close()
    print("  [OK] HTTP 桌面接口与前端静态资源服务")


def test_mindwtr_gtd():
    from khub.gtd import parse_quick_add
    p = parse_quick_add("核查睡眠法论文 @电脑 #健康 !高 ~低精力 20m due:明天")
    assert p["title"] == "核查睡眠法论文", p
    assert "@电脑" in p["contexts"] and "健康" in p["tags"]
    assert p["priority"] == "high" and p["energy_level"] == "low" and p["est_minutes"] == 20 and p["due_date"]

    with tempfile.TemporaryDirectory() as td:
        st = Store(db_path=Path(td) / "gtd.db", auto_migrate_legacy=False)
        proj = st.create_gtd_project("掌握 RAG 检索", mode="sequential")
        t1 = st.create_gtd_task("步骤1：通读核心架构", status="next", project_id=proj["id"], contexts=["@电脑"], energy_level="low", sort_order=1)
        t2 = st.create_gtd_task("步骤2：实操跑通检索", status="next", project_id=proj["id"], contexts=["@电脑"], energy_level="high", sort_order=2)

        # 串行项目只应露出第 1 步
        ov1 = st.gtd_overview(context_filter="@电脑")
        assert len(ov1["focus"]) == 1 and ov1["focus"][0]["id"] == t1["id"], ov1["focus"]

        # 完成第 1 步后，第 2 步自动浮出到今日聚焦！
        st.update_gtd_task(t1["id"], {"status": "done"})
        ov2 = st.gtd_overview(context_filter="@电脑", energy_filter="high")
        assert len(ov2["focus"]) == 1 and ov2["focus"][0]["id"] == t2["id"], ov2["focus"]

        rev = st.save_gtd_review("本周跑通串行项目流")
        assert rev["id"] > 0
        st.con.close()
    print("  [OK] Mindwtr GTD 自然语言快录、串行/并行项目聚焦、精力过滤与周回顾")


def test_three_acceptance_flows():
    """直接验收三条核心端到端场景（群通知多时间防误判 / 视频周末照着做 / 闲鱼快照条件命中）。"""
    from datetime import date
    from khub import notice

    # 1) 群通知防误判：演出时间(12月15日)先出现，报名截止(12月11日)后出现，必须把 12-11 当主截止日！
    raw_notice = "【学院演出通知】冬季音乐会将于 12月15日 19:30 在大礼堂举行，请有意参加的同学于 12月11日（本周五）18:00 前提交报名表。"
    p_notice = notice.parse_notice(raw_notice, ref_date=date(2026, 12, 6))
    assert p_notice["event_date"] == "2026-12-15", p_notice
    assert p_notice["deadline_date"] == "2026-12-11", p_notice
    assert p_notice["primary_due_date"] == "2026-12-11", p_notice
    assert "提交报名表" in p_notice["primary_evidence"], p_notice

    with tempfile.TemporaryDirectory() as td:
        st = Store(db_path=Path(td) / "accept.db", auto_migrate_legacy=False)

        # 统一收件口走轨道 2：群通知 → 自动生成带原文依据与准确截止日的 GTD 草稿
        r1 = pipeline.ingest_smart(raw_notice, store=st, source="phone_test")
        assert r1["track"] == "notice"
        assert r1["gtd_task"]["due_date"] == "2026-12-11"
        assert "原文依据" in r1["gtd_task"]["notes"]

        # 统一收件口走轨道 1：闲鱼预算条件 → 保留快照 → 价格跌破 2000 且成色命中即触发高优提醒
        r3 = pipeline.ingest_smart("这款索尼 ZV-E10 相机预算 2000 元，95新以上有合适的再提醒我", store=st, source="phone_test")
        assert r3["track"] == "xianyu"
        wid = r3["watch"]["id"]
        w_high = st.add_xianyu_snapshot(wid, price=2350, condition_text="95新")
        assert w_high["status"] == "watching"
        w_hit = st.add_xianyu_snapshot(wid, price=1899, condition_text="95新箱说全")
        assert w_hit["status"] == "matched" and len(w_hit["snapshots"]) == 2
        gtd_focus = st.gtd_overview()["focus"]
        assert any("闲鱼好价命中" in t["title"] for t in gtd_focus), gtd_focus

        # 验收链 2：视频保留时间戳 → 一键转 GTD 串行项目进入今日聚焦
        vrec = Record(
            record_id="bilibili_BV1weekend99", platform="bilibili", platform_id="BV1weekend99",
            source_url="https://www.bilibili.com/video/BV1weekend99",
            title="周末实操：30分钟搭好家庭知识库", status="text", density_score=88, density_tier="high",
            transcript="第一步准备目录，第二步导入数据。",
            segments=[Segment(12.0, 28.0, "第一步准备目录"), Segment(30.0, 55.0, "第二步导入数据")],
        )
        st.upsert(vrec, write_md=False)
        st.add_action_step(vrec.record_id, "周末步骤1：准备本地目录")
        st.add_action_step(vrec.record_id, "周末步骤2：导入存量数据")
        res_proj = st.push_record_steps_to_gtd_project(vrec.record_id, mode="sequential")
        assert res_proj["tasks_created"] == 2
        st.con.close()
    print("  [OK] 三条核心验收链（群通知多时间防误判 / 视频周末照着做 / 闲鱼快照条件命中）")


def run_all_tests() -> bool:
    print("=== 运行知枢工作台自动化测试套件 ===")
    test_adapters_and_extract()
    test_store_dehydrator_and_workbench()
    test_mindwtr_gtd()
    test_three_acceptance_flows()
    test_http_api()
    print("=== ALL TESTS PASSED (5/5 模块全绿) ===")
    return True


if __name__ == "__main__":
    run_all_tests()
