from flask import Flask, render_template, request, redirect, url_for, session
import sqlite3
from datetime import datetime

app = Flask(__name__)
app.secret_key = "clave_secreta_ecoruta"

def conectar_db():
    conexion = sqlite3.connect("ecoruta.db")
    conexion.row_factory = sqlite3.Row
    return conexion

# ─── REGISTRO (solo usuarios normales/ciudadanos) ──────────
@app.route("/registro", methods=["GET", "POST"])
def registro():
    if request.method == "POST":
        nombre     = request.form["nombre"]
        correo     = request.form["correo"]
        contrasena = request.form["contrasena"]
        rol        = request.form["rol"]

        try:
            with conectar_db() as conexion:
                conexion.execute("""
                    INSERT INTO usuario (nombre, correo, contrasena, rol)
                    VALUES (?, ?, ?, ?)
                """, (nombre, correo, contrasena, rol))
            return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            return "Ese correo ya está registrado. <a href='/registro'>Volver</a>"

    return render_template("registro.html")

# ─── LOGIN (ciudadanos, encargados y choferes) ─────────────
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        correo     = request.form["correo"]
        contrasena = request.form["contrasena"]

        with conectar_db() as conexion:
            # Buscar en usuarios (ciudadanos o encargados)
            usuario = conexion.execute(
                "SELECT * FROM usuario WHERE correo=? AND contrasena=?",
                (correo, contrasena)
            ).fetchone()
            
            # Si no está en usuarios, buscar en choferes
            if not usuario:
                chofer = conexion.execute(
                    "SELECT * FROM chofer WHERE correo=? AND contrasena=?",
                    (correo, contrasena)
                ).fetchone()
                if chofer:
                    usuario = {
                        "id_usuario": chofer["id_chofer"],
                        "nombre": chofer["nombre"],
                        "correo": chofer["correo"],
                        "rol": "chofer"
                    }

        if usuario:
            session["usuario_id"] = usuario["id_usuario"]
            session["rol"]        = usuario["rol"]
            session["nombre"]     = usuario["nombre"]

            # Redirige según rol
            if usuario["rol"] == "encargado":
                return redirect(url_for("rutas"))
            elif usuario["rol"] == "chofer":
                return redirect(url_for("panel_chofer"))
            elif usuario["rol"] == "usuario":
                return redirect(url_for("reportes"))
            else:
                return redirect(url_for("inicio"))
        else:
            return "Credenciales incorrectas. <a href='/login'>Volver</a>"

    return render_template("login.html")

# ─── LOGIN ADMIN (acceso rápido con contraseña) ────────────
@app.route("/admin/login", methods=["POST"])
def login_admin():
    contrasena_admin = request.form.get("contrasena_admin")
    
    if not contrasena_admin:
        return "<script>alert('Ingresa la contraseña de administrador'); window.location.href='/login';</script>"
    
    with conectar_db() as conexion:
        admin = conexion.execute(
            "SELECT * FROM usuario WHERE rol = 'encargado' LIMIT 1"
        ).fetchone()
    
    if admin and admin["contrasena"] == contrasena_admin:
        session["usuario_id"] = admin["id_usuario"]
        session["rol"]        = admin["rol"]
        session["nombre"]     = admin["nombre"]
        return redirect(url_for("rutas"))
    else:
        return "<script>alert('Contraseña incorrecta'); window.location.href='/login';</script>"

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("inicio"))

# ─── INICIO ────────────────────────────────────────────────
@app.route("/")
def inicio():
    return render_template("index.html")

# ─── PANEL CHOFER (SOLO ve rutas asignadas por administrador) ───
@app.route("/chofer")
def panel_chofer():
    if session.get("rol") != "chofer":
        return "Acceso denegado. Solo para choferes.", 403

    with conectar_db() as conexion:
        # SOLO rutas asignadas a este chofer por el administrador
        rutas_asignadas = conexion.execute("""
            SELECT r.*, c.numero_placa as placa_camion, c.tipo as tipo_camion,
                   a.fecha_asignacion
            FROM ruta r
            JOIN asignacion_ruta a ON r.id_ruta = a.id_ruta
            LEFT JOIN camion c ON r.id_camion = c.id_camion
            WHERE a.id_chofer = ? AND a.estado = 'Activo'
        """, (session["usuario_id"],)).fetchall()

    return render_template("chofer.html", 
                         rutas_asignadas=rutas_asignadas,
                         nombre=session.get("nombre"))

# ─── RUTAS (encargado y ciudadano pueden ver) ──────────────
@app.route("/rutas")
def rutas():
    if "usuario_id" not in session:
        return redirect(url_for("login"))
    
    with conectar_db() as conexion:
        lista_rutas = conexion.execute("""
            SELECT r.*, c.numero_placa as placa_camion, c.tipo as tipo_camion
            FROM ruta r
            LEFT JOIN camion c ON r.id_camion = c.id_camion
        """).fetchall()
        camiones = conexion.execute("SELECT * FROM camion WHERE estado = 'Activo'").fetchall()
    
    return render_template("rutas.html", rutas=lista_rutas, camiones=camiones, rol=session.get("rol"))

@app.route("/registrar_ruta", methods=["POST"])
def registrar_ruta():
    if session.get("rol") != "encargado":
        return "Acceso denegado. Solo administradores.", 403

    nombre_ruta = request.form["nombre_ruta"]
    colonia     = request.form["colonia"]
    horario     = request.form["horario"]
    frecuencia  = request.form["frecuencia"]
    id_camion   = request.form.get("id_camion")

    with conectar_db() as conexion:
        if id_camion and id_camion != "":
            conexion.execute("""
                INSERT INTO ruta (nombre_ruta, colonia, horario, frecuencia, id_camion)
                VALUES (?, ?, ?, ?, ?)
            """, (nombre_ruta, colonia, horario, frecuencia, id_camion))
        else:
            conexion.execute("""
                INSERT INTO ruta (nombre_ruta, colonia, horario, frecuencia)
                VALUES (?, ?, ?, ?)
            """, (nombre_ruta, colonia, horario, frecuencia))
    return redirect(url_for("rutas"))

@app.route("/editar_ruta/<int:id_ruta>")
def editar_ruta(id_ruta):
    if session.get("rol") != "encargado":
        return "Acceso denegado", 403
    with conectar_db() as conexion:
        ruta = conexion.execute("SELECT * FROM ruta WHERE id_ruta=?", (id_ruta,)).fetchone()
        camiones = conexion.execute("SELECT * FROM camion WHERE estado = 'Activo'").fetchall()
    return render_template("editar_ruta.html", ruta=ruta, camiones=camiones)

@app.route("/actualizar_ruta/<int:id_ruta>", methods=["POST"])
def actualizar_ruta(id_ruta):
    if session.get("rol") != "encargado":
        return "Acceso denegado", 403

    nombre_ruta = request.form["nombre_ruta"]
    colonia     = request.form["colonia"]
    horario     = request.form["horario"]
    frecuencia  = request.form["frecuencia"]
    id_camion   = request.form.get("id_camion")

    with conectar_db() as conexion:
        if id_camion and id_camion != "":
            conexion.execute("""
                UPDATE ruta SET nombre_ruta=?, colonia=?, horario=?, frecuencia=?, id_camion=?
                WHERE id_ruta=?
            """, (nombre_ruta, colonia, horario, frecuencia, id_camion, id_ruta))
        else:
            conexion.execute("""
                UPDATE ruta SET nombre_ruta=?, colonia=?, horario=?, frecuencia=?, id_camion=NULL
                WHERE id_ruta=?
            """, (nombre_ruta, colonia, horario, frecuencia, id_ruta))
    return redirect(url_for("rutas"))

@app.route("/eliminar_ruta/<int:id_ruta>")
def eliminar_ruta(id_ruta):
    if session.get("rol") != "encargado":
        return "Acceso denegado", 403
    with conectar_db() as conexion:
        conexion.execute("DELETE FROM asignacion_ruta WHERE id_ruta=?", (id_ruta,))
        conexion.execute("DELETE FROM ruta WHERE id_ruta=?", (id_ruta,))
    return redirect(url_for("rutas"))

# ─── ASIGNAR RUTA A CHOFER (solo encargado) ────────────────
@app.route("/asignar_ruta", methods=["POST"])
def asignar_ruta():
    if session.get("rol") != "encargado":
        return "Acceso denegado", 403
    
    id_chofer = request.form["id_chofer"]
    id_ruta = request.form["id_ruta"]
    fecha = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    with conectar_db() as conexion:
        # Verificar que no esté ya asignada
        existe = conexion.execute("""
            SELECT * FROM asignacion_ruta 
            WHERE id_chofer = ? AND id_ruta = ? AND estado = 'Activo'
        """, (id_chofer, id_ruta)).fetchone()
        
        if not existe:
            conexion.execute("""
                INSERT INTO asignacion_ruta (id_chofer, id_ruta, fecha_asignacion, estado)
                VALUES (?, ?, ?, 'Activo')
            """, (id_chofer, id_ruta, fecha))
    
    return redirect(url_for("listar_choferes"))

# ─── GESTIÓN DE CHOFERES (solo encargado) ─────────────────
@app.route("/choferes")
def listar_choferes():
    if session.get("rol") != "encargado":
        return "Acceso denegado", 403
    
    with conectar_db() as conexion:
        choferes = conexion.execute("""
            SELECT c.*, 
                   (SELECT COUNT(*) FROM asignacion_ruta WHERE id_chofer = c.id_chofer AND estado = 'Activo') as rutas_activas
            FROM chofer c
        """).fetchall()
        rutas_disponibles = conexion.execute("SELECT * FROM ruta").fetchall()
    
    return render_template("choferes.html", choferes=choferes, rutas_disponibles=rutas_disponibles)

@app.route("/registrar_chofer", methods=["GET", "POST"])
def registrar_chofer():
    if session.get("rol") != "encargado":
        return "Acceso denegado", 403
    
    if request.method == "POST":
        nombre = request.form["nombre"]
        correo = request.form["correo"]
        contrasena = request.form["contrasena"]
        telefono = request.form.get("telefono", "")
        licencia = request.form["licencia"]
        fecha_contrato = request.form["fecha_contrato"]
        
        try:
            with conectar_db() as conexion:
                conexion.execute("""
                    INSERT INTO chofer (nombre, correo, contrasena, telefono, licencia, fecha_contrato)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (nombre, correo, contrasena, telefono, licencia, fecha_contrato))
            return redirect(url_for("listar_choferes"))
        except sqlite3.IntegrityError:
            return "Ese correo ya está registrado. <a href='/registrar_chofer'>Volver</a>"
    
    return render_template("registrar_chofer.html")

@app.route("/editar_chofer/<int:id_chofer>", methods=["GET", "POST"])
def editar_chofer(id_chofer):
    if session.get("rol") != "encargado":
        return "Acceso denegado", 403
    
    with conectar_db() as conexion:
        if request.method == "POST":
            nombre = request.form["nombre"]
            correo = request.form["correo"]
            telefono = request.form["telefono"]
            licencia = request.form["licencia"]
            estado = request.form["estado"]
            
            conexion.execute("""
                UPDATE chofer 
                SET nombre=?, correo=?, telefono=?, licencia=?, estado=?
                WHERE id_chofer=?
            """, (nombre, correo, telefono, licencia, estado, id_chofer))
            return redirect(url_for("listar_choferes"))
        else:
            chofer = conexion.execute("SELECT * FROM chofer WHERE id_chofer=?", (id_chofer,)).fetchone()
    
    return render_template("editar_chofer.html", chofer=chofer)

@app.route("/eliminar_chofer/<int:id_chofer>")
def eliminar_chofer(id_chofer):
    if session.get("rol") != "encargado":
        return "Acceso denegado", 403
    
    with conectar_db() as conexion:
        conexion.execute("DELETE FROM asignacion_ruta WHERE id_chofer=?", (id_chofer,))
        conexion.execute("DELETE FROM chofer WHERE id_chofer=?", (id_chofer,))
    
    return redirect(url_for("listar_choferes"))

# ─── GESTIÓN DE CAMIONES (solo encargado) ─────────────────
@app.route("/camiones")
def listar_camiones():
    if session.get("rol") != "encargado":
        return "Acceso denegado", 403
    
    with conectar_db() as conexion:
        camiones = conexion.execute("SELECT * FROM camion").fetchall()
    
    return render_template("camiones.html", camiones=camiones)

@app.route("/registrar_camion", methods=["POST"])
def registrar_camion():
    if session.get("rol") != "encargado":
        return "Acceso denegado", 403
    
    numero_placa = request.form["numero_placa"]
    capacidad = request.form["capacidad"]
    tipo = request.form.get("tipo", "Recolector compactador")
    
    with conectar_db() as conexion:
        conexion.execute("""
            INSERT INTO camion (numero_placa, capacidad, tipo)
            VALUES (?, ?, ?)
        """, (numero_placa, capacidad, tipo))
    
    return redirect(url_for("listar_camiones"))

@app.route("/editar_camion/<int:id_camion>", methods=["POST"])
def editar_camion(id_camion):
    if session.get("rol") != "encargado":
        return "Acceso denegado", 403
    
    estado = request.form["estado"]
    ultimo_mantenimiento = request.form.get("ultimo_mantenimiento")
    
    with conectar_db() as conexion:
        if ultimo_mantenimiento:
            conexion.execute("""
                UPDATE camion SET estado=?, ultimo_mantenimiento=?
                WHERE id_camion=?
            """, (estado, ultimo_mantenimiento, id_camion))
        else:
            conexion.execute("""
                UPDATE camion SET estado=?
                WHERE id_camion=?
            """, (estado, id_camion))
    
    return redirect(url_for("listar_camiones"))

# ─── REPORTES CIUDADANOS ─────────────────────────────────
@app.route("/reportes")
def reportes():
    if "usuario_id" not in session:
        return redirect(url_for("login"))

    with conectar_db() as conexion:
        if session.get("rol") == "encargado":
            lista_reportes = conexion.execute("""
                SELECT r.*, u.nombre as usuario_nombre 
                FROM reporte r
                JOIN usuario u ON r.id_usuario = u.id_usuario
                ORDER BY r.fecha_reporte DESC
            """).fetchall()
        else:
            lista_reportes = conexion.execute("""
                SELECT * FROM reporte WHERE id_usuario=?
                ORDER BY fecha_reporte DESC
            """, (session["usuario_id"],)).fetchall()
    return render_template("reportes.html", reportes=lista_reportes)

@app.route("/registrar_reporte", methods=["POST"])
def registrar_reporte():
    if "usuario_id" not in session:
        return redirect(url_for("login"))

    descripcion      = request.form["descripcion"]
    fecha_reporte    = request.form["fecha_reporte"]
    colonia_afectada = request.form["colonia_afectada"]

    with conectar_db() as conexion:
        conexion.execute("""
            INSERT INTO reporte (descripcion, fecha_reporte, colonia_afectada, id_usuario)
            VALUES (?, ?, ?, ?)
        """, (descripcion, fecha_reporte, colonia_afectada, session["usuario_id"]))
    return redirect(url_for("reportes"))

@app.route("/actualizar_estado/<int:id_reporte>", methods=["POST"])
def actualizar_estado(id_reporte):
    if session.get("rol") != "encargado":
        return "Acceso denegado", 403

    nuevo_estado = request.form["estado_reporte"]

    with conectar_db() as conexion:
        conexion.execute("""
            UPDATE reporte SET estado_reporte=? WHERE id_reporte=?
        """, (nuevo_estado, id_reporte))
    return redirect(url_for("reportes"))

# ─── EJECUTAR ───────────────────────────────────────────
if __name__ == "__main__":
    app.run(debug=True)