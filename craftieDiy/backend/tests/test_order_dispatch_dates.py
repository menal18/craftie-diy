import os
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import patch

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["DATABASE_SSL"] = "false"
os.environ["FLASK_ENV"] = "development"
os.environ["SECRET_KEY"] = "dispatch-test-secret-key-at-least-32-bytes"
os.environ["JWT_SECRET_KEY"] = "dispatch-test-jwt-secret-key-at-least-32-bytes"
os.environ["ADMIN_EMAIL"] = ""
os.environ["ADMIN_PASSWORD"] = ""

from flask_jwt_extended import create_access_token

from app import create_app
from extensions import db
from models.address import Address
from models.cart import Cart
from models.cart_item import CartItem
from models.category import Category
from models.order import Order
from models.product import Product
from models.user import User
from services.order_service import BUSINESS_TIMEZONE


class OrderDispatchDateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.app.config["TESTING"] = True

    def setUp(self):
        with self.app.app_context():
            db.drop_all()
            db.create_all()

            self.customer = User(
                name="Dispatch Customer",
                email="dispatch-customer@example.test",
                password_hash="test-hash",
                role="customer",
            )
            self.admin = User(
                name="Dispatch Admin",
                email="dispatch-admin@example.test",
                password_hash="test-hash",
                role="admin",
            )
            db.session.add_all([self.customer, self.admin])
            db.session.flush()

            self.address = Address(
                user_id=self.customer.id,
                full_name="Dispatch Customer",
                phone="9999999999",
                address_line1="1 Craft Lane",
                city="Jaipur",
                state="Rajasthan",
                postal_code="302001",
                country="India",
            )
            self.category = Category(name="Dispatch Test Category")
            db.session.add_all([self.address, self.category])
            db.session.flush()

            self.product = Product(
                category_id=self.category.id,
                name="Made-to-order Keepsake",
                description="Test product",
                price=Decimal("250.00"),
                stock_quantity=5,
                is_active=True,
            )
            db.session.add(self.product)
            db.session.flush()

            cart = Cart(user_id=self.customer.id)
            db.session.add(cart)
            db.session.flush()
            db.session.add(
                CartItem(
                    cart_id=cart.id,
                    product_id=self.product.id,
                    quantity=1,
                )
            )
            db.session.commit()

            self.customer_id = self.customer.id
            self.admin_id = self.admin.id
            self.address_id = self.address.id

        self.client = self.app.test_client()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def auth_headers(self, user_id):
        with self.app.app_context():
            token = create_access_token(identity=str(user_id))
        return {"Authorization": f"Bearer {token}"}

    def place_order(self):
        return self.client.post(
            "/api/orders",
            headers=self.auth_headers(self.customer_id),
            json={
                "address_id": self.address_id,
                "payment_method": "COD",
            },
        )

    def test_order_dispatch_date_is_saved_and_returned_unchanged(self):
        response = self.place_order()
        self.assertEqual(response.status_code, 201, response.get_json())
        order = response.get_json()["order"]

        created_at = datetime.fromisoformat(
            order["created_at"].replace("Z", "+00:00")
        )
        expected_dispatch_date = (
            created_at.astimezone(BUSINESS_TIMEZONE).date()
            + timedelta(days=15)
        ).isoformat()
        self.assertEqual(order["expected_dispatch_date"], expected_dispatch_date)
        self.assertEqual(order["preparation_time_days"], 15)

        refreshed = self.client.get(
            "/api/orders",
            headers=self.auth_headers(self.customer_id),
        ).get_json()["orders"][0]
        self.assertEqual(
            refreshed["expected_dispatch_date"],
            expected_dispatch_date,
        )

    def test_dispatch_date_uses_india_calendar_date_near_utc_midnight(self):
        created_at_utc = datetime(2026, 11, 15, 20, 0)
        with patch(
            "services.order_service.utc_now_naive",
            return_value=created_at_utc,
        ):
            response = self.place_order()

        self.assertEqual(response.status_code, 201, response.get_json())
        order = response.get_json()["order"]
        expected_date = (
            created_at_utc.replace(tzinfo=timezone.utc)
            .astimezone(BUSINESS_TIMEZONE)
            .date()
            + timedelta(days=15)
        )
        self.assertEqual(
            order["expected_dispatch_date"],
            expected_date.isoformat(),
        )

    def test_legacy_order_without_dates_serializes_safely(self):
        with self.app.app_context():
            legacy_order = Order(
                order_number="LEGACY-DISPATCH-1",
                user_id=self.customer_id,
                address_id=self.address_id,
                subtotal=Decimal("100.00"),
                total=Decimal("100.00"),
                payment_method="COD",
                payment_status="pending",
                order_status="pending",
                created_at=datetime(2026, 1, 1),
            )
            db.session.add(legacy_order)
            db.session.commit()
            order_id = legacy_order.id

        response = self.client.get(
            f"/api/orders/{order_id}",
            headers=self.auth_headers(self.customer_id),
        )
        self.assertEqual(response.status_code, 200)
        order = response.get_json()["order"]
        self.assertIsNone(order["expected_dispatch_date"])
        self.assertIsNone(order["actual_shipped_at"])

    def test_admin_ship_status_records_actual_date_once(self):
        created = self.place_order()
        self.assertEqual(created.status_code, 201, created.get_json())
        order = created.get_json()["order"]
        expected_dispatch_date = order["expected_dispatch_date"]

        shipped = self.client.put(
            f"/api/admin/orders/{order['id']}/status",
            headers=self.auth_headers(self.admin_id),
            json={"order_status": "shipped"},
        )
        self.assertEqual(shipped.status_code, 200, shipped.get_json())
        shipped_order = shipped.get_json()["order"]
        self.assertTrue(shipped_order["actual_shipped_at"])
        self.assertEqual(
            shipped_order["expected_dispatch_date"],
            expected_dispatch_date,
        )

        delivered = self.client.put(
            f"/api/admin/orders/{order['id']}/status",
            headers=self.auth_headers(self.admin_id),
            json={"order_status": "delivered"},
        )
        self.assertEqual(delivered.status_code, 200, delivered.get_json())
        self.assertEqual(
            delivered.get_json()["order"]["actual_shipped_at"],
            shipped_order["actual_shipped_at"],
        )


if __name__ == "__main__":
    unittest.main()
