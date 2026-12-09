
import os
import secrets
import sqlite3
import time
from pathlib import Path

from flask import (
    Flask,
    abort,
    render_template_string,
    request,
    send_file,
    url_for,
)
from werkzeug.utils import secure_filename

UPLOAD_FOLDER = Path(
    os.environ.get("DROPIT_UPLOAD_DIR", "/opt/dropit/uploads")
)
DATA_FOLDER = Path(os.environ.get("DROPIT_DATA_DIR", "/opt/dropit/data"))
DATABASE = DATA_FOLDER / "dropit.db"

LINK_VALIDITY = 24 * 60 * 60
MAX_FILE_SIZE = 25 * 1024 * 1024

UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)
DATA_FOLDER.mkdir(parents=True, exist_ok=True)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_FILE_SIZE


def get_db():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    return connection


def init_db():
    with get_db() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                original_filename TEXT NOT NULL,
                stored_filename TEXT NOT NULL UNIQUE,
                token TEXT NOT NULL UNIQUE,
                uploaded_at INTEGER NOT NULL,
                expires_at INTEGER NOT NULL
            )
        """)
        db.commit()


def cleanup_expired_files():
    now = int(time.time())

    with get_db() as db:
        expired = db.execute(
            "SELECT id, stored_filename FROM files WHERE expires_at <= ?",
            (now,),
        ).fetchall()

        for record in expired:
            file_path = UPLOAD_FOLDER / record["stored_filename"]

            try:
                file_path.unlink(missing_ok=True)
            except OSError:
                app.logger.exception(
                    "Could not delete expired file: %s",
                    file_path,
                )
                continue

            db.execute("DELETE FROM files WHERE id = ?", (record["id"],))

        db.commit()


PAGE = """
<!doctype html>
<html>
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>DropIt - Temporary File Sharing</title>
    <style>
        body {
            font-family: sans-serif;
            max-width: 650px;
            margin: 40px auto;
            padding: 0 15px;
            background: #f4f6f8;
        }
        .card {
            background: white;
            padding: 22px;
            border-radius: 10px;
            margin-bottom: 20px;
        }
        input, button {
            padding: 10px;
            margin-top: 10px;
        }
        .share-link {
            width: 95%;
            box-sizing: border-box;
        }
        .file {
            padding: 12px 0;
            border-bottom: 1px solid #ddd;
        }
        .expiry {
            color: #666;
            font-size: 13px;
        }
    </style>
</head>
<body>
    <h1>DropIt</h1>
    <p>Share files using temporary download links.</p>

    {% if share_url %}
    <div class="card">
        <h2>Your download link is ready</h2>
        <input class="share-link" id="shareLink"
               value="{{ share_url }}" readonly>
        <button onclick="copyLink()">Copy link</button>
        <p class="expiry">This link expires 24 hours after upload.</p>
        <p id="copyStatus"></p>
    </div>
    {% endif %}

    <div class="card">
        <h2>Upload a file</h2>
        <form action="/upload" method="post"
              enctype="multipart/form-data">
            <input type="file" name="file" required>
            <br>
            <button type="submit">Upload and generate link</button>
        </form>
        <p class="expiry">Maximum file size: 25 MB</p>
    </div>

    <div class="card">
        <h2>Active shared files</h2>
        {% for file in files %}
            <div class="file">
                <strong>{{ file.original_filename }}</strong>
                <br>
                <a href="{{ url_for('download', token=file.token) }}">
                    Download
                </a>
                <p class="expiry">
                    Expires: {{ file.expires_at }}
                </p>
            </div>
        {% else %}
            <p>No active shared files.</p>
        {% endfor %}
    </div>

    <script>
        function copyLink() {
            const link = document.getElementById("shareLink");
            link.select();
            link.setSelectionRange(0, 99999);
            navigator.clipboard.writeText(link.value);
            document.getElementById("copyStatus").textContent =
                "Link copied!";
        }
    </script>
</body>
</html>
"""


@app.route("/")
def index():
    cleanup_expired_files()

    with get_db() as db:
        files = db.execute(
            """
            SELECT original_filename, token, expires_at
            FROM files
            WHERE expires_at > ?
            ORDER BY uploaded_at DESC
            """,
            (int(time.time()),),
        ).fetchall()

    formatted_files = [
        {
            "original_filename": row["original_filename"],
            "token": row["token"],
            "expires_at": time.strftime(
                "%Y-%m-%d %H:%M:%S UTC",
                time.gmtime(row["expires_at"]),
            ),
        }
        for row in files
    ]

    return render_template_string(
        PAGE,
        files=formatted_files,
        share_url=None,
    )


@app.route("/upload", methods=["POST"])
def upload():
    cleanup_expired_files()

    uploaded_file = request.files.get("file")

    if not uploaded_file or not uploaded_file.filename:
        abort(400, "No file selected.")

    original_filename = secure_filename(uploaded_file.filename)

    if not original_filename:
        abort(400, "Invalid filename.")

    stored_filename = secrets.token_hex(16)
    token = secrets.token_urlsafe(32)

    uploaded_at = int(time.time())
    expires_at = uploaded_at + LINK_VALIDITY

    file_path = UPLOAD_FOLDER / stored_filename

    uploaded_file.save(file_path)

    try:
        with get_db() as db:
            db.execute(
                """
                INSERT INTO files (
                    original_filename,
                    stored_filename,
                    token,
                    uploaded_at,
                    expires_at
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    original_filename,
                    stored_filename,
                    token,
                    uploaded_at,
                    expires_at,
                ),
            )
            db.commit()
    except Exception:
        file_path.unlink(missing_ok=True)
        raise

    cleanup_expired_files()

    with get_db() as db:
        files = db.execute(
            """
            SELECT original_filename, token, expires_at
            FROM files
            WHERE expires_at > ?
            ORDER BY uploaded_at DESC
            """,
            (int(time.time()),),
        ).fetchall()

    formatted_files = [
        {
            "original_filename": row["original_filename"],
            "token": row["token"],
            "expires_at": time.strftime(
                "%Y-%m-%d %H:%M:%S UTC",
                time.gmtime(row["expires_at"]),
            ),
        }
        for row in files
    ]

    share_url = url_for(
        "download",
        token=token,
        _external=True,
    )

    return render_template_string(
        PAGE,
        files=formatted_files,
        share_url=share_url,
    )

@app.route("/download/<token>")
def download(token):
    with get_db() as db:
        record = db.execute(
            """
            SELECT original_filename, stored_filename, expires_at
            FROM files
            WHERE token = ?
            """,
            (token,),
        ).fetchone()

    if record is None:
        abort(404, "This download link is invalid.")

    if record["expires_at"] <= int(time.time()):
        cleanup_expired_files()
        abort(410, "This download link has expired.")

    file_path = UPLOAD_FOLDER / record["stored_filename"]

    if not file_path.is_file():
        abort(404, "The requested file is unavailable.")

    return send_file(
        file_path,
        as_attachment=True,
        download_name=record["original_filename"],
    )

@app.route("/health")
def health():
    return {"status": "ok"}


init_db()

