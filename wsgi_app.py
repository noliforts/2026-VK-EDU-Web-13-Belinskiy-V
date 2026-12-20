import html
from pathlib import Path
from urllib.parse import parse_qs

BASE_DIR = Path(__file__).resolve().parent
SAMPLE_FILE = BASE_DIR / "static" / "sample.html"


def app(environ, start_response):
    path = environ.get("PATH_INFO", "/")

    # Для замера 2 (отдача статического документа напрямую через gunicorn)
    if path == "/static-doc" and SAMPLE_FILE.is_file():
        body = SAMPLE_FILE.read_bytes()
        start_response(
            "200 OK",
            [("Content-Type", "text/html; charset=utf-8"), ("Content-Length", str(len(body)))],
        )
        return [body]

    method = environ.get("REQUEST_METHOD", "GET")
    get_params = parse_qs(environ.get("QUERY_STRING", ""), keep_blank_values=True)

    try:
        content_length = int(environ.get("CONTENT_LENGTH") or 0)
    except ValueError:
        content_length = 0

    raw_body = environ["wsgi.input"].read(content_length).decode("utf-8", errors="replace") if content_length > 0 else ""
    post_params = parse_qs(raw_body, keep_blank_values=True) if method == "POST" else {}

    lines = [
        "<!DOCTYPE html><html lang='ru'><head><meta charset='utf-8'><title>WSGI</title></head><body>",
        f"<h3>WSGI Info ({html.escape(method)})</h3>",
        f"<p><b>GET:</b> {html.escape(repr(get_params))}</p>",
        f"<p><b>POST:</b> {html.escape(repr(post_params))}</p>",
        "<!-- " + ("x" * 780) + " -->",
        "</body></html>",
    ]
    body = "\n".join(lines).encode("utf-8")

    start_response(
        "200 OK",
        [("Content-Type", "text/html; charset=utf-8"), ("Content-Length", str(len(body)))],
    )
    return [body]
