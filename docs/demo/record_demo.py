# -*- coding: utf-8 -*-
"""录制项目演示视频（Playwright 驱动本机 Edge，真实操作前端页面并录屏）。

前置：后端 8000、前端 5180 已启动。
输出：tmp/video/raw.webm（Playwright 录像），随后由 make_video.py 转 mp4。
"""
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(r"C:/Users/27788/WorkBuddy/2026-12-26-17-28-55")
OUT = ROOT / "tmp" / "video"
OUT.mkdir(parents=True, exist_ok=True)
URL = "http://127.0.0.1:5180/"

INIT = r"""
(() => {
  const boot = () => {
    if (document.getElementById('demo-caption')) return;
    const st = document.createElement('style');
    st.textContent = `
      #demo-caption{position:fixed;left:50%;bottom:28px;transform:translateX(-50%);width:max-content;max-width:1500px;
        padding:11px 28px;border-radius:16px;background:rgba(8,14,28,.88);color:#eaf2ff;
        font:600 22px/1.45 "Microsoft YaHei","PingFang SC",sans-serif;letter-spacing:.3px;
        border:1px solid rgba(110,170,255,.38);box-shadow:0 10px 40px rgba(0,0,0,.55);
        z-index:2147483000;opacity:0;transition:opacity .22s ease;pointer-events:none;text-align:center;}
      #demo-cursor{position:fixed;left:0;top:0;width:24px;height:24px;margin:-12px 0 0 -12px;border-radius:50%;
        border:2px solid rgba(255,255,255,.95);background:rgba(90,160,255,.35);
        box-shadow:0 0 0 4px rgba(90,160,255,.22),0 0 18px rgba(90,160,255,.85);
        z-index:2147483600;pointer-events:none;}
      #demo-ripple{position:fixed;left:0;top:0;width:20px;height:20px;margin:-10px 0 0 -10px;border-radius:50%;
        border:2px solid rgba(140,190,255,.95);z-index:2147483500;pointer-events:none;opacity:0;}
    `;
    document.head.appendChild(st);
    const cur = document.createElement('div'); cur.id = 'demo-cursor'; document.body.appendChild(cur);
    const rip = document.createElement('div'); rip.id = 'demo-ripple'; document.body.appendChild(rip);
    const cap = document.createElement('div'); cap.id = 'demo-caption'; document.body.appendChild(cap);
    document.addEventListener('mousemove', e => {
      cur.style.left = e.clientX + 'px';
      cur.style.top = e.clientY + 'px';
    }, true);
    document.addEventListener('mousedown', e => {
      rip.style.left = e.clientX + 'px'; rip.style.top = e.clientY + 'px';
      try {
        rip.animate([{transform: 'scale(1)', opacity: .95}, {transform: 'scale(3.6)', opacity: 0}],
                    {duration: 420, easing: 'ease-out'});
      } catch (err) {}
    }, true);
    window.__setCaption = (t) => { cap.textContent = t || ''; cap.style.opacity = t ? '1' : '0'; };
    window.__scrollTo = (y, ms = 550) => new Promise(res => {
      const el = document.querySelector('main.stage') || document.scrollingElement;
      const s0 = el.scrollTop, t0 = performance.now();
      const ease = x => 1 - Math.pow(1 - x, 3);
      const step = now => {
        const p = Math.min(1, (now - t0) / ms);
        el.scrollTop = s0 + (y - s0) * ease(p);
        if (p < 1) requestAnimationFrame(step); else res(true);
      };
      requestAnimationFrame(step);
    });
    window.__endCard = (show) => {
      const old = document.getElementById('demo-endcard');
      if (!show) { if (old) old.remove(); return; }
      if (old) return;
      const cur = document.getElementById('demo-cursor'); if (cur) cur.style.display = 'none';
      const card = document.createElement('div');
      card.id = 'demo-endcard';
      card.style.cssText = 'position:fixed;inset:0;z-index:2147483500;display:flex;align-items:center;justify-content:center;' +
        'background:radial-gradient(900px 520px at 50% 38%, #12233f 0%, #0a1120 55%, #060a14 100%);' +
        'font-family:"Microsoft YaHei","PingFang SC",sans-serif;';
      card.innerHTML = `
        <div style="text-align:center;max-width:1300px;padding:0 40px">
          <div style="font-size:21px;letter-spacing:7px;color:#7fb3ff;font-weight:600">2026 秋《人工智能》期末课程论文 · 系统演示</div>
          <div style="font-size:60px;line-height:1.32;margin:28px 0 6px;color:#ffffff;font-weight:800;letter-spacing:1px">规则知识图谱多跳推理中的<br>语义引导搜索与置信校准</div>
          <div style="font-size:29px;color:#9fc3ff;margin-top:12px;letter-spacing:1px">——面向台式机故障诊断</div>
          <div style="margin-top:40px;font-size:25px;color:#cfd9ee;letter-spacing:1px">陈俊佐 · 202425220102 · 软件工程</div>
          <div style="margin-top:28px;display:inline-block;padding:13px 30px;border:1px solid rgba(120,170,255,.45);border-radius:999px;font-size:24px;color:#dbe9ff;background:rgba(40,80,160,.25);font-family:Consolas,monospace">github.com/OrsozZ0606/desktop-fault-diagnosis-kg-search</div>
          <div style="margin-top:22px;font-size:22px;color:#8fa6c8;letter-spacing:1px">代码 · 论文 · 实验数据 全部开源，可一键复现</div>
        </div>`;
      document.body.appendChild(card);
    };
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot); else boot();
})();
"""


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        ctx = browser.new_context(
            viewport={"width": 1600, "height": 900},
            device_scale_factor=1,
            record_video_dir=str(OUT / "raw"),
            record_video_size={"width": 1600, "height": 900},
        )
        ctx.add_init_script(INIT)
        t0 = time.monotonic()

        def at(t):
            d = t - (time.monotonic() - t0)
            if d > 0:
                time.sleep(d)

        page = ctx.new_page()
        page.goto(URL, wait_until="networkidle", timeout=40000)
        page.wait_for_timeout(900)

        def click(locator, settle=120):
            try:
                locator.scroll_into_view_if_needed(timeout=2500)
                page.wait_for_timeout(180)
            except Exception:
                pass
            box = locator.bounding_box()
            if not box:
                raise RuntimeError("no bbox")
            x = box["x"] + box["width"] / 2
            y = box["y"] + box["height"] / 2
            page.mouse.move(x - 90, y - 40, steps=6)
            page.mouse.move(x, y, steps=10)
            page.wait_for_timeout(settle)
            page.mouse.down()
            page.wait_for_timeout(60)
            page.mouse.up()

        def cap(text):
            page.evaluate("(t) => window.__setCaption(t)", text)

        def scroll(y, ms=550):
            page.evaluate("([y, ms]) => window.__scrollTo(y, ms)", [y, ms])

        # ---------- 0–4.6s 诊断工作台首页 ----------
        at(1.2)
        cap("台式机故障诊断专家系统：规则推理 · D-S 证据融合 · 规则知识图谱多跳搜索")
        page.mouse.move(760, 520, steps=10)
        at(4.0)
        click(page.locator("nav.rail").get_by_text("搜索").first)

        # ---------- 4.8–9.4s 搜索工作台 ----------
        at(5.3)
        page.wait_for_selector("text=多跳推理工作台", timeout=15000)
        page.wait_for_timeout(600)
        at(5.6)
        cap("规则知识图谱：1,531 个实体 · 3,640 条三元组 · 816 道 2–4 跳问题")
        at(7.0)
        qsel = page.locator("select", has=page.locator("option", has_text="R176")).first
        opts = qsel.locator("option").all_inner_texts()
        label = [o for o in opts if "R176-chain-h4" in o][0]
        box = qsel.bounding_box()
        page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, steps=12)
        page.wait_for_timeout(250)
        qsel.select_option(label=label)
        page.wait_for_timeout(350)
        at(7.9)
        cap("留出测试集 · 4 跳规则链 R176；Hybrid 混合搜索，预算 80、种子 42")

        # ---------- 9.5–15.6s 运行搜索 + 结果与搜索树 ----------
        at(9.6)
        click(page.get_by_role("button", name="运行搜索"))
        page.wait_for_selector("text=搜索状态树", timeout=20000)
        page.wait_for_timeout(700)
        at(10.9)
        cap("Hybrid 仅 4 次扩展、4 跳命中，冗余路径 0.0%，耗时不足 1 毫秒")
        at(12.4)
        scroll(380, 600)
        page.wait_for_timeout(500)

        # ---------- 15.8–21s 逐跳证明 ----------
        at(15.9)
        page.locator('summary:has-text("逐跳证明")').first.click()
        page.wait_for_timeout(350)
        scroll(650, 500)
        at(16.8)
        cap("逐跳证明：现象→规则→结论→再规则→结论，合取前提必须全部满足")

        # ---------- 21.4–29.6s 同题对比 8 种离线配置 ----------
        at(21.4)
        scroll(0, 450)
        page.wait_for_timeout(300)
        click(page.get_by_role("button", name="同题比较 8 种离线配置"))
        page.wait_for_selector('tr:has-text("A* · GA 优化")', timeout=25000)
        page.wait_for_timeout(500)
        at(23.4)
        cap("同一道题、同一预算 80：8 种离线配置同题对比")
        at(25.0)
        scroll(540, 550)
        at(26.0)
        cap("BFS、零启发 A* 与 MCTS 预算耗尽；手工 A* 需 35 次扩展；GA 与 Hybrid 仅 4 次即命中")

        # ---------- 30–35.5s 对比实验页 ----------
        at(29.9)
        scroll(0, 420)
        page.wait_for_timeout(250)
        click(page.get_by_role("button", name="对比实验").first)
        page.wait_for_timeout(1300)
        at(31.8)
        cap("136 道留出测试题：Hybrid 命中率 100%，平均扩展较 BFS 减少 94.9%")

        # ---------- 35.8–41.2s 真实 LLM 对照 ----------
        at(35.9)
        scroll(560, 550)
        at(36.5)
        cap("真实 DeepSeek 评分（18 题 / 72 次调用）：平均扩展 24.44→22.89，耗时 5.84→6045 ms")

        # ---------- 41.4–46.4s 八种配置总览 ----------
        at(41.4)
        scroll(1230, 650)
        at(42.0)
        cap("八种配置总览：平均扩展 58.59→3.01；模型只给建议，答案只从图谱终点读取")

        # ---------- 46.6–53s 结束卡 ----------
        at(46.6)
        cap("")
        page.evaluate("window.__endCard(true)")
        at(53.0)

        ctx.close()
        browser.close()
    print("recorded, total %.1fs" % (time.monotonic() - t0))
    vids = sorted((OUT / "raw").glob("*.webm"))
    print(vids)


if __name__ == "__main__":
    main()
