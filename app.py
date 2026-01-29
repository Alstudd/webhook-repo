import os
from datetime import datetime, timezone
from typing import Any, Dict, List
from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request
from pymongo import MongoClient, DESCENDING
from pymongo.collection import Collection

# Load environment variables from .env file if it exists
load_dotenv()

def create_app() -> Flask:
    """
    Application factory for the webhook receiver.

    This Flask app exposes:
    - POST `/webhook/github`  : receives events from GitHub Actions / webhooks
    - GET `/api/events`       : returns latest events for the UI (polling)
    - GET `/`                 : simple UI that polls every 15 seconds
    """

    app = Flask(__name__, template_folder="templates", static_folder="static")

    mongo_uri = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
    mongo_db_name = os.getenv("MONGODB_DB_NAME", "main_db")
    mongo_collection_name = os.getenv("MONGODB_COLLECTION_NAME", "events")

    client = MongoClient(mongo_uri)
    db = client[mongo_db_name]
    events_collection: Collection = db[mongo_collection_name]

    @app.route("/", methods=["GET"])
    def index() -> Any:
        """
        Serve the main UI.

        The UI itself will call `/api/events` every 15 seconds using JavaScript.
        """

        return render_template("index.html")

    @app.route("/webhook/github", methods=["POST"])
    def github_webhook() -> Any:
        """
        Receive events posted by the GitHub Action.

        Expected JSON payload (already normalized by the action-repo workflow):
        {
            "request_id": "<commit_sha_or_pr_id>",
            "author": "<github_username>",
            "action": "PUSH" | "PULL_REQUEST" | "MERGE",
            "from_branch": "<source_branch_or_empty>",
            "to_branch": "<target_branch>",
            "timestamp": "<ISO-8601 UTC string>"
        }
        """

        payload: Dict[str, Any] = request.get_json(silent=True) or {}

        required_fields = [
            "request_id",
            "author",
            "action",
            "from_branch",
            "to_branch",
            "timestamp",
        ]

        missing = [field for field in required_fields if field not in payload]
        if missing:
            return (
                jsonify(
                    {
                        "status": "error",
                        "message": f"Missing required fields: {', '.join(missing)}",
                    }
                ),
                400,
            )

        try:
            # Validate and normalize timestamp to a strict ISO-8601 UTC string.
            # We accept any ISO-ish format that Python can parse and then
            # convert it to our canonical representation.
            raw_ts = payload["timestamp"]
            parsed = datetime.fromisoformat(raw_ts.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            else:
                parsed = parsed.astimezone(timezone.utc)
            normalized_ts = parsed.isoformat().replace("+00:00", "Z")
        except Exception:
            return (
                jsonify(
                    {
                        "status": "error",
                        "message": "Invalid timestamp format. Expecting ISO 8601.",
                    }
                ),
                400,
            )

        document = {
            "request_id": str(payload["request_id"]),
            "author": str(payload["author"]),
            "action": str(payload["action"]).upper(),
            "from_branch": str(payload.get("from_branch", "")),
            "to_branch": str(payload.get("to_branch", "")),
            # Store as string (per spec) but in a consistent format for
            # correct lexical ordering and easy client-side parsing.
            "timestamp": normalized_ts,
            # Extra metadata field that is useful for debugging / manual queries.
            "received_at": datetime.now(tz=timezone.utc),
        }

        events_collection.insert_one(document)

        return jsonify({"status": "ok"}), 201

    @app.route("/api/events", methods=["GET"])
    def list_events() -> Any:
        """
        Return recent events for the UI.

        Query parameters:
        - since: ISO-8601 timestamp (UTC). If provided, only events with
                 `timestamp` strictly greater than this value are returned.
                 This ensures we don't resend already displayed items
                 that fall outside the client's polling window.
        - limit: maximum number of events to return (default 20, max 100).
        """

        since = request.args.get("since")
        limit_param = request.args.get("limit", "20")

        try:
            limit = max(1, min(100, int(limit_param)))
        except ValueError:
            limit = 20

        query: Dict[str, Any] = {}

        if since:
            try:
                # Validate the "since" parameter but don't store it.
                parsed_since = datetime.fromisoformat(since.replace("Z", "+00:00"))
                if parsed_since.tzinfo is None:
                    parsed_since = parsed_since.replace(tzinfo=timezone.utc)
                normalized_since = parsed_since.isoformat().replace("+00:00", "Z")
                query["timestamp"] = {"$gt": normalized_since}
            except Exception:
                # Treat invalid "since" as if it wasn't provided.
                pass

        cursor = (
            events_collection.find(query)
            .sort("timestamp", DESCENDING)
            .limit(limit)
        )

        events: List[Dict[str, Any]] = []
        for doc in cursor:
            doc["_id"] = str(doc["_id"])
            # Ensure `timestamp` is a plain string.
            doc["timestamp"] = str(doc.get("timestamp"))
            events.append(doc)

        # We sort descending in Mongo for performance but the UI typically
        # expects newest at the top. To keep that contract clear we keep the
        # descending order here. The client can reorder if needed.
        return jsonify({"events": events})

    return app


if __name__ == "__main__":
    # For local development only. In production, use a proper WSGI server.
    flask_app = create_app()
    flask_app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), debug=True)
