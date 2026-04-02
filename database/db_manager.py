from pymongo import MongoClient
from datetime import datetime, timedelta
import os
import glob
import hashlib


class DBManager:
    def __init__(self, uri="mongodb://localhost:27017/", database="visionsecure_mx"):
        self.client = None
        self.db = None
        
        try:
            self.client = MongoClient(uri)
            self.db = self.client[database]

            # Colecciones originales
            self.miembros = self.db["miembros"]
            self.placas_autorizadas = self.db["placas_autorizadas"]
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
            hashed = hashlib.sha256("admin123".encode()).hexdigest()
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
        
        # Intentar con texto plano (compatibilidad)
        if user.get("password") == password:
            return user
        
        return None

    def create_user(self, username_or_data, password=None, nombre=None, role="checador"):
        """Crear un nuevo usuario"""
        try:
            if isinstance(username_or_data, dict):
                data = username_or_data
                if self.users.find_one({"username": data.get("username")}):
                    return {"success": False, "error": "El usuario ya existe"}
                
                if "password" in data:
                    data["password"] = hashlib.sha256(data["password"].encode()).hexdigest()
                data["creado_en"] = datetime.now()
                
                self.users.insert_one(data)
                return {"success": True}
            else:
                username = username_or_data
                if self.users.find_one({"username": username}):
                    return {"success": False, "error": "El usuario ya existe"}
                
                hashed = hashlib.sha256(password.encode()).hexdigest()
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
            from bson import ObjectId
            if "password" in data:
                data["password"] = hashlib.sha256(data["password"].encode()).hexdigest()
            self.users.update_one({"_id": ObjectId(user_id)}, {"$set": data})
            return {"success": True}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def delete_user(self, user_id):
        """Desactivar un usuario (borrado lógico)"""
        try:
            from bson import ObjectId
            self.users.update_one(
                {"_id": ObjectId(user_id)},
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
            self.plate_logs.insert_one({
                "plate": plate,
                "vehicle_type": vehicle_type,
                "checker_id": user_id,
                "checker_username": checker_username,
                "timestamp": ahora,
                "date": ahora.strftime("%Y-%m-%d"),
                "time": ahora.strftime("%H:%M:%S")
            })
        except Exception as e:
            print(f"Error registrando detección: {e}")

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

    def check_and_update_plate(self, fecha, hora, placa, tipo_vehiculo):
        fecha_hora_str = f"{fecha} {hora}"
        ahora = datetime.strptime(fecha_hora_str, "%Y-%m-%d %H:%M:%S")
        mes_actual = ahora.strftime("%Y-%m")

        try:
            placa_autorizada = self.placas_autorizadas.find_one({
                "placa": placa,
                "esta_activo": True
            })

            if placa_autorizada:
                id_miembro = placa_autorizada["id_miembro"]
                rol_miembro = placa_autorizada["rol_miembro"]
                miembro = self.miembros.find_one({"_id": id_miembro})

                if miembro:
                    mes_ultimo = miembro.get("mes_ultimo_acceso", "")
                    if mes_ultimo == mes_actual:
                        self.miembros.update_one(
                            {"_id": id_miembro},
                            {"$inc": {"contador_entradas": 1}}
                        )
                        self.miembros.update_one(
                            {"_id": id_miembro, "estadisticas_mensuales.mes": mes_actual},
                            {"$inc": {"estadisticas_mensuales.$.cantidad": 1}}
                        )
                    else:
                        self.miembros.update_one(
                            {"_id": id_miembro},
                            {
                                "$set": {"contador_entradas": 1, "mes_ultimo_acceso": mes_actual},
                                "$push": {"estadisticas_mensuales": {"mes": mes_actual, "cantidad": 1}}
                            }
                        )

                    self.accesos.insert_one({
                        "tipo": "MIEMBRO",
                        "placa_detectada": placa,
                        "caseta": "ACCESO_PRINCIPAL",
                        "hora_entrada": ahora,
                        "id_miembro": id_miembro,
                        "id_visitante": None,
                        "fue_autorizado": True,
                        "motivo_denegacion": None,
                        "imagen_captura": None
                    })

                    return {"status": "autorizado", "tipo": "miembro", "rol": rol_miembro}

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
                        "id_miembro": None,
                        "id_visitante": visitante_existente["_id"],
                        "fue_autorizado": True,
                        "motivo_denegacion": None,
                        "imagen_captura": None
                    })
                    return {"status": "autorizado", "tipo": "visitante_recurrente"}
                else:
                    return {"status": "pendiente", "tipo": "visitante_nuevo", "placa": placa}

        except Exception as e:
            print(f"❌ Error al registrar movimiento: {e}")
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
                "id_miembro": None,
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
                "id_miembro": None,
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
            placa_info = self.placas_autorizadas.find_one({"placa": placa})
            if placa_info:
                miembro = self.miembros.find_one({"_id": placa_info["id_miembro"]})
                if miembro:
                    return {
                        "placa": placa,
                        "tipo": "miembro",
                        "rol": placa_info["rol_miembro"],
                        "departamento": miembro.get("departamento"),
                        "modelo_vehiculo": placa_info["modelo_vehiculo"],
                        "esta_activo": placa_info["esta_activo"]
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

            search_pattern = f"captures/{placa}_*.jpg"
            files = glob.glob(search_pattern)
            if files:
                return max(files, key=os.path.getctime)
            return None
        except Exception as e:
            print(f"Error buscando captura: {e}")
            return None

    def fetch_recent_records(self, limit=200):
        try:
            registros = list(self.accesos.find().sort("hora_entrada", -1).limit(limit))
            for r in registros:
                r["_id"] = str(r["_id"])
                if r.get("id_miembro"):
                    miembro = self.miembros.find_one({"_id": r["id_miembro"]})
                    if miembro:
                        r["info_adicional"] = {
                            "rol": miembro.get("rol"),
                            "departamento": miembro.get("departamento")
                        }
                elif r.get("id_visitante"):
                    visitante = self.visitantes.find_one({"_id": r["id_visitante"]})
                    if visitante:
                        r["info_adicional"] = {
                            "nombre": f"{visitante['nombre']} {visitante['apellido_paterno']}",
                            "motivo": visitante.get("motivo")
                        }
            return registros
        except Exception as e:
            print(f"Error al obtener registros: {e}")
            return []

    def get_estadisticas(self):
        try:
            total_accesos_hoy = self.accesos.count_documents({
                "hora_entrada": {"$gte": datetime.now().replace(hour=0, minute=0, second=0)}
            })
            miembros_activos = self.miembros.count_documents({"esta_activo": True})
            visitantes_mes = self.visitantes.count_documents({
                "hora_entrada": {"$gte": datetime.now().replace(day=1, hour=0, minute=0, second=0)}
            })
            accesos_denegados = self.accesos.count_documents({
                "fue_autorizado": False,
                "hora_entrada": {"$gte": datetime.now().replace(hour=0, minute=0, second=0)}
            })
            return {
                "accesos_hoy": total_accesos_hoy,
                "miembros_activos": miembros_activos,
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