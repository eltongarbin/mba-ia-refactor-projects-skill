"""Notification port: inject a delivery adapter; tests never contact SMTP."""
class NotificationService:
    def __init__(self, sender):
        self.sender = sender

    def notify_task_assigned(self, user, task):
        return self.sender(user.email, 'Nova task atribuída', task.title)

    def notify_task_overdue(self, user, task):
        return self.sender(user.email, 'Task atrasada', task.title)
