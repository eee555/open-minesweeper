from datetime import timedelta


TASK_CLEANUP_CONFIGS = [
    {'task_path': 'accountlink.zhihu.tasks.task_refresh_zhihu_profile', 'expires': timedelta(days=7)},
    {'task_path': 'accountlink.msgames.tasks.task_sync_msgames', 'expires': timedelta(days=7)},
    {'task_path': 'accountlink.saolei.tasks.task_sync_saolei_catalogue', 'expires': timedelta(days=7)},
    {'task_path': 'tournament.weekly_eff.tasks.task_weekly_eff_finish', 'expires': timedelta(days=30)},
    {'task_path': 'tournament.weekly_eff.tasks.task_weekly_eff_refresh_best', 'expires': timedelta(days=30)},
    {'task_path': 'tournament.tasks.task_disqualify_participant', 'expires': timedelta(days=30)},
    {
        'task_path': 'accountlink.saolei.tasks.task_import_saolei_hourly',
        'expires': timedelta(days=7),
    },
    {
        'task_path': 'videomanager.tasks.task_video_pluck',
        'expires': timedelta(days=1),
    },
    {
        'task_path': 'accountlink.tasks.task_saolei_video_import',
        'expires': timedelta(days=7),
    },
    {
        'task_path': 'accountlink.tasks.task_saolei_video_import_bulk',
        'expires': timedelta(days=7),
    },
    {
        'task_path': 'speedranking.top.tasks.task_refresh_soft_ranks',
        'expires': timedelta(days=7),
    },
    {
        'task_path': 'tournament.gsc.tasks.task_gsc_finish',
        'expires': timedelta(days=30),
    },
    {
        'task_path': 'medal.tasks.task_refresh_player_medals',
        'expires': timedelta(days=1),
    },
    {
        'task_path': 'medal.tasks.task_backfill_player_medals',
        'expires': timedelta(days=7),
    },
    {
        'task_path': 'tournament.tasks.task_award_tournament',
        'expires': timedelta(days=30),
    },
    {
        'task_path': 'tournament.weekly.tasks.task_weekly_finish',
        'expires': timedelta(days=30),
    },
    {
        'task_path': 'tournament.weekly.tasks.task_weekly_refresh_best',
        'expires': timedelta(days=30),
    },
    {
        'task_path': 'tournament.gsc.tasks.task_gsc_refresh_best',
        'expires': timedelta(days=30),
    },
    {
        'task_path': 'tournament.minigsc.tasks.task_minigsc_finish',
        'expires': timedelta(days=30),
    },
    {
        'task_path': 'tournament.minigsc.tasks.task_minigsc_refresh_best',
        'expires': timedelta(days=30),
    },
]
