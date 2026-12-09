from django.dispatch import Signal


# 排名积分写入和取消资格入口发送，由接收者在事务提交后安排后续工作。
tournament_results_changed = Signal()
