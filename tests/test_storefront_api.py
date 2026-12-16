from collections.abc import Generator
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy import create_engine

from app.database import Base, get_db
from app.main import app
from app.models import Category, Coupon, Product, ProductVariant, User
from app.security import hash_password


@pytest.fixture
def store() -> Generator[tuple[TestClient, sessionmaker[Session], int, int], None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    testing_sessions = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(engine)

    def override_get_db() -> Generator[Session, None, None]:
        with testing_sessions() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    with testing_sessions() as session:
        category = Category(name="Dried Apricots", slug="dried-apricots", description="Mountain-grown fruit.")
        session.add(category)
        session.flush()
        product = Product(
            category_id=category.id,
            name="Faam Apricots",
            slug="faam-apricots",
            sku="TEST-APR-001",
            description="A naturally sweet mountain harvest.",
            base_price_pkr=Decimal("500"),
            image_url="https://example.test/apricots.jpg",
            is_active=True,
        )
        product.variants = [
            ProductVariant(weight_grams=250, price_pkr=Decimal("500"), stock_quantity=3),
            ProductVariant(weight_grams=500, price_pkr=Decimal("950"), stock_quantity=2),
        ]
        session.add(product)
        session.add(Coupon(
            code="WELCOME10",
            discount_type="percent",
            discount_value=Decimal("10"),
            minimum_order_pkr=Decimal("0"),
            is_active=True,
        ))
        session.add(User(
            email="admin@example.com",
            full_name="Store Admin",
            password_hash=hash_password("admin-password-123"),
            role="admin",
        ))
        session.commit()
        variant_ids = [variant.id for variant in product.variants]
        product_id = product.id

    try:
        with TestClient(app) as client:
            yield client, testing_sessions, product_id, variant_ids[0]
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)
        engine.dispose()


def checkout_payload(variant_id: int, quantity: int = 1) -> dict:
    return {
        "customer_name": "Ayesha Khan",
        "phone": "+92 300 1234567",
        "email": "ayesha@example.com",
        "address_line": "12 Valley Road, Block B",
        "city": "Lahore",
        "instructions": "Please call on arrival.",
        "payment_method": "cash_on_delivery",
        "items": [{"variant_id": variant_id, "quantity": quantity, "unit_price_pkr": 1}],
    }


def test_storefront_catalog_search_and_product_details(store: tuple) -> None:
    client, _, _, _ = store

    assert client.get("/").status_code == 200
    assert client.get("/api/health").json() == {"status": "ok"}
    assert client.get("/api/categories").status_code == 200

    products = client.get("/api/products", params={"q": "Faam", "sort": "price_asc"}).json()
    assert len(products) == 1
    assert products[0]["name"] == "Faam Apricots"
    assert products[0]["created_at"]
    assert [variant["weight_grams"] for variant in products[0]["variants"]] == [250, 500]
    assert client.get("/api/products/faam-apricots").json()["sku"] == "TEST-APR-001"
    assert client.get("/api/products/missing-product").status_code == 404


def test_checkout_quote_and_order_use_database_prices_and_track_by_phone(store: tuple) -> None:
    client, sessions, _, variant_id = store

    quote = client.post("/api/checkout/quote", json={
        "items": [{"variant_id": variant_id, "quantity": 1}],
        "coupon_code": "welcome10",
    })
    assert quote.status_code == 200
    assert quote.json() == {
        "subtotal_pkr": "500.00",
        "delivery_fee_pkr": "250.00",
        "discount_pkr": "50.00",
        "total_pkr": "700.00",
        "coupon_code": "WELCOME10",
    }

    payload = checkout_payload(variant_id)
    payload["coupon_code"] = "WELCOME10"
    order_response = client.post("/api/checkout", json=payload)
    assert order_response.status_code == 201
    order = order_response.json()
    assert order["total_pkr"] == "700.00"
    assert order["items"][0]["unit_price_pkr"] == "500.00"
    assert order["status"] == "pending"

    with sessions() as session:
        assert session.get(ProductVariant, variant_id).stock_quantity == 2
        saved_order = session.scalar(select(Product).where(Product.id == order["items"][0].get("product_id", -1)))
        assert saved_order is None

    assert client.get(
        f"/api/orders/track/{order['order_number']}",
        params={"phone": "+92 300 1234567"},
    ).status_code == 200
    assert client.get(
        f"/api/orders/track/{order['order_number']}",
        params={"phone": "+92 300 0000000"},
    ).status_code == 404


def test_checkout_rejects_insufficient_stock_without_reserving_any(store: tuple) -> None:
    client, sessions, _, variant_id = store

    response = client.post("/api/checkout", json=checkout_payload(variant_id, quantity=4))
    assert response.status_code == 409
    assert "stock" in response.json()["detail"].lower()

    with sessions() as session:
        assert session.get(ProductVariant, variant_id).stock_quantity == 3


def test_customer_cart_is_persistent_and_admin_routes_are_role_protected(store: tuple) -> None:
    client, _, _, variant_id = store
    registration = client.post("/api/auth/register", json={
        "full_name": "Samina Ali",
        "email": "samina@example.com",
        "phone": "03001234567",
        "password": "a-strong-password",
    })
    assert registration.status_code == 201

    login = client.post("/api/auth/login/json", json={
        "email": "samina@example.com",
        "password": "a-strong-password",
    })
    assert login.status_code == 200
    customer_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    added = client.post("/api/cart/items", headers=customer_headers, json={"variant_id": variant_id, "quantity": 2})
    assert added.status_code == 200
    assert added.json()["subtotal_pkr"] == "1000.00"
    assert added.json()["items"][0]["quantity"] == 2

    rejected = client.post("/api/cart/items", headers=customer_headers, json={"variant_id": variant_id, "quantity": 2})
    assert rejected.status_code == 409
    assert client.get("/api/admin/dashboard", headers=customer_headers).status_code == 403
    assert client.get("/api/orders/mine", headers=customer_headers).json() == []

    admin_login = client.post("/api/auth/login/json", json={
        "email": "admin@example.com",
        "password": "admin-password-123",
    })
    admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}
    dashboard = client.get("/api/admin/dashboard", headers=admin_headers)
    assert dashboard.status_code == 200
    assert dashboard.json()["customer_count"] == 1


def test_newsletter_signup_is_idempotent_and_invalid_checkout_is_rejected(store: tuple) -> None:
    client, _, _, variant_id = store

    first = client.post("/api/newsletter", json={"email": "Notes@Example.com"})
    second = client.post("/api/newsletter", json={"email": "notes@example.com"})
    assert first.status_code == 200
    assert "on the list" in first.json()["message"]
    assert second.json()["message"] == "You're already on the list. Thank you for being here."

    invalid = checkout_payload(variant_id)
    invalid["payment_method"] = "pretend_card_payment"
    assert client.post("/api/checkout", json=invalid).status_code == 422


def test_first_address_is_default_and_duplicate_address_defaults_are_safe(store: tuple) -> None:
    client, _, _, variant_id = store
    registration = client.post("/api/auth/register", json={
        "full_name": "Address Test",
        "email": "address@example.com",
        "password": "a-strong-password",
    })
    assert registration.status_code == 201
    login = client.post("/api/auth/login/json", json={
        "email": "address@example.com",
        "password": "a-strong-password",
    })
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    first = client.post("/api/users/addresses", headers=headers, json={
        "recipient_name": "Address Test",
        "phone": "03001234567",
        "address_line": "First House, Valley Road",
        "city": "Gilgit",
        "is_default": False,
    })
    assert first.status_code == 201
    assert first.json()["is_default"] is True

    second = client.post("/api/users/addresses", headers=headers, json={
        "recipient_name": "Address Test",
        "phone": "03001234567",
        "address_line": "Second House, Valley Road",
        "city": "Gilgit",
        "is_default": True,
    })
    assert second.status_code == 201
    addresses = client.get("/api/users/addresses", headers=headers).json()
    assert [address["is_default"] for address in addresses] == [True, False]
