#!/usr/bin/env python3
"""微博超话自动签到脚本 - Selenium + GitHub Actions"""

import os
import time
import sys
from datetime import datetime, timezone, timedelta
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.common.exceptions import TimeoutException, NoSuchElementException

# 北京时区
TZ_BEIJING = timezone(timedelta(hours=8))
UID = "7476027945"  # 从 Cookie 自动提取，这里是默认值

def now_str():
    return datetime.now(TZ_BEIJING).strftime("%Y-%m-%d %H:%M:%S")

def setup_driver():
    """配置并返回 Chrome WebDriver"""
    opts = Options()
    opts.add_argument("--headless=new")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument("--disable-gpu")
    opts.add_argument("--window-size=1920,1080")
    opts.add_argument("--disable-blink-features=AutomationControlled")
    opts.add_experimental_option("excludeSwitches", ["enable-automation"])
    opts.add_experimental_option("useAutomationExtension", False)

    # 反检测
    opts.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )

    driver = webdriver.Chrome(options=opts)
    driver.execute_script(
        "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
    )
    return driver

def inject_cookies(driver, cookie_str):
    """向浏览器注入 Cookie"""
    driver.get("https://weibo.com/")
    time.sleep(2)

    for item in cookie_str.split("; "):
        if "=" in item:
            name, value = item.split("=", 1)
            try:
                driver.add_cookie({
                    "name": name,
                    "value": value,
                    "domain": ".weibo.com",
                })
            except Exception:
                pass

    driver.refresh()
    time.sleep(3)

def get_uid(driver):
    """从页面中提取当前登录用户的 UID"""
    try:
        uid_elem = driver.find_element(
            By.CSS_SELECTOR, '[href*="/u/"], [usercard*="id="]'
        )
        href = uid_elem.get_attribute("href") or uid_elem.get_attribute("usercard")
        import re
        match = re.search(r'id=(\d+)', href)
        if match:
            return match.group(1)
    except Exception:
        pass

    # 从页面脚本中提取
    page_source = driver.page_source
    import re
    match = re.search(r'"idstr"\s*:\s*"(\d+)"', page_source)
    if match:
        return match.group(1)
    match = re.search(r'"uid"\s*:\s*"?(\d+)"?', page_source)
    if match:
        return match.group(1)

    return UID  # 回退默认值

def sign_all_chaohua(driver):
    """签到所有关注的超话"""
    uid = get_uid(driver)
    print(f"👤 用户 UID: {uid}")

    # 导航到关注页面
    follow_url = f"https://weibo.com/u/page/follow/{uid}"
    print(f"\n📋 导航到关注页面: {follow_url}")
    driver.get(follow_url)
    time.sleep(3)

    # 尝试找到超话 tab 并点击
    print("🔍 查找超话标签...")
    chaohua_tab = None
    tab_selectors = [
        "//span[contains(text(), '超话')]",
        "//a[contains(text(), '超话')]",
        "//div[contains(@class, 'tab')]//span[contains(text(), '超话')]",
        "//li[contains(text(), '超话')]",
        "[class*='chaohua']",
    ]

    for selector in tab_selectors:
        try:
            if selector.startswith("//"):
                elems = driver.find_elements(By.XPATH, selector)
            else:
                elems = driver.find_elements(By.CSS_SELECTOR, selector)
            if elems:
                chaohua_tab = elems[0]
                print(f"  ✅ 找到超话标签: {selector}")
                break
        except Exception:
            continue

    if chaohua_tab:
        try:
            chaohua_tab.click()
            print("  ✅ 已点击超话标签")
            time.sleep(3)
        except Exception as e:
            print(f"  ⚠️ 点击超话标签失败: {e}")

    # 尝试直接导航到超话关注页面（替代方案）
    alt_urls = [
        f"https://weibo.com/p/100505_{uid}/follow?relate=chaohua",
        f"https://weibo.com/p/{uid}/follow?t=1&type=chaohua",
    ]
    for alt_url in alt_urls:
        try:
            driver.get(alt_url)
            time.sleep(2)
            if "超话" in driver.page_source:
                break
        except Exception:
            continue

    # 滚动加载更多
    print("\n📜 滚动加载超话列表...")
    for i in range(5):
        driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
        time.sleep(2)

    # 找到所有签到按钮
    print("\n🔍 查找签到按钮...")
    sign_buttons = []

    button_selectors = [
        "//span[contains(text(), '签到')]",
        "//a[contains(text(), '签到')]",
        "//button[contains(text(), '签到')]",
        "//div[contains(text(), '签到')]",
        "//span[text()='签到']",
        "//a[text()='签到']",
    ]

    for selector in button_selectors:
        elems = driver.find_elements(By.XPATH, selector)
        if elems:
            sign_buttons = elems
            print(f"  ✅ 通过选择器找到 {len(elems)} 个签到按钮")
            break

    # 去重：只保留可点击的
    unique_buttons = []
    seen_texts = set()
    for btn in sign_buttons:
        try:
            parent_text = btn.find_element(By.XPATH, "..").text[:30]
            if parent_text not in seen_texts and "已签到" not in parent_text:
                seen_texts.add(parent_text)
                unique_buttons.append(btn)
        except Exception:
            unique_buttons.append(btn)

    print(f"📊 共找到 {len(unique_buttons)} 个可签到的超话\n")

    if not unique_buttons:
        print("⚠️ 未找到签到按钮！尝试直接搜索页面中的超话...")
        # 最后的尝试：在所有 class 含 'card' 的元素中查找
        cards = driver.find_elements(By.CSS_SELECTOR, "[class*='card'], [class*='Card']")
        print(f"  找到 {len(cards)} 个卡片元素")
        return False

    # 逐个签到
    success = 0
    already = 0
    failed = 0

    for i, btn in enumerate(unique_buttons, 1):
        try:
            btn_text = btn.text.strip()
            driver.execute_script("arguments[0].scrollIntoView(true);", btn)
            time.sleep(0.5)
            btn.click()
            success += 1
            print(f"  [{i:>2}/{len(unique_buttons)}] ✅ 签到成功")
        except Exception as e:
            failed += 1
            print(f"  [{i:>2}/{len(unique_buttons)}] ❌ 签到失败: {e}")

        time.sleep(1.5)

    print("\n" + "=" * 50)
    print(f"  📊 签到汇总")
    print(f"  ✅ 签到成功: {success} 个")
    print(f"  ❌ 签到失败: {failed} 个")
    print("=" * 50)

    return failed == 0 or success > 0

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

        print("\n🔑 Cookie 注入完成，开始签到...")
        ok = sign_all_chaohua(driver)

        if not ok:
            print("\n⚠️ 部分签到可能失败，请检查 Cookie 是否有效！")
            sys.exit(1)

    except Exception as e:
        print(f"\n❌ 脚本异常: {e}")
        sys.exit(1)
    finally:
        if driver:
            driver.quit()

if __name__ == "__main__":
    main()
