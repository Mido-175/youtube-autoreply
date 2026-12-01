"""One-time: sign in with Google (the owner does this) and save the refresh token.
Usage: python get_token.py client_secret.json
Opens the browser; after you allow access, writes refresh_token.txt next to this file.
Never commit client_secret.json or refresh_token.txt (see .gitignore).
"""
import http.server, json, sys, urllib.parse, urllib.request, webbrowser, secrets

cfg = json.load(open(sys.argv[1]))
c = cfg.get("installed") or cfg.get("web")
PORT = 8765
redirect = f"http://127.0.0.1:{PORT}/"
state = secrets.token_urlsafe(16)
url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
    "client_id": c["client_id"], "redirect_uri": redirect, "response_type": "code",
    "scope": "https://www.googleapis.com/auth/youtube.force-ssl",
    "access_type": "offline", "prompt": "consent", "state": state})
got = {}
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        if q.get("state", [""])[0] == state and "code" in q:
            got["code"] = q["code"][0]
            msg = "OK - you can close this tab."
        else:
            msg = "Error - wrong or missing code."
        self.send_response(200); self.send_header("Content-Type", "text/plain; charset=utf-8"); self.end_headers()
        self.wfile.write(msg.encode())
    def log_message(self, *a): pass
srv = http.server.HTTPServer(("127.0.0.1", PORT), H)
print("Opening browser for Google sign-in ...")
open(__import__("os").environ["TEMP"] + "\oauth_url.txt", "w").write(url)
webbrowser.open(url)
while "code" not in got:
    srv.handle_request()
data = urllib.parse.urlencode({"code": got["code"], "client_id": c["client_id"], "client_secret": c["client_secret"],
                               "redirect_uri": redirect, "grant_type": "authorization_code"}).encode()
tok = json.loads(urllib.request.urlopen("https://oauth2.googleapis.com/token", data).read())
if "refresh_token" not in tok:
    sys.exit("No refresh token returned. Remove the app's access at myaccount.google.com/permissions and run again.")
import subprocess
# straight into GitHub secrets: never printed, never written to disk
for name, val in (("YT_REFRESH_TOKEN", tok["refresh_token"]), ("YT_CLIENT_ID", c["client_id"]), ("YT_CLIENT_SECRET", c["client_secret"])):
    subprocess.run(["gh", "secret", "set", name, "-R", "Mido-175/youtube-autoreply"], input=val.encode(), check=True)
print("Secrets saved in GitHub. Now delete client_secret*.json from Downloads.")
