"""
Notification Settings Service.
Manages retrieval, persistence, reset, and domain rule evaluation for notification settings.
"""

from datetime import datetime, time, timezone
import logging
from typing import Any, Dict, Optional
from uuid import UUID
from zoneinfo import ZoneInfo
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.notification_settings import (
    UserNotificationSettings,
    get_default_alarm_settings,
    get_default_alarm_assignment_settings,
    get_default_general_settings,
    get_default_usage_limit_settings,
    get_default_report_generated_settings,
    get_default_task_failure_settings,
)
from app.schemas.notification_settings import NotificationSettingsUpdate

logger = logging.getLogger(__name__)
VIETNAM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


class NotificationSettingsService:
    """Service to query, persist, and evaluate 6-group notification rules."""

    async def get_or_create_settings(
        self, db: AsyncSession, user_id: UUID
    ) -> UserNotificationSettings:
        stmt = select(UserNotificationSettings).where(UserNotificationSettings.user_id == user_id)
        result = await db.execute(stmt)
        settings = result.scalars().first()

        if not settings:
            settings = UserNotificationSettings(
                user_id=user_id,
                alarm_settings=get_default_alarm_settings(),
                alarm_assignment_settings=get_default_alarm_assignment_settings(),
                general_settings=get_default_general_settings(),
                usage_limit_settings=get_default_usage_limit_settings(),
                report_generated_settings=get_default_report_generated_settings(),
                task_failure_settings=get_default_task_failure_settings(),
            )
            db.add(settings)
            await db.commit()
            await db.refresh(settings)

        return settings

    async def update_settings(
        self, db: AsyncSession, user_id: UUID, payload: NotificationSettingsUpdate
    ) -> UserNotificationSettings:
        settings = await self.get_or_create_settings(db, user_id)

        update_dict = payload.model_dump(exclude_unset=True)
        if "alarm" in update_dict and update_dict["alarm"] is not None:
            settings.alarm_settings = update_dict["alarm"]
        if "alarm_assignment" in update_dict and update_dict["alarm_assignment"] is not None:
            settings.alarm_assignment_settings = update_dict["alarm_assignment"]
        if "general" in update_dict and update_dict["general"] is not None:
            settings.general_settings = update_dict["general"]
        if "usage_limit" in update_dict and update_dict["usage_limit"] is not None:
            settings.usage_limit_settings = update_dict["usage_limit"]
        if "report_generated" in update_dict and update_dict["report_generated"] is not None:
            settings.report_generated_settings = update_dict["report_generated"]
        if "task_failure" in update_dict and update_dict["task_failure"] is not None:
            settings.task_failure_settings = update_dict["task_failure"]

        await db.commit()
        await db.refresh(settings)
        return settings

    async def reset_settings(
        self, db: AsyncSession, user_id: UUID
    ) -> UserNotificationSettings:
        settings = await self.get_or_create_settings(db, user_id)
        settings.alarm_settings = get_default_alarm_settings()
        settings.alarm_assignment_settings = get_default_alarm_assignment_settings()
        settings.general_settings = get_default_general_settings()
        settings.usage_limit_settings = get_default_usage_limit_settings()
        settings.report_generated_settings = get_default_report_generated_settings()
        settings.task_failure_settings = get_default_task_failure_settings()

        await db.commit()
        await db.refresh(settings)
        return settings

    @staticmethod
    def is_in_quiet_hours(
        quiet_hours_enabled: bool,
        start_str: str,
        end_str: str,
        user_tz_str: str = "Asia/Ho_Chi_Minh",
    ) -> bool:
        """Determines if the current moment falls within user quiet hours."""
        if not quiet_hours_enabled:
            return False

        try:
            tz = ZoneInfo(user_tz_str)
            now_time = datetime.now(tz).time()

            sh, sm = map(int, start_str.split(":"))
            eh, em = map(int, end_str.split(":"))
            start_t = time(sh, sm)
            end_t = time(eh, em)

            if start_t <= end_t:
                return start_t <= now_time <= end_t
            else:
                # Spans midnight (e.g. 22:00 to 06:00)
                return now_time >= start_t or now_time <= end_t
        except Exception as e:
            logger.warning("Error evaluating quiet hours: %s", e)
            return False

    def should_deliver_alarm(
        self,
        settings: UserNotificationSettings,
        severity: str,
        event_type: str,
        channel: str,
    ) -> bool:
        """Checks if an alarm should be dispatched to a channel based on user settings."""
        # Check global general enabled
        gen = settings.general_settings
        if not gen.get("enabled", True):
            return False

        # Quiet hours check
        alarm_cfg = settings.alarm_settings
        qh_enabled = alarm_cfg.get("quiet_hours_enabled", False)
        if qh_enabled and self.is_in_quiet_hours(
            True,
            alarm_cfg.get("quiet_hours_start", "22:00"),
            alarm_cfg.get("quiet_hours_end", "06:00"),
            gen.get("timezone", "Asia/Ho_Chi_Minh"),
        ):
            # Critical severity bypasses quiet hours if desired, else blocked
            if severity.lower() != "critical":
                return False

        # Severity level channel check
        sev_key = severity.lower()
        if sev_key in alarm_cfg:
            chan_cfg = alarm_cfg[sev_key]
            if not chan_cfg.get(channel, False):
                return False

        # Event type check
        ev_key = event_type.lower()
        events_cfg = alarm_cfg.get("events", {})
        if ev_key in events_cfg and not events_cfg.get(ev_key, True):
            return False

        return True

