from pymongo import MongoClient
from datetime import datetime, timedelta

# Conexión
client = MongoClient("mongodb://localhost:27017/")
db = client["visionsecure_mx"]

print("🚀 Creando base de datos VisionSecureMX...")

# ============================================
# 1. Colección: miembros (sin datos personales)
# ============================================
miembros = db["miembros"]

miembros.create_index("clave_miembro", unique=True)
miembros.create_index("placas_autorizadas")
miembros.create_index([("rol", 1), ("esta_activo", 1)])

print("✅ Colección 'miembros' creada")

# ============================================
# 2. Colección: placas_autorizadas (lista blanca)
# ============================================
placas_autorizadas = db["placas_autorizadas"]

placas_autorizadas.create_index("placa", unique=True)
placas_autorizadas.create_index("esta_activo")
placas_autorizadas.create_index("id_miembro")

print("✅ Colección 'placas_autorizadas' creada")

# ============================================
# 3. Colección: accesos (con TTL)
# ============================================
accesos = db["accesos"]

accesos.create_index([("placa_detectada", 1), ("hora_entrada", -1)])
accesos.create_index("id_miembro")
accesos.create_index([("tipo", 1), ("hora_entrada", -1)])
accesos.create_index([("fue_autorizado", 1), ("motivo_denegacion", 1)])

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
# DATOS DE PRUEBA
# ============================================

# 1. Crear miembro (sin datos personales en esta colección)
miembro_id = miembros.insert_one({
    "rol": "DOCENTE",
    "departamento": "Ingeniería en Sistemas",
    "clave_miembro": "DOC-2025-001",
    "esta_activo": True,
    "fecha_registro": datetime.now(),
    "placas_autorizadas": ["AAD456B", "XYZ789C"],
    "modelo_vehiculo": "Nissan Sentra 2023",
    "contador_entradas": 0,
    "mes_ultimo_acceso": "2025-03",
    "estadisticas_mensuales": []
}).inserted_id

print(f"✅ Miembro creado: DOC-2025-001")

# 2. Registrar placas en lista blanca (separación de identidad)
placas_autorizadas.insert_many([
    {
        "placa": "AAD456B",
        "id_miembro": miembro_id,
        "rol_miembro": "DOCENTE",
        "esta_activo": True,
        "modelo_vehiculo": "Nissan Sentra 2023",
        "fecha_alta": datetime.now()
    },
    {
        "placa": "XYZ789C",
        "id_miembro": miembro_id,
        "rol_miembro": "DOCENTE",
        "esta_activo": True,
        "modelo_vehiculo": "Honda Civic 2022",
        "fecha_alta": datetime.now()
    }
])

print("✅ Placas autorizadas registradas")

# 3. Registrar un acceso de prueba (miembro)
accesos.insert_one({
    "tipo": "MIEMBRO",
    "placa_detectada": "AAD456B",
    "caseta": "ACCESO_NORTE",
    "hora_entrada": datetime.now(),
    "id_miembro": miembro_id,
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
    "id_miembro": None,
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
    "autorizado_por": miembro_id
}).inserted_id

print("✅ Visitante registrado")

# 6. Registrar acceso de visitante
accesos.insert_one({
    "tipo": "VISITANTE",
    "placa_detectada": "VIS1234",
    "caseta": "ACCESO_NORTE",
    "hora_entrada": datetime.now(),
    "id_miembro": None,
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

print(f"\n📁 Colección miembros: {miembros.count_documents({})} documentos")
print(f"📁 Colección placas_autorizadas: {placas_autorizadas.count_documents({})} documentos")
print(f"📁 Colección accesos: {accesos.count_documents({})} documentos")
print(f"📁 Colección visitantes: {visitantes.count_documents({})} documentos")

print("\n✅ Base de datos VisionSecureMX lista para usar")
print("\n🔐 Principios de privacidad implementados:")
print("   • Separación identidad/acceso (placas_autorizadas sin datos personales)")
print("   • Sin registro de salidas (política de privacidad)")
print("   • TTL automático para accesos (180 días)")
print("   • TTL automático para visitantes (30 días)")
print("   • Manejo de placas no legibles (NO_IDENTIFICADO)")
print("   • Datos mínimos para visitantes")

client.close()