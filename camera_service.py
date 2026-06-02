#!/usr/bin/env python3
import sys
import os
import time
import cv2
import threading
import json
import base64
import redis
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import numpy as np

# Asegurar que reconozca los módulos del proyecto
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from alpr.alprSystem import ALPRSystem
from alpr.utils import get_latest_model_path
from database.db_manager import DBManager
from Levenshtein import distance as levenshtein_distance
        
print("🚀 Iniciando Microservicio de Visión ALPR...")

# Conectar a Redis y MongoDB
redis_client = redis.Redis(host='localhost', port=6379, db=0)
db_manager = DBManager()

# ==========================================
# INICIALIZAR SISTEMA ALPR
# ==========================================
try:
    plate_model = get_latest_model_path()
    if not plate_model:
        print("⚠️ No se encontró modelo entrenado. Usando yolov8n.pt temporal.")
        plate_model = "yolov8n.pt"

    alpr_system = ALPRSystem(plate_model_path=plate_model, vehicle_model_path="yolov8n.pt", plate_conf=0.25)
    print("✅ Motor YOLOv8/OpenVINO inicializado correctamente.")
except Exception as e:
    print(f"⚠️ Error al inicializar ALPRSystem: {e}")
    alpr_system = None

# Variables de estado compartidas
current_frame = None
lock = threading.Lock()
new_frame_event = threading.Event()  # Señal para no desperdiciar CPU codificando video inactivo
fallback_tracker = {}
recent_scans_cache = {} # Caché en memoria para evitar saturar MongoDB en validaciones

# Pool de hilos reusables para I/O (BD y Disco) previene la sobrecarga por creación masiva de hilos
io_executor = ThreadPoolExecutor(max_workers=4)

# Directorio estático para guardar los recortes optimizados (Object Storage Local)
IMG_DIR = os.path.join(os.path.dirname(__file__), "server", "static", "accesos")
os.makedirs(IMG_DIR, exist_ok=True)

def registrar_bd(placa_texto, vehiculo, crop_img):
    """Optimización: Guarda la imagen en disco y solo el enlace en MongoDB"""
    imagen_url = None
    if crop_img is not None:
        filename = f"{placa_texto}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jpg"
        filepath = os.path.join(IMG_DIR, filename)
        cv2.imwrite(filepath, crop_img)
        imagen_url = f"/static/accesos/{filename}"

    datos_acceso = {
        "placa_detectada": placa_texto,
        "caseta": "CÁMARA_PRINCIPAL",
        "hora_entrada": datetime.now(),
        "imagen_captura": imagen_url
    }

    if vehiculo:
        datos_acceso.update({
            "tipo": vehiculo.get("tipo_vehiculo", "Carro"),
            "id_persona": vehiculo.get("id_persona"),
            "id_visitante": None,
            "fue_autorizado": True,
            "motivo_denegacion": None,
        })
    else:
        datos_acceso.update({
            "tipo": "Desconocido",
            "id_persona": None,
            "id_visitante": None,
            "fue_autorizado": False,
            "motivo_denegacion": "Vehículo no registrado",
        })
    
    db_manager.db.accesos.insert_one(datos_acceso)

def procesar_y_registrar(placa_texto, crop_img):
    """Hilo asíncrono para buscar en DB y emitir a Redis sin detener el video"""
    # OPTIMIZACIÓN: Proyecciones en Mongo para transferir menos KB de RAM por la red
    vehiculo = db_manager.db.vehiculos.find_one({"placa": placa_texto}, {"tipo_vehiculo": 1, "modelo_vehiculo": 1, "id_persona": 1})
    visitante = db_manager.db.visitantes.find_one({"placa": placa_texto}, projection={"nombre": 1, "apellido_paterno": 1, "modelo_vehiculo": 1}, sort=[("hora_entrada", -1)]) if not vehiculo else None
    
    color, estado_texto, nombre_mostrar, tipo_mostrar, modelo_mostrar = "red", "DESCONOCIDO", "Sin registro", "N/A", "N/A"
    
    if vehiculo:
        tipo_mostrar, modelo_mostrar = vehiculo.get("tipo_vehiculo", "Carro"), vehiculo.get("modelo_vehiculo", "N/A")
        persona = db_manager.db.personas.find_one({"_id": vehiculo.get("id_persona")}, {"nombre_completo": 1, "rol": 1}) if vehiculo.get("id_persona") else None
        if persona:
            nombre_mostrar, color, estado_texto = persona.get("nombre_completo", "S/N"), "green", f"REGISTRADO ({persona.get('rol', '')})"
        else:
            color, estado_texto = "orange", "DATOS INCOMPLETOS"
    elif visitante:
        color, estado_texto, tipo_mostrar = "orange", "VISITANTE", "Carro"
        nombre_mostrar = f"{visitante.get('nombre', '')} {visitante.get('apellido_paterno', '')}".strip()
        modelo_mostrar = visitante.get("modelo_vehiculo", "N/A")

    latest_scan_data = {"placa": placa_texto, "color": color, "estado": estado_texto, "nombre": nombre_mostrar, "tipo": tipo_mostrar, "modelo": modelo_mostrar, "hora": datetime.now().strftime("%H:%M:%S")}
    redis_client.publish('alpr_new_scan', json.dumps(latest_scan_data))
    registrar_bd(placa_texto, vehiculo, crop_img)

def get_working_camera():
    """
    Intenta abrir cámaras automáticamente priorizando las externas.
    Si fallan todas, pregunta al usuario por consola.
    """
    source = os.environ.get("CAMERA_SOURCE")
    # Forzamos: Variable de entorno -> EMEET SmartCam (0) -> Otra cámara (2)
    sources_to_try = [int(source) if str(source).isdigit() else source] if source is not None else [0, 2]

    for src in sources_to_try:
        print(f"🔄 Buscando cámara automáticamente en el índice: {src}...")
        cap = cv2.VideoCapture(src)
        if cap.isOpened():
            ret, _ = cap.read()
            if ret:
                print(f"✅ Cámara {src} detectada y funcionando correctamente.")
                cap.release()
                return src
            else:
                print(f"⚠️ La cámara {src} se abrió pero no devuelve imagen.")
        else:
            print(f"❌ No se pudo acceder a la cámara {src}.")
        
        if cap is not None:
            cap.release()

    while True:
        print("\n⚠️ No se detectó ninguna cámara automáticamente.")
        print("\nOpciones de cámara comunes:")
        print("  0 = Cámara integrada (Laptop)")
        print("  1 = Primera cámara externa (USB)")
        print("  2 = Segunda cámara externa")
        user_input = input("👉 Ingresa el índice de la cámara a utilizar (o ruta del video): ").strip()
        source = int(user_input) if user_input.isdigit() else user_input
        
        cap = cv2.VideoCapture(source)
        if cap.isOpened():
            ret, _ = cap.read()
            if ret:
                print(f"✅ Cámara {source} detectada y funcionando correctamente.")
                cap.release()
                return source
        print(f"❌ Error: No se pudo acceder a la cámara {source}.")
        if cap is not None:
            cap.release()

def capture_loop(camera_source):
    global current_frame, fallback_tracker, recent_scans_cache
    
    cap = cv2.VideoCapture(camera_source)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    # Full HD (1080p) es el "Punto Dulce" para ALPR. 4K (3840x2160) saturaría demasiado el CPU.
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1920)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080)
    # Intentar forzar el autoenfoque (algunas cámaras USB lo soportan)
    cap.set(cv2.CAP_PROP_AUTOFOCUS, 1)

    last_process_time = time.time()
    PROCESS_INTERVAL = 0.2  # Procesar a 5 FPS para aliviar CPU
    last_redis_check = 0.0
    is_paused = False

    while True:
        ret, frame = cap.read()
        if not ret:
            time.sleep(0.01)
            continue
            
        current_time = time.time()

        # 🔥 Verificar estado de pausa (1 sola vez por segundo en lugar de 30 veces por segundo)
        if (current_time - last_redis_check) > 1.0:
            is_paused = redis_client.get('camera_paused') == b'True'
            last_redis_check = current_time
            
        if is_paused:
            with lock: current_frame = frame  # Quitamos el .copy() que consume RAM
            new_frame_event.set()
            time.sleep(0.05)
            continue

        output_frame = frame.copy()

        if alpr_system and (current_time - last_process_time) > PROCESS_INTERVAL:
            last_process_time = current_time
            try:
                # (Opcional) Aplicar filtro de nitidez para ayudar al OCR con imágenes borrosas
                # kernel_sharpening = np.array([[-1, -1, -1], 
                #                               [-1,  9, -1], 
                #                               [-1, -1, -1]])
                # frame_to_process = cv2.filter2D(frame, -1, kernel_sharpening)
                frame_to_process = frame

                # 1. Enviar el frame al Worker Asíncrono en lugar de bloquear el hilo
                alpr_system.enqueue_frame_for_processing(current_time, frame_to_process)
                
                # 2. Recoger el resultado asíncrono (si ya terminó de procesar alguno)
                async_data = alpr_system.get_async_result()
                if not async_data:
                    continue # Si YOLO/OCR siguen pensando, saltamos al siguiente frame sin detener el video
                    
                _, result = async_data

                # --- FALLBACK TRACKER LÓGICA (Mantenida intacta de tu original) ---
                claves_a_borrar = [k for k, v in fallback_tracker.items() if current_time - v['last_seen'] > 10]
                for k in claves_a_borrar: del fallback_tracker[k]
                    
                oficial_plates = [tp['most_frequent_text'].upper().replace('-', '').replace(' ', '') 
                                  for tp in alpr_system.plate_tracker.tracked_plates if tp.get('confirmed')]

                for p in result.get('processed_plates', []):
                    texto = p['text'].upper().replace('-', '').replace(' ', '')
                    if len(texto) >= 5 and texto.isalnum():
                        if texto not in fallback_tracker:
                            fallback_tracker[texto] = {'count': 1, 'last_seen': current_time, 'reported': False, 'crop': p.get('crop')}
                        else:
                            fallback_tracker[texto]['count'] += 1
                            fallback_tracker[texto]['last_seen'] = current_time
                        
                        # Requerir más frames para placas cortas en el fallback, evitando arruinar lecturas en progreso
                        fallback_thresh = 8 if len(texto) < 7 else 6
                        if fallback_tracker[texto]['count'] >= fallback_thresh and not fallback_tracker[texto]['reported'] and texto not in oficial_plates:
                            fallback_tracker[texto]['reported'] = True
                            if 'confirmed_plates' not in result: result['confirmed_plates'] = []
                            result['confirmed_plates'].append({'plate': texto, 'crop': fallback_tracker[texto]['crop']})
                            oficial_plates.append(texto)

                # Dibujar bounding boxes
                for v in result.get('vehicles', []): cv2.rectangle(output_frame, (v['bbox'][0], v['bbox'][1]), (v['bbox'][2], v['bbox'][3]), (255, 0, 0), 2)
                for p in result.get('plate_bboxes', []): cv2.rectangle(output_frame, (p['bbox'][0], p['bbox'][1]), (p['bbox'][2], p['bbox'][3]), (0, 255, 0), 2)
                for p in result.get('processed_plates', []): cv2.putText(output_frame, p['text'], (p['bbox'][0], p['bbox'][1] - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 0), 2)

                for plate_info in result.get('confirmed_plates', []):
                    placa_texto = plate_info['plate'].upper().replace('-', '').replace(' ', '')
                    
                    # ANTI-DUPLICADOS ULTRA RÁPIDO (Caché en Memoria, no bloquea el video)
                    es_duplicado = False
                    if placa_texto in recent_scans_cache:
                        tiempo_transcurrido = current_time - recent_scans_cache[placa_texto]
                        if tiempo_transcurrido < 60: # 60 segundos de cooldown por la misma placa
                            es_duplicado = True
                    
                    # 🔥 Iteración sin clonar todo el diccionario y con evaluación de cortocircuito
                    claves_viejas = []
                    for placa_reciente, timestamp_reciente in recent_scans_cache.items():
                        if current_time - timestamp_reciente > 120:
                            claves_viejas.append(placa_reciente)
                            continue
                            
                        if not es_duplicado and (current_time - timestamp_reciente < 5) and levenshtein_distance(placa_texto, placa_reciente) <= 2:
                            es_duplicado = True
                    
                    for k in claves_viejas:
                        del recent_scans_cache[k]
                    
                    if es_duplicado: continue
                    recent_scans_cache[placa_texto] = current_time

                    # Ejecutar BD y Redis de forma asíncrona sin bloquear la cámara
                    io_executor.submit(procesar_y_registrar, placa_texto, plate_info.get('crop'))

            except Exception as e:
                print(f"❌ Error ALPR: {e}")

        with lock: current_frame = output_frame  # Sin .copy()
        new_frame_event.set()  # Avisar al hilo de compresión que despierte
        time.sleep(0.005) # Pequeña pausa para no monopolizar el hilo principal

def stream_to_redis():
    """Transmite video en Base64 a Flask por Redis"""
    last_stream_time = time.time()
    STREAM_INTERVAL = 0.066  # Limitar stream a ~15 FPS para reducir uso de CPU en la codificación Base64
    
    while True:
        new_frame_event.wait()   # El hilo duerme aquí (0% CPU) hasta que capture_loop mande la señal
        new_frame_event.clear()
        
        with lock:
            if current_frame is None:
                continue
            frame_to_encode = current_frame  # Eliminamos .copy() para ahorrar memoria RAM
            
        current_time = time.time()
        if (current_time - last_stream_time) < STREAM_INTERVAL:
            continue
        last_stream_time = current_time

        # MEJORA: Aumentar resolución y calidad para que la placa no se vea borrosa en la web
        stream_frame = cv2.resize(frame_to_encode, (640, 480), interpolation=cv2.INTER_AREA)
        ret, buffer = cv2.imencode('.jpg', stream_frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
        if ret:
            frame_b64 = base64.b64encode(buffer).decode('utf-8')
            redis_client.publish('alpr_video_stream', frame_b64)

if __name__ == "__main__":
    cam_source = get_working_camera()
    threading.Thread(target=capture_loop, args=(cam_source,), daemon=True).start()
    try:
        stream_to_redis()
    except KeyboardInterrupt:
        print("\n🛑 Deteniendo el servicio de cámara limpiamente. ¡Hasta luego!")
        os._exit(0)