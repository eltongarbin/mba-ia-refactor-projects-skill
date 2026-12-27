def task_view(task, relations=False):
    data = task.to_dict()
    data['overdue'] = task.is_overdue()
    if relations:
        data['user_name'] = task.user.name if task.user else None
        data['category_name'] = task.category.name if task.category else None
    return data


def user_view(user, task_count=None):
    data = user.to_dict()
    if task_count is not None: data['task_count'] = task_count
    return data
