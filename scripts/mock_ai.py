from http.server import BaseHTTPRequestHandler,HTTPServer
import json
class Handler(BaseHTTPRequestHandler):
 def do_POST(self):
  self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers()
  self.wfile.write(json.dumps({'decision':'escalate','message':'mock server never authorizes HID'}).encode())
HTTPServer(('127.0.0.1',8088),Handler).serve_forever()
