import json

from flask import Blueprint, request, jsonify

from app.extensions import db
from app.models import ImportBatch

from app.services.auth_service import (
    role_required,
    get_current_user
)

from app.services.import_service import (
    process_import,
    ImportError
)


imports_bp = Blueprint(
    "imports",
    __name__,
    url_prefix="/imports"
)


def handle_upload(preview=False):

    user = get_current_user()

    file = request.files.get("file")

    source = request.form.get(
        "source", ""
    ).strip().upper()

    if file is None or not file.filename:

        return jsonify({
            "status": "error",
            "message": "File is required"
        }), 400

    if not source:

        return jsonify({
            "status": "error",
            "message": "Sales channel is required"
        }), 400

    try:

        mapping = json.loads(
            request.form.get("mapping", "{}")
        )

        result = process_import(
            file=file,
            channel_code=source,
            user=user,
            mapping=mapping,
            preview=preview
        )

        return jsonify({
            "status": "success",
            "data": result
        }), 200 if preview else 201

    except (ImportError, json.JSONDecodeError) as error:

        db.session.rollback()

        return jsonify({
            "status": "error",
            "message": str(error)
        }), 400


@imports_bp.route("/preview", methods=["POST"])
@role_required("OWNER", "MANAGER")
def preview_import():

    return handle_upload(preview=True)


@imports_bp.route("/sales", methods=["POST"])
@role_required("OWNER", "MANAGER")
def import_sales():

    return handle_upload(preview=False)


@imports_bp.route("/history", methods=["GET"])
@role_required("OWNER", "MANAGER")
def import_history():

    user = get_current_user()

    batches = db.session.execute(
        db.select(ImportBatch)
        .where(
            ImportBatch.restaurant_id == user.restaurant_id
        )
        .order_by(
            ImportBatch.created_at.desc(),
            ImportBatch.id.desc()
        )
        .limit(100)
    ).scalars().all()

    return jsonify({
        "status": "success",
        "data": [
            {
                "id": batch.id,
                "filename": batch.filename,
                "source": batch.source,
                "status": batch.status,
                "total_rows": batch.total_rows,
                "imported_orders": batch.imported_orders,
                "rejected_orders": batch.rejected_orders,
                "duplicate_orders": batch.duplicate_orders,
                "created_at": batch.created_at.isoformat()
            }
            for batch in batches
        ]
    })


@imports_bp.route(
    "/history/<int:batch_id>",
    methods=["GET"]
)
@role_required("OWNER", "MANAGER")
def get_import_details(batch_id):

    user = get_current_user()

    batch = db.session.get(ImportBatch, batch_id)

    if (
        batch is None
        or batch.restaurant_id != user.restaurant_id
    ):

        return jsonify({
            "status": "error",
            "message": "Import batch not found"
        }), 404

    return jsonify({
        "status": "success",
        "data": {
            "id": batch.id,
            "filename": batch.filename,
            "source": batch.source,
            "status": batch.status,
            "total_rows": batch.total_rows,
            "imported_orders": batch.imported_orders,
            "rejected_orders": batch.rejected_orders,
            "duplicate_orders": batch.duplicate_orders,
            "errors": batch.errors,
            "created_at": batch.created_at.isoformat()
        }
    })
