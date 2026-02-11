"""
小米账号管理路由
"""

from flask import Blueprint, render_template, request, redirect, url_for, jsonify, flash
from datetime import datetime

from models import db, XiaomiAccount
from services.xiaomi_service import start_qr_login, get_login_task, check_account_valid

accounts_bp = Blueprint('accounts', __name__)


@accounts_bp.route('/accounts')
def index():
    accounts = XiaomiAccount.query.order_by(XiaomiAccount.id.desc()).all()
    return render_template('accounts.html', accounts=accounts)


@accounts_bp.route('/accounts/add', methods=['POST'])
def add_account():
    """创建一个新的账号记录并启动扫码登录"""
    account = XiaomiAccount(status='logging_in')
    db.session.add(account)
    db.session.commit()

    try:
        qr_url = start_qr_login(account.id)
        return jsonify({"code": 0, "account_id": account.id, "qr_url": qr_url})
    except Exception as e:
        db.session.delete(account)
        db.session.commit()
        return jsonify({"code": -1, "message": str(e)}), 500


@accounts_bp.route('/accounts/<int:account_id>/login-status')
def login_status(account_id):
    """AJAX 轮询扫码登录状态"""
    task = get_login_task(account_id)
    if not task:
        account = db.session.get(XiaomiAccount, account_id)
        if account and account.status == 'normal':
            return jsonify({"status": "success", "message": "已登录"})
        return jsonify({"status": "unknown", "message": "没有正在进行的登录任务"})
    return jsonify(task)


@accounts_bp.route('/accounts/<int:account_id>/relogin', methods=['POST'])
def relogin(account_id):
    """重新扫码登录"""
    account = db.session.get(XiaomiAccount, account_id)
    if not account:
        return jsonify({"code": -1, "message": "账号不存在"}), 404

    account.status = 'logging_in'
    db.session.commit()

    try:
        qr_url = start_qr_login(account.id)
        return jsonify({"code": 0, "account_id": account.id, "qr_url": qr_url})
    except Exception as e:
        return jsonify({"code": -1, "message": str(e)}), 500


@accounts_bp.route('/accounts/<int:account_id>/delete', methods=['POST'])
def delete_account(account_id):
    """删除账号及其下所有设备和定位记录（级联）"""
    account = db.session.get(XiaomiAccount, account_id)
    if not account:
        return jsonify({"code": -1, "message": "账号不存在"}), 404

    db.session.delete(account)
    db.session.commit()
    return jsonify({"code": 0, "message": "删除成功"})


@accounts_bp.route('/accounts/<int:account_id>/check', methods=['POST'])
def check_status(account_id):
    """手动检查账号登录状态"""
    account = db.session.get(XiaomiAccount, account_id)
    if not account:
        return jsonify({"code": -1, "message": "账号不存在"}), 404

    if account.status != 'normal':
        return jsonify({"code": 0, "valid": False, "status": account.status})

    valid = check_account_valid(account)
    if not valid:
        account.status = 'token_expired'
        db.session.commit()

    return jsonify({"code": 0, "valid": valid, "status": account.status})
