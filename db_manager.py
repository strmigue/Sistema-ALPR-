from pymongo import MongoClient
from datetime import datetime
import os
import glob


class DBManager:
    def __init__(self, uri="mongodb://localhost:27017/", database="visionsecure_mx"):
        self.client = None
        self.db = None
        
        try:
            self.client = MongoClient(uri)
            self.db = self.client[database]

            self.miembros = self.db["miembros"]
            self.placas_autorizadas = self.db["placas_autorizadas"]
            self.accesos = self.db["accesos"]
            self.visitantes = self.db["visitantes"]

            print("✅ Conectado a VisionSecureMX correctamente.")

        except Exception as e:
            print(f"❌ Error al conectar con MongoDB: {e}")

    def check_and_update_plate(self, fecha, hora, placa, tipo_vehiculo):
        """
        Registra entrada/salida automática con política de privacidad
        Args:
            fecha: str fecha en formato YYYY-MM-DD
            hora: str hora en formato HH:MM:SS
            placa: str número de placa
            tipo_vehiculo: str tipo de vehículo
        Returns:
            dict con resultado del proceso
        """
        fecha_hora_str = f"{fecha} {hora}"
        ahora = datetime.strptime(fecha_hora_str, "%Y-%m-%d %H:%M:%S")
        mes_actual = ahora.strftime("%Y-%m")

        try:
            # 1. Verificar si la placa está autorizada
            placa_autorizada = self.placas_autorizadas.find_one({
                "placa": placa,
                "esta_activo": True
            })

            # CASO 1: PLACA AUTORIZADA (MIEMBRO)
            if placa_autorizada:
                id_miembro = placa_autorizada["id_miembro"]
                rol_miembro = placa_autorizada["rol_miembro"]

                # Obtener miembro
                miembro = self.miembros.find_one({"_id": id_miembro})

                if miembro:
                    # Actualizar contador de entradas
                    mes_ultimo = miembro.get("mes_ultimo_acceso", "")
                    
                    if mes_ultimo == mes_actual:
                        # Mismo mes: incrementar contador
                        self.miembros.update_one(
                            {"_id": id_miembro},
                            {"$inc": {"contador_entradas": 1}}
                        )
                        # Actualizar estadísticas mensuales
                        self.miembros.update_one(
                            {"_id": id_miembro, "estadisticas_mensuales.mes": mes_actual},
                            {"$inc": {"estadisticas_mensuales.$.cantidad": 1}}
                        )
                    else:
                        # Nuevo mes: resetear contador y agregar nueva estadística
                        self.miembros.update_one(
                            {"_id": id_miembro},
                            {
                                "$set": {
                                    "contador_entradas": 1,
                                    "mes_ultimo_acceso": mes_actual
                                },
                                "$push": {
                                    "estadisticas_mensuales": {
                                        "mes": mes_actual,
                                        "cantidad": 1
                                    }
                                }
                            }
                        )

                    # Registrar acceso (SIN DATOS PERSONALES)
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

                    print(f"🟢 ENTRADA AUTORIZADA - {rol_miembro} - Placa {placa}")
                    return {"status": "autorizado", "tipo": "miembro", "rol": rol_miembro}

            # CASO 2: PLACA NO AUTORIZADA (VISITANTE)
            else:
                # Verificar si ya existe como visitante en los últimos 30 días
                visitante_existente = self.visitantes.find_one({
                    "placa": placa,
                    "hora_entrada": {"$gte": datetime.now() - timedelta(days=30)}
                })

                if visitante_existente:
                    # Visitante recurrente: registrar acceso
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
                    
                    print(f"🟢 ENTRADA AUTORIZADA - Visitante recurrente - Placa {placa}")
                    return {"status": "autorizado", "tipo": "visitante_recurrente"}
                else:
                    # Nuevo visitante: requiere registro
                    print(f"⚠️ Placa {placa} no autorizada - Registrar como visitante")
                    return {"status": "pendiente", "tipo": "visitante_nuevo", "placa": placa}

        except Exception as e:
            print(f"❌ Error al registrar movimiento: {e}")
            return {"status": "error", "error": str(e)}

    def registrar_visitante(self, placa, nombre, apellido_paterno, apellido_materno, 
                           modelo_vehiculo, motivo, autorizado_por=None):
        """Registrar un nuevo visitante"""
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
            
            # Registrar acceso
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
            
            print(f"✅ Visitante {nombre} registrado correctamente")
            return {"success": True, "id": str(visitante_id)}
            
        except Exception as e:
            print(f"❌ Error registrando visitante: {e}")
            return {"success": False, "error": str(e)}

    def registrar_placa_no_legible(self, imagen_captura=None, caseta="ACCESO_PRINCIPAL"):
        """Registrar evento de placa no legible"""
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
            
            print(f"🔴 ACCESO DENEGADO - Placa no legible")
            return {"status": "denegado", "motivo": "PLACA_NO_LEGIBLE"}
            
        except Exception as e:
            print(f"❌ Error registrando placa no legible: {e}")
            return {"status": "error", "error": str(e)}

    def search_plate_data(self, placa):
        """Buscar información de una placa (para consultas)"""
        try:
            # Buscar en placas autorizadas
            placa_info = self.placas_autorizadas.find_one({"placa": placa})
            
            if placa_info:
                # Obtener información del miembro (sin exponer datos innecesarios)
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
            
            # Buscar en visitantes recientes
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
        """Buscar última captura de imagen para una placa"""
        try:
            # Buscar en accesos la imagen más reciente
            acceso = self.accesos.find_one(
                {"placa_detectada": placa, "imagen_captura": {"$ne": None}},
                sort=[("hora_entrada", -1)]
            )
            
            if acceso and acceso.get("imagen_captura"):
                image_path = acceso["imagen_captura"]
                if os.path.exists(image_path):
                    return image_path
            
            # Búsqueda en archivos como fallback
            search_pattern = f"captures/{placa}_*.jpg"
            files = glob.glob(search_pattern)
            
            if files:
                return max(files, key=os.path.getctime)
                
            return None
            
        except Exception as e:
            print(f"Error buscando captura: {e}")
            return None

    def fetch_recent_records(self, limit=200):
        """Obtener registros recientes (para la interfaz)"""
        try:
            registros = list(
                self.accesos
                .find()
                .sort("hora_entrada", -1)
                .limit(limit)
            )
            
            # Enriquecer con información de miembro o visitante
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
        """Obtener estadísticas del sistema"""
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
        """Cerrar conexión con MongoDB"""
        try:
            if self.client:
                self.client.close()
                print("🔌 Conexión con VisionSecureMX cerrada.")
        except:
            pass