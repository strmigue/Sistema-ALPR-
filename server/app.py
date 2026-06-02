from flask import Flask, render_template, request, jsonify, send_file, Response, session, redirect, url_for
from database.db_manager import DBManager 
import os
from datetime import datetime, time
import time as time_lib
from bson.objectid import ObjectId
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError
from .report_generator import generar_pdf_accesos
import io
import cv2
import threading
from werkzeug.security import generate_password_hash, check_password_hash
import base64
from flask_socketio import SocketIO
import redis
import json

app = Flask(__name__)
app.secret_key = os.environ.get('FLASK_SECRET_KEY', 'visionsecure_mx_secret_key') # Llave desde entorno
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='threading')
db_manager = DBManager()
redis_client = redis.Redis(host='localhost', port=6379, db=0)
redis_client.set('camera_paused', 'False') # Estado inicial

# ==========================================
# ASEGURAR CREDENCIALES POR DEFECTO
# ==========================================
if not db_manager.db.usuarios.find_one({"username": os.environ.get('DEFAULT_ADMIN_USER', 'admin')}):
    db_manager.db.usuarios.insert_one({
        "username": os.environ.get('DEFAULT_ADMIN_USER', 'admin'),
        "password": generate_password_hash(os.environ.get('DEFAULT_ADMIN_PASS', 'admin123')),
        "rol": "ADMIN",
        "fecha_creacion": datetime.now()
    })
    print("✅ Usuario 'admin' autogenerado exitosamente en app.py")

# ==========================================
# SUSCRIPTOR DE REDIS (MICROSERVICIOS)
# ==========================================
def redis_listener():
    pubsub = redis_client.pubsub()
    pubsub.subscribe('alpr_video_stream', 'alpr_new_scan')
    for message in pubsub.listen():
        if message['type'] == 'message':
            channel = message['channel'].decode('utf-8')
            if channel == 'alpr_video_stream':
                socketio.emit('video_frame', {'image': 'data:image/jpeg;base64,' + message['data'].decode('utf-8')})
            elif channel == 'alpr_new_scan':
                data = json.loads(message['data'].decode('utf-8'))
                redis_client.set('latest_scan', message['data'])
                socketio.emit('new_scan', data)

threading.Thread(target=redis_listener, daemon=True).start()

@app.route('/')
def dashboard():
    if 'usuario' not in session:
        return redirect(url_for('login'))
    return render_template('dashboard.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        user = db_manager.db.usuarios.find_one({"username": username})
        
        if user and check_password_hash(user['password'], password):
            session['usuario'] = user['username']
            session['rol'] = user.get('rol', 'USER')
            return redirect(url_for('dashboard'))
        return render_template('login.html', error="Credenciales incorrectas")
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/mobile')
def mobile_app():
    return render_template('mobile.html')

@app.route('/api/verificar', methods=['POST'])
def verificar_placa():
    # silent=True evita crashes si el formato no es JSON, y el 'or {}' 
    # previene el AttributeError (NoneType has no attribute 'get')
    data = request.get_json(silent=True) or {}
    identificador = data.get('placa', '').upper().replace('-', '').replace(' ', '').strip()
    
    if not identificador:
        return jsonify({"status": "error", "mensaje": "⚠️ Ingresa una placa o serie", "tipo": ""})

    # 1. Buscar el vehículo por la placa
    vehiculo = db_manager.db.vehiculos.find_one({"placa": identificador})
    
    if vehiculo:
        # 2. Si el vehículo existe, buscar a la persona asociada
        id_persona = vehiculo.get('id_persona')
        if id_persona:
            persona = db_manager.db.personas.find_one({"_id": id_persona})
            if persona:
                nombre = persona.get('nombre_completo', 'S/N')
                rol = persona.get('rol', 'S/R')
                return jsonify({
                    "status": "success", 
                    "mensaje": f"✅ {nombre}", 
                    "tipo": f"Rol: {rol} | Placa: {identificador}"
                })

        # Caso raro: vehículo registrado pero sin persona asociada (dato huérfano)
        return jsonify({"status": "warning", "mensaje": "⚠️ VEHÍCULO SIN DUEÑO", "tipo": "Contactar a administración"})
    
    # 3. Si no está en vehículos, verificar si ha sido visto por la cámara (lógica existente)
    stats = db_manager.get_plate_statistics(identificador)
    if stats:
        ultima_vez = stats['last_seen'].strftime('%Y-%m-%d %H:%M:%S')
        return jsonify({
            "status": "warning", 
            "mensaje": "⚠️ VISTO POR CÁMARA", 
            "tipo": f"Sin registrar. Última vez: {ultima_vez}"
        })
        
    return jsonify({
        "status": "denied", 
        "mensaje": "❌ ACCESO DENEGADO", 
        "tipo": "Vehículo no registrado en el sistema"
    })

@app.route('/api/registrar', methods=['POST'])
def registrar_vehiculo():
    data = request.get_json(silent=True) or {}
    # Datos de la persona
    nombre_completo = data.get('nombre_completo', '').strip()
    rol = data.get('rol', 'Alumno').strip()
    telefono = data.get('telefono', '').strip()
    matricula = data.get('matricula', '').strip() # Nuevo campo importante

    # Datos del vehículo
    placa = data.get('placa', '').upper().replace('-', '').replace(' ', '').strip()
    tipo_vehiculo = data.get('tipo_vehiculo', 'Carro').strip()

    if not nombre_completo or not placa:
        return jsonify({"status": "error", "mensaje": "⚠️ Nombre y Placa son obligatorios"})

    try:
        # 1. Buscar o crear a la persona. Usamos la matrícula como identificador único si existe, sino el nombre.
        # Usar `find_one_and_update` con `upsert=True` es la forma más eficiente de hacerlo.
        query_persona = {"matricula": matricula} if matricula else {"nombre_completo": nombre_completo}
        
        update_persona = {
            "$set": {
                "nombre_completo": nombre_completo,
                "rol": rol.upper(),
                "telefono": telefono,
                "esta_activo": True
            },
            "$setOnInsert": {"fecha_registro": datetime.utcnow()}
        }
        if matricula:
            update_persona["$set"]["matricula"] = matricula

        persona_doc = db_manager.db.personas.find_one_and_update(
            query_persona,
            update_persona,
            upsert=True,
            return_document=ReturnDocument.AFTER # Devuelve el documento después de actualizarlo
        )
        id_persona = persona_doc['_id']

        # 2. Crear o actualizar el vehículo y vincularlo a la persona
        db_manager.db.vehiculos.update_one(
            {"placa": placa},
            {
                "$set": {"tipo_vehiculo": tipo_vehiculo, "esta_activo": True, "id_persona": id_persona},
                "$setOnInsert": {"fecha_alta": datetime.utcnow()}
            },
            upsert=True
        )
        return jsonify({"status": "success", "mensaje": f"✅ Registrado exitosamente"})
    except DuplicateKeyError:
        return jsonify({"status": "error", "mensaje": "⚠️ La placa o matrícula ya existe en el sistema"})
    except Exception as e:
        return jsonify({"status": "error", "mensaje": f"Error: {str(e)}"})

@app.route('/api/reporte_diario')
def reporte_diario():
    fecha_str = request.args.get('fecha') # Formato esperado: YYYY-MM-DD
    formato = request.args.get('formato', 'json')

    if not fecha_str:
        return jsonify({"status": "error", "mensaje": "Se requiere una fecha."}), 400

    try:
        target_date = datetime.strptime(fecha_str, "%Y-%m-%d")
    except ValueError:
        return jsonify({"status": "error", "mensaje": "Formato de fecha inválido. Usar YYYY-MM-DD."}), 400

    # Obtener los registros usando el nuevo método del DBManager
    registros = db_manager.get_daily_access_report(target_date)

    if formato == 'pdf':
        # Generar y devolver el archivo PDF
        pdf_bytes = generar_pdf_accesos(registros, target_date)
        return send_file(
            io.BytesIO(pdf_bytes),
            mimetype='application/pdf',
            as_attachment=True,
            download_name=f'reporte_accesos_{fecha_str}.pdf'
        )
    else:
        # Devolver los datos en formato JSON
        return jsonify(registros)

@app.route('/api/vehiculos', methods=['GET'])
def get_vehiculos():
    # OPTIMIZACIÓN MONGODB: Utilizar $lookup para evitar hacer una consulta extra por cada vehículo (Problema N+1)
    pipeline = [
        {
            "$lookup": {
                "from": "personas",
                "localField": "id_persona",
                "foreignField": "_id",
                "as": "persona_info"
            }
        },
        {"$unwind": {"path": "$persona_info", "preserveNullAndEmptyArrays": True}},
        {"$sort": {"fecha_alta": -1}}
    ]
    
    lista_vehiculos = [
        {
            "placa": v.get("placa", "N/A"),
            "tipo": v.get("tipo_vehiculo", "N/A"),
            "modelo": v.get("modelo_vehiculo", "N/A"),
            "nombre": v.get("persona_info", {}).get("nombre_completo", "Sin asignar"),
            "rol": v.get("persona_info", {}).get("rol", "N/A"),
            "fecha_alta": v.get("fecha_alta").strftime("%Y-%m-%d %H:%M") if isinstance(v.get("fecha_alta"), datetime) else "N/A",
            "activo": v.get("esta_activo", False)
        }
        for v in db_manager.db.vehiculos.aggregate(pipeline)
    ]
    return jsonify(lista_vehiculos)

@app.route('/api/visitantes', methods=['GET'])
def get_visitantes():
    visitantes_cursor = db_manager.db.visitantes.find().sort("hora_entrada", -1)
    lista_visitantes = []
    for vis in visitantes_cursor:
        lista_visitantes.append({
            "nombre": f"{vis.get('nombre', '')} {vis.get('apellido_paterno', '')}".strip(),
            "placa": vis.get("placa", "N/A"),
            "modelo": vis.get("modelo_vehiculo", "N/A"),
            "motivo": vis.get("motivo", "N/A"),
            "hora_entrada": vis.get("hora_entrada").strftime("%Y-%m-%d %H:%M") if vis.get("hora_entrada") else "N/A",
        })
    return jsonify(lista_visitantes)

@app.route('/api/registrar_visitante', methods=['POST'])
def api_registrar_visitante():
    data = request.get_json(silent=True) or {}
    nombre = data.get('nombre', '').strip()
    apellidos = data.get('apellidos', '').strip()
    placa = data.get('placa', '').upper().replace('-', '').replace(' ', '').strip()
    modelo = data.get('modelo', '').strip()
    motivo = data.get('motivo', '').strip()

    if not nombre or not placa:
        return jsonify({"status": "error", "mensaje": "⚠️ Nombre y Placa son obligatorios"})

    nuevo_visitante = {
        "nombre": nombre,
        "apellido_paterno": apellidos,
        "apellido_materno": "",
        "hora_entrada": datetime.now(),
        "placa": placa,
        "modelo_vehiculo": modelo,
        "rol_visitante": "VISITANTE",
        "motivo": motivo,
        "autorizado_por": None
    }
    
    try:
        visitante_id = db_manager.db.visitantes.insert_one(nuevo_visitante).inserted_id

        # Automáticamente registrar su acceso en caseta al ser registrado como visitante
        db_manager.db.accesos.insert_one({
            "tipo": "VISITANTE",
            "placa_detectada": placa,
            "caseta": "ACCESO_PRINCIPAL",
            "hora_entrada": datetime.now(),
            "id_persona": None,
            "id_visitante": visitante_id,
            "fue_autorizado": True,
            "motivo_denegacion": None,
            "imagen_captura": None
        })

        return jsonify({"status": "success", "mensaje": "✅ Visitante registrado y acceso concedido"})
    except Exception as e:
        return jsonify({"status": "error", "mensaje": f"Error: {str(e)}"})

# ==========================================
# NUEVOS ENDPOINTS PARA EL DASHBOARD WEB
# ==========================================

@app.route('/api/stats')
def get_dashboard_stats():
    # Calcular el inicio del día actual para los filtros
    hoy_inicio = datetime.combine(datetime.now().date(), time.min)
    
    # 1. Accesos hoy
    accesos_hoy = db_manager.db.accesos.count_documents({"hora_entrada": {"$gte": hoy_inicio}})
    
    # 2. Permitidos hoy
    permitidos_hoy = db_manager.db.accesos.count_documents({
        "hora_entrada": {"$gte": hoy_inicio},
        "fue_autorizado": True
    })
    
    # 3. Alertas / Denegados hoy
    alertas_hoy = db_manager.db.accesos.count_documents({
        "hora_entrada": {"$gte": hoy_inicio},
        "fue_autorizado": False
    })
    
    # 4. Obtener TODOS los eventos del día
    eventos_cursor = db_manager.db.accesos.find({"hora_entrada": {"$gte": hoy_inicio}}).sort("hora_entrada", -1)
    eventos_recientes = []
    placas_vistas_hoy = set()
    
    for evento in eventos_cursor:
        placa = evento.get("placa_detectada", "S/N")
        
        # Mostrar solo un registro por placa (el más reciente) para evitar que el historial se inunde
        if placa in placas_vistas_hoy:
            continue
        placas_vistas_hoy.add(placa)
        
        eventos_recientes.append({
            "hora": evento.get("hora_entrada").strftime("%H:%M:%S") if evento.get("hora_entrada") else "N/A",
            "placa": placa,
            "tipo": evento.get("tipo", "Desconocido"),
            "estado": "Permitido" if evento.get("fue_autorizado") else "Denegado",
            "motivo": evento.get("motivo_denegacion", "")
        })

    return jsonify({
        "stats": {
            "accesos_hoy": accesos_hoy,
            "permitidos_hoy": permitidos_hoy,
            "alertas_hoy": alertas_hoy,
            "pendientes": 0 # Puedes ajustar esta lógica según tus necesidades
        },
        "eventos": eventos_recientes
    })

# ==========================================
# ENDPOINTS DE ADMINISTRACIÓN (NUEVOS)
# ==========================================

@app.route('/api/usuarios', methods=['GET', 'POST'])
def gestionar_usuarios():
    if 'usuario' not in session or session.get('rol') != 'ADMIN':
        return jsonify({"status": "error", "mensaje": "No autorizado"}), 403
        
    if request.method == 'GET':
        usuarios = list(db_manager.db.usuarios.find({}, {"password": 0})) # Excluir hashes
        for u in usuarios:
            u['_id'] = str(u['_id'])
            if 'fecha_creacion' in u and isinstance(u['fecha_creacion'], datetime):
                u['fecha_creacion'] = u['fecha_creacion'].strftime("%Y-%m-%d %H:%M:%S")
        return jsonify(usuarios)

    elif request.method == 'POST':
        data = request.get_json(silent=True) or {}
        username = data.get('username', '').strip()
        password = data.get('password', '').strip()
        rol = data.get('rol', 'USER').strip()
        
        if not username or not password:
            return jsonify({"status": "error", "mensaje": "Usuario y contraseña requeridos"})
            
        try:
            db_manager.db.usuarios.insert_one({
                "username": username,
                "password": generate_password_hash(password),
                "rol": rol,
                "fecha_creacion": datetime.now()
            })
            return jsonify({"status": "success", "mensaje": f"Usuario {username} creado exitosamente"})
        except DuplicateKeyError:
            return jsonify({"status": "error", "mensaje": "El nombre de usuario ya existe"})

@app.route('/api/usuarios/<username>', methods=['DELETE'])
def eliminar_usuario(username):
    if 'usuario' not in session or session.get('rol') != 'ADMIN':
        return jsonify({"status": "error", "mensaje": "No autorizado"}), 403
        
    if username == 'admin' or username == session.get('usuario'):
        return jsonify({"status": "error", "mensaje": "No puedes eliminar tu propio usuario o el admin principal"}), 400
        
    resultado = db_manager.db.usuarios.delete_one({"username": username})
    if resultado.deleted_count > 0:
        return jsonify({"status": "success", "mensaje": f"Usuario {username} eliminado"})
    return jsonify({"status": "error", "mensaje": "Usuario no encontrado"}), 404

@app.route('/api/usuarios/<username>/password', methods=['PUT'])
def cambiar_password(username):
    if 'usuario' not in session or session.get('rol') != 'ADMIN':
        return jsonify({"status": "error", "mensaje": "No autorizado"}), 403
        
    data = request.get_json(silent=True) or {}
    new_password = data.get('password')
    if not new_password:
        return jsonify({"status": "error", "mensaje": "La nueva contraseña es requerida"}), 400
        
    db_manager.db.usuarios.update_one(
        {"username": username},
        {"$set": {"password": generate_password_hash(new_password)}}
    )
    return jsonify({"status": "success", "mensaje": "Contraseña actualizada exitosamente"})

@app.route('/api/lista_negra', methods=['GET', 'POST'])
def manage_blacklist():
    if 'usuario' not in session:
        return jsonify({"status": "error", "mensaje": "No autorizado"}), 403

    if request.method == 'POST':
        data = request.get_json(silent=True) or {}
        placa = data.get('placa', '').upper().replace('-', '').replace(' ', '').strip()
        motivo = data.get('motivo', 'Sin motivo especificado').strip()
        
        if not placa:
            return jsonify({"status": "error", "mensaje": "La placa es obligatoria"})
            
        db_manager.db.lista_negra.update_one(
            {"placa": placa},
            {"$set": {"motivo": motivo, "registrado_por": session.get('usuario'), "fecha_registro": datetime.now()}},
            upsert=True
        )
        return jsonify({"status": "success", "mensaje": f"Placa {placa} añadida a lista negra"})
    
    # GET: Listar la lista negra
    records = list(db_manager.db.lista_negra.find({}, {"_id": 0}).sort("fecha_registro", -1))
    for r in records:
        if 'fecha_registro' in r and isinstance(r['fecha_registro'], datetime):
            r['fecha_registro'] = r['fecha_registro'].strftime("%Y-%m-%d %H:%M")
    return jsonify(records)

@app.route('/api/lista_negra/<placa>', methods=['DELETE'])
def remove_blacklist(placa):
    if 'usuario' not in session:
        return jsonify({"status": "error", "mensaje": "No autorizado"}), 403
        
    db_manager.db.lista_negra.delete_one({"placa": placa.upper()})
    return jsonify({"status": "success", "mensaje": "Vehículo removido de la lista negra"})

@app.route('/api/historial', methods=['GET'])
def busqueda_historica():
    query = request.args.get('q', '').strip().upper()
    fecha_inicio = request.args.get('inicio')
    fecha_fin = request.args.get('fin')
    
    filtros = {}
    if query:
        # Búsqueda parcial de la placa usando Regex (ej: buscar "AAA" trae "AAA123")
        filtros["placa_detectada"] = {"$regex": query}
        
    if fecha_inicio and fecha_fin:
        try:
            start_date = datetime.strptime(fecha_inicio, "%Y-%m-%d")
            # Incluir hasta las 23:59:59 del último día
            end_date = datetime.strptime(fecha_fin, "%Y-%m-%d").replace(hour=23, minute=59, second=59)
            filtros["hora_entrada"] = {"$gte": start_date, "$lte": end_date}
        except ValueError:
            return jsonify({"status": "error", "mensaje": "Formato de fecha inválido. Use YYYY-MM-DD"}), 400
            
    # Retornar los últimos 150 registros para no sobrecargar el navegador
    eventos_cursor = db_manager.db.accesos.find(filtros).sort("hora_entrada", -1).limit(150)
    
    resultados = []
    for ev in eventos_cursor:
        resultados.append({
            "hora": ev.get("hora_entrada").strftime("%Y-%m-%d %H:%M:%S") if ev.get("hora_entrada") else "N/A",
            "placa": ev.get("placa_detectada", "S/N"),
            "tipo": ev.get("tipo", "Desconocido"),
            "estado": "Permitido" if ev.get("fue_autorizado") else "Denegado",
            "motivo": ev.get("motivo_denegacion", "")
        })
        
    return jsonify(resultados)

@app.route('/api/entrenar', methods=['POST'])
def api_entrenar():
    if 'usuario' not in session or session.get('rol') != 'ADMIN':
        return jsonify({"status": "error", "mensaje": "No autorizado"}), 403
    try:
        # OPTIMIZACIÓN CRÍTICA: Ejecutar el entrenamiento como un proceso del sistema operativo
        # Totalmente independiente de la aplicación web Flask para no colapsar la memoria y el CPU.
        import subprocess
        import sys
        subprocess.Popen([sys.executable, "training/train.py"])
        return jsonify({"status": "success", "mensaje": "Entrenamiento iniciado en segundo plano. Revisa la consola."})
    except Exception as e:
        return jsonify({"status": "error", "mensaje": f"Error: {str(e)}"})

@app.route('/api/camera/toggle', methods=['POST'])
def toggle_camera():
    # Leer de Redis de forma segura y cambiar estado (sin usar variables globales)
    estado_actual = redis_client.get('camera_paused') == b'True'
    nuevo_estado = not estado_actual
    redis_client.set('camera_paused', str(nuevo_estado))
    return jsonify({"status": "success", "paused": nuevo_estado})

@app.route('/api/latest_scan', methods=['GET'])
def api_latest_scan():
    """Endpoint para que el panel derecho obtenga el auto en vivo"""
    datos_redis = redis_client.get('latest_scan')
    if datos_redis:
        return jsonify({"status": "success", "data": json.loads(datos_redis.decode('utf-8'))})
    return jsonify({"status": "waiting"})

@app.route('/api/logs/descargar', methods=['GET'])
def descargar_logs():
    """Endpoint para descargar el archivo físico de logs del sistema"""
    if 'usuario' not in session or session.get('rol') != 'ADMIN':
        return jsonify({"status": "error", "mensaje": "No autorizado"}), 403
        
    # Buscar el log en la raíz del proyecto
    log_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'logs', 'alpr_system.log')
    if os.path.exists(log_path):
        return send_file(log_path, as_attachment=True, download_name=f'alpr_system_{datetime.now().strftime("%Y%m%d_%H%M")}.log')
    return jsonify({"status": "error", "mensaje": "Archivo de log no encontrado"}), 404

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)