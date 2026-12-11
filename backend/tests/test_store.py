import hashlib
import hmac
import io
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

from fastapi.testclient import TestClient
from PIL import Image

with tempfile.TemporaryDirectory() as directory:
    with patch.dict(os.environ, {
        "APP_ENV": "development",
        "DATABASE_URL": "sqlite:///" + os.path.join(directory, "test.sqlite3"),
        "FRONTEND_URL": "http://localhost:5173",
        "RAZORPAY_KEY_ID": "rzp_test_fixture",
        "RAZORPAY_KEY_SECRET": "test-secret",
        "RAZORPAY_WEBHOOK_SECRET": "test-webhook-secret",
        "CLOUDINARY_CLOUD_NAME": "test",
        "CLOUDINARY_API_KEY": "test",
        "CLOUDINARY_API_SECRET": "test",
        "DELIVERY_CHARGE": "0",
    }):
        from app.database import Base, Session, engine, now
        from app.main import app
        from app.models import Order, Product, ProductSize, User

import bcrypt
from sqlalchemy import select

ORIGIN = {"Origin": "http://localhost:5173"}


def sign(secret, value):
    return hmac.new(secret.encode(), value, hashlib.sha256).hexdigest()


class StoreTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        # Use a fresh test-only engine so production environment settings cannot select the database.
        from sqlalchemy import create_engine
        from app import database

        cls.engine = create_engine("sqlite:///" + os.path.join(cls.temp.name, "test.sqlite3"))
        database.Session.configure(bind=cls.engine)
        cls.addClassCleanup(database.Session.configure, bind=engine)
        cls.addClassCleanup(cls.temp.cleanup)
        cls.addClassCleanup(cls.engine.dispose)

    def setUp(self):
        Base.metadata.drop_all(self.engine)
        Base.metadata.create_all(self.engine)
        with Session() as db:
            db.add_all([
                User(name="Admin", email="admin@example.com", phone="", role="ADMIN",
                     password_hash=bcrypt.hashpw(b"FixturePass123", bcrypt.gensalt(rounds=4)).decode()),
                Product(name="Garnet Anarkali", description="Festive dress", category="Festive Wear",
                        selling_price=100, image_url="/catalog/wine.webp", sizes=[ProductSize(size="M", stock=2)]),
            ])
            db.commit()
        self.customer = TestClient(app)
        self.admin = TestClient(app)
        self.addCleanup(self.customer.close)
        self.addCleanup(self.admin.close)

    def register(self, client=None, email="buyer@example.com"):
        client = client or self.customer
        return client.post("/api/auth/register", headers=ORIGIN, json={
            "name": "Test Buyer", "email": email, "phone": "9876543210",
            "password": "TestBuyer123", "confirm_password": "TestBuyer123", "role": "ADMIN",
        })

    def admin_headers(self):
        response = self.admin.post("/api/auth/login", headers=ORIGIN, json={
            "email": "admin@example.com", "password": "FixturePass123", "admin_only": True,
        })
        self.assertEqual(response.status_code, 200, response.text)
        return {"X-CSRF-Token": response.json()["csrf"]}

    def checkout(self, item=None):
        return {"checkout_key": str(uuid4()), "customer_name": "Test Buyer", "phone": "9876543210",
                "house_number": "12", "street_address": "Market Road", "city": "Bengaluru",
                "district": "Bengaluru Urban", "state": "Karnataka", "pincode": "560001", "item": item}

    def test_browser_cache_applies_only_to_successful_public_catalog_reads(self):
        self.register()
        for path in ("/api/products", "/api/products/1", "/api/products?category=Festive+Wear"):
            response = self.customer.get(path)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers["cache-control"], "private, max-age=30")
            self.assertEqual(response.headers["cdn-cache-control"], "public, max-age=30")
            self.assertNotIn("set-cookie", response.headers)
        search = self.customer.get("/api/products?q=garnet")
        self.assertEqual(search.headers["cache-control"], "private, max-age=30")
        self.assertNotIn("cdn-cache-control", search.headers)
        for path in ("/api/products?fresh=1", "/api/products/1?fresh=1"):
            fresh = self.customer.get(path)
            self.assertEqual(fresh.headers["cache-control"], "no-store")
            self.assertNotIn("cdn-cache-control", fresh.headers)
        categories = self.customer.get("/api/products/categories")
        self.assertEqual(categories.headers["cache-control"], "private, max-age=3600")
        for path in ("/api/products/999", "/api/products?category=invalid", "/api/cart",
                     "/api/auth/me", "/api/orders/my-orders", "/api/admin/orders"):
            self.assertEqual(self.customer.get(path).headers["cache-control"], "no-store")

    def test_bag_quantity_can_be_reduced_after_stock_changes(self):
        auth = {"X-CSRF-Token": self.register().json()["csrf"]}
        item = self.customer.post("/api/cart", headers=auth, json={"product_size_id": 1, "quantity": 2}).json()[0]
        with Session() as db:
            db.get(ProductSize, 1).stock = 0
            db.commit()
        path = "/api/cart/" + str(item["id"])
        reduced = self.customer.put(path, headers=auth, json={"quantity": 1})
        self.assertEqual(reduced.status_code, 200)
        self.assertEqual(reduced.json()[0]["quantity"], 1)
        self.assertEqual(self.customer.put(path, headers=auth, json={"quantity": 2}).status_code, 409)

    def test_checkout_requires_a_ten_digit_mobile_number(self):
        auth = {"X-CSRF-Token": self.register().json()["csrf"]}
        data = self.checkout({"product_size_id": 1, "quantity": 1})
        for phone in ("98765432101", "+919876543210", "1234567890", "987654321"):
            data["phone"] = phone
            response = self.customer.post("/api/orders", headers=auth, json=data)
            self.assertEqual(response.status_code, 422)
            problem = response.json()["detail"][0]
            self.assertEqual(problem["loc"], ["body", "phone"])
            self.assertIn("Enter a 10-digit Indian mobile number", problem["msg"])

    def test_checkout_address_fields(self):
        auth = {"X-CSRF-Token": self.register().json()["csrf"]}
        data = self.checkout({"product_size_id": 1, "quantity": 1})
        address_fields = ("customer_name", "house_number", "street_address", "city", "district", "state")
        for field, value in [(name, "   ") for name in address_fields] + [
            ("street_address", "x" * 251), ("landmark", "x" * 121),
            ("pincode", "012345"), ("pincode", "12345"), ("pincode", "12345a"),
        ]:
            with self.subTest(field=field, value=value):
                response = self.customer.post("/api/orders", headers=auth, json={**data, field: value})
                self.assertEqual(response.status_code, 422)
                self.assertIn(["body", field], [error["loc"] for error in response.json()["detail"]])
        for field in (*address_fields, "phone", "pincode"):
            with self.subTest(missing=field):
                response = self.customer.post("/api/orders", headers=auth,
                                              json={key: value for key, value in data.items() if key != field})
                self.assertEqual(response.status_code, 422)
                self.assertIn(["body", field], [error["loc"] for error in response.json()["detail"]])
        with patch("app.orders.gateway", return_value=Mock()):
            response = self.customer.post("/api/orders", headers=auth, json=data)
        self.assertEqual(response.status_code, 201, response.text)
        for field in (*address_fields, "phone", "pincode"):
            self.assertEqual(response.json()[field], data[field])
        self.assertEqual(response.json()["landmark"], "")

    def test_registration_fields_are_validated(self):
        data = {"name": "Test Buyer", "email": "buyer@example.com", "phone": "9876543210",
                "password": "TestBuyer123", "confirm_password": "TestBuyer123"}
        for field, value in (("name", " "), ("email", "invalid"), ("phone", "98765432101"),
                             ("password", "short"), ("confirm_password", "DifferentPass123")):
            with self.subTest(field=field):
                response = self.customer.post("/api/auth/register", headers=ORIGIN, json={**data, field: value})
                self.assertEqual(response.status_code, 422)
        for field in data:
            with self.subTest(missing=field):
                response = self.customer.post("/api/auth/register", headers=ORIGIN,
                                              json={key: value for key, value in data.items() if key != field})
                self.assertEqual(response.status_code, 422)
        self.assertEqual(self.customer.post("/api/auth/register", headers=ORIGIN, json=data).status_code, 201)

    def test_checkout_payment_mode(self):
        health = self.customer.get("/api/health").json()
        self.assertTrue(health["payment_test_mode"])
        self.assertEqual(health["payment_mode"], "test")
        with patch("app.main.settings.razorpay_key_id", "rzp_live_fixture"):
            health = self.customer.get("/api/health").json()
            self.assertFalse(health["payment_test_mode"])
            self.assertEqual(health["payment_mode"], "live")
            with patch("app.main.settings.razorpay_key_secret", ""):
                self.assertEqual(self.customer.get("/api/health").json()["payment_mode"], "unavailable")

    def test_auth_catalog_and_cart(self):
        self.assertEqual(self.customer.get("/api/admin/dashboard").status_code, 401)
        self.assertEqual(self.customer.get("/api/products/categories").json(), ["Dresses", "Sarees", "Festive Wear"])
        results = self.customer.get("/api/products", params={"q": "garnet", "category": "Festive Wear"}).json()
        self.assertEqual(len(results), 1)
        variant = results[0]["sizes"][0]["id"]
        signup = self.register()
        self.assertEqual(signup.status_code, 201, signup.text)
        self.assertEqual(signup.json()["user"]["role"], "USER")
        self.assertNotIn("password_hash", signup.json()["user"])
        self.assertEqual(self.customer.get("/api/admin/dashboard").status_code, 403)
        item = {"product_size_id": variant, "quantity": 1}
        self.assertEqual(self.customer.post("/api/cart", json=item).status_code, 403)
        auth = {"X-CSRF-Token": signup.json()["csrf"]}
        response = self.customer.post("/api/cart", headers=auth, json=item)
        self.assertEqual(response.status_code, 200, response.text)
        item_url = "/api/cart/" + str(response.json()[0]["id"])
        self.assertEqual(self.customer.put(item_url, headers=auth, json={"quantity": 2}).json()[0]["quantity"], 2)
        self.assertEqual(self.customer.put(item_url, headers=auth, json={"quantity": 3}).status_code, 409)
        self.assertEqual(self.customer.delete(item_url, headers=auth).json(), [])
        self.assertEqual(self.customer.post("/api/auth/logout", headers=auth).status_code, 204)
        self.assertEqual(self.customer.get("/api/auth/me").status_code, 401)

    def test_payment_reconciliation_and_history(self):
        auth = {"X-CSRF-Token": self.register().json()["csrf"]}
        item = {"product_size_id": 1, "quantity": 2}
        self.assertEqual(self.customer.post("/api/cart", headers=auth, json=item).status_code, 200)
        gateway_order = Mock(return_value={"id": "order_TestOne"})
        captured = {"id": "pay_TestOne", "order_id": "order_TestOne", "status": "captured",
                    "amount": 20000, "currency": "INR"}
        client = SimpleNamespace(order=SimpleNamespace(create=gateway_order),
                                 payment=SimpleNamespace(fetch=Mock(return_value=captured)))
        payload = self.checkout()
        with patch("app.orders.gateway", return_value=client):
            init = self.customer.post("/api/payment/create-order", headers=auth, json=payload)
            self.assertEqual(init.status_code, 200, init.text)
            self.assertEqual(init.json()["amount"], 20000)
            order_id = init.json()["order_id"]
            retry = self.customer.post("/api/payment/create-order", headers=auth, json=payload)
            self.assertEqual(retry.json()["order_id"], order_id)
            gateway_order.assert_called_once()
            self.assertEqual(self.customer.post("/api/orders", headers=auth, json=self.checkout(item)).status_code, 409)

            verify = {"razorpay_order_id": captured["order_id"], "razorpay_payment_id": captured["id"],
                      "razorpay_signature": "0" * 64}
            self.assertEqual(self.customer.post("/api/payment/verify", headers=auth, json=verify).status_code, 400)
            verify["razorpay_signature"] = sign("test-secret", b"order_TestOne|pay_TestOne")
            paid = self.customer.post("/api/payment/verify", headers=auth, json=verify)
            self.assertEqual(paid.status_code, 200, paid.text)
            self.assertEqual(paid.json()["payment_status"], "PAID")
            self.assertEqual(self.customer.post("/api/payment/verify", headers=auth, json=verify).status_code, 200)

        event = json.dumps({"event": "payment.captured", "payload": {"payment": {"entity": captured}}}).encode()
        webhook = {"X-Razorpay-Signature": sign("test-webhook-secret", event)}
        self.assertEqual(self.customer.post("/api/payment/webhook", headers=webhook, content=event).status_code, 200)
        client.payment.fetch.assert_called_once_with("pay_TestOne", timeout=(3, 8))
        resumed = self.customer.post(f"/api/payment/orders/{order_id}/resume", headers=auth)
        self.assertEqual(resumed.json()["payment_status"], "PAID")
        self.assertEqual(self.customer.get("/api/cart").json(), [])
        self.assertEqual(self.customer.get("/api/products/1").json()["sizes"][0]["stock"], 0)
        self.assertEqual(len(self.customer.get("/api/orders/my-orders").json()), 1)
        auth_admin = self.admin_headers()
        dashboard = self.admin.get("/api/admin/dashboard")
        self.assertEqual(dashboard.status_code, 200, dashboard.text)
        self.assertEqual(dashboard.json(), {
            "total_products": 1, "total_customers": 1, "total_orders": 1,
            "successful_sales": 200, "pending_orders": 1, "out_of_stock": 1,
        })
        self.assertEqual(self.admin.patch(f"/api/admin/orders/{order_id}/status", headers=auth_admin,
                                          json={"order_status": "SHIPPED"}).json()["order_status"], "SHIPPED")
        self.assertEqual(self.admin.delete("/api/admin/products/1", headers=auth_admin).status_code, 204)
        self.assertEqual(self.customer.get("/api/products/1").status_code, 404)
        self.assertEqual(self.customer.get(f"/api/orders/{order_id}").json()["items"][0]["product_name"], "Garnet Anarkali")

    def test_tracking_updates_and_clears_cancelled_estimate(self):
        auth = {"X-CSRF-Token": self.register().json()["csrf"]}
        item = {"product_size_id": 1, "quantity": 1}
        with patch("app.orders.gateway", return_value=Mock()):
            result = self.customer.post("/api/orders", headers=auth, json=self.checkout(item))
        self.assertEqual(result.status_code, 201, result.text)
        order_id = result.json()["id"]
        self.assertIsNone(result.json()["estimated_delivery"])

        # A placed order already in the database has only its creation timestamp.
        with Session() as db:
            order = db.get(Order, order_id)
            order.payment_status = "PAID"
            order.order_status = "PLACED"
            order.created_at = datetime(2026, 12, 11, 20, 0)
            db.commit()
        path = f"/api/orders/{order_id}"
        placed = self.customer.get(path).json()
        self.assertEqual(placed["reference"], "TRI-26-00001")
        self.assertEqual(placed["estimated_delivery"], {"from": "2026-12-16", "to": "2026-12-17"})
        self.assertIsNone(placed["status_updated_at"])
        self.assertEqual(placed["items"][0]["size"], "M")

        admin_auth = self.admin_headers()
        for status in ("PROCESSING", "SHIPPED", "DELIVERED", "CANCELLED"):
            updated = self.admin.patch(f"/api/admin/orders/{order_id}/status", headers=admin_auth,
                                       json={"order_status": status})
            self.assertEqual(updated.status_code, 200, updated.text)
            order = self.customer.get(path).json()
            self.assertEqual(order["order_status"], status)
            self.assertTrue(order["status_updated_at"].endswith("Z"))
            self.assertEqual(order["reference"], placed["reference"])
            expected_estimate = placed["estimated_delivery"] if status in {"PROCESSING", "SHIPPED"} else None
            self.assertEqual(order["estimated_delivery"], expected_estimate)
        self.assertEqual(order["payment_status"], "PAID")

    def test_private_order_messages_and_admin_reply(self):
        owner_headers = {"X-CSRF-Token": self.register().json()["csrf"]}
        with patch("app.orders.gateway", return_value=Mock()):
            response = self.customer.post("/api/orders", headers=owner_headers,
                                          json=self.checkout({"product_size_id": 1, "quantity": 1}))
        self.assertEqual(response.status_code, 201, response.text)
        order_id = response.json()["id"]
        path = f"/api/orders/{order_id}/messages"
        admin_path = f"/api/admin/orders/{order_id}/messages"
        self.assertEqual(self.customer.get(path).json(), [])
        self.assertEqual(self.customer.post(path, json={"body": "Help"}).status_code, 403)
        self.assertEqual(self.customer.post(path, headers=owner_headers, json={"body": "   "}).status_code, 422)
        self.assertEqual(self.customer.post(path, headers=owner_headers, json={"body": "x" * 1201}).status_code, 422)

        request = self.customer.post(path, headers=owner_headers,
                                     json={"body": " When will my order ship? ", "sender_role": "ADMIN"})
        self.assertEqual(request.status_code, 201, request.text)
        self.assertEqual(request.json()["sender_role"], "USER")
        self.assertEqual(request.json()["body"], "When will my order ship?")
        self.assertEqual(self.customer.get(admin_path).status_code, 403)
        with TestClient(app) as other:
            other_headers = {"X-CSRF-Token": self.register(other, "other@example.com").json()["csrf"]}
            self.assertEqual(other.get(path).status_code, 404)
            self.assertEqual(other.post(path, headers=other_headers, json={"body": "Intrusive"}).status_code, 404)

        admin_auth = self.admin_headers()
        self.assertTrue(self.admin.get("/api/admin/orders").json()[0]["needs_reply"])
        self.assertEqual(self.admin.get(admin_path).json(), [request.json()])
        reply = self.admin.post(admin_path, headers=admin_auth, json={"body": "We expect to dispatch it tomorrow."})
        self.assertEqual(reply.status_code, 201, reply.text)
        self.assertEqual(reply.json()["sender_role"], "ADMIN")
        self.assertEqual(self.customer.get(path).json(), [request.json(), reply.json()])
        self.assertFalse(self.admin.get("/api/admin/orders").json()[0]["needs_reply"])

    def test_expiry_releases_inventory_and_late_payment_is_reviewed(self):
        auth = {"X-CSRF-Token": self.register().json()["csrf"]}
        item = {"product_size_id": 1, "quantity": 2}
        api = SimpleNamespace(order=SimpleNamespace(create=Mock(return_value={"id": "order_Expired"})))
        with patch("app.orders.gateway", return_value=api):
            init = self.customer.post("/api/payment/create-order", headers=auth, json=self.checkout(item))
            self.assertEqual(init.status_code, 200, init.text)
            order_id = init.json()["order_id"]
            with Session() as db:
                db.get(Order, order_id).expires_at = now() - timedelta(seconds=1)
                db.commit()
            self.assertEqual(self.customer.get("/api/products/1").json()["sizes"][0]["stock"], 2)
            self.assertEqual(self.customer.post("/api/orders", headers=auth, json=self.checkout(item)).status_code, 201)

        captured = {"id": "pay_Late", "order_id": "order_Expired", "status": "captured",
                    "amount": 20000, "currency": "INR"}
        event = json.dumps({"event": "payment.captured", "payload": {"payment": {"entity": captured}}}).encode()
        webhook = {"X-Razorpay-Signature": sign("test-webhook-secret", event)}
        self.assertEqual(self.customer.post("/api/payment/webhook", headers=webhook, content=event).status_code, 200)
        self.assertEqual(self.customer.get(f"/api/orders/{order_id}").json()["payment_status"], "REVIEW")
        self.assertEqual(self.customer.get("/api/products/1").json()["sizes"][0]["stock"], 0)

    def test_admin_product_upload_replace_and_remove(self):
        auth = self.admin_headers()
        image = io.BytesIO()
        Image.new("RGB", (16, 16), "red").save(image, "PNG")
        fields = {"name": "New dress", "description": "A sample dress", "category": "Dresses",
                  "selling_price": "100", "sizes": [{"size": "S", "stock": 2}]}
        path = "/api/admin/products"
        invalid = self.admin.post(path, headers=auth, data={"data": json.dumps(fields)},
                                  files={"image": ("fake.png", b"invalid", "image/png")})
        self.assertEqual(invalid.status_code, 422)
        uploads = [{"secure_url": f"https://res.cloudinary.com/test/image/upload/{name}.png", "public_id": name}
                   for name in ["first", "second"]]
        with patch("app.admin.uploader.upload", side_effect=uploads), patch("app.admin.uploader.destroy") as destroy:
            parts = {"image": ("dress.png", image.getvalue(), "image/png")}
            response = self.admin.post(path, headers=auth, data={"data": json.dumps(fields)}, files=parts)
            self.assertEqual(response.status_code, 201, response.text)
            product_id = response.json()["id"]
            fields["sizes"] = [{"size": "M", "stock": 3}]
            response = self.admin.put(f"{path}/{product_id}", headers=auth,
                                      data={"data": json.dumps(fields)}, files=parts)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()["sizes"][0]["size"], "M")
            destroy.assert_called_once_with("first", invalidate=True)
            self.assertEqual(self.admin.delete(f"{path}/{product_id}", headers=auth).status_code, 204)
            self.assertEqual(destroy.call_count, 2)
            with Session() as db:
                self.assertFalse(db.scalar(select(Product.is_active).where(Product.id == product_id)))

