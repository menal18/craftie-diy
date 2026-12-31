from flask import Flask, jsonify, request
import click
import os
from werkzeug.security import generate_password_hash
from config import Config
from extensions import db, jwt, cors,mail
from models.user import User
from models.category import Category
from models.product import Product
from models.product_image import ProductImage
from models.wishlist import Wishlist
from models.cart import Cart
from models.cart_item import CartItem
from models.address import Address
from models.order import Order
from models.order_item import OrderItem
from models.review import Review
from models.promotion import Promotion
from models.custom_order import CustomOrder
from models.custom_order_status_history import CustomOrderStatusHistory
from models.payment import Payment
from models.promo_code import PromoCode
from models.promo_code_usage import PromoCodeUsage
from models.notification import Notification
from models.contact_message import ContactMessage
from routes.auth_routes import auth_bp
from routes.category_routes import category_bp
from routes.product_routes import product_bp
from routes.product_image_routes import product_image_bp
from routes.wishlist_routes import wishlist_bp
from routes.cart_routes import cart_bp
from routes.address_routes import address_bp
from routes.order_routes import order_bp
from routes.review_routes import review_bp
from routes.promo_code_routes import promo_code_bp
from routes.custom_order_routes import custom_order_bp
from routes.payment_routes import payment_bp
from routes.notification_routes import notification_bp
from routes.admin_routes import admin_bp
from routes.contact_message_routes import contact_message_bp
from routes.promotion_routes import promotion_bp



def seed_admin(app):
    email = (os.getenv("ADMIN_EMAIL") or "").strip().lower()
    password = os.getenv("ADMIN_PASSWORD")
    name = (os.getenv("ADMIN_NAME") or "Admin").strip()

    if not email or not password:
        app.logger.warning("Admin seeding skipped: missing credentials.")
        return "skipped"

    existing_user = User.query.filter_by(email=email).first()

    if existing_user:
        app.logger.info("Admin seeding skipped: email already exists.")
        return "existing"

    admin = User(
        name=name,
        email=email,
        password_hash=generate_password_hash(password),
        role="admin",
    )
    db.session.add(admin)
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise

    app.logger.info("Admin account created successfully.")
    return "created"

def create_app():
    app = Flask(__name__)

    app.config.from_object(Config)

    db.init_app(app)
    jwt.init_app(app)
    mail.init_app(app)
    cors(
        app,
        resources={
            r"/api/*": {
                "origins": app.config["CORS_ORIGINS"]
            }
        },
        supports_credentials=True,
    )


    @jwt.unauthorized_loader
    def handle_missing_token(reason):
        app.logger.warning(
            "JWT missing for %s %s: %s",
            request.method,
            request.path,
            reason
        )
        return jsonify({"message": "Authentication token is required"}), 401

    @jwt.invalid_token_loader
    def handle_invalid_token(reason):
        app.logger.warning(
            "JWT invalid for %s %s: %s",
            request.method,
            request.path,
            reason
        )
        return jsonify({"message": "Invalid authentication token"}), 401

    @jwt.expired_token_loader
    def handle_expired_token(jwt_header, jwt_payload):
        app.logger.warning(
            "JWT expired for %s %s",
            request.method,
            request.path
        )
        return jsonify({"message": "Authentication token has expired"}), 401

    @app.errorhandler(500)
    def handle_internal_server_error(error):
        app.logger.error("Unhandled server error: %s", error, exc_info=True)
        return jsonify({
            "message": (
                "The server could not complete the request. "
                "Check the backend logs and database connection."
            )
        }), 500

    app.register_blueprint(auth_bp)
    app.register_blueprint(contact_message_bp)
    app.register_blueprint(category_bp)
    app.register_blueprint(product_bp)
    app.register_blueprint(product_image_bp)
    app.register_blueprint(wishlist_bp)
    app.register_blueprint(cart_bp)
    app.register_blueprint(address_bp)
    app.register_blueprint(order_bp)
    app.register_blueprint(review_bp)
    app.register_blueprint(promo_code_bp)
    app.register_blueprint(custom_order_bp)
    app.register_blueprint(payment_bp)
    app.register_blueprint(notification_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(promotion_bp)
    

    @app.route("/")
    def home():
        return jsonify({
            "message": "CraftieDIY API is running"
        })

    @app.cli.command("init-db")
    def init_db_command():
        """Create missing tables without deleting or replacing existing data."""
        db.create_all()
        admin_status = seed_admin(app)
        click.echo(
            "Database tables are ready. "
            f"Admin account: {admin_status}."
        )

    @app.cli.command("seed-catalog")
    def seed_catalog_command():
        """Add sample catalog data only when categories and products are empty."""
        if Category.query.first() or Product.query.first():
            click.echo(
                "Existing categories or products detected; "
                "catalog seed skipped without changing data."
            )
            return

        gifts = Category(
            name="Handmade Gifts",
            description="Thoughtful handmade gifts and keepsakes.",
        )
        craft_kits = Category(
            name="DIY Craft Kits",
            description="Creative kits for making something personal.",
        )
        db.session.add_all([gifts, craft_kits])

        try:
            db.session.flush()
            db.session.add_all([
                Product(
                    category_id=gifts.id,
                    name="Handmade Keepsake",
                    description="A sample catalog entry for local development.",
                    price=299.00,
                    stock_quantity=10,
                    image_url=None,
                    is_active=True,
                ),
                Product(
                    category_id=craft_kits.id,
                    name="DIY Craft Kit",
                    description="A sample catalog entry for local development.",
                    price=499.00,
                    stock_quantity=10,
                    image_url=None,
                    is_active=True,
                ),
            ])
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        click.echo(
            "Inserted sample categories and products without placeholder images."
        )

    return app


app = create_app()


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=5000,
        debug=True
    )