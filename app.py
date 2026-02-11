"""
Mi-Tracker Flask 应用入口
==========================
"""

import logging
from functools import wraps

from flask import Flask, session, redirect, url_for, request

from config import Config
from models import db

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S',
)
logger = logging.getLogger(__name__)


def create_app():
    flask_app = Flask(__name__)
    flask_app.config.from_object(Config)
    flask_app.config['PERMANENT_SESSION_LIFETIME'] = 86400 * 7  # 7 天

    # 初始化数据库
    db.init_app(flask_app)

    # 注册蓝图
    from routes.auth import auth_bp
    from routes.dashboard import dashboard_bp
    from routes.accounts import accounts_bp
    from routes.devices import devices_bp
    from routes.history import history_bp
    from routes.heatmap import heatmap_bp
    from routes.settings import settings_bp

    flask_app.register_blueprint(auth_bp)
    flask_app.register_blueprint(dashboard_bp)
    flask_app.register_blueprint(accounts_bp)
    flask_app.register_blueprint(devices_bp)
    flask_app.register_blueprint(history_bp)
    flask_app.register_blueprint(heatmap_bp)
    flask_app.register_blueprint(settings_bp)

    # 登录拦截
    @flask_app.before_request
    def require_login():
        # 静态资源和登录页不需要验证
        allowed_endpoints = ('auth.login', 'static')
        if request.endpoint and (
            request.endpoint in allowed_endpoints
            or request.endpoint.startswith('static')
        ):
            return None

        if not session.get('logged_in'):
            return redirect(url_for('auth.login'))

    # 注入模板全局变量
    @flask_app.context_processor
    def inject_globals():
        from models import SystemSetting
        amap_key = Config.AMAP_JS_KEY or SystemSetting.get('amap_js_key', '')
        return {
            'amap_js_key': amap_key,
            'amap_js_secret': Config.AMAP_JS_SECRET,
        }

    # 初始化调度器（在 app context 中）
    with flask_app.app_context():
        try:
            from services.scheduler_service import init_scheduler
            init_scheduler(flask_app)
            logger.info("定时任务调度器已启动")
        except Exception as e:
            logger.warning(f"调度器启动失败（可能数据库未就绪）: {e}")

    return flask_app


app = create_app()

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)
