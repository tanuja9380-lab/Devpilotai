"""Security and audit logging helpers."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import AuditLog


async def record_audit_log(
    db: AsyncSession,
    *,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    user_id: str | None = None,
    status: str = "success",
    ip_address: str | None = None,
    details: str | None = None,
) -> None:
    """Persist an audit event for sensitive or mutating operations."""
    entry = AuditLog(
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        status=status,
        ip_address=ip_address,
        details=details,
    )
    db.add(entry)
    await db.commit()
