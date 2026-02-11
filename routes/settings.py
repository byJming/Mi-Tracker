"""
系统设置路由
"""

from flask import Blueprint, render_template, request, jsonify

from models import db, SystemSetting, XiaomiAccount
from services.scheduler_service import update_poll_interval, get_scheduler_status

settings_bp = Blueprint('settings', __name__)


@settings_bp.route('/settings')
def index():
    settings = {
        'poll_interval_minutes': SystemSetting.get('poll_interval_minutes', '5'),
        'data_retention_days': SystemSetting.get('data_retention_days', '90'),
        'max_login_retries': SystemSetting.get('max_login_retries', '3'),
        'amap_js_key': SystemSetting.get('amap_js_key', ''),
    }
    accounts = XiaomiAccount.query.all()
    scheduler_status = get_scheduler_status()

    return render_template('settings.html',
                           settings=settings,
                           accounts=accounts,
                           scheduler_status=scheduler_status)


@settings_bp.route('/settings/update', methods=['POST'])
def update_settings():
    """更新系统设置"""
    data = request.get_json()

    if not data:
        return jsonify({"code": -1, "message": "无效的请求数据"})

    allowed_keys = {
        'poll_interval_minutes': '定位轮询频率（分钟）',
        'data_retention_days': '历史数据保留天数，0=永久',
        'max_login_retries': '登录失败最大重试次数',
        'amap_js_key': '高德地图 JS API Key',
    }

    updated = []
    for key, value in data.items():
        if key in allowed_keys:
            # 验证数值范围
            if key == 'poll_interval_minutes':
                try:
                    v = int(value)
                    if v < 1 or v > 60:
                        return jsonify({"code": -1, "message": f"轮询频率必须在 1~60 分钟之间"})
                except ValueError:
                    return jsonify({"code": -1, "message": f"轮询频率必须为数字"})

            if key == 'data_retention_days':
                try:
                    v = int(value)
                    if v < 0:
                        return jsonify({"code": -1, "message": f"保留天数不能为负数"})
                except ValueError:
                    return jsonify({"code": -1, "message": f"保留天数必须为数字"})

            SystemSetting.set(key, value, allowed_keys[key])
            updated.append(key)

            # 如果更新了轮询频率，立即生效
            if key == 'poll_interval_minutes':
                update_poll_interval(int(value))

    return jsonify({"code": 0, "message": f"已更新 {len(updated)} 项设置", "updated": updated})
