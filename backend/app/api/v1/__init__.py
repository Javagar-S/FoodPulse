from flask import Blueprint
from .analytics import analytics_bp
from .health import health_bp

api_v1_bp = Blueprint("api_v1", __name__, url_prefix="/api/v1")
api_v1_bp.register_blueprint(health_bp)
api_v1_bp.register_blueprint(analytics_bp)


from .auth import auth_bp
api_v1_bp.register_blueprint(auth_bp)
from .menu import menu_bp
api_v1_bp.register_blueprint(menu_bp)
from .ingredients import ingredients_bp
api_v1_bp.register_blueprint(ingredients_bp)
from .recipes import recipes_bp
api_v1_bp.register_blueprint(recipes_bp)

from .inventory import inventory_bp
api_v1_bp.register_blueprint(inventory_bp)
from .sales import sales_bp
api_v1_bp.register_blueprint(sales_bp)
from .dashboard import dashboard_bp
api_v1_bp.register_blueprint(dashboard_bp)
from .imports import imports_bp
api_v1_bp.register_blueprint(imports_bp)
