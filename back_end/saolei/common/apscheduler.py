from datetime import timezone
import logging

from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger
from captcha.models import CaptchaStore
from django.utils import timezone as django_timezone
from django_apscheduler import util
from django_apscheduler.models import DjangoJob, DjangoJobExecution

from accountlink.saolei.services import sync_saolei_metadata_daily
from accountlink.saolei.tasks import enqueue_saolei_hourly_import
from medal.tasks import task_refresh_weekly_annual_medals
from medal.utils import WEEKLY_ANNUAL_CLOSE
from monitor.services import publish_monitor_snapshot
from tournament.cache import TournamentCache
from tournament.utils import TOURNAMENT_FINISH_DELAY
from userprofile.models import EmailVerifyRecord
from videomanager.cache import video_updates_cache
from .services import cleanup_expired_tasks

logger = logging.getLogger(__name__)


@util.close_old_connections
def sync_saolei_daily_catalogue():
    sync_saolei_metadata_daily()


@util.close_old_connections
def queue_saolei_hourly_import():
    enqueue_saolei_hourly_import()


@util.close_old_connections
def cleanup_video_updates():
    removed = video_updates_cache.trim()
    logger.info('Recent video updates cleanup: removed=%s', removed)
    return removed


@util.close_old_connections
def refresh_monitor_snapshot():
    publish_monitor_snapshot()


@util.close_old_connections
def delete_overdue_emailverifyrecord():
    start = django_timezone.now() - django_timezone.timedelta(seconds=3600)
    EmailVerifyRecord.objects.filter(send_time__lt=start).delete()


@util.close_old_connections
def delete_overdue_captcha():
    CaptchaStore.objects.filter(expiration__lt=django_timezone.now()).delete()


@util.close_old_connections
def delete_old_job_executions(max_age=604_800):
    DjangoJobExecution.objects.delete_old_job_executions(max_age)


@util.close_old_connections
def delete_overdue_tasks():
    deleted_count = cleanup_expired_tasks(delete_all=True)
    logger.info('Deleted expired background tasks: count=%s', deleted_count)


@util.close_old_connections
def refresh_tournament_score_reference():
    changed = TournamentCache().refresh_tournament_score_reference()
    logger.info('Tournament score annual reference refreshed: changed=%s', changed)


@util.close_old_connections
def queue_weekly_annual_medal_refresh():
    task_refresh_weekly_annual_medals.enqueue()


def register_jobs(scheduler):
    # Remove the persisted job before the job store restores its deleted callable.
    DjangoJob.objects.filter(id__in=[
        'refresh_state_always', 'delete_freezed_video', 'sync_saolei_daily', 'refresh_media_hot_reference', 'delete_newest_queue',
    ]).delete()

    scheduler.add_job(
        sync_saolei_daily_catalogue,
        trigger=CronTrigger(hour=3, minute=30, timezone=scheduler.timezone),
        id='sync_saolei_metadata_daily', misfire_grace_time=3600, coalesce=True, max_instances=1, replace_existing=True,
    )
    scheduler.add_job(
        queue_saolei_hourly_import,
        trigger=CronTrigger(minute=0, timezone=scheduler.timezone),
        id='import_saolei_hourly', misfire_grace_time=600, coalesce=True, max_instances=1, replace_existing=True,
    )
    scheduler.add_job(
        cleanup_video_updates,
        trigger=CronTrigger(minute=0, timezone=scheduler.timezone),
        id='cleanup_video_updates_hourly', misfire_grace_time=600, coalesce=True, max_instances=1, replace_existing=True,
    )

    scheduler.add_job(
        refresh_monitor_snapshot,
        trigger=CronTrigger(minute='*/5', second=0, timezone=scheduler.timezone),
        id='refresh_monitor_snapshot',
        next_run_time=django_timezone.now(),
        misfire_grace_time=300,
        coalesce=True,
        max_instances=1,
        replace_existing=True,
    )
    logger.info("Added job 'refresh_monitor_snapshot'.")

    scheduler.add_job(
        refresh_tournament_score_reference,
        trigger=CronTrigger(month=1, day=1, hour=0, minute=0, second=0, timezone=timezone.utc),
        id='refresh_tournament_score_reference',
        # 启动时补一次幂等检查，避免跨年停机或错过执行时间后一直保留旧年锚点。
        next_run_time=django_timezone.now(),
        misfire_grace_time=None,
        coalesce=True,
        max_instances=1,
        replace_existing=True,
    )
    logger.info("Added annual job 'refresh_tournament_score_reference'.")

    scheduler.add_job(
        queue_weekly_annual_medal_refresh,
        trigger=DateTrigger(run_date=max(WEEKLY_ANNUAL_CLOSE + TOURNAMENT_FINISH_DELAY, django_timezone.now())),
        id='refresh_weekly_annual_medals', misfire_grace_time=None, max_instances=1, replace_existing=True,
    )

    scheduler.add_job(
        delete_old_job_executions,
        trigger=CronTrigger(hour='00', minute='03'),
        id='delete_old_job_executions',
        misfire_grace_time=30,
        max_instances=1,
        replace_existing=True,
    )
    logger.info("Added weekly job: 'delete_old_job_executions'.")

    scheduler.add_job(
        delete_overdue_emailverifyrecord,
        trigger=CronTrigger(day_of_week='mon', hour='01', minute='03'),
        id='delete_overdue_emailverifyrecord',
        misfire_grace_time=30,
        max_instances=1,
        replace_existing=True,
    )
    logger.info("Added job 'delete_overdue_emailverifyrecord'.")

    scheduler.add_job(
        delete_overdue_captcha,
        trigger=CronTrigger(day_of_week='mon', hour='01', minute='05'),
        id='delete_overdue_captcha',
        misfire_grace_time=30,
        max_instances=1,
        replace_existing=True,
    )
    logger.info("Added job 'delete_overdue_captcha'.")

    scheduler.add_job(
        delete_overdue_tasks,
        trigger=CronTrigger(day_of_week='mon', hour='01', minute='10', timezone=scheduler.timezone),
        id='delete_overdue_tasks',
        misfire_grace_time=300,
        max_instances=1,
        replace_existing=True,
    )
    logger.info("Added weekly job 'delete_overdue_tasks'.")
