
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
    BT = GSC_Defaults.BT
    IT = GSC_Defaults.IT
    ET = GSC_Defaults.ET

    B_BV_MIN = GSC_Defaults.B_BV_MIN
    I_BV_MIN = GSC_Defaults.I_BV_MIN
    E_BV_MIN = GSC_Defaults.E_BV_MIN

    HOST_ID = 56
    TOKEN_PREFIX = 'k'
    TOKEN_LENGTH = 4


class TournamentWeights:
    GSC = 1000
    MINIGSC = 300
    WEEKLY = 50
    WEEKLY_EFF = 50
