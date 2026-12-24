from pathlib import Path
import ast
import re
import secrets

root = Path.cwd()
if not (root / 'app/models/__init__.py').is_file():
    raise SystemExit('Run from the backend directory.')
changes = {}
new_files = {'app/models/user.py': 'from sqlalchemy import func\nfrom werkzeug.security import (\n    generate_password_hash,\n    check_password_hash\n)\n\nfrom app.extensions import db\n\n\nclass User(db.Model):\n\n    __tablename__ = "users"\n\n    id = db.Column(\n        db.Integer,\n        primary_key=True\n    )\n\n    restaurant_id = db.Column(\n        db.Integer,\n        db.ForeignKey("restaurants.id"),\n        nullable=False\n    )\n\n    full_name = db.Column(\n        db.String(150),\n        nullable=False\n    )\n\n    email = db.Column(\n        db.String(150),\n        nullable=False,\n        unique=True,\n        index=True\n    )\n\n    password_hash = db.Column(\n        db.String(255),\n        nullable=False\n    )\n\n    role = db.Column(\n        db.String(20),\n        nullable=False,\n        default="MANAGER"\n    )\n\n    is_active = db.Column(\n        db.Boolean,\n        nullable=False,\n        default=True\n    )\n\n    created_at = db.Column(\n        db.DateTime(timezone=True),\n        server_default=func.now(),\n        nullable=False\n    )\n\n    restaurant = db.relationship("Restaurant")\n\n    def set_password(self, password):\n        self.password_hash = generate_password_hash(password)\n\n    def check_password(self, password):\n        return check_password_hash(\n            self.password_hash,\n            password\n        )\n\n    def to_dict(self):\n        return {\n            "id": self.id,\n            "restaurant_id": self.restaurant_id,\n            "full_name": self.full_name,\n            "email": self.email,\n            "role": self.role,\n            "is_active": self.is_active\n        }\n\n    __table_args__ = (\n        db.CheckConstraint(\n            "role IN (\'OWNER\', \'MANAGER\')",\n            name="ck_user_role"\n        ),\n    )\n', 'app/services/auth_service.py': 'from functools import wraps\n\nfrom flask import jsonify\nfrom flask_jwt_extended import (\n    jwt_required,\n    get_jwt_identity,\n    create_access_token\n)\n\nfrom app.extensions import db\nfrom app.models.user import User\n\n\ndef authenticate_user(email, password):\n\n    email = email.strip().lower()\n\n    user = db.session.execute(\n        db.select(User).where(User.email == email)\n    ).scalar_one_or_none()\n\n    if user is None:\n        return None\n\n    if not user.is_active:\n        return None\n\n    if not user.check_password(password):\n        return None\n\n    return user\n\n\ndef generate_token(user):\n\n    return create_access_token(\n        identity=str(user.id)\n    )\n\n\ndef get_current_user():\n\n    user_id = get_jwt_identity()\n\n    try:\n        return db.session.get(User, int(user_id))\n\n    except (ValueError, TypeError):\n        return None\n\n\ndef role_required(*allowed_roles):\n\n    def decorator(function):\n\n        @wraps(function)\n        @jwt_required()\n        def wrapper(*args, **kwargs):\n\n            user = get_current_user()\n\n            if user is None or not user.is_active:\n                return jsonify({\n                    "status": "error",\n                    "message": "Invalid or inactive user"\n                }), 401\n\n            if user.role not in allowed_roles:\n                return jsonify({\n                    "status": "error",\n                    "message": "Permission denied"\n                }), 403\n\n            return function(*args, **kwargs)\n\n        return wrapper\n\n    return decorator\n', 'app/api/v1/auth.py': 'from flask import Blueprint, request, jsonify\n\nfrom app.services.auth_service import (\n    authenticate_user,\n    generate_token,\n    get_current_user,\n    role_required\n)\n\n\nauth_bp = Blueprint(\n    "auth",\n    __name__,\n    url_prefix="/auth"\n)\n\n\n@auth_bp.route("/login", methods=["POST"])\ndef login():\n\n    data = request.get_json(silent=True)\n\n    if not isinstance(data, dict):\n        return jsonify({\n            "status": "error",\n            "message": "Valid JSON body is required"\n        }), 400\n\n    email = data.get("email")\n    password = data.get("password")\n\n    if (\n        not isinstance(email, str)\n        or not isinstance(password, str)\n        or not email.strip()\n        or not password\n    ):\n        return jsonify({\n            "status": "error",\n            "message": "Email and password are required"\n        }), 400\n\n    user = authenticate_user(email, password)\n\n    if user is None:\n        return jsonify({\n            "status": "error",\n            "message": "Invalid email or password"\n        }), 401\n\n    token = generate_token(user)\n\n    return jsonify({\n        "status": "success",\n        "message": "Login successful",\n        "access_token": token,\n        "user": user.to_dict()\n    }), 200\n\n\n@auth_bp.route("/me", methods=["GET"])\n@role_required("OWNER", "MANAGER")\ndef me():\n\n    user = get_current_user()\n\n    return jsonify({\n        "status": "success",\n        "user": user.to_dict()\n    }), 200\n\n\n@auth_bp.route("/owner-check", methods=["GET"])\n@role_required("OWNER")\ndef owner_check():\n\n    return jsonify({\n        "status": "success",\n        "message": "Owner access verified"\n    }), 200\n', 'create_admin.py': 'from getpass import getpass\n\nfrom app import create_app\nfrom app.extensions import db\nfrom app.models import Restaurant, User\n\n\napp = create_app()\n\n\ndef create_admin():\n\n    restaurant = db.session.execute(\n        db.select(Restaurant)\n    ).scalars().first()\n\n    if restaurant is None:\n        print("Run seed.py before creating the owner.")\n        return\n\n    name = input("Full name: ").strip()\n    email = input("Email: ").strip().lower()\n\n    if not name or "@" not in email:\n        print("Enter a valid name and email.")\n        return\n\n    existing_user = db.session.execute(\n        db.select(User).where(User.email == email)\n    ).scalar_one_or_none()\n\n    if existing_user:\n        print("A user with this email already exists.")\n        return\n\n    password = getpass("Password: ")\n    confirm = getpass("Confirm password: ")\n\n    if len(password) < 12:\n        print("Password must contain at least 12 characters.")\n        return\n\n    if password != confirm:\n        print("Passwords do not match.")\n        return\n\n    user = User(\n        restaurant_id=restaurant.id,\n        full_name=name,\n        email=email,\n        role="OWNER"\n    )\n\n    user.set_password(password)\n\n    try:\n        db.session.add(user)\n        db.session.commit()\n\n        print("Owner account created successfully!")\n        print(f"Email: {user.email}")\n        print(f"Role: {user.role}")\n\n    except Exception:\n        db.session.rollback()\n        raise\n\n\nif __name__ == "__main__":\n\n    with app.app_context():\n        create_admin()\n'}
for name, content in new_files.items():
    path = root / name
    if path.exists() and path.read_text(encoding='utf-8-sig').strip():
        raise SystemExit(f'{name} already exists; review before continuing.')
    changes[path] = content

def read(name):
    return (root / name).read_text(encoding='utf-8-sig')

def append_line(name, line):
    content = read(name)
    if line not in content.splitlines():
        changes[root / name] = content.rstrip() + '\n' + line + '\n'

append_line('app/models/__init__.py', 'from .user import User')
ext = read('app/extensions.py')
if 'jwt = JWTManager()' not in ext:
    changes[root / 'app/extensions.py'] = ext.rstrip() + '\n\nfrom flask_jwt_extended import JWTManager\njwt = JWTManager()\n'
api = read('app/api/v1/__init__.py')
if 'api_v1_bp.register_blueprint(auth_bp)' not in api:
    changes[root / 'app/api/v1/__init__.py'] = api.rstrip() + '\n\nfrom .auth import auth_bp\napi_v1_bp.register_blueprint(auth_bp)\n'
factory = read('app/__init__.py')
if 'jwt.init_app(app)' not in factory:
    factory, count = re.subn(r'(?m)^( +)(app.register_blueprint\(api_v1_bp\))', r'\1jwt.init_app(app)\n\1\2', factory, count=1)
    if count != 1:
        raise SystemExit('App factory differs from expected structure; no changes written.')
    changes[root / 'app/__init__.py'] = 'from app.extensions import jwt\n' + factory
config = read('config.py')
if 'JWT_SECRET_KEY' not in config:
    tree = ast.parse(config)
    cls = next((n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'Config'), None)
    if cls is None:
        raise SystemExit('Config class not found; no changes written.')
    lines = config.splitlines(keepends=True)
    lines.insert(cls.end_lineno, '\n    JWT_SECRET_KEY = os.environ["JWT_SECRET_KEY"]\n    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=1)\n    JWT_TOKEN_LOCATION = ["headers"]\n')
    changes[root / 'config.py'] = 'import os\nfrom datetime import timedelta\n' + ''.join(lines)
for path, content in changes.items():
    compile(content, str(path), 'exec')
env = root.parent / '.env'
if not env.is_file():
    raise SystemExit('Root .env missing; no changes written.')
existing = env.read_text(encoding='utf-8-sig')
if not re.search(r'(?m)^JWT_SECRET_KEY\s*=', existing):
    with env.open('a', encoding='utf-8') as f:
        f.write('\nJWT_SECRET_KEY=' + secrets.token_hex(32) + '\n')
for path, content in changes.items():
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        backup = path.with_name(path.name + '.auth-backup')
        if not backup.exists():
            backup.write_bytes(path.read_bytes())
    path.write_text(content, encoding='utf-8')
    print('Updated:', path.relative_to(root))
print('Authentication files installed. Run migration next.')
