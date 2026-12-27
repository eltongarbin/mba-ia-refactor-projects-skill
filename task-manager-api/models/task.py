from database import db
from utils.helpers import utc_now, VALID_STATUSES


class Task(db.Model):
    __tablename__ = 'tasks'
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    status = db.Column(db.String(50), default='pending')
    priority = db.Column(db.Integer, default=3)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    category_id = db.Column(db.Integer, db.ForeignKey('categories.id'))
    created_at = db.Column(db.DateTime, default=utc_now)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now)
    due_date = db.Column(db.DateTime)
    tags = db.Column(db.String(500))
    user = db.relationship('User', backref='tasks')
    category = db.relationship('Category', backref='tasks')

    def to_dict(self):
        result = {name: getattr(self, name) for name in
                  ('id', 'title', 'description', 'status', 'priority', 'user_id', 'category_id')}
        result.update(created_at=str(self.created_at), updated_at=str(self.updated_at),
                      due_date=str(self.due_date) if self.due_date else None,
                      tags=self.tags.split(',') if self.tags else [])
        return result

    def validate_status(self, status): return status in VALID_STATUSES
    def validate_priority(self, priority): return type(priority) is int and 1 <= priority <= 5
    def is_overdue(self):
        return bool(self.due_date and self.due_date < utc_now() and self.status not in ('done', 'cancelled'))
