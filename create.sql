-- Mi-Tracker 数据库建表脚本
-- 数据库：mitrack
-- 字符集：utf8mb4
-- ============================

CREATE DATABASE IF NOT EXISTS `mitrack` DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE `mitrack`;

-- 1. 小米账号表
CREATE TABLE IF NOT EXISTS `xiaomi_accounts` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `user_id` VARCHAR(50) DEFAULT NULL COMMENT '小米用户 ID',
    `nickname` VARCHAR(100) DEFAULT NULL COMMENT '昵称',
    `avatar_url` VARCHAR(500) DEFAULT NULL COMMENT '头像 URL',
    `service_token` TEXT DEFAULT NULL COMMENT 'serviceToken',
    `cookies_json` TEXT DEFAULT NULL COMMENT '完整 cookies（JSON 序列化）',
    `status` ENUM('normal', 'logging_in', 'token_expired') NOT NULL DEFAULT 'logging_in' COMMENT '账号状态',
    `last_login_time` DATETIME DEFAULT NULL COMMENT '最后登录时间',
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='小米账号表';

-- 2. 设备表
CREATE TABLE IF NOT EXISTS `devices` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `account_id` INT NOT NULL COMMENT '关联账号',
    `fid` VARCHAR(500) NOT NULL COMMENT '小米设备唯一标识',
    `device_type` VARCHAR(50) NOT NULL DEFAULT 'phone' COMMENT '设备类型 (phone/tablet/watch等)',
    `model_name` VARCHAR(100) DEFAULT NULL COMMENT '型号名称',
    `device_name` VARCHAR(100) DEFAULT NULL COMMENT '设备显示名称',
    `image_url` VARCHAR(500) DEFAULT NULL COMMENT '设备图片',
    `is_tracked` TINYINT(1) NOT NULL DEFAULT 0 COMMENT '是否启用追踪',
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    KEY `idx_account_id` (`account_id`),
    KEY `idx_fid` (`fid`(191)),
    CONSTRAINT `fk_devices_account` FOREIGN KEY (`account_id`) REFERENCES `xiaomi_accounts`(`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='设备表';

-- 3. 定位记录表
CREATE TABLE IF NOT EXISTS `location_records` (
    `id` BIGINT AUTO_INCREMENT PRIMARY KEY,
    `device_id` INT NOT NULL COMMENT '关联设备',
    `latitude` DOUBLE NOT NULL COMMENT '纬度（GCJ-02 高德坐标）',
    `longitude` DOUBLE NOT NULL COMMENT '经度（GCJ-02 高德坐标）',
    `accuracy` DOUBLE DEFAULT NULL COMMENT '精度（米）',
    `address` VARCHAR(500) DEFAULT NULL COMMENT '地址文本',
    `address_component` VARCHAR(500) DEFAULT NULL COMMENT '结构化地址',
    `battery_level` TINYINT DEFAULT NULL COMMENT '电池电量 (0~100)',
    `is_charging` TINYINT(1) DEFAULT NULL COMMENT '是否充电',
    `is_online` TINYINT(1) DEFAULT NULL COMMENT '是否在线',
    `client_update_time` DATETIME DEFAULT NULL COMMENT '设备端定位时间',
    `server_collect_time` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '服务器采集时间',
    KEY `idx_device_time` (`device_id`, `client_update_time`),
    KEY `idx_server_time` (`server_collect_time`),
    CONSTRAINT `fk_location_device` FOREIGN KEY (`device_id`) REFERENCES `devices`(`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='定位记录表';

-- 4. 系统设置表
CREATE TABLE IF NOT EXISTS `system_settings` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `key` VARCHAR(100) NOT NULL UNIQUE COMMENT '配置键',
    `value` TEXT DEFAULT NULL COMMENT '配置值',
    `description` VARCHAR(200) DEFAULT NULL COMMENT '配置说明'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='系统设置表';

-- 插入默认配置
INSERT INTO `system_settings` (`key`, `value`, `description`) VALUES
    ('poll_interval_minutes', '5', '定位轮询频率（分钟），范围 1~60'),
    ('data_retention_days', '90', '历史数据保留天数，0 表示永久保留'),
    ('max_login_retries', '3', '登录失败最大重试次数'),
    ('amap_js_key', '', '高德地图 JS API Key（优先使用 .env 中的配置）')
ON DUPLICATE KEY UPDATE `id`=`id`;
