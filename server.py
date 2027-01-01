import base64, json, mimetypes, re, sqlite3, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
ROOT=Path(__file__).resolve().parent
DB=ROOT/"characters.sqlite3"
IMAGES=ROOT/"images"
PORT=8911
def db():
    c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; return c
def setup():
    with db() as c:
        c.execute("CREATE TABLE IF NOT EXISTS characters (code TEXT PRIMARY KEY, slot INTEGER, notes TEXT DEFAULT '', status TEXT DEFAULT 'recorded', updated TEXT DEFAULT CURRENT_TIMESTAMP)")
        c.execute("CREATE TABLE IF NOT EXISTS photos (id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT NOT NULL, filename TEXT NOT NULL UNIQUE, FOREIGN KEY(code) REFERENCES characters(code))")
        c.execute("INSERT OR IGNORE INTO characters(code,slot,notes,status) VALUES(?,?,?,?)",("ped_fr1_cau_692cd266",2,"ปรับใบหน้า NPC; คงทรงผมเดิม • หุ่นเพรียว กล้ามเนื้อ 0","recorded"))
        for f in ["slot02-1.png","slot02-2.png"]:
            if (IMAGES/f).is_file(): c.execute("INSERT OR IGNORE INTO photos(code,filename) VALUES(?,?)",("ped_fr1_cau_692cd266",f))
def rows():
    with db() as c:
        result=[]
        for x in c.execute("SELECT * FROM characters ORDER BY slot,code"):
            d=dict(x); d["photos"]=[r["filename"] for r in c.execute("SELECT filename FROM photos WHERE code=? ORDER BY id",(x["code"],))]
            result.append(d)
        return result
class Handler(BaseHTTPRequestHandler):
    def reply(self,status,data,mime="application/json; charset=utf-8"):
        if not isinstance(data,bytes): data=json.dumps(data,ensure_ascii=False).encode("utf-8")
        self.send_response(status); self.send_header("Content-Type",mime); self.send_header("Content-Length",str(len(data))); self.send_header("X-Content-Type-Options","nosniff"); self.send_header("Cache-Control","no-store"); self.end_headers(); self.wfile.write(data)
    def do_GET(self):
        path=urlparse(self.path).path
        if path=="/api/characters": return self.reply(200,rows())
        if path=="/": return self.reply(200,(ROOT/"index.html").read_bytes(),"text/html; charset=utf-8")
        if path.startswith("/images/"):
            name=path.split("/")[-1]
            if re.fullmatch(r"[A-Za-z0-9_-]+\.(png|jpg|jpeg|webp)",name,re.I):
                f=IMAGES/name
                if f.is_file(): return self.reply(200,f.read_bytes(),mimetypes.guess_type(f)[0] or "application/octet-stream")
        self.reply(404,{"error":"Not found"})
    def do_POST(self):
        if self.path!="/api/characters": return self.reply(404,{"error":"Not found"})
        if self.headers.get("Origin") not in (None,f"http://127.0.0.1:{PORT}",f"http://localhost:{PORT}"):
            return self.reply(403,{"error":"Local access only"})
        try:
            n=int(self.headers.get("Content-Length","0"))
            if not 0<n<=35*1024*1024: raise ValueError("ขนาดไฟล์รวมเกิน 35 MB")
            x=json.loads(self.rfile.read(n)); code=str(x["code"]).strip().lower(); slot=int(x["slot"])
            if not re.fullmatch(r"[a-z0-9_]{3,120}",code) or not 1<=slot<=999: raise ValueError("รหัสหรือลำดับช่องไม่ถูกต้อง")
            notes=str(x.get("notes",""))[:5000]; status=x.get("status","recorded")
            if status not in ("recorded","liked","review","fixed"): raise ValueError("สถานะไม่ถูกต้อง")
            pics=[]
            for p in x.get("photos",[]):
                m=re.fullmatch(r"data:image/(png|jpeg|webp);base64,(.+)",p,re.S)
                if not m: raise ValueError("รองรับ PNG, JPEG, WebP เท่านั้น")
                raw=base64.b64decode(m[2],validate=True)
                if len(raw)>10*1024*1024: raise ValueError("ภาพละไม่เกิน 10 MB")
                typ=m[1]
                if not ((typ=="png" and raw.startswith(b"\x89PNG\r\n\x1a\n")) or (typ=="jpeg" and raw.startswith(b"\xff\xd8")) or (typ=="webp" and raw[:4]==b"RIFF" and raw[8:12]==b"WEBP")): raise ValueError("ไฟล์ภาพไม่ถูกต้อง")
                filename=uuid.uuid4().hex+"."+("jpg" if typ=="jpeg" else typ); pics.append((filename,raw))
            with db() as c:
                c.execute("INSERT INTO characters(code,slot,notes,status) VALUES(?,?,?,?) ON CONFLICT(code) DO UPDATE SET slot=excluded.slot,notes=excluded.notes,status=excluded.status,updated=CURRENT_TIMESTAMP",(code,slot,notes,status))
                for f,raw in pics:
                    (IMAGES/f).write_bytes(raw); c.execute("INSERT INTO photos(code,filename) VALUES(?,?)",(code,f))
            self.reply(200,{"ok":True,"characters":rows()})
        except Exception as e: self.reply(400,{"error":str(e)})
    def log_message(self,*args): pass
if __name__=="__main__":
    setup()
    ThreadingHTTPServer(("127.0.0.1",PORT),Handler).serve_forever()
