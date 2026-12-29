
# 与 uwsgi.ini 普通上传请求的 harakiri:10 保持一致；管理请求另留提交预算。
TOURNAMENT_ADMISSION_WAIT = 10
TOURNAMENT_MANAGEMENT_TIMEOUT = 20


class GSC_Defaults:
    BT = 10000
    IT = 60000
    ET = 240000

    B_BV_MIN = 10
    I_BV_MIN = 30
    E_BV_MIN = 100

    HOST_ID = 48  # 郭锦洋
    TOKEN_LENGTH = 5


class MiniGSC_Defaults:
    BT = 10000
    IT = 60000
    ET = 240000

    B_BV_MIN = 10
    I_BV_MIN = 30
    E_BV_MIN = 100

    HOST_ID = 56
    TOKEN_PREFIX = 'k'
    TOKEN_LENGTH = 4


class TournamentWeights:
    GSC = 1000
    MINIGSC = 300
    WEEKLY = 50
    WEEKLY_EFF = 50
