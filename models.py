from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

db = SQLAlchemy()


class XiaomiAccount(db.Model):
    __tablename__ = 'xiaomi_accounts'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(db.String(50), nullable=True, comment='小米用户 ID')
    nickname = db.Column(db.String(100), nullable=True, comment='昵称')
    avatar_url = db.Column(db.String(500), nullable=True, comment='头像 URL')
    service_token = db.Column(db.Text, nullable=True, comment='serviceToken')
    cookies_json = db.Column(db.Text, nullable=True, comment='完整 cookies JSON')
    status = db.Column(db.Enum('normal', 'logging_in', 'token_expired'),
                       nullable=False, default='logging_in', comment='账号状态')
    last_login_time = db.Column(db.DateTime, nullable=True, comment='最后登录时间')
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.now)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.now, onupdate=datetime.now)

    devices = db.relationship('Device', backref='account', lazy='dynamic', cascade='all, delete-orphan')

    def __repr__(self):
        return f'<XiaomiAccount {self.user_id} ({self.nickname})>'


class Device(db.Model):
    __tablename__ = 'devices'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    account_id = db.Column(db.Integer, db.ForeignKey('xiaomi_accounts.id', ondelete='CASCADE'), nullable=False)
    fid = db.Column(db.String(500), nullable=False, comment='小米设备唯一标识')
    device_type = db.Column(db.String(50), nullable=False, default='phone', comment='设备类型')
    model_name = db.Column(db.String(100), nullable=True, comment='型号名称')
    device_name = db.Column(db.String(100), nullable=True, comment='设备显示名称')
    image_url = db.Column(db.String(500), nullable=True, comment='设备图片')
    is_tracked = db.Column(db.Boolean, nullable=False, default=False, comment='是否启用追踪')
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.now)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.now, onupdate=datetime.now)

    location_records = db.relationship('LocationRecord', backref='device', lazy='dynamic',
                                       cascade='all, delete-orphan')

    def __repr__(self):
        return f'<Device {self.model_name} ({self.device_name})>'


class LocationRecord(db.Model):
    __tablename__ = 'location_records'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    device_id = db.Column(db.Integer, db.ForeignKey('devices.id', ondelete='CASCADE'), nullable=False)
    latitude = db.Column(db.Float, nullable=False, comment='纬度 GCJ-02')
    longitude = db.Column(db.Float, nullable=False, comment='经度 GCJ-02')
    accuracy = db.Column(db.Float, nullable=True, comment='精度（米）')
    address = db.Column(db.String(500), nullable=True, comment='地址文本')
    address_component = db.Column(db.String(500), nullable=True, comment='结构化地址')
    battery_level = db.Column(db.SmallInteger, nullable=True, comment='电量 0~100')
    is_charging = db.Column(db.Boolean, nullable=True, comment='是否充电')
    is_online = db.Column(db.Boolean, nullable=True, comment='是否在线')
    client_update_time = db.Column(db.DateTime, nullable=True, comment='设备端定位时间')
    server_collect_time = db.Column(db.DateTime, nullable=False, default=datetime.now, comment='服务器采集时间')

    __table_args__ = (
        db.Index('idx_device_time', 'device_id', 'client_update_time'),
        db.Index('idx_server_time', 'server_collect_time'),
    )

    def __repr__(self):
        return f'<LocationRecord device={self.device_id} @ {self.client_update_time}>'


class SystemSetting(db.Model):
    __tablename__ = 'system_settings'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    key = db.Column(db.String(100), unique=True, nullable=False, comment='配置键')
    value = db.Column(db.Text, nullable=True, comment='配置值')
    description = db.Column(db.String(200), nullable=True, comment='配置说明')

    @staticmethod
    def get(key, default=None):
        """获取配置值"""
        setting = SystemSetting.query.filter_by(key=key).first()
        if setting and setting.value is not None:
            return setting.value
        return default

    @staticmethod
    def set(key, value, description=None):
        """设置配置值"""
        setting = SystemSetting.query.filter_by(key=key).first()
        if setting:
            setting.value = str(value)
            if description:
                setting.description = description
        else:
            setting = SystemSetting(key=key, value=str(value), description=description)
            db.session.add(setting)
        db.session.commit()

    def __repr__(self):
        return f'<SystemSetting {self.key}={self.value}>'
