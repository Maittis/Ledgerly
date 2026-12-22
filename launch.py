"""Optional demo during provisioning. A configured database always takes priority."""
import os
from pathlib import Path

from flask import Flask, send_file
from waitress import serve


def application():
    if os.environ.get("DATABASE_URL") or os.environ.get("LEDGERLY_PREVIEW") != "1":
        from server import app
        return app

    preview = Flask(__name__, static_folder=None)

    @preview.get("/")
    def home():
        return send_file(Path(__file__).with_name("demo.html"), max_age=0)

    @preview.get("/healthz")
    def health():
        return {"ok": True, "mode": "demo"}

    return preview


if __name__ == "__main__":
    serve(application(), host="0.0.0.0", port=int(os.getenv("PORT", "8080")))
