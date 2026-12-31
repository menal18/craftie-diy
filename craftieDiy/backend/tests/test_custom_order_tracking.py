import os
import unittest

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["DATABASE_SSL"] = "false"
os.environ["FLASK_ENV"] = "development"
os.environ["SECRET_KEY"] = "custom-order-test-secret-key-at-least-32-bytes"
os.environ["JWT_SECRET_KEY"] = "custom-order-test-jwt-secret-key-at-least-32-bytes"
os.environ["ADMIN_EMAIL"] = ""
os.environ["ADMIN_PASSWORD"] = ""

from flask_jwt_extended import create_access_token

from app import create_app
from extensions import db
from models.address import Address
from models.custom_order import CustomOrder
from models.custom_order_status_history import CustomOrderStatusHistory
from models.user import User


class CustomOrderTrackingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.app.config["TESTING"] = True

    def setUp(self):
        with self.app.app_context():
            db.drop_all()
            db.create_all()

            self.customer = User(
                name="Customer",
                email="customer@example.test",
                password_hash="test-hash",
                role="customer",
            )
            self.other_customer = User(
                name="Other Customer",
                email="other@example.test",
                password_hash="test-hash",
                role="customer",
            )
            self.admin = User(
                name="Admin",
                email="admin@example.test",
                password_hash="test-hash",
                role="admin",
            )
            db.session.add_all([
                self.customer,
                self.other_customer,
                self.admin,
            ])
            db.session.flush()

            self.address = Address(
                user_id=self.customer.id,
                full_name="Customer",
                phone="9999999999",
                address_line1="1 Craft Lane",
                city="Jaipur",
                state="Rajasthan",
                postal_code="302001",
                country="India",
            )
            db.session.add(self.address)
            db.session.commit()

            self.customer_id = self.customer.id
            self.other_customer_id = self.other_customer.id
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

    def create_custom_order(self, status="pending"):
        with self.app.app_context():
            order = CustomOrder(
                user_id=self.customer_id,
                address_id=self.address_id,
                title="Personalized Keepsake",
                description="A custom handmade keepsake.",
                quantity=1,
                status=status,
            )
            db.session.add(order)
            db.session.flush()
            db.session.add(
                CustomOrderStatusHistory(
                    custom_order_id=order.id,
                    previous_status=None,
                    new_status=status,
                    updated_by_user_id=self.customer_id,
                )
            )
            db.session.commit()
            return order.id

    def submit_custom_order(self):
        return self.client.post(
            "/api/custom-orders",
            headers=self.auth_headers(self.customer_id),
            json={
                "title": "Personalized Keepsake",
                "description": "A custom handmade keepsake.",
                "quantity": 1,
                "address_id": self.address_id,
            },
        )

    def test_owner_can_track_and_admin_can_complete_workflow(self):
        submission = self.submit_custom_order()
        self.assertEqual(submission.status_code, 201)
        order_id = submission.get_json()["custom_order"]["id"]

        tracking_url = f"/api/custom-orders/{order_id}/tracking"
        customer_headers = self.auth_headers(self.customer_id)
        initial_tracking = self.client.get(
            tracking_url,
            headers=customer_headers,
        )
        self.assertEqual(initial_tracking.status_code, 200)
        self.assertEqual(
            initial_tracking.get_json()["status_history"][0]["new_status"],
            "pending",
        )

        admin_headers = self.auth_headers(self.admin_id)
        quote = self.client.put(
            f"/api/custom-orders/{order_id}/quote",
            headers=admin_headers,
            json={
                "estimated_price": 499,
                "admin_notes": "Quote prepared.",
            },
        )
        self.assertEqual(quote.status_code, 200)

        accepted = self.client.put(
            f"/api/custom-orders/{order_id}/accept",
            headers=customer_headers,
        )
        self.assertEqual(accepted.status_code, 200)

        approved_tracking = self.client.get(
            tracking_url,
            headers=customer_headers,
        ).get_json()
        self.assertEqual(approved_tracking["tracking_status"], "approved")

        for status in (
            "in_progress",
            "ready_for_shipping",
            "shipped",
            "out_for_delivery",
            "delivered",
        ):
            response = self.client.put(
                f"/api/custom-orders/{order_id}/status",
                headers=admin_headers,
                json={
                    "status": status,
                    "admin_note": f"Moved to {status}.",
                },
            )
            self.assertEqual(response.status_code, 200, response.get_json())
            self.assertEqual(
                response.get_json()["custom_order"]["status"],
                status,
            )

        tracking = self.client.get(
            tracking_url,
            headers=customer_headers,
        )
        self.assertEqual(tracking.status_code, 200)
        tracking_data = tracking.get_json()
        self.assertEqual(tracking_data["tracking_status"], "delivered")
        history = tracking_data["status_history"]
        self.assertEqual(
            [entry["new_status"] for entry in history],
            [
                "pending",
                "quoted",
                "accepted",
                "in_progress",
                "ready_for_shipping",
                "shipped",
                "out_for_delivery",
                "delivered",
            ],
        )
        self.assertTrue(all(entry["updated_at"] for entry in history))
        self.assertEqual(history[1]["updated_by_admin_id"], self.admin_id)
        self.assertEqual(history[2]["updated_by_user_id"], self.customer_id)
        self.assertEqual(history[-1]["admin_note"], "Moved to delivered.")

        status_history = self.client.get(
            f"/api/custom-orders/{order_id}/status-history",
            headers=customer_headers,
        )
        self.assertEqual(status_history.status_code, 200)
        self.assertEqual(
            len(status_history.get_json()["status_history"]),
            len(history),
        )

    def test_tracking_is_owner_scoped_and_only_admin_can_update(self):
        order_id = self.create_custom_order()
        tracking_url = f"/api/custom-orders/{order_id}/tracking"

        for endpoint in (
            tracking_url,
            f"/api/custom-orders/{order_id}/status-history",
        ):
            response = self.client.get(
                endpoint,
                headers=self.auth_headers(self.other_customer_id),
            )
            self.assertEqual(response.status_code, 404)

        forbidden = self.client.put(
            f"/api/custom-orders/{order_id}/status",
            headers=self.auth_headers(self.customer_id),
            json={"status": "approved"},
        )
        self.assertEqual(forbidden.status_code, 403)

    def test_admin_can_follow_approved_status_workflow(self):
        order_id = self.create_custom_order()
        admin_headers = self.auth_headers(self.admin_id)

        for status in (
            "approved",
            "in_progress",
            "ready_for_shipping",
            "shipped",
            "out_for_delivery",
            "delivered",
        ):
            response = self.client.put(
                f"/api/custom-orders/{order_id}/status",
                headers=admin_headers,
                json={"status": status},
            )
            self.assertEqual(response.status_code, 200, response.get_json())

        history = self.client.get(
            f"/api/custom-orders/{order_id}/status-history",
            headers=self.auth_headers(self.customer_id),
        ).get_json()["status_history"]
        self.assertEqual(
            [entry["new_status"] for entry in history],
            [
                "pending",
                "approved",
                "in_progress",
                "ready_for_shipping",
                "shipped",
                "out_for_delivery",
                "delivered",
            ],
        )
        self.assertTrue(
            all(entry["updated_by_admin_id"] == self.admin_id
                for entry in history[1:])
        )

    def test_invalid_quote_does_not_apply_status_transition(self):
        order_id = self.create_custom_order()
        admin_headers = self.auth_headers(self.admin_id)
        quote_response = self.client.put(
            f"/api/custom-orders/{order_id}/quote",
            headers=admin_headers,
            json={"estimated_price": "not-a-price"},
        )
        self.assertEqual(quote_response.status_code, 400)

        response = self.client.put(
            f"/api/custom-orders/{order_id}/admin",
            headers=admin_headers,
            json={
                "status": "approved",
                "estimated_price": "not-a-price",
            },
        )
        self.assertEqual(response.status_code, 400)

        tracking = self.client.get(
            f"/api/custom-orders/{order_id}/tracking",
            headers=self.auth_headers(self.customer_id),
        ).get_json()
        self.assertEqual(tracking["tracking_status"], "pending")
        self.assertEqual(
            [entry["new_status"] for entry in tracking["status_history"]],
            ["pending"],
        )

    def test_invalid_transitions_and_terminal_statuses(self):
        order_id = self.create_custom_order()
        admin_headers = self.auth_headers(self.admin_id)
        status_url = f"/api/custom-orders/{order_id}/status"

        for invalid_status in ("processing", "unknown", "shipped"):
            response = self.client.put(
                status_url,
                headers=admin_headers,
                json={"status": invalid_status},
            )
            self.assertEqual(response.status_code, 400)

        rejected = self.client.put(
            status_url,
            headers=admin_headers,
            json={"status": "rejected"},
        )
        self.assertEqual(rejected.status_code, 200)
        rejected_tracking = self.client.get(
            f"/api/custom-orders/{order_id}/tracking",
            headers=self.auth_headers(self.customer_id),
        )
        self.assertEqual(
            rejected_tracking.get_json()["tracking_status"],
            "rejected",
        )

        after_terminal = self.client.put(
            status_url,
            headers=admin_headers,
            json={"status": "approved"},
        )
        self.assertEqual(after_terminal.status_code, 400)

        cancelled_order_id = self.create_custom_order()
        cancelled = self.client.put(
            f"/api/custom-orders/{cancelled_order_id}/status",
            headers=admin_headers,
            json={"status": "cancelled"},
        )
        self.assertEqual(cancelled.status_code, 200)
        cancelled_tracking = self.client.get(
            f"/api/custom-orders/{cancelled_order_id}/tracking",
            headers=self.auth_headers(self.customer_id),
        )
        self.assertEqual(
            cancelled_tracking.get_json()["tracking_status"],
            "cancelled",
        )


if __name__ == "__main__":
    unittest.main()
