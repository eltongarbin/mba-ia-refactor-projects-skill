"""Notification service with external, fail-closed SMTP configuration."""

import os
import smtplib
from datetime import datetime


class NotificationService:
    def __init__(self, config=None):
        config = config or {}
        self.notifications = []
        self.email_host = config.get("SMTP_HOST", os.environ.get("SMTP_HOST"))
        self.email_user = config.get("SMTP_USER", os.environ.get("SMTP_USER"))
        self.email_password = config.get("SMTP_PASSWORD", os.environ.get("SMTP_PASSWORD"))
        try:
            self.email_port = int(config.get("SMTP_PORT", os.environ.get("SMTP_PORT", 587)))
            self.email_timeout = float(config.get("SMTP_TIMEOUT", os.environ.get("SMTP_TIMEOUT", 10)))
        except (TypeError, ValueError, OverflowError):
            self.email_port = 587
            self.email_timeout = 10

    def send_email(self, to, subject, body):
        if not all((self.email_host, self.email_user, self.email_password)):
            return False
        if not all(isinstance(value, str) for value in (to, subject, body)):
            return False
        if any("\r" in value or "\n" in value for value in (to, subject)):
            return False

        server = None
        try:
            server = smtplib.SMTP(self.email_host, self.email_port, timeout=self.email_timeout)
            server.starttls()
            server.login(self.email_user, self.email_password)
            message = f"From: {self.email_user}\r\nTo: {to}\r\nSubject: {subject}\r\n\r\n{body}"
            refused = server.sendmail(self.email_user, [to], message)
            return not refused
        except Exception:
            # Do not emit exception text: SMTP errors can contain addresses or credentials.
            return False
        finally:
            if server is not None:
                try:
                    server.quit()
                except Exception:
                    try:
                        server.close()
                    except Exception:
                        pass

    def notify_task_assigned(self, user, task):
        subject = f"Nova task atribuída: {task.title}"
        body = (
            f"Olá {user.name},\n\nA task '{task.title}' foi atribuída a você.\n\n"
            f"Prioridade: {task.priority}\nStatus: {task.status}"
        )
        self.send_email(user.email, subject, body)
        self.notifications.append(
            {
                "type": "task_assigned",
                "user_id": user.id,
                "task_id": task.id,
                "timestamp": datetime.utcnow(),
            }
        )

    def notify_task_overdue(self, user, task):
        subject = f"Task atrasada: {task.title}"
        body = f"Olá {user.name},\n\nA task '{task.title}' está atrasada!\n\nData limite: {task.due_date}"
        self.send_email(user.email, subject, body)

    def get_notifications(self, user_id):
        return [notification for notification in self.notifications if notification["user_id"] == user_id]
