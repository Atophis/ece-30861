import flask
from flask import send_file
from io import BytesIO
import json
from pathlib import Path
import tempfile
import time

from detection import detect_watermark_bytes
from tester_runner import (
    ALL_RUN_TIMEOUT, FINAL_STATUS_GRACE, TesterBusyError, get_tester_run, start_tester_run,
)
from watermark import SUPPORTED_EXTENSIONS, WatermarkError, watermark_bytes
from watermark_progress import WatermarkProgress

app = flask.Flask(__name__, static_folder="assets", static_url_path="/assets")
# Expand report arrays so every test is on separate lines in production too.
app.json.compact = False
# Accept a full 500 MiB file plus 1 MiB for multipart form data. Keep the
# request limit in sync with the Elastic Beanstalk nginx configuration.
app.config["MAX_FILE_SIZE"] = 500 * 1024 * 1024
app.config["MAX_CONTENT_LENGTH"] = app.config["MAX_FILE_SIZE"] + 1024 * 1024
app.config["WATERMARK_PROGRESS_ROOT"] = Path(tempfile.gettempdir()) / "ece30861-watermark-progress"

# The application currently holds one processed upload at a time.
temp_file = None
original_name = None


def _progress_json(payload, status=200):
    response = flask.jsonify(payload)
    response.status_code = status
    response.cache_control.no_store = True
    return response


@app.errorhandler(413)
def upload_too_large(_error):
    limit_mib = app.config["MAX_FILE_SIZE"] / (1024 * 1024)
    message = f"Upload too large. The maximum file size is {limit_mib:g} MiB."
    if "X-Watermark-Job" in flask.request.headers:
        return _progress_json({"message": message}, 413)
    return (
        message + " Choose a smaller file and try again.",
        413,
        {"Content-Type": "text/plain; charset=utf-8"},
    )


def _read_uploaded_file(upload):
    limit = app.config["MAX_FILE_SIZE"]
    data = upload.read(limit + 1)
    if len(data) > limit:
        flask.abort(413)
    return data


@app.get("/insert")
@app.route("/", methods=["GET", "POST"])
def start():
    return flask.redirect(flask.url_for("system"))


@app.route("/system", methods=["GET"])
def system():
    return flask.render_template("system.html")


@app.route("/detection", methods=["GET", "POST"])
def detection():
    if flask.request.method == "GET":
        return flask.render_template("detectionMode.html")

    files = flask.request.files.getlist("user-file")
    if len(files) != 1 or not files[0].filename:
        return flask.render_template(
            "detectionMode.html", error="Please upload exactly one file to check."
        ), 400

    file = files[0]
    if Path(file.filename).suffix.lower() not in SUPPORTED_EXTENSIONS:
        return flask.render_template(
            "detectionMode.html",
            error="Unsupported file type. Choose one of the supported formats listed above.",
        ), 400

    try:
        detected = detect_watermark_bytes(_read_uploaded_file(file), file.filename)
    except WatermarkError as exc:
        app.logger.warning("Watermark detection failed: %s", exc)
        return flask.render_template(
            "detectionMode.html",
            error="Unable to check this file. Please choose a valid file in a supported format.",
        ), 400

    endpoint = "watermark_found" if detected else "watermark_not_found"
    return flask.redirect(flask.url_for(endpoint), code=303)


@app.route("/detection/found", methods=["GET"])
def watermark_found():
    return flask.render_template("watermarkFound.html")


@app.route("/detection/not-found", methods=["GET"])
def watermark_not_found():
    return flask.render_template("watermarkNotFound.html")


@app.route("/tester", methods=["GET"])
def tester_mode():
    run = None
    run_id = flask.request.args.get("run")
    if run_id:
        try:
            run = get_tester_run(run_id)
        except (ValueError, FileNotFoundError):
            flask.abort(404)
    response = flask.make_response(flask.render_template("testerMode.html", run=run))
    response.cache_control.no_store = True
    return response


@app.route("/tester/run", methods=["POST"])
def tester_run():
    mode = flask.request.form.get("mode", "full")
    if mode not in {"full", "quick"}:
        return flask.render_template(
            "testerMode.html", run=None, error="Choose full or quick tester mode."
        ), 400
    try:
        run_id = start_tester_run(mode)
    except TesterBusyError as exc:
        return flask.render_template("testerMode.html", run=None, error=str(exc)), 409
    except (OSError, RuntimeError):
        app.logger.exception("Unable to start the automatic tester")
        return flask.render_template(
            "testerMode.html", run=None,
            error="The tester could not start. Try again shortly and check the server logs if it continues.",
        ), 503
    return flask.redirect(flask.url_for("tester_mode", run=run_id), code=303)


def _stream_tester_result(run_id):
    # Standalone JSON permits leading whitespace. Each chunk keeps idle
    # intermediaries active while the worker saves the terminal report.
    yield "\n"
    deadline = time.monotonic() + ALL_RUN_TIMEOUT + FINAL_STATUS_GRACE
    message = "The tester did not complete in time."
    while time.monotonic() < deadline:
        try:
            run = get_tester_run(run_id)
        except (OSError, ValueError, KeyError):
            app.logger.exception("Unable to read the all-tests result")
            message = "The tester result could not be retrieved."
            break
        if run.get("mode") != "all":
            message = "The tester returned an unexpected run."
            break
        if run.get("status") in {"passed", "failed", "error"}:
            yield json.dumps(run, indent=2) + "\n"
            return
        if run.get("status") != "running":
            message = "The tester returned an unexpected status."
            break
        time.sleep(min(5, max(0, deadline - time.monotonic())))
        yield "\n"
    yield json.dumps({
        "id": run_id, "mode": "all", "status": "error", "message": message, "report": None,
    }, indent=2) + "\n"


@app.post("/tester/run-all")
def tester_run_all():
    if flask.request.query_string or flask.request.content_length or flask.request.stream.read(1):
        return _progress_json({"message": "Send an empty POST without query parameters."}, 400)
    try:
        run_id = start_tester_run("all")
    except TesterBusyError as exc:
        return _progress_json({"message": str(exc)}, 409)
    except (OSError, RuntimeError):
        app.logger.exception("Unable to start the all-tests run")
        return _progress_json({"message": "The tester could not start."}, 503)
    response = flask.Response(_stream_tester_result(run_id), mimetype="application/json")
    response.headers["X-Accel-Buffering"] = "no"
    response.cache_control.no_store = True
    response.cache_control.no_transform = True
    return response


@app.route("/tester/report/<run_id>", methods=["GET"])
def tester_report(run_id):
    try:
        run = get_tester_run(run_id)
    except (ValueError, FileNotFoundError):
        flask.abort(404)
    response = flask.jsonify(run)
    response.headers["Content-Disposition"] = f'attachment; filename="tester-{run_id}.json"'
    response.cache_control.no_store = True
    return response


@app.route("/insert_submit", methods=["POST"])
def submitFile():
    global temp_file, original_name
    job_id = flask.request.headers.get("X-Watermark-Job")
    job = None
    if job_id is None:
        # A failed standard form upload clears its previous download.
        temp_file = None
        original_name = None
    else:
        try:
            job = WatermarkProgress(app.config["WATERMARK_PROGRESS_ROOT"], job_id)
        except ValueError as exc:
            return _progress_json({"message": str(exc)}, 400)

    files = flask.request.files.getlist("user-file")
    if len(files) != 1 or not files[0].filename:
        message = "Please upload exactly one file."
        return _progress_json({"message": message}, 400) if job else (message, 400)

    file = files[0]
    if Path(file.filename).suffix.lower() not in SUPPORTED_EXTENSIONS:
        if job:
            return _progress_json({"message": "The selected file type cannot be watermarked."}, 400)
        return flask.render_template("unsupportedFile.html"), 400

    if job:
        try:
            job.start()
        except FileExistsError:
            return _progress_json({"message": "This upload was already started. Please try again."}, 409)
        except OSError:
            app.logger.exception("Unable to start watermark progress")
            return _progress_json({"message": "Watermarking could not start. Please try again."}, 503)

    finished = False
    try:
        data = _read_uploaded_file(file)
        if job:
            marked = watermark_bytes(data, file.filename, progress=job.report)
            job.report(98, "Preparing the download")
            filename = file.filename.replace("\\", "/").rsplit("/", 1)[-1]
            job.finish(marked, filename.replace("\r", "").replace("\n", ""))
            finished = True
            return _progress_json({"download_url": flask.url_for("watermark_result", job_id=job_id)})
        marked = watermark_bytes(data, file.filename)
    except WatermarkError as exc:
        if job:
            return _progress_json({"message": str(exc)}, 400)
        return str(exc), 400, {"Content-Type": "text/plain; charset=utf-8"}
    except OSError:
        if not job:
            raise
        app.logger.exception("Unable to save watermarked media")
        return _progress_json({"message": "The download could not be saved. Please try again."}, 503)
    finally:
        if job and not finished:
            job.discard()

    temp_file = marked
    original_name = file.filename
    return flask.render_template("postWatermark.html", file_type=Path(file.filename).suffix)


def _watermark_job(job_id):
    try:
        job = WatermarkProgress(app.config["WATERMARK_PROGRESS_ROOT"], job_id)
        return job, job.status()
    except (ValueError, FileNotFoundError):
        flask.abort(404)


@app.get("/watermark-progress/<job_id>")
def watermark_status(job_id):
    _, status = _watermark_job(job_id)
    return _progress_json({"percent": status["percent"], "message": status["message"]})


@app.get("/watermark-progress/<job_id>/download")
def watermark_result(job_id):
    job, status = _watermark_job(job_id)
    if status["percent"] != 100:
        flask.abort(404)
    response = send_file(job.result, as_attachment=True, download_name=status["filename"])
    response.cache_control.no_store = True
    return response


@app.route("/download", methods=["GET"])
def download():
    if temp_file is None:
        return "Upload and watermark a file before downloading.", 400
    return send_file(
        BytesIO(temp_file),
        as_attachment=True,
        download_name=original_name,
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("application:app", host="0.0.0.0", port=8000)
