"""
热力图与停留点分析路由
"""

from datetime import datetime, timedelta

from flask import Blueprint, render_template, request, jsonify

from models import db, Device, LocationRecord

heatmap_bp = Blueprint('heatmap', __name__)


@heatmap_bp.route('/heatmap')
def index():
    devices = Device.query.filter_by(is_tracked=True).all()
    return render_template('heatmap.html', devices=devices)


@heatmap_bp.route('/api/heatmap-data')
def api_heatmap_data():
    """获取热力图数据"""
    device_id = request.args.get('device_id', type=int, default=0)
    start_date = request.args.get('start_date', '')
    end_date = request.args.get('end_date', '')

    query = LocationRecord.query

    if device_id:
        query = query.filter_by(device_id=device_id)
    else:
        # 所有追踪设备
        tracked_ids = [d.id for d in Device.query.filter_by(is_tracked=True).all()]
        if tracked_ids:
            query = query.filter(LocationRecord.device_id.in_(tracked_ids))
        else:
            return jsonify({"code": 0, "data": []})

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

    records = query.all()

    points = []
    for r in records:
        points.append({
            "lat": r.latitude,
            "lng": r.longitude,
            "count": 1,
        })

    return jsonify({"code": 0, "data": points})


@heatmap_bp.route('/api/stay-points')
def api_stay_points():
    """
    停留点分析：识别在同一位置（半径 100 米内）停留超过 30 分钟的记录。
    """
    device_id = request.args.get('device_id', type=int, default=0)
    start_date = request.args.get('start_date', '')
    end_date = request.args.get('end_date', '')

    query = LocationRecord.query

    if device_id:
        query = query.filter_by(device_id=device_id)
    else:
        tracked_ids = [d.id for d in Device.query.filter_by(is_tracked=True).all()]
        if tracked_ids:
            query = query.filter(LocationRecord.device_id.in_(tracked_ids))
        else:
            return jsonify({"code": 0, "data": []})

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

    stay_points = _detect_stay_points(records, radius_deg=0.0009, min_duration_minutes=30)

    return jsonify({"code": 0, "data": stay_points})


def _detect_stay_points(records, radius_deg=0.0009, min_duration_minutes=30):
    """
    停留点检测算法。
    radius_deg ≈ 0.0009 约等于 100 米。
    """
    if not records:
        return []

    stay_points = []
    i = 0

    while i < len(records):
        anchor = records[i]
        cluster = [anchor]

        j = i + 1
        while j < len(records):
            r = records[j]
            lat_diff = abs(r.latitude - anchor.latitude)
            lon_diff = abs(r.longitude - anchor.longitude)

            if lat_diff < radius_deg and lon_diff < radius_deg:
                cluster.append(r)
                j += 1
            else:
                break

        # 检查停留时长
        if len(cluster) >= 2:
            first_time = cluster[0].client_update_time
            last_time = cluster[-1].client_update_time

            if first_time and last_time:
                duration = (last_time - first_time).total_seconds() / 60

                if duration >= min_duration_minutes:
                    avg_lat = sum(r.latitude for r in cluster) / len(cluster)
                    avg_lng = sum(r.longitude for r in cluster) / len(cluster)

                    stay_points.append({
                        "lat": avg_lat,
                        "lng": avg_lng,
                        "address": cluster[0].address or "未知位置",
                        "arrive_time": first_time.strftime('%Y-%m-%d %H:%M'),
                        "leave_time": last_time.strftime('%Y-%m-%d %H:%M'),
                        "duration_minutes": round(duration),
                        "duration_text": _format_duration(duration),
                        "count": len(cluster),
                    })

        i = j

    return stay_points


def _format_duration(minutes):
    """格式化时长"""
    if minutes < 60:
        return f"{int(minutes)}分钟"
    hours = int(minutes // 60)
    mins = int(minutes % 60)
    if mins == 0:
        return f"{hours}小时"
    return f"{hours}小时{mins}分钟"
