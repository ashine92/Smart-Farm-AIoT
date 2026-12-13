"""
GmailNotificationService — Gmail REST API Notification & IoT Alert Engine.
Uses official Google Gmail REST API v1 (users.messages.send)
with OAuth 2.0 (gmail.send scope), RFC 2822 MIME encoding,
deterministic alert rules evaluation, and cooldown deduplication.
"""

import asyncio
import base64
import email.utils
import logging
import mimetypes
import re
import uuid
from datetime import datetime, timezone, timedelta
from email.message import EmailMessage
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

import httpx
from sqlalchemy import select, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import AlarmSeverity, NotificationChannel, NotificationDeliveryStatus
from app.models.notification import Notification, NotificationDelivery
from app.models.notification_rule import NotificationRule
from app.services.google_oauth_service import GoogleOAuthService

logger = logging.getLogger(__name__)

GMAIL_SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"
EMAIL_REGEX = re.compile(r"^[\w\.-]+@[\w\.-]+\.\w+$")


class GmailNotificationService:
    """Manages transactional and alert email dispatch using Google Gmail REST API."""

    def __init__(self, db: Optional[AsyncSession] = None):
        self.db = db
        self.oauth_svc = GoogleOAuthService(db)

    def validate_recipient(self, recipient: str) -> bool:
        """Validate email format to prevent header injection or invalid delivery."""
        if not recipient or not isinstance(recipient, str):
            return False
        return bool(EMAIL_REGEX.match(recipient.strip()))

    def build_mime_message(
        self,
        sender_email: str,
        recipient: str,
        subject: str,
        html_body: str,
        plain_body: Optional[str] = None,
        attachments: Optional[List[Dict[str, Any]]] = None,
    ) -> str:
        """
        Build RFC 2822 compliant MIME message and return base64url encoded string.
        """
        msg = EmailMessage()
        msg["From"] = sender_email
        msg["To"] = recipient.strip()
        msg["Subject"] = subject
        msg["Date"] = email.utils.formatdate(localtime=True)
        msg["Message-ID"] = email.utils.make_msgid(domain="smartfarm-aiot.local")

        # Set content (plain text + HTML alternative)
        fallback_text = plain_body or "Vui lòng xem thông báo trong trình xem hỗ trợ HTML."
        msg.set_content(fallback_text)
        msg.add_alternative(html_body, subtype="html")

        # Attachments: [{ "bytes": b"...", "filename": "report.pdf", "content_type": "application/pdf" }]
        if attachments:
            for att in attachments:
                file_bytes = att.get("bytes")
                filename = att.get("filename", "attachment.bin")
                ctype = att.get("content_type") or mimetypes.guess_type(filename)[0] or "application/octet-stream"
                main_type, sub_type = ctype.split("/", 1)
                msg.add_attachment(file_bytes, maintype=main_type, subtype=sub_type, filename=filename)

        return base64.urlsafe_b64encode(msg.as_bytes()).decode("utf-8")

    async def send_email(
        self,
        user_id: UUID,
        recipient: str,
        subject: str,
        html_body: str,
        plain_body: Optional[str] = None,
        attachments: Optional[List[Dict[str, Any]]] = None,
        max_attempts: int = 3,
    ) -> Dict[str, Any]:
        """
        Send email via Gmail REST API users.messages.send with bounded retry.
        Returns: { "status": "sent" | "failed", "provider_message_id": "...", "error": "..." }
        """
        if not self.validate_recipient(recipient):
            raise ValueError(f"Địa chỉ email người nhận không hợp lệ: '{recipient}'")

        from app.services.email_test_guard import reserve_email, finish_email
        receipt = reserve_email(recipient, subject, html_body + (plain_body or ""))
        if receipt is not None:
            # Ambiguous write timeout must not cause a duplicate test email.
            max_attempts = 1

        # 1. Fetch valid OAuth access token for Gmail
        access_token = await self.oauth_svc.get_valid_access_token(user_id=user_id, service="gmail")
        if not access_token:
            raise ValueError(
                "Tài khoản chưa kết nối Gmail hoặc quyền gửi email (gmail.send) chưa được cấp. "
                "Vui lòng kết nối Google OAuth trên trang Cài đặt."
            )

        info = await self.oauth_svc.get_connection_info(user_id=user_id)
        sender_email = (info and info.get("google_email")) or "me"

        # 2. Build RFC 2822 base64url message
        raw_message = self.build_mime_message(
            sender_email=sender_email,
            recipient=recipient,
            subject=subject,
            html_body=html_body,
            plain_body=plain_body,
            attachments=attachments,
        )

        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "FarmAI-GmailNotifier/1.0",
        }
        payload = {"raw": raw_message}

        # 3. Dispatch with bounded exponential backoff retry
        last_error = None
        for attempt in range(1, max_attempts + 1):
            try:
                async with httpx.AsyncClient(timeout=15.0) as client:
                    resp = await client.post(GMAIL_SEND_URL, json=payload, headers=headers)
                    if resp.status_code in (200, 201):
                        finish_email(receipt, "api_accepted")
                        data = resp.json()
                        msg_id = data.get("id")
                        logger.info(
                            f"Gmail message sent successfully to {recipient} (msg_id={msg_id}, attempt={attempt})"
                        )
                        return {
                            "status": "sent",
                            "provider_message_id": msg_id,
                            "recipient": recipient,
                            "sent_at": datetime.now(timezone.utc).isoformat(),
                            "attempts": attempt,
                        }
                    elif resp.status_code == 403:
                        err_data = resp.json().get("error", {})
                        last_error = f"Google 403: {err_data.get('message', resp.text)}"
                        logger.error(f"Gmail API 403 error: {last_error}")
                        # Don't retry permission / quota 403 errors
                        break
                    else:
                        last_error = f"Google HTTP {resp.status_code}: {resp.text}"
            except Exception as ex:
                last_error = str(ex)
                logger.warning(f"Gmail send attempt {attempt} failed: {ex}")

            if attempt < max_attempts:
                await asyncio.sleep(0.3 * (2 ** (attempt - 1)))

        finish_email(receipt, "failed")
        return {
            "status": "failed",
            "error": last_error or "Unknown error",
            "recipient": recipient,
            "attempts": max_attempts,
        }

    async def evaluate_sensor_telemetry(
        self,
        farm_id: UUID,
        telemetry: Dict[str, Any],
        device_id: Optional[UUID] = None,
        operator_user_id: Optional[UUID] = None,
    ) -> List[Notification]:
        """
        Deterministic Rule Engine: Evaluates incoming telemetry against configured NotificationRules.
        Checks thresholds, duration, cooldowns, suppresses duplicates, and dispatches Gmail notifications.
        """
        if not self.db:
            return []

        # Load active rules for this farm
        stmt = select(NotificationRule).where(
            NotificationRule.farm_id == farm_id,
            NotificationRule.enabled == True,
        )
        if device_id:
            stmt = stmt.where(or_(NotificationRule.device_id == device_id, NotificationRule.device_id.is_(None)))

        rules_res = await self.db.execute(stmt)
        rules = rules_res.scalars().all()
        now = datetime.now(timezone.utc)
        dispatched_notifications = []

        for rule in rules:
            metric_val = telemetry.get(rule.metric)
            if metric_val is None:
                continue

            try:
                val = float(metric_val)
            except (ValueError, TypeError):
                continue

            # Evaluate operator
            triggered = False
            if rule.operator == "lt" and val < rule.threshold:
                triggered = True
            elif rule.operator == "lte" and val <= rule.threshold:
                triggered = True
            elif rule.operator == "gt" and val > rule.threshold:
                triggered = True
            elif rule.operator == "gte" and val >= rule.threshold:
                triggered = True
            elif rule.operator == "eq" and val == rule.threshold:
                triggered = True

            if not triggered:
                continue

            # Cooldown check (Deduplication protection)
            if rule.last_triggered_at:
                seconds_since_last = (now - rule.last_triggered_at).total_seconds()
                if seconds_since_last < rule.cooldown_seconds:
                    logger.debug(
                        f"Rule '{rule.name}' suppressed by cooldown ({int(seconds_since_last)}s < {rule.cooldown_seconds}s)"
                    )
                    continue

            # Rule triggered! Update last_triggered_at
            rule.last_triggered_at = now
            self.db.add(rule)

            # Create Notification entity
            event_id = f"rule_{rule.rule_id}_{farm_id}_{int(now.timestamp())}"
            severity_enum = AlarmSeverity.WARNING
            if rule.severity == "CRITICAL":
                severity_enum = AlarmSeverity.CRITICAL
            elif rule.severity == "INFO":
                severity_enum = AlarmSeverity.INFO

            title = f"Cảnh báo IoT: {rule.name}"
            message = (
                f"Chỉ số {rule.metric} hiện tại là {val} (ngưỡng quy định: {rule.operator} {rule.threshold}). "
                f"Vui lòng kiểm tra thiết bị và điều chỉnh hệ thống canh tác."
            )

            notification = Notification(
                event_id=event_id,
                event_type="SENSOR_THRESHOLD_ALERT",
                severity=severity_enum,
                farm_id=farm_id,
                title=title,
                message=message,
                metadata_json={
                    "rule_id": rule.rule_id,
                    "metric": rule.metric,
                    "value": val,
                    "threshold": rule.threshold,
                    "operator": rule.operator,
                    "device_id": str(device_id) if device_id else None,
                },
                created_at=now,
            )
            self.db.add(notification)
            await self.db.flush()

            # Create deliveries and attempt Gmail dispatch
            recipients = rule.recipient_emails or []
            html_content = self.render_alert_template(
                title=title,
                rule_name=rule.name,
                metric=rule.metric,
                val=val,
                threshold=rule.threshold,
                operator=rule.operator,
                severity=rule.severity,
            )

            for rec in recipients:
                deliv = NotificationDelivery(
                    notification_id=notification.id,
                    channel=NotificationChannel.EMAIL,
                    status=NotificationDeliveryStatus.PENDING,
                    recipient_email=rec,
                    attempt_count=0,
                )
                self.db.add(deliv)
                await self.db.flush()

                # Dispatch if operator has connected Gmail
                if operator_user_id:
                    try:
                        res = await self.send_email(
                            user_id=operator_user_id,
                            recipient=rec,
                            subject=f"[{rule.severity}] {title}",
                            html_body=html_content,
                        )
                        deliv.attempt_count = res.get("attempts", 1)
                        deliv.last_attempt_at = now
                        if res.get("status") == "sent":
                            deliv.status = NotificationDeliveryStatus.DELIVERED
                            deliv.delivered_at = now
                            deliv.provider_message_id = res.get("provider_message_id")
                        else:
                            deliv.status = NotificationDeliveryStatus.FAILED
                            deliv.error_detail = res.get("error")
                    except Exception as e:
                        deliv.status = NotificationDeliveryStatus.FAILED
                        deliv.error_detail = str(e)
                    self.db.add(deliv)

            dispatched_notifications.append(notification)

        await self.db.commit()
        return dispatched_notifications

    def render_alert_template(
        self,
        title: str,
        rule_name: str,
        metric: str,
        val: float,
        threshold: float,
        operator: str,
        severity: str,
    ) -> str:
        """Render responsive, clear HTML email in Vietnamese for farm operators."""
        color = "#ef4444" if severity == "CRITICAL" else ("#f59e0b" if severity == "WARNING" else "#10b981")
        now_str = datetime.now(timezone.utc).strftime("%H:%M:%S - %d/%m/%Y (UTC)")

        return f"""
        <!DOCTYPE html>
        <html>
        <head>
          <meta charset="utf-8">
          <style>
            body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background-color: #f8fafc; color: #0f172a; padding: 20px; }}
            .card {{ max-width: 580px; margin: 0 auto; background: #ffffff; border-radius: 14px; border: 1px solid #e2e8f0; overflow: hidden; }}
            .header {{ background-color: {color}; padding: 20px 24px; color: #ffffff; }}
            .header h2 {{ margin: 0; font-size: 18px; font-weight: 700; }}
            .body {{ padding: 24px; font-size: 14px; line-height: 1.6; }}
            .metric-box {{ background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 10px; padding: 14px 18px; margin: 16px 0; }}
            .btn {{ display: inline-block; background: #0f172a; color: #ffffff !important; padding: 10px 20px; border-radius: 8px; text-decoration: none; font-weight: 600; font-size: 13px; margin-top: 16px; }}
            .footer {{ text-align: center; font-size: 11px; color: #64748b; padding: 16px; }}
          </style>
        </head>
        <body>
          <div class="card">
            <div class="header">
              <h2>Smart Farm AIoT — {title}</h2>
            </div>
            <div class="body">
              <p>Hệ thống tự động phát hiện chỉ số cảm biến nông trại vi phạm quy tắc an toàn:</p>
              <div class="metric-box">
                <p><strong>Quy tắc kích hoạt:</strong> {rule_name}</p>
                <p><strong>Chỉ số đo lường:</strong> <code>{metric}</code> = <span style="font-size: 16px; font-weight: bold; color: {color};">{val}</span></p>
                <p><strong>Ngưỡng an toàn quy định:</strong> {operator} {threshold}</p>
                <p><strong>Thời điểm phát hiện:</strong> {now_str}</p>
              </div>
              <p>Khuyến nghị: Kiểm tra trạng thái van tưới, hệ thống tưới nhỏ giọt hoặc thiết bị cảm biến tương ứng.</p>
              <a href="http://localhost/app/dashboard" class="btn">Mở Bảng Điều Khiển Nông Trại</a>
            </div>
            <div class="footer">
              Email thông báo tự động từ Smart Farm AIoT qua Gmail REST API chính thức.
            </div>
          </div>
        </body>
        </html>
        """


# Module-level singleton instance
gmail_notification_service = GmailNotificationService()
