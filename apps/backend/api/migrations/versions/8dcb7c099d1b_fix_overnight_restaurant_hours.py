"""fix overnight restaurant hours

Revision ID: 8dcb7c099d1b
Revises: 0b180113173e
Create Date: 2026-11-30 22:55:18.246682

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '8dcb7c099d1b'
down_revision: Union[str, Sequence[str], None] = '0b180113173e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# (source_id, days_of_week, open_time, old_close_time, old_next_day, new_close_time, new_next_day)
# All 25 intervals flagged under [WARNING] suspicious_overnight in data/clean/report.txt.
HOUR_FIXES: tuple[tuple[str, tuple[int, ...], str, str, bool, str, bool], ...] = (
    # Ichiban (Sun 11:30-09:00 -> 11:30-21:00)
    ("5644728535545", (0,), "11:30:00", "09:00:00", True, "21:00:00", False),
    # Padadak Korean Chicken (Sun-Thu 11:00-09:00 -> 21:00; Fri 11:00-10:00 -> 22:00)
    ("23891334425568", (0, 1, 2, 3, 4), "11:00:00", "09:00:00", True, "21:00:00", False),
    ("23891334425568", (5,), "11:00:00", "10:00:00", True, "22:00:00", False),
    # The Cordova (Mon-Thu 17:00-12:00 -> 17:00-00:00 midnight, still closes_next_day=True)
    ("29517152346760", (1, 2, 3, 4), "17:00:00", "12:00:00", True, "00:00:00", True),
    # Pushkin Russian Restaurant & Bar (Mon-Thu 17:00-10:00 -> 17:00-22:00)
    ("27283619000084", (1, 2, 3, 4), "17:00:00", "10:00:00", True, "22:00:00", False),
    # Ketch Grill & Taps (Sun 10:00-09:00, Mon-Thu 11:00-09:00, Fri-Sat 11:00-09:30)
    ("7433014734570", (0,), "10:00:00", "09:00:00", True, "21:00:00", False),
    ("7433014734570", (1, 2, 3, 4), "11:00:00", "09:00:00", True, "21:00:00", False),
    ("7433014734570", (5, 6), "11:00:00", "09:30:00", True, "21:30:00", False),
    # Basilico La Pizzeria (Sun, Sat 12:00-10:00 -> 12:00-22:00)
    ("2275190290987", (0, 6), "12:00:00", "10:00:00", True, "22:00:00", False),
    # Tribute Pizza (Wed 17:00-10:00 -> 17:00-22:00)
    ("99830887484", (3,), "17:00:00", "10:00:00", True, "22:00:00", False),
)

_UPDATE_SQL = sa.text(
    """
    UPDATE restaurant_hours AS h
    SET close_time = :new_close,
        closes_next_day = :new_next_day
    FROM restaurants AS r
    WHERE h.restaurant_id = r.id
      AND r.source_id = :source_id
      AND h.day_of_week = :dow
      AND h.open_time = :open_time
      AND h.close_time = :old_close
      AND h.closes_next_day = :old_next_day
    """
)


def upgrade() -> None:
    """Fix the 25 AM/PM overnight hour typos in place without touching swipes."""
    bind = op.get_bind()
    for source_id, days, open_time, old_close, old_next, new_close, new_next in HOUR_FIXES:
        for dow in days:
            bind.execute(
                _UPDATE_SQL,
                {
                    "source_id": source_id,
                    "dow": dow,
                    "open_time": open_time,
                    "old_close": old_close,
                    "old_next_day": old_next,
                    "new_close": new_close,
                    "new_next_day": new_next,
                },
            )


def downgrade() -> None:
    """Restore the original pre-fix overnight hour values."""
    bind = op.get_bind()
    for source_id, days, open_time, old_close, old_next, new_close, new_next in HOUR_FIXES:
        for dow in days:
            bind.execute(
                _UPDATE_SQL,
                {
                    "source_id": source_id,
                    "dow": dow,
                    "open_time": open_time,
                    "old_close": new_close,
                    "old_next_day": new_next,
                    "new_close": old_close,
                    "new_next_day": old_next,
                },
            )

