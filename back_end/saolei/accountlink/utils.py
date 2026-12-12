from django.db import models


class Platform(models.TextChoices):
    BILIBILI = 'B', ('Bilibili')
    DISCORD = 'd', ('Discord')
    MSGAMES = 'a', ('Authoritative Minesweeper')
    MINERACER = 'm', ('Mineracer')
    QQ = 'q', ('腾讯QQ')
    SAOLEI = 'c', ('扫雷网')
    WOM = 'w', ('Minesweeper.Online')
    CLASSIC = 'x', ('95经典扫雷')
    GITHUB = 'g', ('GitHub')
    ZHIHU = 'z', ('知乎')


MINERACER_USERID_MAX_LENGTH = 64
CLASSIC_USERID_MIN = 10000000
CLASSIC_USERID_MAX = 99999999
PRIVATE_PLATFORMS = (Platform.QQ, Platform.DISCORD)
