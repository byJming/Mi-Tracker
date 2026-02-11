import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.getenv('SECRET_KEY', 'change-me')
    ADMIN_PASSWORD = os.getenv('ADMIN_PASSWORD', 'admin123')

    # 数据库
    DB_USER = os.getenv('DB_USER', 'mitrack')
    DB_PASSWORD = os.getenv('DB_PASSWORD', '')
    DB_HOST = os.getenv('DB_HOST', '127.0.0.1')
    DB_PORT = os.getenv('DB_PORT', '3306')
    DB_NAME = os.getenv('DB_NAME', 'mitrack')

    SQLALCHEMY_DATABASE_URI = (
        f"mysql+pymysql://{DB_USER}:{DB_PASSWORD}"
        f"@{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # 高德地图
    AMAP_JS_KEY = os.getenv('AMAP_JS_KEY', '')
    AMAP_JS_SECRET = os.getenv('AMAP_JS_SECRET', '')
