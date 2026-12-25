
from flask_cors import CORS
from app.extensions import jwt
from flask import Flask
from config import Config
from app.extensions import db, migrate
from app.api.v1 import api_v1_bp


def create_app():

    app = Flask(__name__)
    app.config.from_object(Config)

    # Enable CORS for React frontend
    CORS(
        app,
        resources={
            r"/api/*": {
                "origins": [
                    "http://localhost:5173",
                    "http://127.0.0.1:5173"
                ]
            }
        },
        allow_headers=[
            "Content-Type",
            "Authorization"
        ],
        methods=[
            "GET",
            "POST",
            "PUT",
            "PATCH",
            "DELETE",
            "OPTIONS"
        ],
        supports_credentials=True
    )

    db.init_app(app)

    from app import models

    migrate.init_app(app, db)

    jwt.init_app(app)
    app.register_blueprint(api_v1_bp)

    return app
