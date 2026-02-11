"""
小米云服务扫码登录 + 查找设备定位信息
========================================
流程:
  1. 获取二维码登录 URL
  2. 在终端显示二维码 / 保存为 PNG 文件
  3. 长轮询等待用户扫码确认
  4. 跟踪重定向获取 serviceToken
  5. 调用查找设备接口获取设备定位
"""

import json
import time
import uuid
import os
import sys
from urllib.parse import urlencode, quote, urlparse, parse_qs

import requests

# ---------- 常量 ----------
ACCOUNT_HOST = "https://account.xiaomi.com"
MI_CLOUD_HOST = "https://i.mi.com"
SID = "i.mi.com"

HEADERS_COMMON = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/134.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "zh-CN,zh;q=0.9",
    "DNT": "1",
}


def _parse_response(text: str) -> dict:
    """去除 &&&START&&& 前缀后解析 JSON。"""
    prefix = "&&&START&&&"
    if text.startswith(prefix):
        text = text[len(prefix):]
    return json.loads(text)


# ============================================================
# 步骤 1: 获取二维码登录 URL
# ============================================================
def get_login_url(session: requests.Session) -> dict:
    """
    请求 /longPolling/loginUrl 获取:
      - qr:      二维码图片 URL
      - lp:      长轮询地址
      - loginUrl: 长轮询登录地址
      - timeout:  超时秒数
    """
    callback = f"https://i.mi.com/sts?sign=mF32YtfY7XReThOa0pZzXhZXJ0U%3D&followup=https%3A%2F%2Fi.mi.com%2F&sid={SID}"

    # 构造 qs 参数（多层 URL 编码）
    qs_inner = (
        f"?callback={quote(callback, safe='')}"
        f"&sid={SID}&_locale=zh_CN&_group=DEFAULT&_snsNone=false"
    )
    qs = quote(qs_inner, safe='')

    params = {
        "_locale": "zh_CN",
        "_group": "DEFAULT",
        "_snsNone": "false",
        "sid": SID,
        "qs": qs,
        "callback": callback,
        "_sign": "HQHJq8NM6uanH/ItVlIFoM4rNgc=",
        "serviceParam": json.dumps({
            "checkSafePhone": False,
            "checkSafeAddress": False,
            "lsrp_score": 0.0,
        }),
        "showActiveX": "false",
        "theme": "",
        "needTheme": "false",
        "bizDeviceType": "",
        "_hasLogo": "false",
        "_qrsize": "240",
        "_dc": str(int(time.time() * 1000)),
        "deviceFingerprint": uuid.uuid4().hex,
    }

    headers = {
        **HEADERS_COMMON,
        "X-Requested-With": "XMLHttpRequest",
        "Accept": "application/json, text/plain, */*",
        "Referer": f"{ACCOUNT_HOST}/fe/service/lpLogin/lp",
        "Sec-Fetch-Site": "same-origin",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Dest": "empty",
    }

    resp = session.get(
        f"{ACCOUNT_HOST}/longPolling/loginUrl",
        params=params,
        headers=headers,
    )
    resp.raise_for_status()
    data = _parse_response(resp.text)

    if data.get("code") != 0:
        raise RuntimeError(f"获取登录 URL 失败: {data}")

    print(f"[✓] 获取登录 URL 成功 (超时 {data['timeout']}s)")
    return data


# ============================================================
# 步骤 2: 显示二维码
# ============================================================
def show_qr_code(qr_url: str, session: requests.Session):
    """
    下载二维码 PNG 并保存到本地文件。
    同时尝试在终端以字符画形式显示二维码。
    """
    # 保存 PNG 文件
    resp = session.get(qr_url, headers={
        **HEADERS_COMMON,
        "Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8",
        "Referer": f"{ACCOUNT_HOST}/fe/service/lpLogin/lp",
    })
    resp.raise_for_status()

    png_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "qrcode.png")
    with open(png_path, "wb") as f:
        f.write(resp.content)
    print(f"[✓] 二维码已保存到: {png_path}")

    # 尝试在终端显示二维码（需要 qrcode 库）
    try:
        import qrcode as qr_lib
        # 从 qr_url 中提取 ticket 信息并生成终端二维码
        # QR 码内容就是 qr_url 本身对应的链接内容
        # 实际上扫码时用户扫的是这个二维码图片中编码的内容
        # 我们直接把 qr_url 对应的内容用 qrcode 库重新生成到终端
        qr = qr_lib.QRCode(
            version=1,
            error_correction=qr_lib.constants.ERROR_CORRECT_L,
            box_size=1,
            border=1,
        )
        # 从原始 URL 中提取 ticket 参数，构建扫码链接
        parsed = urlparse(qr_url)
        qs = parse_qs(parsed.query)
        ticket = qs.get("ticket", [""])[0]
        dc = qs.get("dc", [""])[0]
        sid = qs.get("sid", [SID])[0]
        ts = qs.get("ts", [""])[0]

        # 小米扫码登录的二维码内容格式
        qr_content = f"https://account.xiaomi.com/pass/qr/login?ticket={ticket}&dc={dc}&sid={sid}&ts={ts}"
        qr.add_data(qr_content)
        qr.make(fit=True)

        print("\n📱 请使用小米手机扫描以下二维码登录:")
        print("   (设置 > 小米账号 > 扫码登录，或其他扫码工具)\n")
        qr.print_ascii(invert=True)
        print()
    except ImportError:
        print("\n📱 请使用小米手机扫描上面保存的 qrcode.png 文件登录")
        print("   (设置 > 小米账号 > 扫码登录，或其他扫码工具)\n")

    # 尝试自动打开图片
    try:
        if sys.platform == "win32":
            os.startfile(png_path)
        elif sys.platform == "darwin":
            os.system(f"open '{png_path}'")
        else:
            os.system(f"xdg-open '{png_path}' 2>/dev/null &")
    except Exception:
        pass


# ============================================================
# 步骤 3: 长轮询等待扫码
# ============================================================
def wait_for_scan(lp_url: str, session: requests.Session, timeout: int = 300) -> dict:
    """
    长轮询等待用户扫码。
    扫码成功后返回包含 location、passToken、userId、ssecurity 等信息的 dict。
    """
    headers = {
        **HEADERS_COMMON,
        "X-Requested-With": "XMLHttpRequest",
        "Accept": "application/json, text/plain, */*",
        "Origin": "https://account.xiaomi.com",
        "Referer": f"{ACCOUNT_HOST}/fe/service/lpLogin/lp",
        "Sec-Fetch-Site": "same-site",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Dest": "empty",
    }

    print(f"[...] 等待扫码中 (超时 {timeout}s)...")

    start_time = time.time()
    while time.time() - start_time < timeout:
        try:
            resp = session.get(
                lp_url,
                headers=headers,
                timeout=timeout + 10,  # HTTP 超时略大于轮询超时
            )
            resp.raise_for_status()
            data = _parse_response(resp.text)

            if data.get("code") == 0 and data.get("location"):
                print(f"[✓] 扫码成功! 用户ID: {data.get('userId')}")
                return data

            # 如果返回了但不是成功状态，可能需要重新轮询
            if data.get("code") != 0:
                print(f"[!] 轮询返回: code={data.get('code')}, desc={data.get('desc')}")
                # 某些错误码表示超时，需要重新获取二维码
                if data.get("code") in (-1, 2):
                    raise TimeoutError("二维码已过期，请重新运行程序")
                time.sleep(1)

        except requests.exceptions.Timeout:
            raise TimeoutError("等待扫码超时")
        except requests.exceptions.ConnectionError:
            print("[!] 连接断开，正在重连...")
            time.sleep(2)

    raise TimeoutError("等待扫码超时，请重新运行程序")


# ============================================================
# 步骤 4: 跟踪重定向获取 serviceToken
# ============================================================
def follow_login_redirect(location_url: str, session: requests.Session) -> dict:
    """
    访问长轮询返回的 location URL (i.mi.com/sts?...)
    该请求会 302 重定向，并在 Set-Cookie 中设置 serviceToken 等。
    返回提取到的 cookies dict。
    """
    headers = {
        **HEADERS_COMMON,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Upgrade-Insecure-Requests": "1",
        "Sec-Fetch-Site": "cross-site",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Dest": "document",
    }

    # 先设置 i.mi.com 的基础 cookies
    session.cookies.set("uLocale", "zh_CN", domain=".mi.com", path="/")
    session.cookies.set("iplocale", "zh_CN", domain=".mi.com", path="/")

    resp = session.get(
        location_url,
        headers=headers,
        allow_redirects=True,  # 自动跟踪重定向
    )
    resp.raise_for_status()

    # 检查关键 cookie 是否已设置
    service_token = None
    user_id = None
    for cookie in session.cookies:
        if cookie.name == "serviceToken" and ".i.mi.com" in cookie.domain:
            service_token = cookie.value
        if cookie.name == "userId":
            user_id = cookie.value

    if not service_token:
        raise RuntimeError("未能获取 serviceToken，登录可能失败")

    print(f"[✓] 获取 serviceToken 成功 (userId: {user_id})")
    return {
        "serviceToken": service_token,
        "userId": user_id,
    }


# ============================================================
# 步骤 5: 检查登录状态
# ============================================================
def check_login(session: requests.Session) -> bool:
    """检查登录状态是否有效。"""
    headers = {
        **HEADERS_COMMON,
        "Accept": "*/*",
        "Referer": f"{MI_CLOUD_HOST}/",
        "Sec-Fetch-Site": "same-origin",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Dest": "empty",
    }

    ts = str(int(time.time() * 1000))
    resp = session.get(
        f"{MI_CLOUD_HOST}/find/lite/check",
        params={"ts": ts},
        headers=headers,
    )
    resp.raise_for_status()
    data = resp.json()
    ok = data.get("code") == 0
    if ok:
        print("[✓] 登录状态验证通过")
    else:
        print(f"[✗] 登录状态异常: {data}")
    return ok


# ============================================================
# 步骤 6: 获取设备列表及定位信息
# ============================================================
def get_device_list(session: requests.Session) -> dict:
    """请求查找设备接口，返回设备列表数据。"""
    headers = {
        **HEADERS_COMMON,
        "Accept": "*/*",
        "Referer": f"{MI_CLOUD_HOST}/find",
        "Sec-Fetch-Site": "same-origin",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Dest": "empty",
    }

    ts = str(int(time.time() * 1000))
    resp = session.get(
        f"{MI_CLOUD_HOST}/find/v3/device/status/list",
        params={"ts": ts},
        headers=headers,
    )
    resp.raise_for_status()
    data = resp.json()

    if data.get("code") != 0:
        raise RuntimeError(f"获取设备列表失败: {data}")

    device_list = data.get("data", {}).get("deviceList", [])
    print(f"[✓] 获取到 {len(device_list)} 台设备")
    return data


# ============================================================
# 步骤 7: 解析并展示定位信息
# ============================================================
def parse_and_display_locations(device_data: dict):
    """从设备列表数据中提取并展示每台设备的定位信息。"""
    device_list = device_data.get("data", {}).get("deviceList", [])

    if not device_list:
        print("\n[!] 没有找到设备")
        return

    print("\n" + "=" * 60)
    print("📍 设备定位信息")
    print("=" * 60)

    for i, device in enumerate(device_list, 1):
        # 获取设备名称
        model_info = device.get("componentModelInfo", {})
        device_name = "未知设备"
        for comp_id, comp_info in model_info.items():
            model_name_data = comp_info.get("modelName", {})
            zh_cn = model_name_data.get("zhCN", "{}")
            try:
                name_obj = json.loads(zh_cn)
                device_name = name_obj.get("modelName", "未知设备")
                device_display_name = name_obj.get("deviceName", "")
                if device_display_name:
                    device_name = f"{device_name} ({device_display_name})"
            except (json.JSONDecodeError, TypeError):
                pass

        # 设备类型和在线状态
        device_type = device.get("deviceType", "unknown")
        components = device.get("componentList", [])

        print(f"\n{'─' * 50}")
        print(f"📱 设备 {i}: {device_name}")
        print(f"   类型: {device_type}")
        print(f"   状态: {'🟢 在线' if device.get('isLocating') else '🔴 离线'}")

        for comp in components:
            # 电量信息
            battery = comp.get("batteryInfo", {})
            if battery:
                level = battery.get("level", "?")
                charging = battery.get("charging", False)
                charge_icon = "🔌" if charging else "🔋"
                print(f"   电量: {charge_icon} {level}%")

            # 在线状态
            online = comp.get("online", False)
            print(f"   在线: {'是' if online else '否'}")

            # 定位信息
            location_list = comp.get("locationList", [])
            if not location_list:
                print(f"   定位: 暂无定位信息")
                continue

            for loc in location_list:
                update_time = loc.get("clientUpdateTime", 0)
                if update_time:
                    from datetime import datetime
                    dt = datetime.fromtimestamp(update_time / 1000)
                    print(f"   更新时间: {dt.strftime('%Y-%m-%d %H:%M:%S')}")

                gps_list = loc.get("gpsInfoTransformed", [])
                for gps in gps_list:
                    coord_type = gps.get("coordinateType", "unknown")
                    # 优先显示高德坐标（autonavi）
                    if coord_type == "autonavi":
                        lat = gps.get("latitude", 0)
                        lng = gps.get("longitude", 0)
                        address = gps.get("address", "未知地址")
                        accuracy = gps.get("accuracy", 0)
                        addr_comp = gps.get("addressComponent", "")

                        print(f"\n   📍 定位详情 (高德坐标):")
                        print(f"      地址: {address}")
                        print(f"      地址组成: {addr_comp}")
                        print(f"      纬度: {lat}")
                        print(f"      经度: {lng}")
                        print(f"      精度: {accuracy:.1f}m")
                        print(f"      中国大陆: {'是' if gps.get('inChinaMainLand') else '否'}")

                # 也输出其他坐标系信息
                print(f"\n   🗺️ 其他坐标系:")
                for gps in gps_list:
                    coord_type = gps.get("coordinateType", "unknown")
                    if coord_type != "autonavi":
                        lat = gps.get("latitude", 0)
                        lng = gps.get("longitude", 0)
                        print(f"      {coord_type}: ({lat}, {lng})")

    print(f"\n{'=' * 60}")


# ============================================================
# 主入口
# ============================================================
def main():
    print("=" * 60)
    print("🔐 小米云服务扫码登录 + 查找设备定位")
    print("=" * 60)
    print()

    # 创建会话
    session = requests.Session()

    # 设置初始 cookies
    device_id = f"wb_{uuid.uuid4()}"
    session.cookies.set("deviceId", device_id, domain="account.xiaomi.com", path="/")
    session.cookies.set("pass_ua", "web", domain="account.xiaomi.com", path="/")
    session.cookies.set("uLocale", "zh_CN", domain="account.xiaomi.com", path="/")

    try:
        # 1. 获取登录 URL 和二维码
        login_data = get_login_url(session)
        qr_url = login_data["qr"]
        lp_url = login_data["lp"]
        timeout = login_data.get("timeout", 300)

        # 2. 显示二维码
        show_qr_code(qr_url, session)

        # 3. 等待扫码
        scan_result = wait_for_scan(lp_url, session, timeout=timeout)
        location_url = scan_result["location"]

        # 4. 跟踪重定向获取 serviceToken
        tokens = follow_login_redirect(location_url, session)

        # 5. 检查登录状态
        check_login(session)

        # 6. 获取设备列表
        device_data = get_device_list(session)

        # 7. 解析并展示定位信息
        parse_and_display_locations(device_data)

        # 8. 保存完整的设备数据到文件
        output_path = os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "device_data.json"
        )
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(device_data, f, ensure_ascii=False, indent=2)
        print(f"\n[✓] 完整设备数据已保存到: {output_path}")

    except TimeoutError as e:
        print(f"\n[✗] 超时: {e}")
        sys.exit(1)
    except RuntimeError as e:
        print(f"\n[✗] 错误: {e}")
        sys.exit(1)
    except KeyboardInterrupt:
        print("\n\n[!] 用户取消操作")
        sys.exit(0)
    except Exception as e:
        print(f"\n[✗] 未知错误: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
