 # Faam Organic Harvest

A responsive storefront and REST API for Faam Organic Harvest, a premium organic dry-fruit and traditional-food shop. The application uses vanilla HTML/CSS/JavaScript, FastAPI, SQLAlchemy, PostgreSQL, and Alembic.

## What is included

- Responsive product discovery, category filters, search, sorting, product details, and PKR variant pricing.
- Product sizes, stock levels, sale prices, product-image uploads, and a sample catalog focused on Gilgit-Baltistan harvests.
- Guest and signed-in shopping bags, server-calculated delivery/coupon totals, and stock-checked checkout.
- Customer registration and login with Argon2 password hashing and expiring JWT access tokens.
- Cash-on-delivery and bank-transfer orders. Bank transfers remain pending manual confirmation; this app does not simulate card payments.
- Order history, cancellation of pending orders, and order lookup using the order number and checkout phone.
- Protected admin APIs and dashboard for orders, sales, customers, catalog, categories, inventory, coupons, image uploads, and review approvals.
- Customer addresses, wishlist, product reviews, and newsletter subscriptions.
- PostgreSQL Docker Compose configuration, Alembic migration scaffolding, API docs, and focused API tests.

## Run on Windows with Docker Desktop

1. Install and start Docker Desktop.
2. In PowerShell, from this project directory, create your local environment file:

   ```powershell
   Copy-Item .env.example .env
   ```

3. Open `.env` and set a private `SECRET_KEY` and `ADMIN_PASSWORD`. For local development, set `ADMIN_PASSWORD` to a password with at least 10 characters; production requires at least 12 characters and a unique `SECRET_KEY` of at least 32 characters. Keep `.env` private.
4. Start PostgreSQL and the application:

   ```powershell
   docker compose up --build
   ```

   The application waits for PostgreSQL, applies Alembic migrations, seeds the sample catalog and configured administrator, and starts the web server.
5. Visit:

   - Storefront: <http://localhost:8000>
   - Interactive REST documentation: <http://localhost:8000/api/docs>
   - Health check: <http://localhost:8000/api/health>

The configured administrator signs in using `ADMIN_EMAIL` and `ADMIN_PASSWORD` from `.env`. The first run creates that account only if the email is unused. If the email already belongs to a customer account, seeding stops rather than silently granting that account administrator permissions.

To stop the containers, press **Ctrl+C**. To stop the detached Compose stack, run `docker compose down`. The named `postgres_data` volume preserves database data. Removing that volume deletes the local database; do so only when you intentionally want a fresh database.

## Run the API locally with Docker PostgreSQL

Docker can host PostgreSQL while Python runs directly on Windows:

```powershell
Copy-Item .env.example .env
# Set ADMIN_PASSWORD in .env before seeding.
docker compose up -d db
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.seed
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

In this mode, the `.env` `DATABASE_URL` should point to `localhost:5432` (the value in `.env.example` already does). In VS Code, run these commands from the workspace root.

For frontend-only work, FastAPI serves the static site at `/`; the browser calls the same-origin `/api` endpoints. No Node.js build step is required.

## Run tests

The API tests use an isolated in-memory SQLite database and do not require Docker:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

The application defaults to a local SQLite database only when no `DATABASE_URL` is configured, which is useful for local experiments. PostgreSQL is the documented and recommended deployment database.

## API overview

| Area | Routes |
| --- | --- |
| Authentication | `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/login/json`, `GET /api/auth/me` |
| Catalog | `GET /api/categories`, `GET /api/products`, `GET /api/products/{slug}` |
| Cart | `GET /api/cart`, `POST /api/cart/items`, `PATCH /api/cart/items/{item_id}`, `DELETE /api/cart/items/{item_id}` |
| Checkout and orders | `POST /api/checkout/quote`, `POST /api/checkout`, `GET /api/orders/mine`, `POST /api/orders/{order_number}/cancel`, `GET /api/orders/track/{order_number}?phone=...` |
| Customer | `GET/POST /api/users/addresses`, `GET /api/wishlist`, `POST/DELETE /api/wishlist/{product_id}` |
| Reviews/newsletter | `GET/POST /api/products/{product_id}/reviews`, `POST /api/newsletter` |
| Admin | `/api/admin/dashboard`, `/api/admin/products`, `/api/admin/categories`, `/api/admin/orders`, `/api/admin/variants`, `/api/admin/coupons`, `/api/admin/reviews` |

Interactive request/response schemas are available in FastAPI's API documentation. Admin routes require a bearer token for a user with the `admin` role. Product images accept PNG, JPEG, or WebP uploads up to 5 MB.

## Database and operations notes

The schema includes users, addresses, categories, products, variants, product images, carts, cart items, wishlists, orders, order items, payments, coupons, reviews, and newsletter subscribers. Database constraints protect unique identifiers, valid prices, package weights, stock counts, and review ratings. The initial Alembic revision bootstraps the SQLAlchemy metadata; use new Alembic revisions for subsequent schema changes.

The checkout API takes variant identifiers and quantities, then reads current prices from the database, checks inventory, calculates coupons and delivery, writes an order/payment record, and reserves stock within a database transaction. A successful bank-transfer order is marked `awaiting_bank_transfer`; funds are never represented as paid without a future payment-provider integration and verified callback.

Before deploying publicly, rotate development secrets, use HTTPS, set a specific `CORS_ORIGINS` allow-list, set `ENVIRONMENT=production`, configure managed PostgreSQL backups, and decide on an operational image-storage and email provider. Uploaded images currently live on the application container filesystem, so use persistent/object storage for a multi-instance production deployment. Email delivery and third-party payment processing are intentionally not configured without provider credentials.
