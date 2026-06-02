from pymongo import MongoClient
from datetime import datetime, timedelta
import os
import glob
import hashlib
import bcrypt
from bson.binary import Binary
from bson.objectid import ObjectId
from bson.errors import InvalidId


class DBManager:
    def __init__(self, uri="mongodb://localhost:27017/", database="visionsecure_mx"):
        self.client = None
        self.db = None
        
        try:
            # TIMEOUT Y CONNECTION POOL: Previene que la app se congele si la BD falla
            self.client = MongoClient(
                uri, 
                serverSelectionTimeoutMS=5000, 
                maxPoolSize=50
            )
            self.db = self.client[database]

            # Colecciones originales
            self.personas = self.db["personas"]
            self.vehiculos = self.db["vehiculos"]
            self.accesos = self.db["accesos"]
            self.visitantes = self.db["visitantes"]

            # Colecciones nuevas para el sistema ALPR
            self.users = self.db["users"]
            self.plate_logs = self.db["plate_logs"]
            self.shifts = self.db["shifts"]

            # Crear usuario admin por defecto si no existe
            self._crear_admin_default()

            print("✅ Conectado a VisionSecureMX correctamente.")

        except Exception as e:
            print(f"❌ Error al conectar con MongoDB: {e}")

    # ==================== USUARIOS ====================

    def _crear_admin_default(self):
        """Crear usuario administrador por defecto si no existe"""
        if self.users.count_documents({"username": "admin"}) == 0:
            admin_pass = os.getenv("ADMIN_PASSWORD", "admin123")
            hashed = bcrypt.hashpw(admin_pass.encode('utf-8'), bcrypt.gensalt())
            self.users.insert_one({
                "username": "admin",
                "password": hashed,
                "nombre": "Administrador",
                "role": "admin",
                "activo": True,
                "creado_en": datetime.now()
            })
            print("✅ Usuario admin creado por defecto.")

    def authenticate_user(self, username, password):
        """Autenticar usuario con username y password"""
        user = self.users.find_one({"username": username, "activo": True})
        
        if not user:
            return None
        
        # Intentar con hash SHA256
        hashed = hashlib.sha256(password.encode()).hexdigest()
        if user.get("password") == hashed:
            return user
        stored_password = user.get("password")
        if not stored_password:
            return None

        password_bytes = password.encode('utf-8')

        # Nuevo método con bcrypt (preferido)
        if isinstance(stored_password, (bytes, Binary)):
            if isinstance(stored_password, Binary):
                stored_password = bytes(stored_password)
            if bcrypt.checkpw(password_bytes, stored_password):
                return user
        
        # Intentar con texto plano (compatibilidad)
        if user.get("password") == password:
            return user
        # Método legacy con SHA256 o texto plano (para migración automática)
        elif isinstance(stored_password, str):
            hashed_input = hashlib.sha256(password_bytes).hexdigest()
            if stored_password == hashed_input or stored_password == password:
                new_hashed = bcrypt.hashpw(password_bytes, bcrypt.gensalt())
                self.users.update_one({"_id": user["_id"]}, {"$set": {"password": new_hashed}})
                return user
        
        return None

    def create_user(self, username_or_data, password=None, nombre=None, role="checador"):
        """Crear un nuevo usuario"""
        try:
            if isinstance(username_or_data, dict):
                data = username_or_data
                if self.users.find_one({"username": data.get("username")}):
                    return {"success": False, "error": "El usuario ya existe"}
                
                if "password" in data and data.get("password"):
                    data["password"] = bcrypt.hashpw(data["password"].encode('utf-8'), bcrypt.gensalt())
                data["creado_en"] = datetime.now()
                
                self.users.insert_one(data)
                return {"success": True}
            else:
                username = username_or_data
                if self.users.find_one({"username": username}):
                    return {"success": False, "error": "El usuario ya existe"}
                
                hashed = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())
                self.users.insert_one({
                    "username": username,
                    "password": hashed,
                    "nombre": nombre,
                    "role": role,
                    "activo": True,
                    "creado_en": datetime.now()
                })
                return {"success": True}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def get_all_users(self):
        """Obtener todos los usuarios"""
        try:
            return list(self.users.find({}, {"password": 0}))
        except Exception as e:
            print(f"Error obteniendo usuarios: {e}")
            return []

    def update_user(self, user_id, data):
        """Actualizar datos de un usuario"""
        try:
            oid = ObjectId(user_id)
        except InvalidId:
            return {"success": False, "error": "ID de usuario inválido"}
            
        try:
            if "password" in data and data.get("password"):
                data["password"] = bcrypt.hashpw(data["password"].encode('utf-8'), bcrypt.gensalt())
            else:
                data.pop("password", None) # Evitar guardar una contraseña vacía
            self.users.update_one({"_id": oid}, {"$set": data})
            return {"success": True}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def delete_user(self, user_id):
        """Desactivar un usuario (borrado lógico)"""
        try:
            oid = ObjectId(user_id)
        except InvalidId:
            return {"success": False, "error": "ID de usuario inválido"}
            
        try:
            self.users.update_one(
                {"_id": oid},
                {"$set": {"activo": False}}
            )
            return {"success": True}
        except Exception as e:
            return {"success": False, "error": str(e)}

    # ==================== TURNOS ====================

    def start_shift(self, user_id):
        """Iniciar turno de un usuario"""
        try:
            self.shifts.insert_one({
                "user_id": user_id,
                "inicio": datetime.now(),
                "fin": None,
                "activo": True
            })
        except Exception as e:
            print(f"Error iniciando turno: {e}")

    def end_shift(self, user_id):
        """Finalizar turno activo de un usuario"""
        try:
            self.shifts.update_one(
                {"user_id": user_id, "activo": True},
                {"$set": {"fin": datetime.now(), "activo": False}}
            )
        except Exception as e:
            print(f"Error finalizando turno: {e}")

    # ==================== DETECCIONES DE PLACAS ====================

    def log_plate_detection(self, plate, vehicle_type, user_id, checker_username):
        """Registrar una detección de placa"""
        try:
            ahora = datetime.now()
            result = self.plate_logs.insert_one({
                "plate": plate,
                "vehicle_type": vehicle_type,
                "checker_id": user_id,
                "checker_username": checker_username,
                "timestamp": ahora,
                "date": ahora.strftime("%Y-%m-%d"),
                "time": ahora.strftime("%H:%M:%S"),
                "authorized": None
            })
            return result.inserted_id
        except Exception as e:
            print(f"Error registrando detección: {e}")
            return None

    def get_today_detections(self, user_id=None):
        """Obtener detecciones del día actual, opcionalmente filtradas por usuario"""
        try:
            hoy = datetime.now().strftime("%Y-%m-%d")
            query = {"date": hoy}
            if user_id:
                query["checker_id"] = user_id
            return list(self.plate_logs.find(query).sort("timestamp", -1))
        except Exception as e:
            print(f"Error obteniendo detecciones de hoy: {e}")
            return []

    def search_plate_history(self, plate, limit=50):
        """Obtener historial de detecciones de una placa específica"""
        try:
            return list(
                self.plate_logs.find({"plate": plate})
                .sort("timestamp", -1)
                .limit(limit)
            )
        except Exception as e:
            print(f"Error buscando historial: {e}")
            return []

    def get_plate_statistics(self, plate):
        """Obtener estadísticas de una placa"""
        try:
            logs = list(self.plate_logs.find({"plate": plate}).sort("timestamp", 1))
            
            if not logs:
                return None
            
            checkers = list({log.get("checker_username", "") for log in logs})
            
            return {
                "total_detections": len(logs),
                "first_seen": logs[0]["timestamp"],
                "last_seen": logs[-1]["timestamp"],
                "unique_checkers": checkers
            }
        except Exception as e:
            print(f"Error obteniendo estadísticas de placa: {e}")
            return None

    # ==================== MÉTODOS ORIGINALES ====================

    def check_and_update_plate(self, fecha, hora, placa, tipo_vehiculo, user_id=None, checker_username="sistema"):
        fecha_hora_str = f"{fecha} {hora}"
        ahora = datetime.strptime(fecha_hora_str, "%Y-%m-%d %H:%M:%S")

        # Mejora: Registrar toda detección, sin importar el resultado.
        log_id = self.log_plate_detection(placa, tipo_vehiculo, user_id, checker_username)

        try:
            vehiculo = self.vehiculos.find_one({"placa": placa})

            if vehiculo:
                # 2. Validar si el vehículo está activo.
                if not vehiculo.get("esta_activo", False):
                    if log_id: self.plate_logs.update_one({"_id": log_id}, {"$set": {"authorized": False}})
                    return {"status": "denegado", "motivo": "VEHICULO_INACTIVO"}

                id_persona = vehiculo.get("id_persona")
                id_vehiculo = vehiculo["_id"]

                # 3. Validar si la persona asociada existe Y está activa.
                persona = self.personas.find_one({
                    "_id": id_persona,
                    "esta_activo": True
                })

                if persona:
                    rol_persona = persona.get("rol", "DESCONOCIDO")

                    self.accesos.insert_one({
                        "tipo": "MIEMBRO",
                        "placa_detectada": placa,
                        "caseta": "ACCESO_PRINCIPAL",
                        "hora_entrada": ahora,
                        "id_persona": id_persona,
                        "id_vehiculo": id_vehiculo,
                        "id_visitante": None,
                        "fue_autorizado": True,
                        "motivo_denegacion": None,
                        "imagen_captura": None
                    })

                    if log_id: self.plate_logs.update_one({"_id": log_id}, {"$set": {"authorized": True}})
                    return {"status": "autorizado", "tipo": "miembro", "rol": rol_persona}

                else:
                    # La persona no existe o está inactiva.
                    if log_id: self.plate_logs.update_one({"_id": log_id}, {"$set": {"authorized": False}})
                    return {"status": "denegado", "motivo": "PERSONA_INACTIVA"}
            else:
                visitante_existente = self.visitantes.find_one({
                    "placa": placa,
                    "hora_entrada": {"$gte": datetime.now() - timedelta(days=30)}
                })

                if visitante_existente:
                    self.accesos.insert_one({
                        "tipo": "VISITANTE",
                        "placa_detectada": placa,
                        "caseta": "ACCESO_PRINCIPAL",
                        "hora_entrada": ahora,
                        "id_persona": None,
                        "id_vehiculo": None,
                        "id_visitante": visitante_existente["_id"],
                        "fue_autorizado": True,
                        "motivo_denegacion": None,
                        "imagen_captura": None
                    })
                    if log_id: self.plate_logs.update_one({"_id": log_id}, {"$set": {"authorized": True}})
                    return {"status": "autorizado", "tipo": "visitante_recurrente"}
                else:
                    self.accesos.insert_one({
                        "tipo": "VISITANTE_NO_REGISTRADO",
                        "placa_detectada": placa,
                        "caseta": "ACCESO_PRINCIPAL",
                        "hora_entrada": ahora,
                        "id_persona": None,
                        "id_vehiculo": None,
                        "id_visitante": None,
                        "fue_autorizado": False,
                        "motivo_denegacion": "VISITANTE_NO_REGISTRADO",
                        "imagen_captura": None
                    })
                    if log_id: self.plate_logs.update_one({"_id": log_id}, {"$set": {"authorized": False}})
                    return {"status": "pendiente", "tipo": "visitante_nuevo", "placa": placa}

        except Exception as e:
            print(f"❌ Error al registrar movimiento: {e}")
            if log_id:
                self.plate_logs.update_one(
                    {"_id": log_id},
                    {"$set": {"authorized": False, "error": str(e)}}
                )
            return {"status": "error", "error": str(e)}

    def registrar_visitante(self, placa, nombre, apellido_paterno, apellido_materno,
                            modelo_vehiculo, motivo, autorizado_por=None):
        try:
            visitante = {
                "nombre": nombre,
                "apellido_paterno": apellido_paterno,
                "apellido_materno": apellido_materno,
                "hora_entrada": datetime.now(),
                "placa": placa,
                "modelo_vehiculo": modelo_vehiculo,
                "rol_visitante": "VISITANTE",
                "motivo": motivo,
                "autorizado_por": autorizado_por
            }
            result = self.visitantes.insert_one(visitante)
            visitante_id = result.inserted_id

            self.accesos.insert_one({
                "tipo": "VISITANTE",
                "placa_detectada": placa,
                "caseta": "ACCESO_PRINCIPAL",
                "hora_entrada": datetime.now(),
                "id_persona": None,
                "id_vehiculo": None,
                "id_visitante": visitante_id,
                "fue_autorizado": True,
                "motivo_denegacion": None,
                "imagen_captura": None
            })

            return {"success": True, "id": str(visitante_id)}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def registrar_placa_no_legible(self, imagen_captura=None, caseta="ACCESO_PRINCIPAL"):
        try:
            self.accesos.insert_one({
                "tipo": "NO_IDENTIFICADO",
                "placa_detectada": None,
                "caseta": caseta,
                "hora_entrada": datetime.now(),
                "id_persona": None,
                "id_vehiculo": None,
                "id_visitante": None,
                "fue_autorizado": False,
                "motivo_denegacion": "PLACA_NO_LEGIBLE",
                "imagen_captura": imagen_captura
            })
            return {"status": "denegado", "motivo": "PLACA_NO_LEGIBLE"}
        except Exception as e:
            return {"status": "error", "error": str(e)}

    def search_plate_data(self, placa):
        try:
            vehiculo = self.vehiculos.find_one({"placa": placa})
            if vehiculo:
                persona = self.personas.find_one({"_id": vehiculo.get("id_persona")})
                if persona:
                    return {
                        "placa": placa,
                        "tipo": "miembro",
                        "rol": persona.get("rol"),
                        "nombre": persona.get("nombre_completo"),
                        "tipo_vehiculo": vehiculo.get("tipo_vehiculo", "CARRO"),
                        "esta_activo": vehiculo.get("esta_activo", False)
                    }

            visitante = self.visitantes.find_one({
                "placa": placa,
                "hora_entrada": {"$gte": datetime.now() - timedelta(days=30)}
            })
            if visitante:
                return {
                    "placa": placa,
                    "tipo": "visitante",
                    "nombre": f"{visitante['nombre']} {visitante['apellido_paterno']}",
                    "motivo": visitante.get("motivo"),
                    "fecha_entrada": visitante["hora_entrada"]
                }
            return None
        except Exception as e:
            print(f"Error buscando placa: {e}")
            return None

    def find_latest_capture(self, placa):
        try:
            acceso = self.accesos.find_one(
                {"placa_detectada": placa, "imagen_captura": {"$ne": None}},
                sort=[("hora_entrada", -1)]
            )
            if acceso and acceso.get("imagen_captura"):
                image_path = acceso["imagen_captura"]
                if os.path.exists(image_path):
                    return image_path

            search_pattern = f"capturas/{placa}_*.jpg"
            files = glob.glob(search_pattern)
            if files:
                return max(files, key=os.path.getctime)
            return None
        except Exception as e:
            print(f"Error buscando captura: {e}")
            return None

    def fetch_recent_records(self, limit=200):
        try:
            # AGREGACIÓN (N+1 SOLVED): Hace el cruce de tablas (join) directo en la BD 
            # en vez de hacer cientos de consultas desde Python.
            pipeline = [
                {"$sort": {"hora_entrada": -1}},
                {"$limit": limit},
                {"$lookup": {
                    "from": "personas",
                    "localField": "id_persona",
                    "foreignField": "_id",
                    "as": "persona_info"
                }},
                {"$lookup": {
                    "from": "visitantes",
                    "localField": "id_visitante",
                    "foreignField": "_id",
                    "as": "visitante_info"
                }}
            ]
            
            registros = list(self.accesos.aggregate(pipeline))
            
            for r in registros:
                r["_id"] = str(r["_id"])
                
                if r.get("id_persona"): r["id_persona"] = str(r["id_persona"])
                if r.get("id_vehiculo"): r["id_vehiculo"] = str(r["id_vehiculo"])
                if r.get("id_visitante"): r["id_visitante"] = str(r["id_visitante"])
                
                if r.get("persona_info"):
                    persona = r["persona_info"][0]
                    r["info_adicional"] = {"rol": persona.get("rol"), "nombre": persona.get("nombre_completo")}
                elif r.get("visitante_info"):
                    visitante = r["visitante_info"][0]
                    r["info_adicional"] = {"nombre": f"{visitante.get('nombre', '')} {visitante.get('apellido_paterno', '')}".strip(), "motivo": visitante.get("motivo")}
                
                # Limpiar la salida para no mandar datos crudos innecesarios al frontend
                r.pop("persona_info", None)
                r.pop("visitante_info", None)
                
            return registros
        except Exception as e:
            print(f"Error al obtener registros: {e}")
            return []

    def get_daily_access_report(self, target_date):
        """
        Obtiene todos los registros de acceso para una fecha específica,
        enriquecidos con datos de personas o visitantes.
        """
        try:
            start_of_day = target_date.replace(hour=0, minute=0, second=0, microsecond=0)
            end_of_day = target_date.replace(hour=23, minute=59, second=59, microsecond=999999)

            pipeline = [
                {"$match": {"hora_entrada": {"$gte": start_of_day, "$lte": end_of_day}}},
                {"$sort": {"hora_entrada": 1}},
                {"$lookup": {
                    "from": "personas", "localField": "id_persona", "foreignField": "_id", "as": "persona_info"
                }},
                {"$lookup": {
                    "from": "visitantes", "localField": "id_visitante", "foreignField": "_id", "as": "visitante_info"
                }}
            ]
            
            registros = list(self.accesos.aggregate(pipeline))
            
            for r in registros:
                r["_id"] = str(r["_id"])
                
                if r.get("id_persona"): r["id_persona"] = str(r["id_persona"])
                if r.get("id_vehiculo"): r["id_vehiculo"] = str(r["id_vehiculo"])
                if r.get("id_visitante"): r["id_visitante"] = str(r["id_visitante"])
                
                if r.get("persona_info"):
                    persona = r["persona_info"][0]
                    r["info_adicional"] = {"rol": persona.get("rol"), "nombre": persona.get("nombre_completo")}
                elif r.get("visitante_info"):
                    visitante = r["visitante_info"][0]
                    r["info_adicional"] = {"nombre": f"{visitante.get('nombre', '')} {visitante.get('apellido_paterno', '')}".strip(), "motivo": visitante.get("motivo")}
                
                r.pop("persona_info", None)
                r.pop("visitante_info", None)
            return registros
        except Exception as e:
            print(f"Error generando reporte diario: {e}")
            return []

    def get_estadisticas(self):
        try:
            total_accesos_hoy = self.accesos.count_documents({
                "hora_entrada": {"$gte": datetime.now().replace(hour=0, minute=0, second=0)}
            })
            personas_activas = self.personas.count_documents({"esta_activo": True})
            visitantes_mes = self.visitantes.count_documents({
                "hora_entrada": {"$gte": datetime.now().replace(day=1, hour=0, minute=0, second=0)}
            })
            accesos_denegados = self.accesos.count_documents({
                "fue_autorizado": False,
                "hora_entrada": {"$gte": datetime.now().replace(hour=0, minute=0, second=0)}
            })
            return {
                "accesos_hoy": total_accesos_hoy,
                "personas_activas": personas_activas,
                "visitantes_mes": visitantes_mes,
                "accesos_denegados_hoy": accesos_denegados
            }
        except Exception as e:
            print(f"Error obteniendo estadísticas: {e}")
            return {}

    def close(self):
        try:
            if self.client:
                self.client.close()
                print("🔌 Conexión con VisionSecureMX cerrada.")
        except:
            pass