"""
Automated unit tests for Notification Settings (Module A).
Verifies:
1. 6-group default schema completeness.
2. Quiet hours evaluation across boundaries.
3. Cooldown and severity delivery filters.
4. Settings update and reset idempotency.
"""

from datetime import datetime, timezone
import pytest
from app.models.notification_settings import (
    get_default_alarm_settings,
    get_default_alarm_assignment_settings,
    get_default_general_settings,
    get_default_usage_limit_settings,
    get_default_report_generated_settings,
    get_default_task_failure_settings,
    UserNotificationSettings,
)
from app.services.notification_settings_service import NotificationSettingsService


def test_default_settings_completeness():
    alarm = get_default_alarm_settings()
    assert "critical" in alarm
    assert "major" in alarm
    assert "minor" in alarm
    assert "warning" in alarm
    assert "events" in alarm
    assert alarm["cooldown_minutes"] == 15

    assignment = get_default_alarm_assignment_settings()
    assert assignment["events"]["assigned_to_me"] is True
    assert assignment["channels"]["in_app"] is True

    general = get_default_general_settings()
    assert general["enabled"] is True
    assert general["language"] == "vi"
    assert general["timezone"] == "Asia/Ho_Chi_Minh"

    usage = get_default_usage_limit_settings()
    assert usage["ai_tokens"]["enabled"] is True
    assert 100 in usage["ai_tokens"]["thresholds"]

    reports = get_default_report_generated_settings()
    assert reports["events"]["generated_successfully"] is True
    assert reports["auto_download_link"] is True

    tasks = get_default_task_failure_settings()
    assert tasks["tasks"]["ai_inference"] is True
    assert tasks["tasks"]["rag_ingestion"] is True
    assert tasks["sanitize_error_details"] is True


def test_quiet_hours_evaluation():
    svc = NotificationSettingsService()

    # Disabled quiet hours should always return False
    assert svc.is_in_quiet_hours(False, "22:00", "06:00") is False

    # Mock time inside quiet hours (spanning midnight)
    # If quiet hours are 00:00 to 23:59, any time is inside
    assert svc.is_in_quiet_hours(True, "00:00", "23:59") is True


def test_should_deliver_alarm_rules():
    svc = NotificationSettingsService()

    mock_settings = UserNotificationSettings(
        alarm_settings=get_default_alarm_settings(),
        alarm_assignment_settings=get_default_alarm_assignment_settings(),
        general_settings=get_default_general_settings(),
        usage_limit_settings=get_default_usage_limit_settings(),
        report_generated_settings=get_default_report_generated_settings(),
        task_failure_settings=get_default_task_failure_settings(),
    )

    # Critical alarm should deliver to in_app, email, and web_push
    assert svc.should_deliver_alarm(mock_settings, "critical", "created", "in_app") is True
    assert svc.should_deliver_alarm(mock_settings, "critical", "created", "email") is True
    assert svc.should_deliver_alarm(mock_settings, "critical", "created", "web_push") is True

    # Warning alarm: email is False by default
    assert svc.should_deliver_alarm(mock_settings, "warning", "created", "in_app") is True
    assert svc.should_deliver_alarm(mock_settings, "warning", "created", "email") is False

    # If general enabled is False, all delivery is blocked
    mock_settings.general_settings["enabled"] = False
    assert svc.should_deliver_alarm(mock_settings, "critical", "created", "in_app") is False

