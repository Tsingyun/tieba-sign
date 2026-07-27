#!/usr/bin/env python3
"""百度贴吧自动签到脚本 - 适用于 GitHub Actions"""

import os
import time
import random
import hashlib
import requests
from datetime import datetime, timezone, timedelta

# ========== 配置 ==========
TBS_URL = "https://tieba.baidu.com/dc/common/tbs"
FORUM_LIST_URL = "https://tieba.baidu.com/mo/q/newmoindex"
SIGN_URL = "https://tieba.baidu.com/c/c/forum/sign"

# 北京时区
TZ_BEIJING = timezone(timedelta(hours=8))

# 通用请求头（模拟 iPhone Safari）
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (iPhone; CPU iPhone OS 14_0 like Mac OS X) "
        "AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 Safari/604.1"
    ),
    "Content-Type": "application/octet-stream",
    "Referer": "https://tieba.baidu.com/index/tbwise/forum",
}

# 跳过名单：以下贴吧已失效/被封（签到必失败），拉取后直接跳过，不再尝试签到
SKIP_LIST = {
    "谷歌地球", "色戒", "德国骨科", "苍井空", "警吧表白墙", "ios账号分享",
    "东尼大木", "gta5", "plagueinc", "心灵终结百夫长", "扣字", "夏子寒人渣",
    "掏粪男孩", "张起灵在我身下娇喘", "美少女万华镜", "小王", "袁腾飞",
    "南大碎尸案", "金门", "telegram", "没有黄段子的无聊世界", "带秀tv",
    "戒拉屎", "懒维林", "都督", "二战", "如果一切都是元首的错那么谁来拯救德意志",
    "sqsx", "帝国的毁灭", "秋名山显卡团", "香港记者", "铃木拉面摊", "宗文瑞",
}

# ========== 工具函数 ==========

def now_str():
    """获取当前北京时间字符串"""
    return datetime.now(TZ_BEIJING).strftime("%Y-%m-%d %H:%M:%S")


def get_bduss():
    """从环境变量获取 BDUSS"""
    bduss = os.environ.get("BDUSS", "").strip()
    if not bduss:
        raise ValueError("❌ 环境变量 BDUSS 未设置！请在 GitHub Secrets 中配置。")
    # 安全打印：只显示前6位和后4位
    print(f"📌 BDUSS: {bduss[:6]}...{bduss[-4:]}")
    return bduss


def get_tbs(bduss):
    """获取 tbs 令牌（同时验证 BDUSS 有效性）"""
    try:
        resp = requests.get(TBS_URL, cookies={"BDUSS": bduss}, timeout=10)
        data = resp.json()
        if data.get("is_login") != 1:
            raise Exception(f"BDUSS 已失效，请更新！响应: {data}")
        return data["tbs"]
    except requests.RequestException as e:
        raise Exception(f"网络请求失败: {e}")


def get_tieba_list(bduss):
    """获取用户关注的贴吧列表（使用移动端 API）"""
    headers = HEADERS.copy()
    headers["Cookie"] = f"BDUSS={bduss}"

    try:
        resp = requests.get(FORUM_LIST_URL, headers=headers, timeout=15)
        data = resp.json()
    except requests.RequestException as e:
        raise Exception(f"获取贴吧列表网络错误: {e}")
    except ValueError:
        raise Exception(f"解析贴吧列表响应失败")

    if data.get("error") != "success":
        raise Exception(f"获取贴吧列表失败: {data.get('error_msg', '未知错误')}")

    forums = data.get("data", {}).get("like_forum", [])
    return [f["forum_name"] for f in forums if f.get("forum_name")]


def sign_tieba(bduss, tbs, tieba_name):
    """使用移动端接口签到单个贴吧（经验 +6）"""
    # MD5 签名: kw={贴吧名}tbs={tbs}tiebaclient!!!
    sign_str = f"kw={tieba_name}tbs={tbs}tiebaclient!!!"
    sign = hashlib.md5(sign_str.encode("utf-8")).hexdigest()

    payload = {
        "kw": tieba_name,
        "tbs": tbs,
        "sign": sign,
    }

    try:
        resp = requests.post(
            SIGN_URL,
            cookies={"BDUSS": bduss},
            data=payload,
            timeout=10,
        )
    except requests.RequestException as e:
        return {"status": "fail", "name": tieba_name, "error": f"网络错误: {e}"}

    try:
        result = resp.json()
    except Exception:
        return {"status": "fail", "name": tieba_name, "error": f"解析响应失败: {resp.text[:100]}"}

    # 判断签到结果
    if "user_info" in result:
        user_info = result["user_info"]
        return {
            "status": "success",
            "name": tieba_name,
            "sign_days": user_info.get("sign_days", "?"),
            "rank": user_info.get("user_sign_rank", "?"),
        }

    error_code = result.get("error_code", "")
    error_msg = result.get("error_msg", "")

    if error_code == "160002":
        return {"status": "already", "name": tieba_name}
    elif error_code == "160004":
        # 贴吧不存在或已关闭：视为失效，跳过（不计入失败）
        return {"status": "dead", "name": tieba_name}
    else:
        return {"status": "fail", "name": tieba_name, "error": f"[{error_code}] {error_msg}"}


# ========== 主流程 ==========

def main():
    print("=" * 50)
    print(f"  百度贴吧自动签到")
    print(f"  时间: {now_str()}")
    print("=" * 50)

    # 1. 获取 BDUSS
    bduss = get_bduss()

    # 2. 获取 tbs 并验证登录
    print("\n🔑 正在验证登录状态...")
    try:
        tbs = get_tbs(bduss)
        print("✅ BDUSS 有效，登录成功！")
    except Exception as e:
        print(f"❌ {e}")
        exit(1)

    # 3. 获取贴吧列表
    print("\n📋 正在获取关注的贴吧列表...")
    tiebas = get_tieba_list(bduss)

    if not tiebas:
        print("⚠️ 未找到任何关注的贴吧！")
        exit(0)

    # 过滤跳过名单中的失效贴吧
    skipped = [t for t in tiebas if t in SKIP_LIST]
    tiebas = [t for t in tiebas if t not in SKIP_LIST]
    if skipped:
        print(f"⏭️ 跳过 {len(skipped)} 个失效贴吧（已在跳过名单中）")

    print(f"✅ 共找到 {len(tiebas)} 个贴吧\n")

    # 4. 逐个签到
    success_list = []
    already_count = 0
    dead_count = 0
    fail_list = []

    for i, name in enumerate(tiebas, 1):
        try:
            result = sign_tieba(bduss, tbs, name)

            if result["status"] == "success":
                success_list.append(result)
                print(
                    f"  [{i:>3}/{len(tiebas)}] ✅ {name}吧 "
                    f"— 排名第{result['rank']}，连签{result['sign_days']}天"
                )
            elif result["status"] == "already":
                already_count += 1
                print(f"  [{i:>3}/{len(tiebas)}] 📌 {name}吧 — 今天已签到")
            elif result["status"] == "dead":
                dead_count += 1
                print(f"  [{i:>3}/{len(tiebas)}] ⏭️ {name}吧 — 已失效，跳过")
            else:
                fail_list.append(result)
                print(f"  [{i:>3}/{len(tiebas)}] ❌ {name}吧 — {result['error']}")

        except Exception as e:
            fail_list.append({"status": "fail", "name": name, "error": str(e)})
            print(f"  [{i:>3}/{len(tiebas)}] ❌ {name}吧 — 异常: {e}")

        # 随机延迟 1~3 秒，避免触发风控
        time.sleep(random.uniform(1, 3))

    # 5. 输出汇总
    print("\n" + "=" * 50)
    print(f"  📊 签到汇总")
    print(f"  ✅ 签到成功: {len(success_list)} 个")
    print(f"  📌 已经签到: {already_count} 个")
    print(f"  ⏭️ 已失效跳过: {dead_count} 个")
    print(f"  ❌ 签到失败: {len(fail_list)} 个")
    print("=" * 50)

    # 如果全部失败则退出码为 1（触发 GitHub Actions 失败通知）
    if len(success_list) == 0 and len(fail_list) > 0:
        print("\n⚠️ 所有贴吧签到均失败，请检查 BDUSS 是否有效！")
        exit(1)


if __name__ == "__main__":
    main()
