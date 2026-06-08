#!/usr/bin/env python3
"""微博超话自动签到脚本 - Selenium + GitHub Actions"""

import os
import time
import sys
import re
from datetime import datetime, timezone, timedelta
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
from selenium.common.exceptions import TimeoutException, NoSuchElementException

TZ_BEIJING = timezone(timedelta(hours=8))

def now_str():
    return datetime.now(TZ_BEIJING).strftime("%Y-%m-%d %H:%M:%S")

def setup_driver():
    opts = Options()
    opts.add_argument("--headless=new")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument("--disable-gpu")
    opts.add_argument("--window-size=1920,1080")
    opts.add_argument("--disable-blink-features=AutomationControlled")
    opts.add_experimental_option("excludeSwitches", ["enable-automation"])
    opts.add_experimental_option("useAutomationExtension", False)
    opts.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

    driver = webdriver.Chrome(options=opts)
    driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
    return driver

def inject_cookies(driver, cookie_str):
    """注入 Cookie 并验证登录"""
    driver.get("https://weibo.com/")
    time.sleep(2)

    for item in cookie_str.split("; "):
        if "=" in item:
            name, value = item.split("=", 1)
            for domain in [".weibo.com", "weibo.com"]:
                try:
                    driver.add_cookie({"name": name, "value": value, "domain": domain})
                    break
                except Exception:
                    continue

    driver.refresh()
    time.sleep(5)  # 等 SPA 渲染

def get_uid(driver):
    """从页面中提取当前用户 UID"""
    for _ in range(3):
        page = driver.page_source
        m = re.search(r'"idstr"\s*:\s*"(\d+)"', page) or re.search(r'"uid"\s*:\s*"?(\d+)"?', page)
        if m:
            return m.group(1)
        time.sleep(2)
    return "7476027945"

def find_and_click_sign_buttons(driver):
    """在当前页面查找并点击所有签到按钮"""
    try:
        WebDriverWait(driver, 10).until(
            lambda d: d.execute_script("return document.readyState") == "complete"
        )
    except Exception:
        pass

    time.sleep(5)

    # 先检查页面中是否有超话内容
    page_text = driver.execute_script("return document.body.innerText;")
    has_chaohua = "超话" in page_text
    has_signed = "已签到" in page_text
    has_sign = "签到" in page_text and not has_signed
    print(f"  页面含'超话': {has_chaohua}, 含'已签到': {has_signed}, 含待签: {has_sign}")

    if has_signed and not has_sign:
        print(f"  ℹ️ 所有超话今天已签到完毕")
        return 0, 0

    buttons = driver.execute_script("""
        let btns = [];
        let all = document.querySelectorAll('*');
        all.forEach(el => {
            if (el.children.length === 0 && el.textContent.trim() === '签到') {
                let parent = el.closest('[class*=\"card\"], [class*=\"Card\"], li, .item, .follow_item');
                if (parent && !parent.textContent.includes('已签到')) {
                    btns.push(el);
                }
            }
        });
        return btns;
    """)

    print(f"📊 找到 {len(buttons)} 个签到按钮")
    if not buttons:
        return 0, 0

    success = 0
    failed = 0
    for i, btn in enumerate(buttons, 1):
        try:
            driver.execute_script("arguments[0].scrollIntoView(true);", btn)
            time.sleep(0.5)
            btn.click()
            success += 1
            print(f"  [{i:>2}/{len(buttons)}] ✅ 签到成功")
        except Exception as e:
            failed += 1
            print(f"  [{i:>2}/{len(buttons)}] ❌ {e}")
        time.sleep(1.5)

    return success, failed

def main():
    cookie_str = os.environ.get("WEIBO_COOKIE", "").strip()
    if not cookie_str:
        print("❌ 环境变量 WEIBO_COOKIE 未设置！")
        sys.exit(1)

    print("=" * 50)
    print(f"  微博超话自动签到")
    print(f"  时间: {now_str()}")
    print("=" * 50)

    driver = None
    try:
        driver = setup_driver()
        inject_cookies(driver, cookie_str)
        uid = get_uid(driver)
        print(f"👤 UID: {uid}")

        # 方案: 使用 Selenium 的 JS 执行调用微博 API 获取超话列表，然后逐个签到
        total_success = 0
        total_failed = 0

        # 先导航到首页确保 session 完整
        driver.get("https://weibo.com/")
        time.sleep(5)

        # 使用 JS 通过浏览器调用微博 API 获取超话列表
        print("\n📋 通过 API 获取关注的超话列表...")
        chaohua_list = driver.execute_script("""
            async function getChaohua() {
                try {
                    let resp = await fetch('/ajax/profile/followContent?page=1', {
                        headers: { 'X-Requested-With': 'XMLHttpRequest' }
                    });
                    let data = await resp.json();
                    if (data.ok === 1) {
                        let follows = data.data.follows;
                        // 检查是否有超话类型的关注
                        // 微博 API 返回的 follows 可能包含 users 和 topics
                        let topics = follows.topics || [];
                        let users = follows.users || [];
                        return JSON.stringify({
                            topics: topics.map(t => ({name: t.screen_name || t.name, id: t.id})),
                            users: users.map(u => ({name: u.screen_name, id: u.id})),
                            total: follows.total_number
                        });
                    }
                    return JSON.stringify({error: 'API not ok', msg: data});
                } catch(e) {
                    return JSON.stringify({error: e.toString()});
                }
            }
            return getChaohua();
        """)
        print(f"API 响应: {chaohua_list[:500]}")

        # 解析超话列表
        import json
        try:
            ch_data = json.loads(chaohua_list)
            if ch_data.get("error"):
                print(f"⚠️ API 返回错误: {ch_data['error']}")
            topics = ch_data.get("topics", [])
            if topics:
                print(f"✅ 找到 {len(topics)} 个超话")
            else:
                print("⚠️ API 未返回超话列表，尝试其他方式...")
        except Exception as e:
            print(f"⚠️ 解析失败: {e}")
            topics = []

        # 如果 API 没返回超话，尝试直接访问超话页面
        if not topics:
            print("\n🔄 尝试通过页面查找超话...")
            urls_to_try = [
                f"https://weibo.com/u/page/follow/{uid}",
                f"https://weibo.com/p/100505_{uid}/myfollow",
                "https://weibo.com/chaohua",
            ]
            for url in urls_to_try:
                print(f"\n📋 访问: {url}")
                driver.get(url)
                time.sleep(8)

                # 打印调试信息
                title = driver.title
                cur_url = driver.current_url
                print(f"  页面标题: {title}")
                print(f"  当前URL: {cur_url[:80]}")

                # 尝试点击超话标签
                try:
                    tabs = driver.execute_script("""
                        let all = document.querySelectorAll('*');
                        let found = [];
                        all.forEach(el => {
                            let t = el.textContent.trim();
                            // 找"超话"、"我关注的"等
                            if (['超话', '我关注的', '关注的超话', '超话社区'].includes(t) && el.children.length <= 3) {
                                found.push(el.tagName + '|' + t);
                            }
                        });
                        return found;
                    """)
                    print(f"  找到的标签: {tabs}")

                    # 点击第一个超话相关标签
                    chaohua_els = driver.execute_script("""
                        return Array.from(document.querySelectorAll('*'))
                            .filter(el => {
                                let t = el.textContent.trim();
                                return ['超话', '超话社区'].includes(t) && el.children.length <= 3 && el.offsetParent !== null;
                            });
                    """)
                    if chaohua_els:
                        chaohua_els[0].click()
                        print("  ✅ 已点击超话标签")
                        time.sleep(8)
                        # 滚动几次触发生成式加载
                        for _ in range(4):
                            driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                            time.sleep(2)
                except Exception as e:
                    print(f"  点击失败: {e}")

                for _ in range(3):
                    driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                    time.sleep(2)

                s, f = find_and_click_sign_buttons(driver)
                total_success += s
                total_failed += f
                if total_success > 0:
                    break

            if total_success == 0:
                body_text = driver.execute_script("return document.body.innerText;")
                print(f"页面文本前500字: {body_text[:500]}")

        print("\n" + "=" * 50)
        print(f"  📊 签到汇总")
        print(f"  ✅ 成功: {total_success} | ❌ 失败: {total_failed}")
        print("=" * 50)

        if total_success == 0 and total_failed == 0:
            print("\n⚠️ 未找到可签到的超话（可能今天已全部签到，或 Cookie 过期）")

        if total_failed > total_success:
            sys.exit(1)

    except Exception as e:
        print(f"\n❌ 异常: {e}")
        if driver:
            try:
                driver.save_screenshot("/tmp/weibo_error.png")
            except Exception:
                pass
        sys.exit(1)
    finally:
        if driver:
            driver.quit()

if __name__ == "__main__":
    main()
