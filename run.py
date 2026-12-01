"""Local development entry point. Production WSGI imports `app` from this file."""

from app import create_app

app = create_app()

if __name__ == "__main__":
    # Bind only to this computer. Keep Flask's interactive debugger disabled by default.
    app.run(host="127.0.0.1", port=5000, debug=False)
