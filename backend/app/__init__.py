from app.extensions import jwt
from flask import Flask
from config import Config
from app.extensions import db, migrate
from app.api.v1 import api_v1_bp


def create_app():

    app = Flask(__name__)
    app.config.from_object(Config)

    db.init_app(app)

    from app import models

    migrate.init_app(app, db)

    jwt.init_app(app)
    app.register_blueprint(api_v1_bp)

    return app