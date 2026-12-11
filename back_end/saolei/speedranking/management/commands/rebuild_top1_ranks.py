from django.core.management.base import BaseCommand, CommandError

from speedranking.top.services import rebuild_top1_ranks


class Command(BaseCommand):
    help = '从已有 top hash 重建 24 个 top1 小榜，不查询录像数据库'

    def add_arguments(self, parser):
        parser.add_argument('--batch-size', type=int, default=100)

    def handle(self, *args, **options):
        if options['batch_size'] <= 0:
            raise CommandError('--batch-size must be positive')
        count = rebuild_top1_ranks(options['batch_size'])
        self.stdout.write(self.style.SUCCESS(f'top1: {count} players; 24 rankings published'))
