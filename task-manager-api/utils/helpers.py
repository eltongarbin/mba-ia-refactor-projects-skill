from datetime import datetime, timezone

# SQLite's original DateTime columns store naive UTC. Preserve that convention
# for historic rows AND comparisons, without deprecated datetime.utcnow().
def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def calculate_percentage(part, total):
    return round(part / total * 100, 2) if total else 0


VALID_STATUSES = ('pending', 'in_progress', 'done', 'cancelled')
VALID_ROLES = ('user', 'admin', 'manager')
MAX_TITLE_LENGTH = 200
MIN_TITLE_LENGTH = 3
MIN_PASSWORD_LENGTH = 12
DEFAULT_PRIORITY = 3
DEFAULT_COLOR = '#000000'
