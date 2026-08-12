import sqlite3, io, os
from flask import Flask, render_template, request, redirect, url_for, session, send_file, flash
from werkzeug.security import generate_password_hash, check_password_hash
import pandas as pd

app = Flask(__name__)
app.secret_key = "change-this-secret-key"
DB = "pharmacy.db"

CATEGORIES = ["شربت‌ها", "قرص‌ها", "کپسول‌ها", "پمادها", "قطره‌ها", "آمپول‌ها", "سایر"]

def db():
    con=sqlite3.connect(DB); con.row_factory=sqlite3.Row; return con

def init_db():
    con=db()
    con.execute("""CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY, username TEXT UNIQUE, password TEXT NOT NULL)""")
    con.execute("""CREATE TABLE IF NOT EXISTS medicines(
        id INTEGER PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL,
        shelf TEXT, quantity INTEGER DEFAULT 0, min_quantity INTEGER DEFAULT 5,
        expiry TEXT, supplier TEXT, notes TEXT)""")
    con.execute("""CREATE TABLE IF NOT EXISTS purchase_requests(
        id INTEGER PRIMARY KEY, medicine_id INTEGER, amount INTEGER,
        status TEXT DEFAULT 'در انتظار', created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(medicine_id) REFERENCES medicines(id))""")
    con.commit(); con.close()

@app.route("/")
def index():
    if "user" not in session: return redirect(url_for("login"))
    con=db()
    meds=con.execute("SELECT * FROM medicines ORDER BY expiry").fetchall()
    low=con.execute("SELECT * FROM medicines WHERE quantity <= min_quantity ORDER BY quantity").fetchall()
    con.close()
    return render_template("dashboard.html", meds=meds, low=low, categories=CATEGORIES)

@app.route("/register", methods=["GET","POST"])
def register():
    if request.method=="POST":
        u=request.form["username"].strip(); p=request.form["password"]
        if not u or len(p)<4: flash("نام کاربری و رمز عبور را صحیح وارد کنید."); return render_template("register.html")
        try:
            con=db(); con.execute("INSERT INTO users(username,password) VALUES(?,?)",(u,generate_password_hash(p))); con.commit(); con.close()
            flash("ثبت‌نام انجام شد؛ اکنون وارد شوید."); return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            flash("این نام کاربری قبلاً ثبت شده است.")
    return render_template("register.html")

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method=="POST":
        con=db(); user=con.execute("SELECT * FROM users WHERE username=?",(request.form["username"],)).fetchone(); con.close()
        if user and check_password_hash(user["password"], request.form["password"]):
            session["user"]=user["username"]; return redirect(url_for("index"))
        flash("نام کاربری یا رمز عبور اشتباه است.")
    return render_template("login.html")

@app.route("/logout")
def logout(): session.clear(); return redirect(url_for("login"))

@app.route("/medicine/add", methods=["POST"])
def add_medicine():
    con=db()
    con.execute("""INSERT INTO medicines(name,category,shelf,quantity,min_quantity,expiry,supplier,notes)
                   VALUES(?,?,?,?,?,?,?,?)""",
                (request.form["name"],request.form["category"],request.form["shelf"],
                 int(request.form.get("quantity",0)),int(request.form.get("min_quantity",5)),
                 request.form["expiry"],request.form.get("supplier",""),request.form.get("notes","")))
    con.commit(); con.close(); return redirect(url_for("index"))

@app.route("/medicine/delete/<int:mid>", methods=["POST"])
def delete_medicine(mid):
    con=db(); con.execute("DELETE FROM medicines WHERE id=?",(mid,)); con.commit(); con.close()
    return redirect(url_for("index"))

@app.route("/request/<int:mid>", methods=["POST"])
def purchase_request(mid):
    amount=max(1,int(request.form.get("amount",1)))
    con=db(); con.execute("INSERT INTO purchase_requests(medicine_id,amount) VALUES(?,?)",(mid,amount)); con.commit(); con.close()
    return redirect(url_for("index"))

@app.route("/purchases")
def purchases():
    con=db()
    rows=con.execute("""SELECT pr.*,m.name,m.category FROM purchase_requests pr
                        JOIN medicines m ON m.id=pr.medicine_id ORDER BY pr.id DESC""").fetchall()
    con.close(); return render_template("purchases.html", rows=rows)

@app.route("/export")
def export_excel():
    con=db(); df=pd.read_sql_query("SELECT * FROM medicines",con); con.close()
    out=io.BytesIO()
    with pd.ExcelWriter(out, engine="openpyxl") as writer: df.to_excel(writer,index=False,sheet_name="داروها")
    out.seek(0); return send_file(out,as_attachment=True,download_name="pharmacy_inventory.xlsx",
                                  mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

@app.route("/import", methods=["POST"])
def import_excel():
    f=request.files.get("file")
    if not f or not f.filename.lower().endswith((".xlsx",".xls")):
        flash("فایل Excel معتبر انتخاب کنید."); return redirect(url_for("index"))
    df=pd.read_excel(f)
    required={"name","category","shelf","quantity","min_quantity","expiry"}
    if not required.issubset(set(df.columns)):
        flash("ستون‌های ضروری: name, category, shelf, quantity, min_quantity, expiry"); return redirect(url_for("index"))
    con=db()
    for _,r in df.fillna("").iterrows():
        con.execute("""INSERT INTO medicines(name,category,shelf,quantity,min_quantity,expiry,supplier,notes)
                       VALUES(?,?,?,?,?,?,?,?)""",
                    (str(r["name"]),str(r["category"]),str(r["shelf"]),int(r["quantity"] or 0),
                     int(r["min_quantity"] or 5),str(r["expiry"]),str(r.get("supplier","")),str(r.get("notes",""))))
    con.commit(); con.close(); flash("اطلاعات Excel وارد شد."); return redirect(url_for("index"))


from functools import wraps
from datetime import datetime

def api_auth_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user" not in session:
            return ({"error":"احراز هویت لازم است"},401)
        return fn(*args, **kwargs)
    return wrapper

@app.route("/api/login", methods=["POST"])
def api_login():
    data=request.get_json(silent=True) or {}
    con=db()
    user=con.execute("SELECT * FROM users WHERE username=?",(data.get("username",""),)).fetchone()
    con.close()
    if user and check_password_hash(user["password"], data.get("password","")):
        session["user"]=user["username"]
        return {"ok":True,"username":user["username"]}
    return {"ok":False,"error":"نام کاربری یا رمز عبور اشتباه است"},401

@app.route("/api/register", methods=["POST"])
def api_register():
    data=request.get_json(silent=True) or {}
    u=str(data.get("username","")).strip(); p=str(data.get("password",""))
    if not u or len(p)<4: return {"ok":False,"error":"نام کاربری و رمز عبور معتبر وارد کنید"},400
    try:
        con=db(); con.execute("INSERT INTO users(username,password) VALUES(?,?)",(u,generate_password_hash(p))); con.commit(); con.close()
        return {"ok":True}
    except sqlite3.IntegrityError:
        return {"ok":False,"error":"این نام کاربری قبلاً ثبت شده است"},409

@app.route("/api/me")
@api_auth_required
def api_me():
    return {"ok":True,"username":session["user"]}

@app.route("/api/medicines")
@api_auth_required
def api_medicines():
    q=request.args.get("q","").strip()
    con=db()
    if q:
        rows=con.execute("SELECT * FROM medicines WHERE name LIKE ? OR category LIKE ? OR shelf LIKE ? ORDER BY expiry",
                         (f"%{q}%",f"%{q}%",f"%{q}%")).fetchall()
    else:
        rows=con.execute("SELECT * FROM medicines ORDER BY expiry").fetchall()
    con.close()
    return {"items":[dict(r) for r in rows]}

@app.route("/api/medicines", methods=["POST"])
@api_auth_required
def api_add_medicine():
    d=request.get_json(silent=True) or {}
    required=["name","category","shelf","quantity","min_quantity","expiry"]
    if any(k not in d for k in required): return {"error":"اطلاعات ناقص است"},400
    con=db()
    con.execute("""INSERT INTO medicines(name,category,shelf,quantity,min_quantity,expiry,supplier,notes)
                   VALUES(?,?,?,?,?,?,?,?)""",
                (d["name"],d["category"],d["shelf"],int(d["quantity"]),int(d["min_quantity"]),
                 d["expiry"],d.get("supplier",""),d.get("notes","")))
    con.commit(); con.close()
    return {"ok":True}

@app.route("/api/purchases")
@api_auth_required
def api_purchases():
    con=db()
    rows=con.execute("""SELECT pr.*,m.name,m.category FROM purchase_requests pr
                        JOIN medicines m ON m.id=pr.medicine_id ORDER BY pr.id DESC""").fetchall()
    con.close()
    return {"items":[dict(r) for r in rows]}

@app.route("/api/purchases", methods=["POST"])
@api_auth_required
def api_purchase():
    d=request.get_json(silent=True) or {}
    mid=int(d.get("medicine_id",0)); amount=max(1,int(d.get("amount",1)))
    con=db(); con.execute("INSERT INTO purchase_requests(medicine_id,amount) VALUES(?,?)",(mid,amount)); con.commit(); con.close()
    return {"ok":True}

@app.route("/api/stats")
@api_auth_required
def api_stats():
    con=db()
    total=con.execute("SELECT COUNT(*) c FROM medicines").fetchone()["c"]
    low=con.execute("SELECT COUNT(*) c FROM medicines WHERE quantity<=min_quantity").fetchone()["c"]
    cats=con.execute("SELECT COUNT(DISTINCT category) c FROM medicines").fetchone()["c"]
    con.close()
    return {"total":total,"low":low,"categories":cats,"status":"فعال"}


if __name__=="__main__":
    init_db()
    app.run(debug=True)
