from pymongo import MongoClient
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash

# Conexión
client = MongoClient("mongodb://localhost:27017/")
db = client["visionsecure_mx"]

print("🚀 Creando base de datos VisionSecureMX...")

# ============================================
# 1. Colección: personas
# ============================================
personas = db["personas"]

personas.create_index("nombre_completo")
personas.create_index("matricula", unique=True, sparse=True) # sparse=True permite documentos sin este campo
personas.create_index([("rol", 1), ("esta_activo", 1)])

print("✅ Colección 'personas' creada")

# ============================================
# 2. Colección: vehiculos
# ============================================
vehiculos = db["vehiculos"]

vehiculos.create_index("placa", unique=True)
vehiculos.create_index("id_persona") # FK a la colección personas
vehiculos.create_index("esta_activo")

print("✅ Colección 'vehiculos' creada")

# ============================================
# 3. Colección: accesos (con TTL)
# ============================================
accesos = db["accesos"]

accesos.create_index([("id_vehiculo", 1), ("hora_entrada", -1)])
accesos.create_index("id_persona")
accesos.create_index([("tipo", 1), ("hora_entrada", -1)])
accesos.create_index([("fue_autorizado", 1), ("motivo_denegacion", 1)])
accesos.create_index("placa_detectada")

# TTL: eliminar automáticamente después de 180 días
accesos.create_index("hora_entrada", expireAfterSeconds=15552000)  # 180 días

print("✅ Colección 'accesos' creada con TTL de 180 días")

# ============================================
# 4. Colección: visitantes (con TTL)
# ============================================
visitantes = db["visitantes"]

visitantes.create_index([("placa", 1), ("hora_entrada", -1)])
visitantes.create_index("rol_visitante")

# TTL: eliminar automáticamente después de 30 días
visitantes.create_index("hora_entrada", expireAfterSeconds=2592000)  # 30 días

print("✅ Colección 'visitantes' creada con TTL de 30 días")

# ============================================
# 5. Colección: plate_logs
# ============================================
plate_logs = db["plate_logs"]

plate_logs.create_index([("plate", 1), ("timestamp", -1)])
plate_logs.create_index([("date", 1), ("checker_id", 1)])

print("✅ Colección 'plate_logs' creada con índices")

# ============================================
# 6. Colección: usuarios (Sistema de Login)
# ============================================
usuarios = db["usuarios"]
usuarios.create_index("username", unique=True)

try:
    usuarios.insert_one({
        "username": "admin",
        "password": generate_password_hash("admin123"),
        "rol": "ADMIN",
        "fecha_creacion": datetime.now()
    })
    print("✅ Colección 'usuarios' creada. Usuario administrador insertado (admin / admin123)")
except Exception as e:
    print("✅ Colección 'usuarios' ya contenía al administrador o hubo un error.")


# ============================================
# DATOS DE PRUEBA
# ============================================

# 1. Crear persona
persona_id = personas.insert_one({
    "nombre_completo": "Miguel Angel",
    "rol": "ALUMNO",
    "telefono": "5512345678",
    "matricula": "ALU-2025-001",
    "esta_activo": True,
    "fecha_registro": datetime.now(),
}).inserted_id

print(f"✅ Persona creada: Miguel Angel")

# 2. Registrar vehículos vinculados a la persona
vehiculo1_id = vehiculos.insert_one({
    "placa": "AAD456B",
    "id_persona": persona_id,
    "tipo_vehiculo": "CARRO",
    "esta_activo": True,
    "modelo_vehiculo": "Nissan Sentra 2023",
    "fecha_alta": datetime.now()
}).inserted_id

vehiculos.insert_one({
    "placa": "XYZ789C",
    "id_persona": persona_id,
    "tipo_vehiculo": "CARRO",
    "esta_activo": True,
    "modelo_vehiculo": "Honda Civic 2022",
    "fecha_alta": datetime.now()
})

print("✅ Vehículos registrados")

# 3. Registrar un acceso de prueba
accesos.insert_one({
    "tipo": "MIEMBRO",
    "placa_detectada": "AAD456B",
    "caseta": "ACCESO_NORTE",
    "hora_entrada": datetime.now(),
    "id_persona": persona_id,
    "id_vehiculo": vehiculo1_id,
    "id_visitante": None,
    "fue_autorizado": True,
    "motivo_denegacion": None,
    "imagen_captura": None
})

print("✅ Acceso de prueba registrado")

# 4. Registrar un acceso denegado por placa no legible
accesos.insert_one({
    "tipo": "NO_IDENTIFICADO",
    "placa_detectada": None,
    "caseta": "ACCESO_NORTE",
    "hora_entrada": datetime.now(),
    "id_persona": None,
    "id_visitante": None,
    "fue_autorizado": False,
    "motivo_denegacion": "PLACA_NO_LEGIBLE",
    "imagen_captura": "capturas/2025-03-20_placa_ilegible.jpg"
})

print("✅ Acceso denegado por placa ilegible registrado")

# 5. Registrar un visitante
visitante_id = visitantes.insert_one({
    "nombre": "Carlos",
    "apellido_paterno": "Martínez",
    "apellido_materno": "López",
    "hora_entrada": datetime.now(),
    "placa": "VIS1234",
    "modelo_vehiculo": "Toyota Corolla",
    "rol_visitante": "VISITANTE",
    "motivo": "Entrevista de trabajo",
    "autorizado_por": persona_id
}).inserted_id

print("✅ Visitante registrado")

# 6. Registrar acceso de visitante
accesos.insert_one({
    "tipo": "VISITANTE",
    "placa_detectada": "VIS1234",
    "caseta": "ACCESO_NORTE",
    "hora_entrada": datetime.now(),
    "id_persona": None,
    "id_visitante": visitante_id,
    "fue_autorizado": True,
    "motivo_denegacion": None,
    "imagen_captura": None
})

print("✅ Acceso de visitante registrado")

# ============================================
# VERIFICACIÓN
# ============================================

print("\n" + "="*50)
print("📊 RESUMEN DE LA BASE DE DATOS")
print("="*50)

print(f"\n📁 Colección personas: {personas.count_documents({})} documentos")
print(f"📁 Colección vehiculos: {vehiculos.count_documents({})} documentos")
print(f"📁 Colección accesos: {accesos.count_documents({})} documentos")
print(f"📁 Colección visitantes: {visitantes.count_documents({})} documentos")

print("\n✅ Base de datos VisionSecureMX lista para usar")
print("\n🔐 Principios de privacidad implementados:")
print("   • Separación identidad/acceso (vehículos vinculados a personas)")
print("   • Sin registro de salidas (política de privacidad)")
print("   • TTL automático para accesos (180 días)")
print("   • TTL automático para visitantes (30 días)")
print("   • Manejo de placas no legibles (NO_IDENTIFICADO)")
print("   • Datos mínimos para visitantes")

client.close()