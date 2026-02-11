"""
小米云服务封装层
================
封装 mi_login.py 的扫码登录流程，提供 Session 重建、设备列表获取、定位数据采集等功能。
"""

import json
import uuid
import threading
import logging
from datetime import datetime

import requests as http_requests

from models import db, XiaomiAccount, Device, LocationRecord

# 导入 mi_login.py 中的函数
import mi_login

logger = logging.getLogger(__name__)

# 存储正在进行中的扫码登录任务 {account_id: {status, qr_url, ...}}
_login_tasks = {}
_login_tasks_lock = threading.Lock()


def get_login_task(account_id):
    """获取扫码登录任务状态（排除不可序列化的对象）"""
    with _login_tasks_lock:
        task = _login_tasks.get(account_id, {})
        # 过滤掉 requests.Session 等不可 JSON 序列化的对象
        return {k: v for k, v in task.items() if k != 'session'}


def start_qr_login(account_id):
    """
    启动二维码扫码登录流程。
    返回二维码 URL 供前端展示。
    """
    session = _create_fresh_session()

    try:
        login_data = mi_login.get_login_url(session)
    except Exception as e:
        logger.error(f"获取登录 URL 失败: {e}")
        raise RuntimeError(f"获取登录 URL 失败: {e}")

    qr_url = login_data["qr"]
    lp_url = login_data["lp"]
    timeout = login_data.get("timeout", 300)

    with _login_tasks_lock:
        _login_tasks[account_id] = {
            "status": "waiting",
            "qr_url": qr_url,
            "message": "等待扫码...",
            "session": session,
        }

    # 启动后台线程等待扫码
    thread = threading.Thread(
        target=_wait_scan_thread,
        args=(account_id, lp_url, session, timeout),
        daemon=True,
    )
    thread.start()

    return qr_url


def _wait_scan_thread(account_id, lp_url, session, timeout):
    """后台线程：等待扫码并完成登录"""
    from app import app

    try:
        # 等待扫码
        scan_result = mi_login.wait_for_scan(lp_url, session, timeout=timeout)
        location_url = scan_result["location"]
        user_id_from_scan = str(scan_result.get("userId", ""))

        with _login_tasks_lock:
            _login_tasks[account_id]["status"] = "processing"
            _login_tasks[account_id]["message"] = "扫码成功，正在获取 Token..."

        # 跟踪重定向获取 serviceToken
        tokens = mi_login.follow_login_redirect(location_url, session)
        service_token = tokens.get("serviceToken", "")
        user_id = tokens.get("userId", user_id_from_scan)

        # 获取用户信息（昵称、头像）
        nickname, avatar_url = _get_user_profile(session)

        # 序列化 cookies
        cookies_dict = {}
        for cookie in session.cookies:
            cookies_dict[f"{cookie.domain}|{cookie.path}|{cookie.name}"] = {
                "name": cookie.name,
                "value": cookie.value,
                "domain": cookie.domain,
                "path": cookie.path,
            }
        cookies_json = json.dumps(cookies_dict, ensure_ascii=False)

        # 更新数据库
        with app.app_context():
            account = db.session.get(XiaomiAccount, account_id)
            if account:
                account.user_id = str(user_id)
                account.nickname = nickname
                account.avatar_url = avatar_url
                account.service_token = service_token
                account.cookies_json = cookies_json
                account.status = 'normal'
                account.last_login_time = datetime.now()
                db.session.commit()

                # 登录成功后自动获取设备列表
                _sync_devices(account_id, session)

        with _login_tasks_lock:
            _login_tasks[account_id] = {
                "status": "success",
                "message": f"登录成功！用户: {nickname or user_id}",
            }

    except TimeoutError:
        with _login_tasks_lock:
            _login_tasks[account_id] = {
                "status": "timeout",
                "message": "二维码已过期，请重新扫码",
            }
        with app.app_context():
            account = db.session.get(XiaomiAccount, account_id)
            if account and account.status == 'logging_in':
                account.status = 'token_expired'
                db.session.commit()

    except Exception as e:
        logger.error(f"扫码登录失败: {e}", exc_info=True)
        with _login_tasks_lock:
            _login_tasks[account_id] = {
                "status": "error",
                "message": f"登录失败: {str(e)}",
            }
        with app.app_context():
            account = db.session.get(XiaomiAccount, account_id)
            if account and account.status == 'logging_in':
                account.status = 'token_expired'
                db.session.commit()


def _create_fresh_session():
    """创建全新的 requests.Session 并设置初始 cookies"""
    session = http_requests.Session()
    device_id = f"wb_{uuid.uuid4()}"
    session.cookies.set("deviceId", device_id, domain="account.xiaomi.com", path="/")
    session.cookies.set("pass_ua", "web", domain="account.xiaomi.com", path="/")
    session.cookies.set("uLocale", "zh_CN", domain="account.xiaomi.com", path="/")
    return session


def rebuild_session(account):
    """从数据库存储的 cookies 重建 requests.Session"""
    session = http_requests.Session()

    if not account.cookies_json:
        raise RuntimeError("没有保存的 cookies 信息")

    cookies_dict = json.loads(account.cookies_json)
    for key, cookie_info in cookies_dict.items():
        session.cookies.set(
            cookie_info["name"],
            cookie_info["value"],
            domain=cookie_info.get("domain", ""),
            path=cookie_info.get("path", "/"),
        )

    return session


def check_account_valid(account):
    """检查账号的 serviceToken 是否仍然有效"""
    try:
        session = rebuild_session(account)
        return mi_login.check_login(session)
    except Exception as e:
        logger.warning(f"检查账号 {account.id} 状态失败: {e}")
        return False


def _get_user_profile(session):
    """获取用户昵称和头像"""
    try:
        import time
        ts = str(int(time.time() * 1000))
        headers = {
            **mi_login.HEADERS_COMMON,
            "Accept": "*/*",
            "Referer": "https://i.mi.com/",
        }
        resp = session.get(
            "https://i.mi.com/status/lite/profile",
            params={"ts": ts},
            headers=headers,
        )
        resp.raise_for_status()
        data = resp.json()
        if data.get("code") == 0:
            profile = data.get("data", {})
            return profile.get("nickname", ""), profile.get("icon", "")
    except Exception as e:
        logger.warning(f"获取用户信息失败: {e}")

    return "", ""


def _sync_devices(account_id, session):
    """从小米云获取设备列表并同步到数据库"""
    from app import app

    try:
        device_data = mi_login.get_device_list(session)
        device_list = device_data.get("data", {}).get("deviceList", [])

        with app.app_context():
            existing_fids = {
                d.fid: d for d in Device.query.filter_by(account_id=account_id).all()
            }

            for dev in device_list:
                fid = dev.get("fid", "")
                device_type = dev.get("deviceType", "unknown")
                model_name_str, device_name_str, image_url = _parse_device_info(dev)

                if fid in existing_fids:
                    # 更新已有设备
                    d = existing_fids[fid]
                    d.model_name = model_name_str
                    d.device_name = device_name_str
                    d.image_url = image_url
                    d.device_type = device_type
                else:
                    # 新增设备
                    d = Device(
                        account_id=account_id,
                        fid=fid,
                        device_type=device_type,
                        model_name=model_name_str,
                        device_name=device_name_str,
                        image_url=image_url,
                        is_tracked=False,
                    )
                    db.session.add(d)

            db.session.commit()
            logger.info(f"账号 {account_id} 设备同步完成，共 {len(device_list)} 台设备")

    except Exception as e:
        logger.error(f"同步设备列表失败: {e}", exc_info=True)


def _parse_device_info(device_data):
    """解析设备型号信息，处理嵌套 JSON"""
    model_name = "未知设备"
    device_name = ""
    image_url = ""

    model_info = device_data.get("componentModelInfo", {})
    for comp_id, comp_info in model_info.items():
        model_name_data = comp_info.get("modelName", {})
        zh_cn = model_name_data.get("zhCN", "{}")
        try:
            name_obj = json.loads(zh_cn)
            model_name = name_obj.get("modelName", "未知设备")
            device_name = name_obj.get("deviceName", "")
        except (json.JSONDecodeError, TypeError):
            pass
        image_url = comp_info.get("imageUrl", "")
        break  # 通常只有一个组件

    return model_name, device_name, image_url


def fetch_and_store_locations(app):
    """
    定时任务：遍历所有启用追踪的设备，获取定位数据并存储。
    这个函数被 APScheduler 调用。
    """
    with app.app_context():
        accounts = XiaomiAccount.query.filter_by(status='normal').all()

        for account in accounts:
            try:
                session = rebuild_session(account)

                # 先检查登录状态
                if not mi_login.check_login(session):
                    logger.warning(f"账号 {account.id} Token 已失效")
                    account.status = 'token_expired'
                    db.session.commit()
                    continue

                # 获取设备列表（含定位）
                device_data = mi_login.get_device_list(session)
                device_list = device_data.get("data", {}).get("deviceList", [])

                # 同步设备信息
                _sync_devices_from_data(account.id, device_list)

                # 存储定位数据
                tracked_devices = Device.query.filter_by(
                    account_id=account.id, is_tracked=True
                ).all()
                tracked_fids = {d.fid: d for d in tracked_devices}

                for dev_data in device_list:
                    fid = dev_data.get("fid", "")
                    if fid not in tracked_fids:
                        continue

                    device = tracked_fids[fid]
                    _store_location_data(device, dev_data)

            except Exception as e:
                logger.error(f"账号 {account.id} 定位采集失败: {e}", exc_info=True)


def _sync_devices_from_data(account_id, device_list):
    """从已获取的设备数据同步到数据库"""
    existing_fids = {
        d.fid: d for d in Device.query.filter_by(account_id=account_id).all()
    }

    for dev in device_list:
        fid = dev.get("fid", "")
        device_type = dev.get("deviceType", "unknown")
        model_name_str, device_name_str, image_url = _parse_device_info(dev)

        if fid in existing_fids:
            d = existing_fids[fid]
            d.model_name = model_name_str
            d.device_name = device_name_str
            d.image_url = image_url
            d.device_type = device_type
        else:
            d = Device(
                account_id=account_id,
                fid=fid,
                device_type=device_type,
                model_name=model_name_str,
                device_name=device_name_str,
                image_url=image_url,
                is_tracked=False,
            )
            db.session.add(d)

    db.session.commit()


def _store_location_data(device, dev_data):
    """解析设备的定位数据并存入数据库（含去重）"""
    components = dev_data.get("componentList", [])

    for comp in components:
        # 获取电量信息
        battery_info = comp.get("batteryInfo", {})
        battery_level = battery_info.get("level")
        is_charging = battery_info.get("charging", False)
        is_online = comp.get("online", False)

        location_list = comp.get("locationList", [])
        for loc in location_list:
            client_update_ts = loc.get("clientUpdateTime", 0)
            if not client_update_ts:
                continue

            client_update_time = datetime.fromtimestamp(client_update_ts / 1000)

            gps_list = loc.get("gpsInfoTransformed", [])
            for gps in gps_list:
                # 仅保存高德坐标
                if gps.get("coordinateType") != "autonavi":
                    continue

                latitude = gps.get("latitude", 0)
                longitude = gps.get("longitude", 0)
                accuracy = gps.get("accuracy", 0)
                address = gps.get("address", "")
                address_component = gps.get("addressComponent", "")

                if not latitude or not longitude:
                    continue

                # 去重检查：与最新一条记录比较
                last_record = LocationRecord.query.filter_by(
                    device_id=device.id
                ).order_by(LocationRecord.id.desc()).first()

                if last_record:
                    lat_diff = abs(last_record.latitude - latitude)
                    lon_diff = abs(last_record.longitude - longitude)
                    if lat_diff < 0.0001 and lon_diff < 0.0001:
                        # 位置没变，但仍然更新在线状态和电量
                        last_record.is_online = is_online
                        last_record.battery_level = battery_level
                        last_record.is_charging = is_charging
                        last_record.client_update_time = client_update_time
                        logger.debug(
                            f"设备 {device.id} 位置未变化，已更新状态"
                        )
                        continue

                # 插入新记录
                record = LocationRecord(
                    device_id=device.id,
                    latitude=latitude,
                    longitude=longitude,
                    accuracy=accuracy,
                    address=address,
                    address_component=address_component,
                    battery_level=battery_level,
                    is_charging=is_charging,
                    is_online=is_online,
                    client_update_time=client_update_time,
                    server_collect_time=datetime.now(),
                )
                db.session.add(record)

    db.session.commit()


def get_device_latest_locations():
    """获取所有启用追踪设备的最新定位（用于仪表盘）"""
    tracked_devices = Device.query.filter_by(is_tracked=True).all()
    result = []

    for device in tracked_devices:
        latest = LocationRecord.query.filter_by(
            device_id=device.id
        ).order_by(LocationRecord.id.desc()).first()

        account = db.session.get(XiaomiAccount, device.account_id)
        result.append({
            "device": device,
            "location": latest,
            "account_nickname": account.nickname if account else "",
        })

    return result


def fetch_single_device_location(device_id, app):
    """
    为单个设备立即获取一次定位数据。
    用于新开启追踪时不用等定时器。
    """
    with app.app_context():
        device = db.session.get(Device, device_id)
        if not device:
            return

        account = db.session.get(XiaomiAccount, device.account_id)
        if not account or account.status != 'normal':
            return

        try:
            session = rebuild_session(account)
            import mi_login
            device_data = mi_login.get_device_list(session)
            device_list = device_data.get("data", {}).get("deviceList", [])

            for dev_data in device_list:
                if dev_data.get("fid", "") == device.fid:
                    _store_location_data(device, dev_data)
                    logger.info(f"设备 {device_id} 立即定位成功")
                    break
        except Exception as e:
            logger.error(f"设备 {device_id} 立即定位失败: {e}", exc_info=True)
