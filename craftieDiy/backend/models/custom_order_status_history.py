from datetime import datetime, timezone

from extensions import db


class CustomOrderStatusHistory(db.Model):
    __tablename__ = "custom_order_status_history"
    __table_args__ = (
        db.Index(
            "ix_custom_order_status_history_order_created",
            "custom_order_id",
            "created_at",
        ),
    )

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)

    custom_order_id = db.Column(
        db.Integer,
        db.ForeignKey("custom_orders.id", ondelete="CASCADE"),
        nullable=False,
    )
    previous_status = db.Column(db.String(30), nullable=True)
    new_status = db.Column(db.String(30), nullable=False)
    updated_by_admin_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    updated_by_user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    admin_note = db.Column(db.Text, nullable=True)
    created_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        server_default=db.func.current_timestamp(),
        nullable=False,
    )

    custom_order = db.relationship(
        "CustomOrder",
        back_populates="status_history",
    )
