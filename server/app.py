from flask import Flask, render_template, request, jsonify
from database.db_manager import DBManager 
import os
from datetime import datetime
from bson.objectid import ObjectId

app = Flask(__name__)
db_manager = DBManager()

@app.route('/')
def index():
    return render_template('mobile.html')

@app.route('/api/verificar', methods=['POST'])
def verificar_placa():
    data = request.json
    identificador = data.get('placa', '').upper().strip()
    
    if not identificador:
        return jsonify({"status": "error", "mensaje": "⚠️ Ingresa una placa o serie", "tipo": ""})

    vehiculo = db_manager.db.placas_autorizadas.find_one({"placa": identificador})
    
    if vehiculo:
        rol = vehiculo.get('rol_miembro', 'S/R')
        tel = vehiculo.get('telefono', 'Sin Tel')
        return jsonify({
            "status": "success", 
            "mensaje": "✅ ACCESO PERMITIDO", 
            "tipo": f"Rol: {rol} | Tel: {tel}"
        })
    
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
    data = request.json
    placa = data.get('placa', '').upper().strip()
    id_miembro = data.get('id_miembro', '').strip()
    telefono = data.get('telefono', '').strip()
    tipo = data.get('tipo', 'Carro').strip()
    rol = data.get('rol', 'Alumno').strip()
    rol_otro = data.get('rol_otro', '').strip()

    if not placa:
        return jsonify({"status": "error", "mensaje": "⚠️ La placa o serie es obligatoria"})

    if rol == "Otro" and rol_otro:
        rol = rol_otro

    try:
        campos_a_actualizar = {
            "placa": placa,
            "rol_miembro": rol.upper(),
            "esta_activo": True,
            "tipo_vehiculo": tipo
        }
        
        if telefono: campos_a_actualizar["telefono"] = telefono
        
        if id_miembro:
            try:
                campos_a_actualizar["id_miembro"] = ObjectId(id_miembro)
            except:
                campos_a_actualizar["id_miembro"] = id_miembro

        # $setOnInsert crea la fecha_alta solo la primera vez para no perder la fecha original
        db_manager.db.placas_autorizadas.update_one(
            {"placa": placa},
            {
                "$set": campos_a_actualizar,
                "$setOnInsert": {"fecha_alta": datetime.utcnow()}
            },
            upsert=True
        )
        return jsonify({"status": "success", "mensaje": f"✅ Registrado exitosamente"})
    except Exception as e:
        return jsonify({"status": "error", "mensaje": f"Error: {str(e)}"})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)