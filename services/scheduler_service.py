"""
定时任务调度服务
================
使用 APScheduler 管理定位轮询和数据清理任务。
"""

import logging
from datetime import datetime, timedelta

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.triggers.cron import CronTrigger

from models import db, SystemSetting, LocationRecord

logger = logging.getLogger(__name__)

scheduler = BackgroundScheduler(daemon=True)


def init_scheduler(app):
    """初始化定时任务调度器"""
    if scheduler.running:
        return

    # 定位轮询任务
    poll_interval = int(SystemSetting.get('poll_interval_minutes', '5') or '5')
    poll_interval = max(1, min(60, poll_interval))

    scheduler.add_job(
        func=_poll_locations,
        trigger=IntervalTrigger(minutes=poll_interval),
        id='poll_locations',
        name='定位数据轮询',
        replace_existing=True,
        kwargs={'app': app},
    )

    # 每日清理过期数据（凌晨 3:00）
    scheduler.add_job(
        func=_cleanup_old_data,
        trigger=CronTrigger(hour=3, minute=0),
        id='cleanup_old_data',
        name='清理过期定位数据',
        replace_existing=True,
        kwargs={'app': app},
    )

    scheduler.start()
    logger.info(f"调度器已启动，轮询间隔: {poll_interval} 分钟")


def update_poll_interval(minutes):
    """动态更新轮询频率"""
    minutes = max(1, min(60, int(minutes)))
    try:
        scheduler.reschedule_job(
            'poll_locations',
            trigger=IntervalTrigger(minutes=minutes),
        )
        logger.info(f"轮询间隔已更新为 {minutes} 分钟")
    except Exception as e:
        logger.error(f"更新轮询间隔失败: {e}")


def _poll_locations(app):
    """执行定位数据采集"""
    from services.xiaomi_service import fetch_and_store_locations
    logger.info("开始执行定位轮询...")
    try:
        fetch_and_store_locations(app)
        logger.info("定位轮询完成")
    except Exception as e:
        logger.error(f"定位轮询异常: {e}", exc_info=True)


def _cleanup_old_data(app):
    """清理过期的历史定位数据"""
    with app.app_context():
        retention_days = int(SystemSetting.get('data_retention_days', '90') or '90')

        if retention_days == 0:
            logger.info("数据保留天数设为 0（永久保留），跳过清理")
            return

        cutoff = datetime.now() - timedelta(days=retention_days)
        deleted = LocationRecord.query.filter(
            LocationRecord.server_collect_time < cutoff
        ).delete()
        db.session.commit()

        logger.info(f"清理了 {deleted} 条过期定位记录（保留 {retention_days} 天）")


def get_scheduler_status():
    """获取调度器状态信息"""
    jobs = []
    for job in scheduler.get_jobs():
        jobs.append({
            "id": job.id,
            "name": job.name,
            "next_run": job.next_run_time.strftime('%Y-%m-%d %H:%M:%S') if job.next_run_time else '未调度',
            "trigger": str(job.trigger),
        })
    return {
        "running": scheduler.running,
        "jobs": jobs,
    }
