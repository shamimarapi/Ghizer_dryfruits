from decimal import Decimal

from sqlalchemy import select

from app.config import settings
from app.database import SessionLocal
from app.models import Category, Product, ProductVariant, User
from app.security import hash_password

CATEGORY_PRODUCTS = [
    ("Dried Apricots", "dried-apricots", "Sun-dried mountain apricots from the orchards of Ghizer, Gilgit-Baltistan.", "dried-apricots", "Ghizer Sun-Dried Apricots", "Naturally sweet apricots, sun-dried and packed with care.", "FD-APR-001", 420, "apricots.jpg"),
    ("Dried Mulberries", "dried-mulberries", "Sun-dried white mulberries (khushk toot) from the valleys of Ghizer.", "dried-mulberries", "Wild Ghizer Mulberries", "Naturally sweet sun-dried white mulberries, selected and packed with care.", "FD-MUL-002", 560, "mulberries.jpg"),
    ("Dried Apples", "dried-apples", "Orchard-grown apples from Ghizer, thinly sliced and sun-dried for the pantry.", "dried-apples", "Mountain Dried Apples", "Crisp sun-dried orchard apple rings, prepared and packed with care.", "FD-APP-003", 380, "apples.jpg"),
    ("Dried Cherries", "dried-cherries", "Sun-dried tart-sweet cherries grown in the mountain orchards of Ghizer.", "dried-cherries", "Ghizer Dried Cherries", "Seasonal mountain cherries, sun-dried for rich, tangy flavour.", "FD-CHE-004", 690, "cherries.jpg"),
    ("Walnuts", "walnuts", "Organic mountain walnuts from the harvests of Ghizer, Gilgit-Baltistan.", "walnuts", "Mountain Walnut Kernels", "Full-bodied walnut kernels, carefully selected and packed.", "FD-WAL-005", 780, "walnuts.jpg"),
    ("Almonds", "almonds", "Natural valley almonds harvested from Gilgit-Baltistan.", "almonds", "Natural Valley Almonds", "Crunchy organic almonds, selected and packed with care.", "FD-ALM-006", 840, "almonds.jpg"),
    ("Apricot Kernels", "apricot-kernels", "A traditional Ghizer favourite from the apricot harvest.", "apricot-kernels", "Apricot Kernels", "Authentic sweet apricot kernels, carefully sorted and packed.", "FD-KER-007", 460, "apricot-kernels.jpg"),
    ("Mixed Dry Fruits", "mixed-dry-fruits", "An authentic Ghizer mix of apricots, mulberries, walnuts, almonds, and cherries.", "mixed-dry-fruits", "Ghizer Harvest Mix", "A rich valley mix of sun-dried apricots, mulberries, walnuts, almonds, and cherries.", "FD-MIX-008", 920, "dry-fruit-mix.jpg"),
    ("Natural Honey", "natural-honey", "Pure mountain honey from the wildflower valleys of Gilgit-Baltistan.", "natural-honey", "Wildflower Mountain Honey", "Pure floral mountain honey, carefully collected and packed.", "FD-HON-009", 1250, "honey.jpg"),
    ("Traditional Local Products", "traditional-local-products", "A handcrafted gift box of authentic Ghizer dry fruits and honey.", "traditional-local-products", "Traditional Ghizer Pantry Box", "A curated wooden gift assortment of Ghizer apricots, walnuts, almonds, mulberries, apricot kernels, and honey.", "FD-LOC-010", 1100, "ghizer-gift-box.jpg"),
]


def _image_url(filename: str) -> str:
    return f"/static/images/{filename}"


def seed() -> None:
    with SessionLocal() as db:
        for name, slug, description, product_slug, product_name, product_description, sku, base_price, filename in CATEGORY_PRODUCTS:
            image_url = _image_url(filename)
            category = db.scalar(select(Category).where(Category.slug == slug))
            if category is None:
                category = Category(name=name, slug=slug, description=description, image_url=image_url)
                db.add(category)
                db.flush()
            else:
                category.name = name
                category.description = description
                category.image_url = image_url

            product = db.scalar(select(Product).where(Product.slug == product_slug))
            if product is None:
                product = Product(
                    category_id=category.id,
                    name=product_name,
                    slug=product_slug,
                    sku=sku,
                    description=product_description,
                    base_price_pkr=Decimal(base_price),
                    image_url=image_url,
                    is_featured=slug in {"dried-apricots", "walnuts", "natural-honey", "mixed-dry-fruits"},
                )
                product.variants = [
                    ProductVariant(weight_grams=250, price_pkr=Decimal(base_price), compare_at_price_pkr=Decimal(base_price + 100), stock_quantity=30),
                    ProductVariant(weight_grams=500, price_pkr=Decimal(base_price * 2 - 50), compare_at_price_pkr=Decimal(base_price * 2 + 100), stock_quantity=24),
                    ProductVariant(weight_grams=1000, price_pkr=Decimal(base_price * 4 - 150), compare_at_price_pkr=None, stock_quantity=12),
                ]
                db.add(product)
            else:
                product.category_id = category.id
                product.name = product_name
                product.description = product_description
                product.image_url = image_url
        if settings.admin_password:
            admin_email = settings.admin_email.strip().lower()
            admin = db.scalar(select(User).where(User.email == admin_email))
            if admin is None:
                db.add(User(
                    email=admin_email,
                    full_name="Faam Store Administrator",
                    password_hash=hash_password(settings.admin_password),
                    role="admin",
                ))
            elif admin.role != "admin":
                raise RuntimeError(
                    "The configured administrator email already belongs to a customer account. "
                    "Choose a new ADMIN_EMAIL or promote the account through a controlled database change."
                )
        db.commit()
    print("Sample catalog is ready. Set ADMIN_PASSWORD in .env to create the administrator account.")


if __name__ == "__main__":
    seed()
