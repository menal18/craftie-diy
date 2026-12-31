from extensions import db
from models.address import Address
from models.custom_order import CustomOrder
from models.custom_order_status_history import CustomOrderStatusHistory
from models.product import Product
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation


CUSTOM_ORDER_STATUS_TRANSITIONS = {
    "pending": {"approved", "rejected", "cancelled"},
    "quoted": {"approved", "rejected", "cancelled"},
    "accepted": {"in_progress", "rejected", "cancelled"},
    "approved": {"in_progress", "rejected", "cancelled"},
    "processing": {"ready_for_shipping", "cancelled"},
    "in_progress": {"ready_for_shipping", "cancelled"},
    "ready_for_shipping": {"shipped", "cancelled"},
    "shipped": {"out_for_delivery"},
    "out_for_delivery": {"delivered"},
    "delivered": set(),
    "completed": set(),
    "rejected": set(),
    "cancelled": set(),
}

ADMIN_UPDATABLE_CUSTOM_ORDER_STATUSES = {
    "approved",
    "in_progress",
    "ready_for_shipping",
    "shipped",
    "out_for_delivery",
    "delivered",
    "rejected",
    "cancelled",
}


def _utc_now_naive():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _record_custom_order_status(
    custom_order,
    previous_status,
    new_status,
    updated_by_admin_id=None,
    updated_by_user_id=None,
    admin_note=None,
):
    db.session.add(
        CustomOrderStatusHistory(
            custom_order_id=custom_order.id,
            previous_status=previous_status,
            new_status=new_status,
            updated_by_admin_id=updated_by_admin_id,
            updated_by_user_id=updated_by_user_id,
            admin_note=admin_note,
        )
    )


def _set_custom_order_status(
    custom_order,
    new_status,
    updated_by_admin_id=None,
    updated_by_user_id=None,
    admin_note=None,
):
    previous_status = custom_order.status
    if previous_status == new_status:
        return False

    custom_order.status = new_status
    custom_order.updated_at = _utc_now_naive()
    _record_custom_order_status(
        custom_order,
        previous_status,
        new_status,
        updated_by_admin_id=updated_by_admin_id,
        updated_by_user_id=updated_by_user_id,
        admin_note=admin_note,
    )
    return True


def _validate_admin_status_transition(current_status, requested_status):
    if not isinstance(requested_status, str):
        return None, "Invalid custom order status"

    normalized_status = requested_status.strip().lower()
    if normalized_status not in ADMIN_UPDATABLE_CUSTOM_ORDER_STATUSES:
        return None, "Invalid custom order status"

    allowed_transitions = CUSTOM_ORDER_STATUS_TRANSITIONS.get(
        str(current_status or "").strip().lower(),
        set(),
    )
    if normalized_status not in allowed_transitions:
        return None, (
            f"Cannot change custom order status from "
            f"{current_status} to {normalized_status}"
        )

    return normalized_status, None


# =========================================================
# CUSTOMER FUNCTIONS
# =========================================================

def create_custom_order(
    user_id,
    title,
    description,
    customization_details=None,
    reference_image_url=None,
    quantity=1,
    product_id=None,
    address_id=None
):
    """
    Create a new custom order request.
    """

    # -----------------------------------------------------
    # Validate title
    # -----------------------------------------------------

    if not title:
        return None, "Custom order title is required"

    title = title.strip()

    if not title:
        return None, "Custom order title is required"

    # -----------------------------------------------------
    # Validate description
    # -----------------------------------------------------

    if not description:
        return None, "Description is required"

    description = description.strip()

    if not description:
        return None, "Description is required"

    # -----------------------------------------------------
    # Validate quantity
    # -----------------------------------------------------

    try:
        quantity = int(quantity)
    except (ValueError, TypeError):
        return None, "Invalid quantity"

    if quantity <= 0:
        return None, "Quantity must be greater than 0"

    if isinstance(address_id, bool):
        return None, "A valid delivery address is required"

    try:
        address_id = int(address_id)
    except (ValueError, TypeError):
        return None, "A valid delivery address is required"

    if address_id <= 0:
        return None, "A valid delivery address is required"

    address = Address.query.filter_by(
        id=address_id,
        user_id=user_id
    ).first()

    if not address:
        return None, "A valid delivery address is required"

    # -----------------------------------------------------
    # Validate product if provided
    # -----------------------------------------------------

    if product_id is not None:

        product = db.session.get(
            Product,
            product_id
        )

        if not product:
            return None, "Product not found"

        if not product.is_active:
            return None, "Product is not available"

    # -----------------------------------------------------
    # Create custom order
    # -----------------------------------------------------

    custom_order = CustomOrder(
        user_id=user_id,
        address_id=address.id,
        product_id=product_id,
        title=title,
        description=description,
        customization_details=customization_details,
        reference_image_url=reference_image_url,
        quantity=quantity,
        status="pending"
    )

    db.session.add(custom_order)

    try:
        db.session.flush()
        _record_custom_order_status(
            custom_order,
            previous_status=None,
            new_status="pending",
            updated_by_user_id=user_id,
        )
        db.session.commit()

    except Exception as e:
        db.session.rollback()
        return None, str(e)

    return custom_order, None


# =========================================================
# GET USER CUSTOM ORDERS
# =========================================================

def get_user_custom_orders(user_id):
    """
    Get all custom orders created by the logged-in user.
    """

    return CustomOrder.query.filter_by(
        user_id=user_id
    ).order_by(
        CustomOrder.created_at.desc()
    ).all()


# =========================================================
# GET USER CUSTOM ORDER BY ID
# =========================================================

def get_user_custom_order(
    user_id,
    custom_order_id
):
    """
    Get a specific custom order belonging to the user.
    """

    return CustomOrder.query.filter_by(
        id=custom_order_id,
        user_id=user_id
    ).first()


# =========================================================
# GET CUSTOM ORDER BY ID
# =========================================================

def get_custom_order_by_id(custom_order_id):
    """
    Get custom order by ID.
    """

    return db.session.get(
        CustomOrder,
        custom_order_id
    )


# =========================================================
# UPDATE CUSTOMER CUSTOM ORDER
# =========================================================

def update_custom_order(
    user_id,
    custom_order_id,
    title=None,
    description=None,
    customization_details=None,
    reference_image_url=None,
    quantity=None
):
    """
    Customer can update their custom order.

    Updates are allowed only while the request is pending.
    """

    custom_order = get_user_custom_order(
        user_id,
        custom_order_id
    )

    if not custom_order:
        return None, "Custom order not found"

    # -----------------------------------------------------
    # Check status
    # -----------------------------------------------------

    if custom_order.status not in [
        "pending"
    ]:
        return None, (
            "This custom order can no longer be edited"
        )

    # -----------------------------------------------------
    # Title
    # -----------------------------------------------------

    if title is not None:

        title = title.strip()

        if not title:
            return None, (
                "Custom order title cannot be empty"
            )

        custom_order.title = title

    # -----------------------------------------------------
    # Description
    # -----------------------------------------------------

    if description is not None:

        description = description.strip()

        if not description:
            return None, (
                "Description cannot be empty"
            )

        custom_order.description = description

    # -----------------------------------------------------
    # Customization details
    # -----------------------------------------------------

    if customization_details is not None:
        custom_order.customization_details = (
            customization_details
        )

    # -----------------------------------------------------
    # Reference image
    # -----------------------------------------------------

    if reference_image_url is not None:
        custom_order.reference_image_url = (
            reference_image_url
        )

    # -----------------------------------------------------
    # Quantity
    # -----------------------------------------------------

    if quantity is not None:

        try:
            quantity = int(quantity)
        except (ValueError, TypeError):
            return None, "Invalid quantity"

        if quantity <= 0:
            return None, (
                "Quantity must be greater than 0"
            )

        custom_order.quantity = quantity

    custom_order.updated_at = datetime.utcnow()

    try:
        db.session.commit()

    except Exception as e:
        db.session.rollback()
        return None, str(e)

    return custom_order, None


# =========================================================
# CANCEL CUSTOMER CUSTOM ORDER
# =========================================================

def cancel_custom_order(
    user_id,
    custom_order_id
):
    """
    Customer cancels their custom order.

    Cancellation is allowed while the order is pending
    or quoted.
    """

    custom_order = get_user_custom_order(
        user_id,
        custom_order_id
    )

    if not custom_order:
        return None, "Custom order not found"

    if custom_order.status not in [
        "pending",
        "quoted"
    ]:
        return None, (
            "This custom order cannot be cancelled"
        )

    _set_custom_order_status(
        custom_order,
        "cancelled",
        updated_by_user_id=user_id,
    )

    try:
        db.session.commit()

    except Exception as e:
        db.session.rollback()
        return None, str(e)

    return custom_order, None


# =========================================================
# ACCEPT QUOTATION
# =========================================================

def accept_custom_order(
    user_id,
    custom_order_id
):
    """
    Customer accepts an admin quotation.

    Only quoted custom orders can be accepted.
    """

    custom_order = get_user_custom_order(
        user_id,
        custom_order_id
    )

    if not custom_order:
        return None, "Custom order not found"

    if custom_order.status != "quoted":
        return None, (
            "Only quoted custom orders can be accepted"
        )

    _set_custom_order_status(
        custom_order,
        "accepted",
        updated_by_user_id=user_id,
    )

    try:
        db.session.commit()

    except Exception as e:
        db.session.rollback()
        return None, str(e)

    return custom_order, None

    
# =========================================================
# CUSTOMER REJECT QUOTATION
# =========================================================

def reject_custom_order(user_id, custom_order_id):
    """
    Customer rejects an admin quotation.
    Only quoted custom orders can be rejected.
    """

    custom_order = get_user_custom_order(
        user_id,
        custom_order_id
    )

    if not custom_order:
        return None, "Custom order not found"

    if custom_order.status != "quoted":
        return None, "Only quoted custom orders can be rejected"

    _set_custom_order_status(
        custom_order,
        "rejected",
        updated_by_user_id=user_id,
    )

    try:
        db.session.commit()

    except Exception as e:
        db.session.rollback()
        return None, str(e)

    return custom_order, None



# =========================================================
# ADMIN FUNCTIONS
# =========================================================

def get_all_custom_orders():
    """
    Get all custom order requests.

    Intended for admin/staff use.
    """

    return CustomOrder.query.order_by(
        CustomOrder.created_at.desc()
    ).all()


# =========================================================
# ADMIN GET SINGLE CUSTOM ORDER
# =========================================================

def admin_get_custom_order(custom_order_id):
    """
    Get any custom order by ID.

    Intended for admin/staff use.
    """

    custom_order = db.session.get(
        CustomOrder,
        custom_order_id
    )

    if not custom_order:
        return None, "Custom order not found"

    return custom_order, None


# =========================================================
# ADMIN UPDATE CUSTOM ORDER
# =========================================================

def admin_update_custom_order(
    custom_order_id,
    status=None,
    estimated_price=None,
    admin_notes=None,
    admin_id=None,
):
    """
    Admin updates custom order quotation/status.
    """

    custom_order = db.session.get(
        CustomOrder,
        custom_order_id
    )

    if not custom_order:
        return None, "Custom order not found"

    # -----------------------------------------------------
    # Status
    # -----------------------------------------------------

    new_status = None
    if status is not None:
        new_status, error = _validate_admin_status_transition(
            custom_order.status,
            status,
        )
        if error:
            return None, error

    # -----------------------------------------------------
    # Estimated price
    # -----------------------------------------------------

    new_estimated_price = None
    if estimated_price is not None:
        try:
            new_estimated_price = Decimal(
                str(estimated_price)
            )
        except (InvalidOperation, ValueError, TypeError):
            return None, (
                "Invalid estimated price"
            )

        if not new_estimated_price.is_finite():
            return None, "Invalid estimated price"

        if new_estimated_price < 0:
            return None, (
                "Estimated price cannot be negative"
            )

    if new_status is not None:
        _set_custom_order_status(
            custom_order,
            new_status,
            updated_by_admin_id=admin_id,
            admin_note=admin_notes,
        )

    if new_estimated_price is not None:
        custom_order.estimated_price = new_estimated_price

    # -----------------------------------------------------
    # Admin notes
    # -----------------------------------------------------

    if admin_notes is not None:
        custom_order.admin_notes = admin_notes

    if new_status is None:
        custom_order.updated_at = datetime.utcnow()

    try:
        db.session.commit()

    except Exception as e:
        db.session.rollback()
        return None, str(e)

    return custom_order, None


# =========================================================
# ADMIN REJECT CUSTOM ORDER
# =========================================================

def admin_reject_custom_order(
    custom_order_id,
    admin_notes=None,
    admin_id=None,
):
    """
    Admin rejects a custom order.
    """

    custom_order = db.session.get(
        CustomOrder,
        custom_order_id
    )

    if not custom_order:
        return None, "Custom order not found"

    _, transition_error = _validate_admin_status_transition(
        custom_order.status,
        "rejected",
    )
    if transition_error:
        return None, transition_error

    _set_custom_order_status(
        custom_order,
        "rejected",
        updated_by_admin_id=admin_id,
        admin_note=admin_notes,
    )

    if admin_notes is not None:
        custom_order.admin_notes = admin_notes

    try:
        db.session.commit()

    except Exception as e:
        db.session.rollback()
        return None, str(e)

    return custom_order, None


# =========================================================
# ADMIN CANCEL CUSTOM ORDER
# =========================================================

def admin_cancel_custom_order(
    custom_order_id,
    admin_notes=None,
    admin_id=None,
):
    """
    Admin cancels a custom order.
    """

    custom_order = db.session.get(
        CustomOrder,
        custom_order_id
    )

    if not custom_order:
        return None, "Custom order not found"

    _, transition_error = _validate_admin_status_transition(
        custom_order.status,
        "cancelled",
    )
    if transition_error:
        return None, transition_error

    _set_custom_order_status(
        custom_order,
        "cancelled",
        updated_by_admin_id=admin_id,
        admin_note=admin_notes,
    )

    if admin_notes is not None:
        custom_order.admin_notes = admin_notes

    try:
        db.session.commit()

    except Exception as e:
        db.session.rollback()
        return None, str(e)

    return custom_order, None


# =========================================================
# ADMIN SET QUOTATION
# =========================================================

def set_custom_order_quote(
    custom_order_id,
    estimated_price,
    admin_notes=None,
    admin_id=None,
):
    """
    Admin gives a price quotation to the customer.
    """

    custom_order = db.session.get(
        CustomOrder,
        custom_order_id
    )

    if not custom_order:
        return None, "Custom order not found"

    # -----------------------------------------------------
    # Validate price
    # -----------------------------------------------------

    try:
        estimated_price = Decimal(
            str(estimated_price)
        )
    except (InvalidOperation, ValueError, TypeError):
        return None, (
            "Invalid estimated price"
        )

    if not estimated_price.is_finite():
        return None, "Invalid estimated price"

    if estimated_price < 0:
        return None, (
            "Estimated price cannot be negative"
        )

    # -----------------------------------------------------
    # Check current status
    # -----------------------------------------------------

    if custom_order.status not in {"pending", "quoted"}:
        return None, (
            "Quotation cannot be created for this order"
        )

    custom_order.estimated_price = (
        estimated_price
    )

    status_changed = _set_custom_order_status(
        custom_order,
        "quoted",
        updated_by_admin_id=admin_id,
        admin_note=admin_notes,
    )

    if admin_notes is not None:
        custom_order.admin_notes = admin_notes

    if not status_changed:
        custom_order.updated_at = datetime.utcnow()

    try:
        db.session.commit()

    except Exception as e:
        db.session.rollback()
        return None, str(e)

    return custom_order, None


# =========================================================
# UPDATE CUSTOM ORDER STATUS
# =========================================================

def update_custom_order_status(
    custom_order_id,
    status,
    admin_id=None,
    admin_note=None,
):
    """
    Update custom order status.

    Intended for admin/staff use.
    """

    custom_order = db.session.get(
        CustomOrder,
        custom_order_id
    )

    if not custom_order:
        return None, "Custom order not found"

    status, error = _validate_admin_status_transition(
        custom_order.status,
        status,
    )
    if error:
        return None, error

    if admin_note is not None and not isinstance(admin_note, str):
        return None, "Admin note must be text"
    if admin_note and len(admin_note) > 2000:
        return None, "Admin note must be 2000 characters or fewer"

    _set_custom_order_status(
        custom_order,
        status,
        updated_by_admin_id=admin_id,
        admin_note=admin_note,
    )

    try:
        db.session.commit()

    except Exception as e:
        db.session.rollback()
        return None, str(e)

    return custom_order, None


def get_custom_order_status_history(custom_order_id):
    return (
        CustomOrderStatusHistory.query
        .filter_by(custom_order_id=custom_order_id)
        .order_by(
            CustomOrderStatusHistory.created_at.asc(),
            CustomOrderStatusHistory.id.asc(),
        )
        .all()
    )


# =========================================================
# GET CUSTOM ORDERS BY STATUS
# =========================================================

def get_custom_orders_by_status(status):
    """
    Get custom orders filtered by status.
    """

    status = str(
        status
    ).lower().strip()

    return CustomOrder.query.filter_by(
        status=status
    ).order_by(
        CustomOrder.created_at.desc()
    ).all()


# =========================================================
# GET CUSTOM ORDER COUNT
# =========================================================

def get_custom_order_count(status=None):
    """
    Get total custom order count.

    If status is provided, return count for that status.
    """

    query = CustomOrder.query

    if status:
        query = query.filter_by(
            status=str(status).lower().strip()
        )

    return query.count()