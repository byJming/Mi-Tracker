"""
设备管理路由
"""

import logging
from datetime import datetime, timedelta
from flask import Blueprint, render_template, request, jsonify, current_app

from models import db, Device, XiaomiAccount, LocationRecord
from services.xiaomi_service import fetch_and_store_locations, fetch_single_device_location

logger = logging.getLogger(__name__)

devices_bp = Blueprint('devices', __name__)


@devices_bp.route('/devices')
def index():
    # 只显示手机类型，但数据库保留所有类型
    devices = Device.query.filter_by(device_type='phone').order_by(Device.account_id, Device.id).all()

    # 获取每个设备的最新状态
    device_list = []
    for device in devices:
        latest = LocationRecord.query.filter_by(device_id=device.id).order_by(
            LocationRecord.id.desc()
        ).first()
        account = db.session.get(XiaomiAccount, device.account_id)
        device_list.append({
            "device": device,
            "latest_location": latest,
            "account": account,
        })

    return render_template('devices.html', device_list=device_list)


@devices_bp.route('/devices/<int:device_id>/toggle-track', methods=['POST'])
def toggle_track(device_id):
    """切换设备的追踪状态，开启时立即触发一次定位"""
    device = db.session.get(Device, device_id)
    if not device:
        return jsonify({"code": -1, "message": "设备不存在"}), 404

    device.is_tracked = not device.is_tracked
    db.session.commit()

    # 开启追踪时立即获取一次定位
    if device.is_tracked:
        try:
            fetch_single_device_location(device.id, current_app._get_current_object())
        except Exception as e:
            logger.warning(f"开启追踪后立即定位失败: {e}")

    return jsonify({
        "code": 0,
        "is_tracked": device.is_tracked,
        "message": f"已{'启用' if device.is_tracked else '关闭'}追踪",
    })


@devices_bp.route('/api/refresh-locations', methods=['POST'])
def api_refresh_locations():
    """手动触发一次全部设备定位采集"""
    try:
        fetch_and_store_locations(current_app._get_current_object())
        return jsonify({"code": 0, "message": "定位刷新成功"})
    except Exception as e:
        logger.error(f"手动刷新定位失败: {e}", exc_info=True)
        return jsonify({"code": -1, "message": f"刷新失败: {str(e)}"}), 500


@devices_bp.route('/api/device-battery/<int:device_id>')
def api_device_battery(device_id):
    """获取设备最近 24 小时电量趋势"""
    since = datetime.now() - timedelta(hours=24)
    records = LocationRecord.query.filter(
        LocationRecord.device_id == device_id,
        LocationRecord.client_update_time >= since,
        LocationRecord.battery_level.isnot(None),
    ).order_by(LocationRecord.client_update_time.asc()).all()

    data = [
        {
            "time": r.client_update_time.strftime('%H:%M'),
            "level": r.battery_level,
            "charging": r.is_charging,
        }
        for r in records
    ]
    return jsonify({"code": 0, "data": data})
