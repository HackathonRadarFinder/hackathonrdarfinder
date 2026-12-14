import threading, http.server, socketserver
from app.core.database import SessionLocal
from app.services.job_ingestion import run_job_ingestion_cycle

html = b'<html><body><a href="/jobs/junior-python-dev">Junior Python Developer Fresher</a></body></html>'

class Handler(http.server.BaseHTTPRequestHandler):
def do_GET(self):
    self.send_response(200)
    self.send_header("Content-Type", "text/html")
    self.end_headers()
    self.wfile.write(html)
def log_message(self, *args):
    pass

httpd = socketserver.TCPServer(("127.0.0.1", 0), Handler)
port = httpd.server_address[1]
threading.Thread(target=httpd.serve_forever, daemon=True).start()

db = SessionLocal()
print(run_job_ingestion_cycle(db, [{"name": "local_test", "url": f"http://127.0.0.1:{port}/careers"}]))
httpd.shutdown()
