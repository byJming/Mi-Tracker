"""
历史行程路由
"""

import csv
import io
from datetime import datetime, timedelta

from flask import Blueprint, render_template, request, jsonify, Response

from models import db, Device, LocationRecord, XiaomiAccount

history_bp = Blueprint('history', __name__)


@history_bp.route('/history')
def index():
    devices = Device.query.filter_by(is_tracked=True).all()
    return render_template('history.html', devices=devices)


@history_bp.route('/api/history')
def api_history():
    """AJAX 分页获取历史定位数据"""
    device_id = request.args.get('device_id', type=int)
    start_date = request.args.get('start_date', '')
    end_date = request.args.get('end_date', '')
    page = request.args.get('page', 1, type=int)
    per_page = 50

    if not device_id:
        return jsonify({"code": -1, "message": "请选择设备"})

    query = LocationRecord.query.filter_by(device_id=device_id)

    if start_date:
        try:
            st = datetime.strptime(start_date, '%Y-%m-%d')
            query = query.filter(LocationRecord.client_update_time >= st)
        except ValueError:
            pass

    if end_date:
        try:
            et = datetime.strptime(end_date, '%Y-%m-%d') + timedelta(days=1)
            query = query.filter(LocationRecord.client_update_time < et)
        except ValueError:
            pass

    total = query.count()
    records = query.order_by(LocationRecord.client_update_time.desc()).offset(
        (page - 1) * per_page
    ).limit(per_page).all()

    data = []
    for r in records:
        data.append({
            "id": r.id,
            "latitude": r.latitude,
            "longitude": r.longitude,
            "accuracy": r.accuracy,
            "address": r.address,
            "address_component": r.address_component,
            "battery_level": r.battery_level,
            "is_charging": r.is_charging,
            "is_online": r.is_online,
            "client_update_time": r.client_update_time.strftime('%Y-%m-%d %H:%M:%S') if r.client_update_time else '',
            "server_collect_time": r.server_collect_time.strftime('%Y-%m-%d %H:%M:%S') if r.server_collect_time else '',
        })

    return jsonify({
        "code": 0,
        "data": data,
        "total": total,
        "page": page,
        "pages": (total + per_page - 1) // per_page,
    })


@history_bp.route('/api/track-points')
def api_track_points():
    """获取轨迹点（用于地图绘制）"""
    device_id = request.args.get('device_id', type=int)
    start_date = request.args.get('start_date', '')
    end_date = request.args.get('end_date', '')

    if not device_id:
        return jsonify({"code": -1, "message": "请选择设备"})

    query = LocationRecord.query.filter_by(device_id=device_id)

    if start_date:
        try:
            st = datetime.strptime(start_date, '%Y-%m-%d')
            query = query.filter(LocationRecord.client_update_time >= st)
        except ValueError:
            pass

    if end_date:
        try:
            et = datetime.strptime(end_date, '%Y-%m-%d') + timedelta(days=1)
            query = query.filter(LocationRecord.client_update_time < et)
        except ValueError:
            pass

    records = query.order_by(LocationRecord.client_update_time.asc()).all()

    points = []
    for r in records:
        points.append({
            "lat": r.latitude,
            "lng": r.longitude,
            "time": r.client_update_time.strftime('%Y-%m-%d %H:%M:%S') if r.client_update_time else '',
            "address": r.address or '',
            "battery": r.battery_level,
        })

    return jsonify({"code": 0, "data": points})


@history_bp.route('/api/battery-trend')
def api_battery_trend():
    """获取电量趋势数据"""
    device_id = request.args.get('device_id', type=int)
    start_date = request.args.get('start_date', '')
    end_date = request.args.get('end_date', '')

    if not device_id:
        return jsonify({"code": -1, "message": "请选择设备"})

    query = LocationRecord.query.filter_by(device_id=device_id).filter(
        LocationRecord.battery_level.isnot(None)
    )

    if start_date:
        try:
            st = datetime.strptime(start_date, '%Y-%m-%d')
            query = query.filter(LocationRecord.client_update_time >= st)
        except ValueError:
            pass

    if end_date:
        try:
            et = datetime.strptime(end_date, '%Y-%m-%d') + timedelta(days=1)
            query = query.filter(LocationRecord.client_update_time < et)
        except ValueError:
            pass

    records = query.order_by(LocationRecord.client_update_time.asc()).all()

    data = []
    for r in records:
        data.append({
            "time": r.client_update_time.strftime('%m-%d %H:%M') if r.client_update_time else '',
            "level": r.battery_level,
            "charging": r.is_charging,
        })

    return jsonify({"code": 0, "data": data})


@history_bp.route('/api/export-csv')
def export_csv():
    """导出 CSV"""
    device_id = request.args.get('device_id', type=int)
    start_date = request.args.get('start_date', '')
    end_date = request.args.get('end_date', '')

    if not device_id:
        return "请选择设备", 400

    device = db.session.get(Device, device_id)
    device_label = device.model_name or '设备' if device else '设备'

    query = LocationRecord.query.filter_by(device_id=device_id)

    if start_date:
        try:
            st = datetime.strptime(start_date, '%Y-%m-%d')
            query = query.filter(LocationRecord.client_update_time >= st)
        except ValueError:
            pass

    if end_date:
        try:
            et = datetime.strptime(end_date, '%Y-%m-%d') + timedelta(days=1)
            query = query.filter(LocationRecord.client_update_time < et)
        except ValueError:
            pass

    records = query.order_by(LocationRecord.client_update_time.desc()).all()

    output = io.StringIO()
    # BOM header for Excel
    output.write('\ufeff')
    writer = csv.writer(output)
    writer.writerow(['定位时间', '纬度', '经度', '精度(米)', '地址', '电量(%)', '是否充电', '是否在线', '采集时间'])

    for r in records:
        writer.writerow([
            r.client_update_time.strftime('%Y-%m-%d %H:%M:%S') if r.client_update_time else '',
            r.latitude,
            r.longitude,
            r.accuracy,
            r.address or '',
            r.battery_level if r.battery_level is not None else '',
            '是' if r.is_charging else '否',
            '是' if r.is_online else '否',
            r.server_collect_time.strftime('%Y-%m-%d %H:%M:%S') if r.server_collect_time else '',
        ])

    filename = f"{device_label}_历史轨迹_{start_date or '全部'}_{end_date or '全部'}.csv"

    return Response(
        output.getvalue(),
        mimetype='text/csv',
        headers={
            'Content-Disposition': f'attachment; filename*=UTF-8\'\'{filename}'
        }
    )
