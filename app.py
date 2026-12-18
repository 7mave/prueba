"""
Nexo — espacio de trabajo todo en uno (notas, documentos, bases de datos, proyectos).

!!! ADVERTENCIA !!!
Esta aplicación es DELIBERADAMENTE VULNERABLE. Está pensada para practicar
seguridad web en un entorno local y controlado. NO la expongas a Internet ni
la uses con datos reales. Consulta VULNERABILIDADES.md.
"""
import base64
import hashlib
import json
import os
import pickle
import re
import sqlite3
import urllib.request
from datetime import datetime, date

from flask import (Flask, g, jsonify, redirect, render_template,
                   render_template_string, request, send_file, session,
                   url_for, abort, make_response, flash)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "nexo.db")
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

app = Flask(__name__)
# VULN: clave secreta fija y débil -> cookies de sesión falsificables
app.secret_key = "nexo-secret-123"
# VULN: cookie de sesión accesible desde JavaScript
app.config["SESSION_COOKIE_HTTPONLY"] = False
app.config["UPLOAD_DIR"] = UPLOAD_DIR
app.config["ADMIN_API_KEY"] = "nexo-admin-key-2026"


# --------------------------------------------------------------------------
# Base de datos
# --------------------------------------------------------------------------
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def md5(text):
    # VULN: MD5 sin sal para contraseñas
    return hashlib.md5(text.encode()).hexdigest()


SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    email TEXT,
    password TEXT NOT NULL,
    role TEXT DEFAULT 'user',
    bio TEXT DEFAULT '',
    avatar TEXT DEFAULT '',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS pages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id INTEGER NOT NULL,
    parent_id INTEGER,
    title TEXT NOT NULL DEFAULT 'Sin título',
    icon TEXT DEFAULT '📄',
    content TEXT DEFAULT '',
    is_favorite INTEGER DEFAULT 0,
    is_deleted INTEGER DEFAULT 0,
    is_public INTEGER DEFAULT 0,
    share_token TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS comments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    page_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    body TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS databases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    description TEXT DEFAULT '',
    columns TEXT NOT NULL DEFAULT '[]',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS db_rows (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    database_id INTEGER NOT NULL,
    data TEXT NOT NULL DEFAULT '{}',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    description TEXT DEFAULT '',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    description TEXT DEFAULT '',
    status TEXT DEFAULT 'todo',
    priority TEXT DEFAULT 'media',
    due_date TEXT,
    assignee TEXT DEFAULT '',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id INTEGER NOT NULL,
    filename TEXT NOT NULL,
    size INTEGER DEFAULT 0,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS activity (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    action TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""


def init_db():
    fresh = not os.path.exists(DB_PATH)
    db = sqlite3.connect(DB_PATH)
    db.executescript(SCHEMA)
    if fresh:
        seed(db)
    db.commit()
    db.close()


def seed(db):
    c = db.cursor()
    c.execute("INSERT INTO users (username,email,password,role,bio) VALUES (?,?,?,?,?)",
              ("admin", "admin@nexo.local", md5("admin123"), "admin", "Administrador del sistema"))
    c.execute("INSERT INTO users (username,email,password,role,bio) VALUES (?,?,?,?,?)",
              ("alicia", "alicia@nexo.local", md5("password1"), "user", "Diseñadora de producto"))
    c.execute("INSERT INTO users (username,email,password,role,bio) VALUES (?,?,?,?,?)",
              ("bruno", "bruno@nexo.local", md5("qwerty"), "user", "Desarrollador backend"))

    # Páginas del admin (una "secreta")
    c.execute("INSERT INTO pages (owner_id,title,icon,content) VALUES (1,?,?,?)",
              ("Credenciales internas", "🔒",
               "# Credenciales internas\n\n> Documento confidencial\n\n- Servidor de backups: `backup.nexo.local`\n"
               "- Usuario: `root`\n- Contraseña: `B4ckup!2026`\n\n**FLAG{idor_en_paginas_privadas}**"))

    # Páginas de alicia
    pages = [
        ("Bienvenida a Nexo", "👋",
         "# Bienvenida a Nexo\n\nNexo combina **notas**, **documentos**, **bases de datos** y **proyectos** en un solo lugar.\n\n"
         "## Primeros pasos\n\n- [x] Crear una cuenta\n- [ ] Escribir tu primera página\n- [ ] Crear una base de datos\n"
         "- [ ] Organizar un proyecto en el tablero\n\n## Atajos\n\n- `Ctrl + K` abre la búsqueda rápida\n"
         "- `Ctrl + S` guarda la página en el editor\n\n---\n\n> Consejo: usa Markdown para dar formato."),
        ("Notas de reunión — Q1", "📝",
         "# Reunión de planificación Q1\n\n**Asistentes:** Alicia, Bruno\n\n## Acuerdos\n\n1. Lanzar la versión 2.0 en marzo\n"
         "2. Rediseñar el onboarding\n\n## Pendientes\n\n- [ ] Alicia: maquetas del onboarding\n- [ ] Bruno: API de exportación"),
        ("Ideas de producto", "💡",
         "# Ideas\n\n- Modo oscuro automático\n- Plantillas de páginas\n- Integración con calendario\n\n```\nconst idea = 'pensar en grande';\n```"),
    ]
    for title, icon, content in pages:
        c.execute("INSERT INTO pages (owner_id,title,icon,content) VALUES (2,?,?,?)", (title, icon, content))
    c.execute("INSERT INTO pages (owner_id,parent_id,title,icon,content) VALUES (2,2,?,?,?)",
              ("Seguimiento de acuerdos", "📌", "# Seguimiento\n\nTodo va según lo previsto."))
    c.execute("UPDATE pages SET is_favorite=1 WHERE id=2")

    # Base de datos de ejemplo
    cols = [
        {"name": "Nombre", "type": "text"},
        {"name": "Estado", "type": "select", "options": ["Pendiente", "En curso", "Hecho"]},
        {"name": "Horas", "type": "number"},
        {"name": "Tarifa", "type": "number"},
        {"name": "Total", "type": "formula", "expr": "Horas * Tarifa"},
        {"name": "Entrega", "type": "date"},
        {"name": "Facturado", "type": "checkbox"},
    ]
    c.execute("INSERT INTO databases (owner_id,name,description,columns) VALUES (2,?,?,?)",
              ("Clientes y encargos", "Seguimiento de trabajos freelance", json.dumps(cols)))
    rows = [
        {"Nombre": "Rediseño web Acme", "Estado": "En curso", "Horas": 24, "Tarifa": 45, "Entrega": "2027-01-15", "Facturado": False},
        {"Nombre": "Logo Panadería Sol", "Estado": "Hecho", "Horas": 8, "Tarifa": 40, "Entrega": "2026-12-01", "Facturado": True},
        {"Nombre": "App de reservas", "Estado": "Pendiente", "Horas": 60, "Tarifa": 50, "Entrega": "2027-02-28", "Facturado": False},
    ]
    for r in rows:
        c.execute("INSERT INTO db_rows (database_id,data) VALUES (1,?)", (json.dumps(r),))

    # Proyecto de ejemplo
    c.execute("INSERT INTO projects (owner_id,name,description) VALUES (2,?,?)",
              ("Lanzamiento v2.0", "Todo lo necesario para lanzar la nueva versión"))
    tasks = [
        ("Definir alcance", "done", "alta", "2026-12-05", "alicia"),
        ("Maquetas del onboarding", "doing", "alta", "2026-12-22", "alicia"),
        ("API de exportación", "doing", "media", "2026-12-28", "bruno"),
        ("Pruebas de usabilidad", "todo", "media", "2027-01-10", "alicia"),
        ("Campaña de lanzamiento", "todo", "baja", "2027-01-20", ""),
    ]
    for t in tasks:
        c.execute("INSERT INTO tasks (project_id,title,status,priority,due_date,assignee) VALUES (1,?,?,?,?,?)", t)

    # Proyecto privado de bruno
    c.execute("INSERT INTO projects (owner_id,name,description) VALUES (3,?,?)",
              ("Migración de servidores", "Confidencial: credenciales en la tarea 'Accesos'"))
    c.execute("INSERT INTO tasks (project_id,title,description,status,priority) VALUES (2,?,?,?,?)",
              ("Accesos", "ssh deploy@10.0.0.5 / clave: Depl0y#Nexo", "todo", "alta"))


def log(user_id, action):
    db = get_db()
    db.execute("INSERT INTO activity (user_id, action) VALUES (?,?)", (user_id, action))
    db.commit()


# --------------------------------------------------------------------------
# Utilidades
# --------------------------------------------------------------------------
def current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    return get_db().execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()


def login_required(fn):
    from functools import wraps

    @wraps(fn)
    def wrapper(*a, **kw):
        if not session.get("user_id"):
            return redirect(url_for("login", next=request.path))
        return fn(*a, **kw)
    return wrapper


def is_admin():
    # VULN: control de acceso basado en una cookie modificable por el cliente
    return request.cookies.get("role") == "admin" or session.get("role") == "admin"


def render_markdown(text):
    """Renderizador Markdown mínimo. VULN: no escapa HTML (XSS almacenado)."""
    if not text:
        return ""
    out, in_code, in_list = [], False, None
    for line in text.split("\n"):
        if line.strip().startswith("```"):
            if in_code:
                out.append("</code></pre>")
            else:
                if in_list:
                    out.append(f"</{in_list}>"); in_list = None
                out.append("<pre><code>")
            in_code = not in_code
            continue
        if in_code:
            out.append(line)
            continue
        m_ul = re.match(r"^\s*[-*]\s+(.*)", line)
        m_ol = re.match(r"^\s*\d+\.\s+(.*)", line)
        kind = "ul" if m_ul else ("ol" if m_ol else None)
        if in_list and kind != in_list:
            out.append(f"</{in_list}>"); in_list = None
        if kind and not in_list:
            out.append(f"<{kind}>"); in_list = kind
        if kind:
            item = (m_ul or m_ol).group(1)
            cb = re.match(r"^\[( |x|X)\]\s+(.*)", item)
            if cb:
                checked = "checked" if cb.group(1).lower() == "x" else ""
                out.append(f'<li class="todo"><input type="checkbox" disabled {checked}> <span>{inline(cb.group(2))}</span></li>')
            else:
                out.append(f"<li>{inline(item)}</li>")
            continue
        if line.startswith("### "):
            out.append(f"<h3>{inline(line[4:])}</h3>")
        elif line.startswith("## "):
            out.append(f"<h2>{inline(line[3:])}</h2>")
        elif line.startswith("# "):
            out.append(f"<h1>{inline(line[2:])}</h1>")
        elif line.startswith("> "):
            out.append(f"<blockquote>{inline(line[2:])}</blockquote>")
        elif line.strip() == "---":
            out.append("<hr>")
        elif line.strip() == "":
            out.append("")
        else:
            out.append(f"<p>{inline(line)}</p>")
    if in_list:
        out.append(f"</{in_list}>")
    if in_code:
        out.append("</code></pre>")
    return "\n".join(out)


def inline(s):
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", s)
    s = re.sub(r"~~([^~]+)~~", r"<del>\1</del>", s)
    # VULN: enlaces sin validar el esquema (javascript: permitido)
    s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', s)
    return s


@app.context_processor
def inject_sidebar():
    user = current_user() if session.get("user_id") else None
    if not user:
        return {"me": None}
    db = get_db()
    pages = db.execute("SELECT id,parent_id,title,icon,is_favorite FROM pages WHERE owner_id=? AND is_deleted=0 ORDER BY created_at",
                       (user["id"],)).fetchall()
    tree = [p for p in pages if p["parent_id"] is None]
    children = {}
    for p in pages:
        if p["parent_id"]:
            children.setdefault(p["parent_id"], []).append(p)
    return {
        "me": user,
        "nav_tree": tree,
        "nav_children": children,
        "nav_favs": [p for p in pages if p["is_favorite"]],
        "nav_dbs": db.execute("SELECT id,name FROM databases WHERE owner_id=?", (user["id"],)).fetchall(),
        "nav_projects": db.execute("SELECT id,name FROM projects WHERE owner_id=?", (user["id"],)).fetchall(),
        "is_admin": is_admin(),
    }


app.jinja_env.filters["md"] = render_markdown


# --------------------------------------------------------------------------
# Autenticación
# --------------------------------------------------------------------------
@app.route("/")
def index():
    return redirect(url_for("dashboard") if session.get("user_id") else url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    nxt = request.args.get("next") or request.form.get("next") or "/dashboard"
    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")
        db = get_db()
        # VULN: inyección SQL (concatenación de cadenas)
        query = f"SELECT * FROM users WHERE username = '{username}' AND password = '{md5(password)}'"
        try:
            user = db.execute(query).fetchone()
        except sqlite3.Error as e:
            # VULN: se muestran errores SQL al usuario
            error = f"Error de base de datos: {e} — consulta: {query}"
            user = None
        if user:
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["role"] = user["role"]
            log(user["id"], "inició sesión")
            # VULN: redirección abierta
            resp = make_response(redirect(nxt))
            resp.set_cookie("role", user["role"])
            return resp
        if not error:
            # VULN: enumeración de usuarios
            exists = db.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone()
            error = "Contraseña incorrecta." if exists else "El usuario no existe."
    return render_template("login.html", error=error, next=nxt)


@app.route("/register", methods=["GET", "POST"])
def register():
    error = None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        # VULN: asignación masiva — el cliente puede enviar role=admin
        role = request.form.get("role", "user")
        # VULN: sin política de contraseñas
        if not username or not password:
            error = "Usuario y contraseña son obligatorios."
        else:
            try:
                db = get_db()
                cur = db.execute("INSERT INTO users (username,email,password,role) VALUES (?,?,?,?)",
                                 (username, email, md5(password), role))
                db.commit()
                uid = cur.lastrowid
                db.execute("INSERT INTO pages (owner_id,title,icon,content) VALUES (?,?,?,?)",
                           (uid, "Mi primera página", "✨", "# Hola, " + username + "\n\nEmpieza a escribir aquí."))
                db.commit()
                session["user_id"], session["username"], session["role"] = uid, username, role
                resp = make_response(redirect(url_for("dashboard")))
                resp.set_cookie("role", role)
                return resp
            except sqlite3.IntegrityError:
                error = "Ese nombre de usuario ya está en uso."
    return render_template("register.html", error=error)


@app.route("/logout")
def logout():
    session.clear()
    resp = make_response(redirect(url_for("login")))
    resp.delete_cookie("role")
    return resp


# --------------------------------------------------------------------------
# Panel
# --------------------------------------------------------------------------
@app.route("/dashboard")
@login_required
def dashboard():
    db = get_db()
    uid = session["user_id"]
    stats = {
        "pages": db.execute("SELECT COUNT(*) FROM pages WHERE owner_id=? AND is_deleted=0", (uid,)).fetchone()[0],
        "dbs": db.execute("SELECT COUNT(*) FROM databases WHERE owner_id=?", (uid,)).fetchone()[0],
        "projects": db.execute("SELECT COUNT(*) FROM projects WHERE owner_id=?", (uid,)).fetchone()[0],
        "open_tasks": db.execute("SELECT COUNT(*) FROM tasks t JOIN projects p ON p.id=t.project_id WHERE p.owner_id=? AND t.status!='done'", (uid,)).fetchone()[0],
    }
    recent = db.execute("SELECT * FROM pages WHERE owner_id=? AND is_deleted=0 ORDER BY updated_at DESC LIMIT 6", (uid,)).fetchall()
    upcoming = db.execute("""SELECT t.*, p.name AS project FROM tasks t JOIN projects p ON p.id=t.project_id
                             WHERE p.owner_id=? AND t.status!='done' AND t.due_date IS NOT NULL AND t.due_date!=''
                             ORDER BY t.due_date LIMIT 6""", (uid,)).fetchall()
    activity = db.execute("SELECT * FROM activity WHERE user_id=? ORDER BY id DESC LIMIT 8", (uid,)).fetchall()
    hour = datetime.now().hour
    greeting = "Buenos días" if hour < 12 else ("Buenas tardes" if hour < 20 else "Buenas noches")
    return render_template("dashboard.html", stats=stats, recent=recent, upcoming=upcoming,
                           activity=activity, greeting=greeting, today=date.today().isoformat())


# --------------------------------------------------------------------------
# Páginas (notas y documentos)
# --------------------------------------------------------------------------
@app.route("/pages")
@login_required
def pages_list():
    pages = get_db().execute("SELECT * FROM pages WHERE owner_id=? AND is_deleted=0 ORDER BY updated_at DESC",
                             (session["user_id"],)).fetchall()
    return render_template("pages.html", pages=pages)


@app.route("/pages/new", methods=["POST", "GET"])
@login_required
def page_new():
    parent = request.values.get("parent_id") or None
    db = get_db()
    cur = db.execute("INSERT INTO pages (owner_id,parent_id,title,icon,content) VALUES (?,?,?,?,?)",
                     (session["user_id"], parent, "Sin título", "📄", ""))
    db.commit()
    log(session["user_id"], "creó una página")
    return redirect(url_for("page_edit", page_id=cur.lastrowid))


@app.route("/pages/<int:page_id>")
@login_required
def page_view(page_id):
    db = get_db()
    # VULN: IDOR — no se comprueba que la página pertenezca al usuario
    page = db.execute("SELECT p.*, u.username AS author FROM pages p JOIN users u ON u.id=p.owner_id WHERE p.id=?",
                      (page_id,)).fetchone()
    if not page:
        abort(404)
    comments = db.execute("SELECT c.*, u.username FROM comments c JOIN users u ON u.id=c.user_id WHERE page_id=? ORDER BY c.id",
                          (page_id,)).fetchall()
    children = db.execute("SELECT * FROM pages WHERE parent_id=? AND is_deleted=0", (page_id,)).fetchall()
    words = len((page["content"] or "").split())
    return render_template("page_view.html", page=page, comments=comments, children=children, words=words)


@app.route("/pages/<int:page_id>/edit", methods=["GET", "POST"])
@login_required
def page_edit(page_id):
    db = get_db()
    page = db.execute("SELECT * FROM pages WHERE id=?", (page_id,)).fetchone()
    if not page:
        abort(404)
    if request.method == "POST":
        # VULN: IDOR en escritura + sin token CSRF
        db.execute("UPDATE pages SET title=?, icon=?, content=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                   (request.form.get("title") or "Sin título", request.form.get("icon") or "📄",
                    request.form.get("content", ""), page_id))
        db.commit()
        log(session["user_id"], f"editó «{request.form.get('title')}»")
        if request.headers.get("X-Requested-With") == "fetch":
            return jsonify(ok=True, saved_at=datetime.now().strftime("%H:%M:%S"))
        return redirect(url_for("page_view", page_id=page_id))
    return render_template("page_edit.html", page=page)


@app.route("/pages/<int:page_id>/comment", methods=["POST"])
@login_required
def page_comment(page_id):
    body = request.form.get("body", "").strip()
    if body:
        db = get_db()
        db.execute("INSERT INTO comments (page_id,user_id,body) VALUES (?,?,?)", (page_id, session["user_id"], body))
        db.commit()
    return redirect(url_for("page_view", page_id=page_id) + "#comentarios")


# VULN: acciones que modifican estado mediante GET (CSRF trivial)
@app.route("/pages/<int:page_id>/favorite")
@login_required
def page_favorite(page_id):
    db = get_db()
    db.execute("UPDATE pages SET is_favorite = 1 - is_favorite WHERE id=?", (page_id,))
    db.commit()
    return redirect(request.referrer or url_for("page_view", page_id=page_id))


@app.route("/pages/<int:page_id>/delete")
@login_required
def page_delete(page_id):
    db = get_db()
    db.execute("UPDATE pages SET is_deleted=1 WHERE id=?", (page_id,))
    db.commit()
    log(session["user_id"], "movió una página a la papelera")
    return redirect(url_for("dashboard"))


@app.route("/pages/<int:page_id>/share")
@login_required
def page_share(page_id):
    db = get_db()
    # VULN: token de compartición predecible (md5 del id)
    token = md5(str(page_id))
    db.execute("UPDATE pages SET is_public=1, share_token=? WHERE id=?", (token, page_id))
    db.commit()
    flash("Enlace público creado: " + url_for("shared", token=token, _external=True))
    return redirect(url_for("page_view", page_id=page_id))


@app.route("/s/<token>")
def shared(token):
    page = get_db().execute("SELECT p.*, u.username AS author FROM pages p JOIN users u ON u.id=p.owner_id WHERE share_token=?",
                            (token,)).fetchone()
    if not page:
        abort(404)
    return render_template("shared.html", page=page)


@app.route("/pages/<int:page_id>/export")
@login_required
def page_export(page_id):
    page = get_db().execute("SELECT * FROM pages WHERE id=?", (page_id,)).fetchone()
    if not page:
        abort(404)
    fmt = request.args.get("format", "html")
    if fmt == "md":
        resp = make_response(page["content"])
        resp.headers["Content-Type"] = "text/markdown; charset=utf-8"
        resp.headers["Content-Disposition"] = f'attachment; filename="pagina-{page_id}.md"'
        return resp
    # VULN: SSTI — el título se inserta en la plantilla antes de renderizarla
    template = """<!doctype html><html><head><meta charset="utf-8"><title>""" + page["title"] + """</title>
<style>body{font-family:Georgia,serif;max-width:720px;margin:40px auto;color:#111;line-height:1.7}
code,pre{background:#f2f2f2;padding:2px 4px}blockquote{border-left:3px solid #111;margin:0;padding-left:14px;color:#555}</style>
</head><body><h1 style="border-bottom:1px solid #ddd">""" + page["title"] + """</h1>{{ body|safe }}
<p style="color:#888;font-size:12px">Exportado desde Nexo · {{ now }}</p></body></html>"""
    return render_template_string(template, body=render_markdown(page["content"]), now=datetime.now().strftime("%d/%m/%Y %H:%M"))


@app.route("/trash")
@login_required
def trash():
    pages = get_db().execute("SELECT * FROM pages WHERE owner_id=? AND is_deleted=1 ORDER BY updated_at DESC",
                             (session["user_id"],)).fetchall()
    return render_template("trash.html", pages=pages)


@app.route("/trash/<int:page_id>/restore")
@login_required
def trash_restore(page_id):
    db = get_db()
    db.execute("UPDATE pages SET is_deleted=0 WHERE id=?", (page_id,))
    db.commit()
    return redirect(url_for("trash"))


@app.route("/trash/<int:page_id>/purge")
@login_required
def trash_purge(page_id):
    db = get_db()
    db.execute("DELETE FROM pages WHERE id=?", (page_id,))
    db.commit()
    return redirect(url_for("trash"))


# --------------------------------------------------------------------------
# Búsqueda
# --------------------------------------------------------------------------
@app.route("/search")
@login_required
def search():
    q = request.args.get("q", "")
    results, tasks, error = [], [], None
    if q:
        db = get_db()
        # VULN: inyección SQL en la búsqueda
        sql = (f"SELECT id, title, icon, substr(content,1,160) AS snippet FROM pages "
               f"WHERE owner_id = {session['user_id']} AND is_deleted = 0 "
               f"AND (title LIKE '%{q}%' OR content LIKE '%{q}%')")
        try:
            results = db.execute(sql).fetchall()
        except sqlite3.Error as e:
            error = str(e)
        tasks = db.execute("""SELECT t.*, p.name AS project FROM tasks t JOIN projects p ON p.id=t.project_id
                              WHERE p.owner_id=? AND t.title LIKE ?""", (session["user_id"], f"%{q}%")).fetchall()
    return render_template("search.html", q=q, results=results, tasks=tasks, error=error)


@app.route("/api/quick-search")
@login_required
def quick_search():
    q = request.args.get("q", "")
    rows = get_db().execute("SELECT id,title,icon FROM pages WHERE owner_id=? AND is_deleted=0 AND title LIKE ? LIMIT 8",
                            (session["user_id"], f"%{q}%")).fetchall()
    return jsonify([dict(r) for r in rows])


# --------------------------------------------------------------------------
# Bases de datos
# --------------------------------------------------------------------------
COLUMN_TYPES = ["text", "number", "select", "date", "checkbox", "url", "formula"]


def eval_formula(expr, row):
    # VULN: eval() sobre expresiones del usuario -> ejecución remota de código
    try:
        env = {k: v for k, v in row.items()}
        return eval(expr, {}, env)
    except Exception as e:
        return f"#ERROR ({e.__class__.__name__})"


@app.route("/databases")
@login_required
def databases():
    db = get_db()
    dbs = db.execute("""SELECT d.*, (SELECT COUNT(*) FROM db_rows r WHERE r.database_id=d.id) AS nrows
                        FROM databases d WHERE owner_id=?""", (session["user_id"],)).fetchall()
    return render_template("databases.html", dbs=dbs)


@app.route("/databases/new", methods=["POST"])
@login_required
def database_new():
    db = get_db()
    cols = [{"name": "Nombre", "type": "text"}, {"name": "Estado", "type": "select", "options": ["Pendiente", "En curso", "Hecho"]}]
    cur = db.execute("INSERT INTO databases (owner_id,name,description,columns) VALUES (?,?,?,?)",
                     (session["user_id"], request.form.get("name") or "Nueva base de datos",
                      request.form.get("description", ""), json.dumps(cols)))
    db.commit()
    log(session["user_id"], "creó una base de datos")
    return redirect(url_for("database_view", db_id=cur.lastrowid))


@app.route("/databases/<int:db_id>")
@login_required
def database_view(db_id):
    db = get_db()
    # VULN: IDOR
    d = db.execute("SELECT * FROM databases WHERE id=?", (db_id,)).fetchone()
    if not d:
        abort(404)
    cols = json.loads(d["columns"])
    raw = db.execute("SELECT * FROM db_rows WHERE database_id=?", (db_id,)).fetchall()
    rows = []
    for r in raw:
        data = json.loads(r["data"])
        for c in cols:
            if c["type"] == "formula":
                data[c["name"]] = eval_formula(c.get("expr", ""), data)
        rows.append({"id": r["id"], "data": data})
    sort = request.args.get("sort")
    if sort:
        desc = request.args.get("dir") == "desc"
        rows.sort(key=lambda x: (x["data"].get(sort) is None, str(x["data"].get(sort, ""))), reverse=desc)
    flt = request.args.get("filter", "").lower()
    if flt:
        rows = [r for r in rows if any(flt in str(v).lower() for v in r["data"].values())]
    view = request.args.get("view", "table")
    return render_template("database_view.html", d=d, cols=cols, rows=rows, types=COLUMN_TYPES,
                           sort=sort, dir=request.args.get("dir"), flt=flt, view=view)


@app.route("/databases/<int:db_id>/columns", methods=["POST"])
@login_required
def database_add_column(db_id):
    db = get_db()
    d = db.execute("SELECT * FROM databases WHERE id=?", (db_id,)).fetchone()
    cols = json.loads(d["columns"])
    col = {"name": request.form.get("name") or "Columna", "type": request.form.get("type", "text")}
    if col["type"] == "select":
        col["options"] = [o.strip() for o in request.form.get("options", "").split(",") if o.strip()]
    if col["type"] == "formula":
        col["expr"] = request.form.get("expr", "")
    cols.append(col)
    db.execute("UPDATE databases SET columns=? WHERE id=?", (json.dumps(cols), db_id))
    db.commit()
    return redirect(url_for("database_view", db_id=db_id))


@app.route("/databases/<int:db_id>/columns/<int:idx>/delete")
@login_required
def database_del_column(db_id, idx):
    db = get_db()
    d = db.execute("SELECT * FROM databases WHERE id=?", (db_id,)).fetchone()
    cols = json.loads(d["columns"])
    if 0 <= idx < len(cols):
        cols.pop(idx)
    db.execute("UPDATE databases SET columns=? WHERE id=?", (json.dumps(cols), db_id))
    db.commit()
    return redirect(url_for("database_view", db_id=db_id))


@app.route("/databases/<int:db_id>/rows", methods=["POST"])
@login_required
def database_add_row(db_id):
    db = get_db()
    d = db.execute("SELECT * FROM databases WHERE id=?", (db_id,)).fetchone()
    cols = json.loads(d["columns"])
    data = {}
    for c in cols:
        if c["type"] == "formula":
            continue
        v = request.form.get(c["name"], "")
        if c["type"] == "number":
            try:
                v = float(v) if "." in v else int(v)
            except ValueError:
                v = 0
        elif c["type"] == "checkbox":
            v = request.form.get(c["name"]) == "on"
        data[c["name"]] = v
    db.execute("INSERT INTO db_rows (database_id,data) VALUES (?,?)", (db_id, json.dumps(data)))
    db.commit()
    return redirect(url_for("database_view", db_id=db_id))


@app.route("/api/rows/<int:row_id>", methods=["PATCH", "DELETE"])
@login_required
def api_row(row_id):
    db = get_db()
    # VULN: sin comprobación de propietario
    row = db.execute("SELECT * FROM db_rows WHERE id=?", (row_id,)).fetchone()
    if not row:
        return jsonify(error="no encontrado"), 404
    if request.method == "DELETE":
        db.execute("DELETE FROM db_rows WHERE id=?", (row_id,))
        db.commit()
        return jsonify(ok=True)
    data = json.loads(row["data"])
    data.update(request.get_json(force=True) or {})
    db.execute("UPDATE db_rows SET data=? WHERE id=?", (json.dumps(data), row_id))
    db.commit()
    return jsonify(ok=True, data=data)


@app.route("/databases/<int:db_id>/delete")
@login_required
def database_delete(db_id):
    db = get_db()
    db.execute("DELETE FROM db_rows WHERE database_id=?", (db_id,))
    db.execute("DELETE FROM databases WHERE id=?", (db_id,))
    db.commit()
    return redirect(url_for("databases"))


@app.route("/databases/<int:db_id>/export.csv")
@login_required
def database_csv(db_id):
    db = get_db()
    d = db.execute("SELECT * FROM databases WHERE id=?", (db_id,)).fetchone()
    cols = json.loads(d["columns"])
    lines = [",".join(c["name"] for c in cols)]
    for r in db.execute("SELECT * FROM db_rows WHERE database_id=?", (db_id,)).fetchall():
        data = json.loads(r["data"])
        # VULN: inyección CSV/fórmulas (=, +, -, @ sin neutralizar)
        lines.append(",".join(str(data.get(c["name"], "")) for c in cols))
    resp = make_response("\n".join(lines))
    resp.headers["Content-Type"] = "text/csv; charset=utf-8"
    resp.headers["Content-Disposition"] = f'attachment; filename="{d["name"]}.csv"'
    return resp


# --------------------------------------------------------------------------
# Proyectos (Kanban)
# --------------------------------------------------------------------------
@app.route("/projects")
@login_required
def projects():
    db = get_db()
    rows = db.execute("""SELECT p.*,
          (SELECT COUNT(*) FROM tasks t WHERE t.project_id=p.id) AS total,
          (SELECT COUNT(*) FROM tasks t WHERE t.project_id=p.id AND t.status='done') AS done
          FROM projects p WHERE owner_id=?""", (session["user_id"],)).fetchall()
    return render_template("projects.html", projects=rows)


@app.route("/projects/new", methods=["POST"])
@login_required
def project_new():
    db = get_db()
    cur = db.execute("INSERT INTO projects (owner_id,name,description) VALUES (?,?,?)",
                     (session["user_id"], request.form.get("name") or "Nuevo proyecto", request.form.get("description", "")))
    db.commit()
    log(session["user_id"], "creó un proyecto")
    return redirect(url_for("project_view", project_id=cur.lastrowid))


@app.route("/projects/<int:project_id>")
@login_required
def project_view(project_id):
    db = get_db()
    # VULN: IDOR
    p = db.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
    if not p:
        abort(404)
    tasks = db.execute("SELECT * FROM tasks WHERE project_id=? ORDER BY CASE priority WHEN 'alta' THEN 0 WHEN 'media' THEN 1 ELSE 2 END, due_date",
                       (project_id,)).fetchall()
    columns = [("todo", "Por hacer"), ("doing", "En curso"), ("done", "Hecho")]
    users = db.execute("SELECT username FROM users").fetchall()
    return render_template("project_view.html", p=p, tasks=tasks, columns=columns, users=users,
                           today=date.today().isoformat(), view=request.args.get("view", "board"))


@app.route("/projects/<int:project_id>/tasks", methods=["POST"])
@login_required
def task_new(project_id):
    db = get_db()
    db.execute("INSERT INTO tasks (project_id,title,description,status,priority,due_date,assignee) VALUES (?,?,?,?,?,?,?)",
               (project_id, request.form.get("title") or "Nueva tarea", request.form.get("description", ""),
                request.form.get("status", "todo"), request.form.get("priority", "media"),
                request.form.get("due_date", ""), request.form.get("assignee", "")))
    db.commit()
    log(session["user_id"], f"creó la tarea «{request.form.get('title')}»")
    return redirect(url_for("project_view", project_id=project_id))


@app.route("/api/tasks/<int:task_id>", methods=["GET", "PATCH", "DELETE"])
@login_required
def api_task(task_id):
    db = get_db()
    # VULN: IDOR en API
    t = db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
    if not t:
        return jsonify(error="no encontrado"), 404
    if request.method == "GET":
        return jsonify(dict(t))
    if request.method == "DELETE":
        db.execute("DELETE FROM tasks WHERE id=?", (task_id,))
        db.commit()
        return jsonify(ok=True)
    body = request.get_json(force=True) or {}
    # VULN: nombres de columna controlados por el cliente en el SQL
    for k, v in body.items():
        db.execute(f"UPDATE tasks SET {k}=? WHERE id=?", (v, task_id))
    db.commit()
    return jsonify(ok=True)


@app.route("/projects/<int:project_id>/delete")
@login_required
def project_delete(project_id):
    db = get_db()
    db.execute("DELETE FROM tasks WHERE project_id=?", (project_id,))
    db.execute("DELETE FROM projects WHERE id=?", (project_id,))
    db.commit()
    return redirect(url_for("projects"))


# --------------------------------------------------------------------------
# Archivos
# --------------------------------------------------------------------------
@app.route("/files", methods=["GET", "POST"])
@login_required
def files():
    db = get_db()
    if request.method == "POST":
        f = request.files.get("file")
        if f and f.filename:
            # VULN: subida sin restricciones y nombre sin sanear (path traversal)
            path = os.path.join(UPLOAD_DIR, f.filename)
            f.save(path)
            db.execute("INSERT INTO files (owner_id,filename,size) VALUES (?,?,?)",
                       (session["user_id"], f.filename, os.path.getsize(path)))
            db.commit()
            log(session["user_id"], f"subió {f.filename}")
        return redirect(url_for("files"))
    rows = db.execute("SELECT * FROM files WHERE owner_id=? ORDER BY id DESC", (session["user_id"],)).fetchall()
    return render_template("files.html", files=rows)


@app.route("/files/download")
@login_required
def file_download():
    name = request.args.get("name", "")
    # VULN: path traversal (../../app.py)
    return send_file(os.path.join(UPLOAD_DIR, name))


@app.route("/uploads/<path:name>")
def uploads(name):
    # VULN: archivos subidos servidos inline (HTML/SVG -> XSS) y sin autenticación
    return send_file(os.path.join(UPLOAD_DIR, name))


@app.route("/import-url", methods=["POST"])
@login_required
def import_url():
    url = request.form.get("url", "")
    # VULN: SSRF (y file:// permite leer archivos locales)
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            content = r.read(200_000).decode("utf-8", errors="replace")
    except Exception as e:
        content = f"No se pudo importar: {e}"
    db = get_db()
    cur = db.execute("INSERT INTO pages (owner_id,title,icon,content) VALUES (?,?,?,?)",
                     (session["user_id"], "Importado: " + url[:60], "🌐", "```\n" + content + "\n```"))
    db.commit()
    return redirect(url_for("page_view", page_id=cur.lastrowid))


# --------------------------------------------------------------------------
# Perfil y copias de seguridad
# --------------------------------------------------------------------------
@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    db = get_db()
    msg = None
    if request.method == "POST":
        # VULN: asignación masiva — cualquier campo enviado se actualiza (incluido role)
        allowed = ["email", "bio", "avatar", "role", "username"]
        uid = request.form.get("id", session["user_id"])  # VULN: id manipulable
        for k in allowed:
            if k in request.form:
                db.execute(f"UPDATE users SET {k}=? WHERE id=?", (request.form[k], uid))
        # VULN: cambio de contraseña sin pedir la actual
        if request.form.get("new_password"):
            db.execute("UPDATE users SET password=? WHERE id=?", (md5(request.form["new_password"]), uid))
        db.commit()
        if "role" in request.form and str(uid) == str(session["user_id"]):
            session["role"] = request.form["role"]
        msg = "Perfil actualizado."
    user = current_user()
    return render_template("profile.html", user=user, msg=msg)


@app.route("/backup/export")
@login_required
def backup_export():
    db = get_db()
    uid = session["user_id"]
    data = {
        "pages": [dict(r) for r in db.execute("SELECT * FROM pages WHERE owner_id=?", (uid,))],
        "projects": [dict(r) for r in db.execute("SELECT * FROM projects WHERE owner_id=?", (uid,))],
    }
    blob = base64.b64encode(pickle.dumps(data)).decode()
    resp = make_response(blob)
    resp.headers["Content-Disposition"] = 'attachment; filename="nexo-backup.nexo"'
    return resp


@app.route("/backup/import", methods=["POST"])
@login_required
def backup_import():
    blob = request.form.get("blob") or (request.files["file"].read().decode() if "file" in request.files else "")
    try:
        # VULN: deserialización insegura con pickle -> RCE
        data = pickle.loads(base64.b64decode(blob))
        db = get_db()
        n = 0
        for p in data.get("pages", []):
            db.execute("INSERT INTO pages (owner_id,title,icon,content) VALUES (?,?,?,?)",
                       (session["user_id"], p.get("title"), p.get("icon"), p.get("content")))
            n += 1
        db.commit()
        flash(f"Copia importada: {n} páginas.")
    except Exception as e:
        flash(f"Error al importar: {e}")
    return redirect(url_for("profile"))


# --------------------------------------------------------------------------
# Administración
# --------------------------------------------------------------------------
@app.route("/admin", methods=["GET", "POST"])
@login_required
def admin():
    if not is_admin():
        return render_template("error.html", code=403, msg="Solo administradores."), 403
    db = get_db()
    output = None
    host = ""
    if request.method == "POST":
        host = request.form.get("host", "")
        # VULN: inyección de comandos del sistema operativo
        flag = "-n" if os.name == "nt" else "-c"
        output = os.popen(f"ping {flag} 1 {host}").read()
    users = db.execute("""SELECT u.*, (SELECT COUNT(*) FROM pages p WHERE p.owner_id=u.id) AS npages
                          FROM users u ORDER BY u.id""").fetchall()
    stats = {t: db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
             for t in ["users", "pages", "databases", "projects", "tasks", "files"]}
    logs = db.execute("SELECT a.*, u.username FROM activity a JOIN users u ON u.id=a.user_id ORDER BY a.id DESC LIMIT 20").fetchall()
    return render_template("admin.html", users=users, stats=stats, output=output, host=host, logs=logs)


@app.route("/admin/users/<int:uid>/delete")
@login_required
def admin_delete_user(uid):
    if not is_admin():
        abort(403)
    db = get_db()
    db.execute("DELETE FROM users WHERE id=?", (uid,))
    db.commit()
    return redirect(url_for("admin"))


@app.route("/api/users")
def api_users():
    # VULN: exposición de datos sensibles sin autenticación (incluye hashes)
    rows = get_db().execute("SELECT id, username, email, password, role FROM users").fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/api/admin/stats")
def api_admin_stats():
    # VULN: API key fija en el código y aceptada por query string
    if request.args.get("key") != app.config["ADMIN_API_KEY"]:
        return jsonify(error="clave inválida"), 401
    db = get_db()
    return jsonify({t: db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ["users", "pages", "tasks"]})


@app.route("/debug")
def debug_info():
    # VULN: endpoint de depuración que filtra configuración y entorno
    return jsonify(config={k: str(v) for k, v in app.config.items()},
                   env=dict(os.environ), db_path=DB_PATH, cwd=os.getcwd())


@app.route("/robots.txt")
def robots():
    resp = make_response("User-agent: *\nDisallow: /admin\nDisallow: /debug\nDisallow: /api/users\nDisallow: /backup/\n")
    resp.headers["Content-Type"] = "text/plain"
    return resp


@app.errorhandler(404)
def not_found(_e):
    # VULN: XSS reflejado en la página 404 (la ruta se muestra sin escapar)
    return render_template("error.html", code=404, msg="No existe: " + request.path, raw=True), 404


if __name__ == "__main__":
    init_db()
    # VULN: modo debug activado (consola interactiva de Werkzeug)
    app.run(host="127.0.0.1", port=5000, debug=True)
