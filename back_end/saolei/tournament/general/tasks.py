from django.tasks import task, TaskContext

from .services import finish_general, reweight_general


@task(takes_context=True)
def task_general_award(context: TaskContext, tournament_id: int):
    return finish_general(tournament_id, context.task_result.id)


@task
def task_general_reweight(tournament_id: int, weight: int):
    return reweight_general(tournament_id, weight)
