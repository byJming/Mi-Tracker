"""
仪表盘路由
"""

import logging
from flask import Blueprint, render_template, jsonify
from models import db, Device, LocationRecord, XiaomiAccount
from services.xiaomi_service import get_device_latest_locations, fetch_and_store_locations

logger = logging.getLogger(__name__)

dashboard_bp = Blueprint('dashboard', __name__)


@dashboard_bp.route('/')
def index():
    device_locations = get_device_latest_locations()
    return render_template('dashboard.html', device_locations=device_locations)


@dashboard_bp.route('/api/device-locations')
def api_device_locations():
    """AJAX 接口：获取所有追踪设备的最新位置"""
    device_locations = get_device_latest_locations()
    result = []
    for item in device_locations:
        device = item["device"]
        loc = item["location"]
        data = {
            "device_id": device.id,
            "device_name": device.device_name or device.model_name,
            "model_name": device.model_name,
            "image_url": device.image_url,
            "account_nickname": item["account_nickname"],
        }
        if loc:
            data.update({
                "latitude": loc.latitude,
                "longitude": loc.longitude,
                "accuracy": loc.accuracy,
                "address": loc.address,
                "battery_level": loc.battery_level,
                "is_charging": loc.is_charging,
                "is_online": loc.is_online,
                "update_time": loc.client_update_time.strftime('%Y-%m-%d %H:%M:%S') if loc.client_update_time else '',
            })
        else:
            data.update({
                "latitude": None, "longitude": None,
                "address": "暂无定位数据", "battery_level": None,
                "is_online": False, "update_time": "",
            })
        result.append(data)

    return jsonify({"code": 0, "data": result})


@dashboard_bp.route('/api/refresh-locations', methods=['POST'])
def api_refresh_locations():
    """手动触发一次全部设备定位采集"""
    from flask import current_app
    try:
        fetch_and_store_locations(current_app._get_current_object())
        return jsonify({"code": 0, "message": "定位刷新成功"})
    except Exception as e:
        logger.error(f"手动刷新定位失败: {e}", exc_info=True)
        return jsonify({"code": -1, "message": f"刷新失败: {str(e)}"}), 500
