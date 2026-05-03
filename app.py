from dotenv import load_dotenv
load_dotenv()

from flask import Flask, send_from_directory
from flask_cors import CORS
from routes.incidents import incidents_bp
from routes.responders import responders_bp
from routes.users import users_bp
from routes.reports import reports_bp


def create_app():
    app = Flask(__name__, static_folder="static")
    CORS(app)

    app.config["SECRET_KEY"] = "replace-with-env-variable"
    app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0

    app.register_blueprint(incidents_bp,  url_prefix="/api/v1/incidents")
    app.register_blueprint(responders_bp, url_prefix="/api/v1/responders")
    app.register_blueprint(users_bp,      url_prefix="/api/v1/users")
    app.register_blueprint(reports_bp,    url_prefix="/api/v1/reports")

    @app.route("/admin")
    def admin():
        return send_from_directory("static", "admin-dashboard.html")

    @app.errorhandler(404)
    def not_found(e):
        return {"error": "Resource not found"}, 404

    @app.errorhandler(403)
    def forbidden(e):
        return {"error": "Forbidden — insufficient role"}, 403

    @app.errorhandler(401)
    def unauthorized(e):
        return {"error": "Unauthorised — invalid or missing token"}, 401

    return app


if __name__ == "__main__":
    app = create_app()
    app.run(debug=True, port=5000)