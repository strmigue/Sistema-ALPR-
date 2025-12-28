import os
import threading
import tkinter as tk
from tkinter import ttk
from PIL import Image, ImageTk, ImageDraw
import cv2
import glob
from datetime import datetime
import numpy as np
import easyocr
import re
from Levenshtein import distance as levenshtein_distance
import mysql.connector
from ultralytics import YOLO

# Configuración de EasyOCR para español/inglés
reader = easyocr.Reader(['en', 'es'])

# ------------------------------
# GESTOR DE BASE DE DATOS (MySQL/phpMyAdmin) - MEJORADO
# ------------------------------
class DBManager:
    def __init__(self, host="localhost", user="root", password="12345", database="alpr_db"):
        self.host = host
        self.user = user
        self.password = password
        self.database = database
        self.connection = None
        self.cursor = None
        
        try:
            self.connection = mysql.connector.connect(
                host=self.host,
                user=self.user,
                password=self.password, 
                database=self.database
            )
            self.cursor = self.connection.cursor()
            print("✅ Conexión a la base de datos exitosa.")
        except mysql.connector.Error as err:
            print(f"❌ Error al conectar a MySQL. Asegúrate de que XAMPP esté activo: {err}")

    # Este método será usado por ALPRSystem para el registro inteligente
    def check_and_update_plate(self, fecha, hora, placa, tipo_vehiculo):
        if self.connection is None or not self.connection.is_connected():
            return
        
        try:
            # 1. INTENTAR ENCONTRAR la placa
            select_sql = "SELECT id, veces_registrada FROM registros_placas WHERE placa = %s"
            self.cursor.execute(select_sql, (placa,))
            result = self.cursor.fetchone() # Obtiene la primera coincidencia
            
            if result:
                # 2. PLACA ENCONTRADA: Actualizar el contador, fecha y hora
                plate_id, current_count = result
                new_count = current_count + 1
                
                update_sql = """
                    UPDATE registros_placas 
                    SET 
                        veces_registrada = %s, 
                        ultima_hora = %s, 
                        fecha = %s
                    WHERE 
                        id = %s
                """
                self.cursor.execute(update_sql, (new_count, hora, fecha, plate_id))
                print(f"📝 Placa {placa} (ID: {plate_id}) ACTUALIZADA. Veces registradas: {new_count}.")
                
            else:
                # 3. PLACA NUEVA: Insertar nueva fila (el contador empieza en 1)
                insert_sql = """
                    INSERT INTO registros_placas (fecha, ultima_hora, placa, tipo_vehiculo, veces_registrada) 
                    VALUES (%s, %s, %s, %s, 1)
                """
                self.cursor.execute(insert_sql, (fecha, hora, placa, tipo_vehiculo)) 
                new_id = self.cursor.lastrowid
                print(f"📝 Placa {placa} (ID: {new_id}) REGISTRADA. (Primera vez).")
                
            self.connection.commit()
            
        except mysql.connector.Error as err:
            print(f"❌ Error al actualizar/insertar datos en DB: {err}")

    # Método para la consulta de la GUI
    def search_plate_data(self, placa):
        """Busca una placa específica y devuelve todos sus datos."""
        if self.connection is None or not self.connection.is_connected():
            return None

        sql = "SELECT fecha, ultima_hora, placa, tipo_vehiculo, veces_registrada FROM registros_placas WHERE placa = %s"
        self.cursor.execute(sql, (placa,))
        result = self.cursor.fetchone()
        
        # Devolver un diccionario con los nombres de las columnas para Tkinter
        if result:
            columns = ['fecha', 'ultima_hora', 'placa', 'tipo_vehiculo', 'veces_registrada']
            return dict(zip(columns, result))
        return None

    # Método para encontrar la imagen de la consulta de la GUI
    def find_latest_capture(self, placa):
        """Busca el archivo de imagen más reciente para la placa."""
        search_pattern = f"captures/{placa}_*.jpg"
        files = glob.glob(search_pattern)
        
        if not files:
            return None
            
        latest_file = max(files, key=os.path.getctime)
        return latest_file

    # Nuevo: obtener registros recientes (para llenar el Treeview)
    def fetch_recent_records(self, limit=200):
        """Devuelve una lista de tuplas (placa, fecha, ultima_hora, tipo_vehiculo, veces_registrada)."""
        if self.connection is None or not self.connection.is_connected():
            return []
        try:
            sql = "SELECT placa, fecha, ultima_hora, tipo_vehiculo, veces_registrada FROM registros_placas ORDER BY fecha DESC, ultima_hora DESC LIMIT %s"
            self.cursor.execute(sql, (limit,))
            return self.cursor.fetchall()
        except Exception as e:
            print(f"Error al obtener registros: {e}")
            return []

    def close(self):
        if self.connection and self.connection.is_connected():
            self.cursor.close()
            self.connection.close()
            print("Cerrando conexión a la base de datos.")

# ------------------------------
# CLASES DE DETECCIÓN Y RASTREO
# ------------------------------
class PlateTracker:
    def __init__(self, max_frames_to_live=10, similarity_threshold=2):
        self.tracked_plates = []
        self.max_frames_to_live = max_frames_to_live
        self.similarity_threshold = similarity_threshold

    def update(self, detected_texts):
        # Actualizar la "vida" de las placas rastreadas
        for plate in self.tracked_plates:
            plate['frames_since_seen'] += 1

        # Intentar hacer coincidir las nuevas detecciones con las existentes
        for text in detected_texts:
            best_match = None
            min_dist = self.similarity_threshold + 1

            for plate in self.tracked_plates:
                # Usamos el texto más frecuente para la comparación de distancia
                dist = levenshtein_distance(text, plate['most_frequent_text']) 
                if dist < min_dist:
                    min_dist = dist
                    best_match = plate
            
            if min_dist <= self.similarity_threshold:
                # Coincidencia encontrada, actualizar
                best_match['readings'].append(text)
                best_match['frames_since_seen'] = 0
                # Actualizar el texto más frecuente
                counts = {r: best_match['readings'].count(r) for r in set(best_match['readings'])}
                best_match['most_frequent_text'] = max(counts, key=counts.get)
            else:
                # No hay coincidencia, crear nuevo tracker
                self.tracked_plates.append({
                    'readings': [text],
                    'most_frequent_text': text,
                    'frames_since_seen': 0,
                    'confirmed': False
                })

        # Eliminar trackers viejos
        self.tracked_plates = [p for p in self.tracked_plates if p['frames_since_seen'] < self.max_frames_to_live]

    def get_confirmed_plates(self, confirmation_threshold=5):
        confirmed = []
        for plate in self.tracked_plates:
            if len(plate['readings']) >= confirmation_threshold and not plate['confirmed']:
                plate['confirmed'] = True
                confirmed.append(plate['most_frequent_text'])
        return confirmed

class ALPRSystem:
    def __init__(self, plate_model_path, plate_conf=0.4, vehicle_model_path='yolov8m.pt'):
        print("Inicializando sistema ALPR mejorado...")

        # Cargar modelos YOLOv8
        self.vehicle_model = YOLO(vehicle_model_path)
        self.plate_model = YOLO(plate_model_path)

        self.vehicle_conf = 0.4
        self.plate_conf = plate_conf # Usamos la configuración de confianza pasada

        # Crear directorio para logs e imágenes
        os.makedirs("logs", exist_ok=True)
        os.makedirs("captures", exist_ok=True)
        
        print("Modelos cargados correctamente")
        
        # Inicializar el gestor de la base de datos
        self.db_manager = DBManager()

    # LOGGING DE PLACAS
    def log_plate(self, plate_text, vehicle_type=None, plate_image=None):
        timestamp = datetime.now()
        fecha_str = timestamp.strftime("%Y-%m-%d")
        hora_str = timestamp.strftime("%H:%M:%S")

        # LLAMADA AL MÉTODO DE GESTIÓN INTELIGENTE EN LA BASE DE DATOS
        self.db_manager.check_and_update_plate(fecha_str, hora_str, plate_text, vehicle_type or "Desconocido")

        # Guardar imagen (solo si es la primera vez que se confirma, para ahorrar espacio)
        if plate_image is not None:
            filename = f"captures/{plate_text}_{timestamp.strftime('%Y-%m-%d_%H-%M-%S')}.jpg"
            # Solo guardamos si el archivo no existe (lógica simplificada)
            if not os.path.exists(filename):
                 cv2.imwrite(filename, plate_image)


    # DETECCIÓN DE VEHÍCULOS
    def detect_vehicles(self, frame):
        results = self.vehicle_model(frame, verbose=False)
        vehicles = []

        vehicle_classes = {2: 'car', 3: 'motorcycle', 5: 'bus', 7: 'truck'}

        for result in results:
            for box in result.boxes:
                conf = box.conf.item()
                cls = int(box.cls.item())

                if conf > self.vehicle_conf and cls in vehicle_classes:
                    x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
                    vehicles.append({
                        'bbox': [x1, y1, x2, y2],
                        'confidence': conf,
                        'type': vehicle_classes[cls]
                    })

        return vehicles

    # DETECCIÓN DE PLACAS
    def detect_plates(self, frame):
        results = self.plate_model(frame, verbose=False)
        plates = []

        for result in results:
            for box in result.boxes:
                conf = box.conf.item()
                # La clase de placa es 0 si tu modelo solo detecta placas
                if conf > self.plate_conf: 
                    x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
                    plates.append({'bbox': [x1, y1, x2, y2], 'confidence': conf})
        return plates

    # PREPROCESAMIENTO PARA EASYOCR (se mantiene del código original)
    def preprocess_plate(self, plate_image):
        if plate_image.size == 0:
            return None
        target_height = 120
        height, width, _ = plate_image.shape
        scale_ratio = target_height / height
        new_width = int(width * scale_ratio)
        resized_plate = cv2.resize(plate_image, (new_width, target_height), interpolation=cv2.INTER_CUBIC)
        gray = cv2.cvtColor(resized_plate, cv2.COLOR_BGR2GRAY)
        gray = cv2.equalizeHist(gray)
        clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8))
        contrast = clahe.apply(gray)
        blurred = cv2.medianBlur(contrast, 3)
        binary = cv2.adaptiveThreshold(
            blurred, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 15, 2
        )
        kernel = np.ones((2, 2), np.uint8)
        morph = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel)
        return morph

    # CORRECCIÓN INTELIGENTE DE OCR (se mantiene del código original)
    def correct_ocr_errors(self, text):
        if not text or not text[0].isalpha():
            return text

        map_numbers_to_letters = {'0': 'O', '1': 'I', '2': 'Z', '5': 'S', '8': 'B'}
        map_letters_to_numbers = {'O': '0', 'I': '1', 'Z': '2', 'S': '5', 'B': '8', 'G': '6', 'T': '7'}
        map_ambiguous_letters = {'H': 'N', 'A': 'N'}

        corrected_text = ""
        char_position = 0 

        for char in text:
            if char.isalnum():
                if char_position < 3: # Primeras 3 posiciones (asumimos letras)
                    if char in map_ambiguous_letters:
                        char = map_ambiguous_letters[char]
                    
                    if char in map_numbers_to_letters:
                        corrected_text += map_numbers_to_letters[char]
                    else:
                        corrected_text += char
                else: # Últimas posiciones (asumimos números)
                    if char in map_letters_to_numbers:
                        corrected_text += map_letters_to_numbers[char]
                    else:
                        corrected_text += char
                char_position += 1
            else:
                corrected_text += char
        return corrected_text

    def clean_text(self, text):
        return re.sub(r'[^A-Z0-9-]', '', text.upper())

    # OCR CON EASYOCR
    def recognize_plate_text(self, plate_image):
        if plate_image is None: return ""

        try:
            plate_image = cv2.resize(plate_image, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
            results = reader.readtext(
                plate_image,
                detail=0,
                allowlist='ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789',
                paragraph=False
            )
            if not results: return ""

            cleaned_results = [self.clean_text(r) for r in results if len(r) >= 4]
            if not cleaned_results: return ""

            corrected_list = [self.correct_ocr_errors(r) for r in cleaned_results]
            from collections import Counter
            most_common, freq = Counter(corrected_list).most_common(1)[0]

            similar = [r for r in corrected_list if levenshtein_distance(r, most_common) <= 1]
            if len(similar) >= 2:
                return most_common

            if 5 <= len(most_common) <= 8:
                return most_common

        except Exception as e:
            # print(f"Error en EasyOCR: {e}") # Desactivado para no llenar la consola en la GUI
            pass
        return ""

    # ASOCIACIÓN VEHÍCULO-PLACA
    def associate_vehicle_plate(self, vehicles, plates):
        for vehicle in vehicles:
            vehicle['plate'] = None
            vehicle['plate_bbox'] = None
            vehicle['plate_crop'] = None

        for plate in plates:
            plate_center_x = (plate['bbox'][0] + plate['bbox'][2]) / 2
            plate_center_y = (plate['bbox'][1] + plate['bbox'][3]) / 2
            
            best_vehicle = None
            min_distance = float('inf')
            
            for vehicle in vehicles:
                # Verificar si la placa está dentro del área del vehículo (criterio principal)
                plate_in_vehicle = (plate['bbox'][0] >= vehicle['bbox'][0] and 
                                    plate['bbox'][2] <= vehicle['bbox'][2] and
                                    plate['bbox'][1] >= vehicle['bbox'][1] and 
                                    plate['bbox'][3] <= vehicle['bbox'][3])
                
                if plate_in_vehicle:
                    # Calcular distancia (como criterio secundario para elegir el vehículo más cercano)
                    vehicle_center_x = (vehicle['bbox'][0] + vehicle['bbox'][2]) / 2
                    vehicle_center_y = (vehicle['bbox'][1] + vehicle['bbox'][3]) / 2
                    distance = ((plate_center_x - vehicle_center_x) ** 2 +  
                              (plate_center_y - vehicle_center_y) ** 2) ** 0.5
                    
                    if distance < min_distance:
                        min_distance = distance
                        best_vehicle = vehicle
            
            if best_vehicle and min_distance < 200: # Umbral de distancia razonable
                best_vehicle['plate'] = plate['text']
                best_vehicle['plate_bbox'] = plate['bbox']
                best_vehicle['plate_crop'] = plate['crop']

        return vehicles

    # PROCESAMIENTO DE FRAME COMPLETO
    def process_frame(self, frame):
        results = {'vehicles': [], 'plates': []}

        vehicles = self.detect_vehicles(frame)
        plates = self.detect_plates(frame)

        # Procesar placas con OCR
        for plate in plates:
            x1, y1, x2, y2 = plate['bbox']
            h, w, _ = frame.shape
            x1 = max(0, x1)
            y1 = max(0, y1)
            x2 = min(w, x2)
            y2 = min(h, y2)

            plate_crop = frame[y1:y2, x1:x2]

            processed = self.preprocess_plate(plate_crop)
            plate_text = self.recognize_plate_text(processed)

            if plate_text:
                plate['text'] = plate_text
                plate['crop'] = plate_crop
                results['plates'].append(plate)

        results['vehicles'] = vehicles
        
        # Asociar vehículos con placas
        results['vehicles'] = self.associate_vehicle_plate(vehicles, results['plates'])

        return results


# ------------------------------
# FUNCIÓN DE ENTRENAMIENTO (Ejecutada en un hilo por la GUI)
# ------------------------------
def train_model(app_instance=None): 
    if app_instance:
        app_instance.update_status("ENTRENANDO... No cerrar la consola.", "orange")

    model = YOLO('yolov8n.pt') 

    try:
        results = model.train(
            data='placas_mexico.yaml', 
            epochs=10, 
            imgsz=640,          
            batch=4,              
            name='alpr_v2_ultima_nano', # Nombre del run
        )
        if app_instance:
            app_instance.update_status("✅ ENTRENAMIENTO FINALIZADO. Modelo NANO listo.", "green")
        print("\n✅ ENTRENAMIENTO FINALIZADO. El nuevo modelo (best.pt) está listo.")
    except Exception as e:
        if app_instance:
            app_instance.update_status(f"❌ ERROR durante el entrenamiento. Revisa la instalación: {e}", "red")
        print(f"❌ ERROR durante el entrenamiento. Error: {e}")

# ------------------------------
# FUNCIÓN DE LÓGICA: BUSCAR EL ÚLTIMO MODELO ENTRENADO
# ------------------------------
def get_latest_model_path():
    RUNS_DIR = 'runs/detect'
    if not os.path.exists(RUNS_DIR): return None
    try:
        valid_models = []
        for folder_name in os.listdir(RUNS_DIR):
            folder_path = os.path.join(RUNS_DIR, folder_name)
            best_pt_path = os.path.join(folder_path, 'weights', 'best.pt')
            
            # Usamos el patrón de alpr_v2_final o alpr_v2_ultima_nano
            if (os.path.isdir(folder_path) and 
                (folder_name.startswith('alpr_v2_fina') or folder_name.startswith('alpr_v2_ultima_nano')) and os.path.exists(best_pt_path)):
                
                folder_mtime = os.path.getmtime(folder_path)
                valid_models.append({'path': best_pt_path, 'mtime': folder_mtime, 'folder': folder_name})
        
        if not valid_models: return None
        
        valid_models.sort(key=lambda x: x['mtime'], reverse=True)
        latest_model = valid_models[0]
        
        return latest_model['path']
    except Exception:
        return None

# ------------------------------
# FUNCIÓN DE DETECCIÓN (Ejecución de la Cámara en hilo)
# ------------------------------
def camera_loop(app_instance):
    TRAINED_MODEL_PATH = get_latest_model_path()
    
    if TRAINED_MODEL_PATH:
        model_to_use = TRAINED_MODEL_PATH
        app_instance.update_status(f"Usando modelo ENTRENADO.", "blue")
    else:
        model_to_use = 'license_plate_detector.pt'
        app_instance.update_status("Usando modelo BASE.", "orange")

    try:
        # Inicializamos ALPRSystem
        alpr = ALPRSystem(plate_model_path=model_to_use, plate_conf=0.3) 
    except Exception as e:
        app_instance.update_status(f"Error ALPR Init: {e}", "red")
        return

    # Manejo de la cámara (Índices 1, 2, 3, y 0 como último recurso)
    camera_index = 1 
    cap = cv2.VideoCapture(camera_index)
    while not cap.isOpened() and camera_index < 3: 
        camera_index += 1
        cap = cv2.VideoCapture(camera_index)
    
    if not cap.isOpened():
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            app_instance.update_status("Error: Cámara no accesible. Ningún índice funciona.", "red")
            alpr.db_manager.close()
            return

    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)  
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480) 

    plate_tracker = PlateTracker(max_frames_to_live=15, similarity_threshold=1) 
    frames_to_skip = 4
    frame_counter = 0
    # Inicialización necesaria para evitar UnboundLocalError
    last_results = {'vehicles': [], 'plates': []}
    
    # Usamos un set en la instancia de la aplicación para evitar duplicados en DB
    app_instance.detected_plates = set() 

    try:
        while app_instance.running_camera: 
            ret, frame = cap.read()
            if not ret: break
            
            frame_counter += 1

            if frame_counter % frames_to_skip == 0:
                results = alpr.process_frame(frame)
                last_results = results
                app_instance.update_status("Detectando...", "blue")
            else:
                results = last_results

            # Lógica de rastreo y logging
            current_frame_plates = [p['text'] for p in results['plates'] if p.get('text')]
            plate_tracker.update(current_frame_plates)
            confirmed_plates = plate_tracker.get_confirmed_plates(confirmation_threshold=7)
            
            for plate_text in confirmed_plates:
                if plate_text not in app_instance.detected_plates:
                    app_instance.detected_plates.add(plate_text)
                    app_instance.update_status(f"Placa: {plate_text} REGISTRADA", "green")
                    
                    # Buscar el tipo de vehículo y la imagen de corte
                    vehicle_type = "Detectado"
                    plate_image = None
                    for vehicle in results['vehicles']:
                        if vehicle.get('plate') == plate_text:
                            vehicle_type = vehicle['type']
                            plate_image = vehicle.get('plate_crop')
                            break

                    alpr.log_plate(plate_text, vehicle_type, plate_image)

            # Dibujo de resultados (para mostrar en la GUI)
            draw_frame = frame.copy()
            for vehicle in results['vehicles']:
                x1, y1, x2, y2 = vehicle['bbox']
                color = (0, 255, 255) if vehicle.get('plate') else (0, 255, 0)
                cv2.rectangle(draw_frame, (x1, y1), (x2, y2), color, 2)
                label = f"{vehicle['type']}"
                if vehicle.get('plate'):
                    label += f" - {vehicle['plate']}"
                cv2.putText(draw_frame, label, (x1, y1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
            
            # Dibujar el contador en el frame (opcional, si es útil para el usuario)
            cv2.putText(draw_frame, f"Placas Conf: {len(app_instance.detected_plates)}", (10, 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
                        
            app_instance.update_frame(draw_frame)

    finally:
        cap.release()
        alpr.db_manager.close()
        app_instance.running_camera = False
        app_instance.update_status("Detección detenida. Sistema listo.", "black")

# ------------------------------
# CLASE DE LA VENTANA DE CONSULTA (Separada para Tkinter)
# ------------------------------
class ALPRAppQuery:
    def __init__(self, master):
        self.master = master
        self.master.protocol("WM_DELETE_WINDOW", self.master.destroy)
        self.db_manager = DBManager() # Conexión a DB
        self.font_main = ("Segoe UI", 11)
        self.create_widgets(master)
        
    def create_widgets(self, master):
        master.configure(bg="#FFFFFF")
        marco = ttk.LabelFrame(master, text="Consulta de Placas Registradas", padding="12")
        marco.pack(padx=16, pady=16, fill="both", expand=False)

        ttk.Label(marco, text="Placa a Buscar:", font=self.font_main).grid(row=0, column=0, padx=8, pady=8, sticky="w")

        self.plate_search_var = tk.StringVar()
        entrada = ttk.Entry(marco, textvariable=self.plate_search_var, width=20, font=("Segoe UI", 12))
        entrada.grid(row=0, column=1, padx=8, pady=8)
        ttk.Button(marco, text="🔍 BUSCAR", command=self.perform_search).grid(row=0, column=2, padx=8, pady=8)

        # Resultado textual
        self.result_text = tk.StringVar(value="Esperando consulta...")
        resultado_label = tk.Label(marco, textvariable=self.result_text, justify=tk.LEFT, bg="#EFEFEF", relief="groove",
                                height=6, font=("Segoe UI", 11), anchor="nw")
        resultado_label.grid(row=1, column=0, columnspan=3, pady=8, sticky="ew")

        # Marco de imagen
        self.capture_label = tk.Label(marco, borderwidth=2, relief="groove", width=300, height=200, text="Vista previa del vehículo",
                                    font=("Segoe UI", 10, "italic"))
        self.capture_label.grid(row=0, column=3, rowspan=3, padx=12, pady=8, sticky="nsew")

        # Tabla de registros (sin filas vacías)
        tabla_frame = tk.Frame(master, bg="#FFFFFF")
        tabla_frame.pack(padx=16, pady=(0,12), fill="both", expand=True)

        columns = ("Placa", "Fecha", "Hora", "Tipo", "Veces")
        self.tabla = ttk.Treeview(tabla_frame, columns=columns, show="headings", height=8)
        for col in columns:
            # cabecera con textos más grandes
            self.tabla.heading(col, text=col)
            self.tabla.column(col, anchor="center", width=110)
        self.tabla.pack(side="left", fill="both", expand=True, padx=(0,6))

        # Scrollbar
        vsb = ttk.Scrollbar(tabla_frame, orient="vertical", command=self.tabla.yview)
        self.tabla.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")

        # Controles
        controles = tk.Frame(master, bg="#FFFFFF")
        controles.pack(fill="x", padx=16, pady=(0,12))

        ttk.Button(controles, text="🔄 Refrescar", command=self.refresh_table).pack(side="left", padx=6)
        ttk.Button(controles, text="⬅ Volver", command=master.destroy).pack(side="right", padx=6)

        # Cargar datos iniciales
        self.refresh_table()

    def refresh_table(self):
        # Limpia la tabla
        for row in self.tabla.get_children():
            self.tabla.delete(row)

        records = self.db_manager.fetch_recent_records(limit=300)
        # Insertar solo registros reales (evitamos filas vacías)
        for rec in records:
            placa, fecha, hora, tipo, veces = rec
            self.tabla.insert("", "end", values=(placa, fecha, hora, tipo, veces))

    def perform_search(self):
        plate = self.plate_search_var.get().upper().strip()
        
        if not plate:
            self.result_text.set("❌ Ingresa una placa válida para buscar.")
            self.capture_label.config(image='', text="Vista previa del vehículo")
            return
            
        data = self.db_manager.search_plate_data(plate)
        
        if data:
            info = (
                f"✅ Placa Encontrada: {data['placa']}\n"
                f"Tipo de Vehículo: {data['tipo_vehiculo']}\n"
                f"Veces Registrada: {data['veces_registrada']}\n"
                f"Última Detección: {data['fecha']} a las {data['ultima_hora']}"
            )
            self.result_text.set(info)
            
            image_path = self.db_manager.find_latest_capture(plate)
            if image_path:
                try:
                    img_pil = Image.open(image_path)
                    img_pil = img_pil.resize((300, 200), Image.LANCZOS)
                    img_tk = ImageTk.PhotoImage(img_pil)
                    
                    self.capture_label.imgtk = img_tk
                    self.capture_label.config(image=img_tk, text="")
                except Exception as e:
                    self.result_text.set(info + f"\n[Error al cargar imagen: {e}]")
                    self.capture_label.config(image='', text="Error al cargar imagen")
            else:
                self.capture_label.config(image='', text="No se encontró imagen de captura")
        else:
            self.result_text.set(f"❌ La placa {plate} no se encontró en la base de datos.")
            self.capture_label.config(image='', text="Vista previa del vehículo")

    def close(self):
        try:
            self.db_manager.close()
        except:
            pass
        try:
            self.master.destroy()
        except:
            pass


# --------------------------------------------------
# CLASE PRINCIPAL DEL SISTEMA (INTERFAZ INTEGRADA)
# --------------------------------------------------
class SistemaALPR:
    def __init__(self, master):
        self.master = master
        master.title("Sistema ALPR - Bienvenida")
        master.geometry("850x600")
        self.centrar_ventana(master, 850, 600)
        master.configure(bg="#FFFFFF")
        self.running_camera = False
        self.detected_plates = set() 

        # Estilos y fuentes (más grandes y legibles)
        self.estilo = ttk.Style()
        try:
            self.estilo.theme_use("clam")
        except Exception:
            pass

        azul = "#004990"
        verde = "#009F40"
        blanco = "#FFFFFF"

        # Botones con fuente más grande
        self.estilo.configure("TButton",
                            background=verde,
                            foreground=blanco,
                            font=("Segoe UI", 12, "bold"),
                            padding=8)
        self.estilo.map("TButton",
                        background=[("active", azul)],
                        foreground=[("active", blanco)])

        self.crear_pantalla_bienvenida(azul, verde, blanco)
        
    # Actualiza el texto de estado en la ventana de detección
    def update_status(self, message, color="black"):
        if hasattr(self, 'status_detection'):
            # mostramos el mensaje tal cual (con iconos según color)
            if color == "red":
                self.status_detection.set(f"❌ {message}")
            elif color == "green":
                self.status_detection.set(f"✅ {message}")
            else:
                self.status_detection.set(f"{message}")

    # Actualiza el frame de video en la ventana de detección
    def update_frame(self, cv2_frame):
        try:
            # Convertir OpenCV BGR a PIL RGB
            rgb_frame = cv2.cvtColor(cv2_frame, cv2.COLOR_BGR2RGB)
            img_pil = Image.fromarray(rgb_frame)
            
            # Redimensionar para el Label (se ajusta al tamaño 640x480)
            img_pil = img_pil.resize((640, 480), Image.LANCZOS)
            
            img_tk = ImageTk.PhotoImage(img_pil)
            
            # Evitar garbage collector
            self.video_label.imgtk = img_tk
            self.video_label.config(image=img_tk, text="")
        except Exception:
            pass

    # ------------------------------
    # CENTRAR VENTANA
    # ------------------------------
    def centrar_ventana(self, ventana, ancho, alto):
        ventana.update_idletasks()
        screen_width = ventana.winfo_screenwidth()
        screen_height = ventana.winfo_screenheight()
        x = (screen_width // 2) - (ancho // 2)
        y = (screen_height // 2) - (alto // 2)
        ventana.geometry(f"{ancho}x{alto}+{x}+{y}")

    # ------------------------------
    # PANTALLA DE BIENVENIDA (DISEÑO DE interfaz.py)
    # ------------------------------
    def crear_pantalla_bienvenida(self, azul, verde, blanco):
        for widget in self.master.winfo_children():
            widget.destroy()

        marco = tk.Frame(self.master, bg=blanco)
        marco.pack(expand=True, fill="both")

        # Encabezado con logo
        encabezado = tk.Frame(marco, bg=azul)
        encabezado.pack(fill="x")

        try:
            # Intentamos cargar un logo bonito (logo.png)
            logo_path = "logo1.png"
            logo_img = Image.open(logo_path).convert("RGBA")
            logo_img = logo_img.resize((70, 70), Image.LANCZOS)
            mask = Image.new("L", logo_img.size, 0)
            ImageDraw.Draw(mask).ellipse((0, 0, 70, 70), fill=255)
            logo_img.putalpha(mask)
            self.logo_tk = ImageTk.PhotoImage(logo_img)
            logo_label = tk.Label(encabezado, image=self.logo_tk, bg=azul)
            logo_label.image = self.logo_tk
            logo_label.pack(side="left", padx=15, pady=10)
        except Exception:
            tk.Label(encabezado, text="[Logo no disponible]", bg=azul, fg=blanco, font=("Segoe UI", 11)).pack(side="left", padx=15, pady=10)

        tk.Label(encabezado, text="🚘 Sistema ALPR", bg=azul, fg=blanco,
                font=("Segoe UI", 20, "bold")).pack(side="left", padx=10)

        # Contenido principal
        contenido = tk.Frame(marco, bg=blanco)
        contenido.pack(expand=True)

        tk.Label(contenido, text="Bienvenido al Sistema de Detección Automática de Placas",
                bg=blanco, fg=azul, font=("Segoe UI", 16, "bold"), pady=30).pack()

        # Botones principales (conexiones a las funciones reales)
        ttk.Button(contenido, text="📸 Detección en Vivo",
                command=lambda: threading.Thread(target=self.abrir_detectar_hilo).start()).pack(pady=8, ipadx=6)
        ttk.Button(contenido, text="📋 Entrenar Modelo",
                command=lambda: threading.Thread(target=train_model, args=(self,)).start()).pack(pady=8, ipadx=6)
        ttk.Button(contenido, text="🔍 Consultar Registros",
                command=lambda: self.abrir_buscar()).pack(pady=8, ipadx=6)

        tk.Label(contenido, text="Desarrollado por ALPR System | © 2025",
                bg=blanco, fg="#777777", font=("Segoe UI", 9, "italic")).pack(side="bottom", pady=16)

    # ------------------------------
    # VENTANA: DETECTAR PLACA (Llama al hilo de la cámara)
    # ------------------------------
    def abrir_detectar_hilo(self):
        """Lanza la ventana de detección en el hilo principal y el loop en un hilo secundario."""
        if self.running_camera:
            return 

        detect_window = tk.Toplevel(self.master)
        detect_window.title("Detección de Placas en Vivo")
        detect_window.geometry("900x700")
        self.centrar_ventana(detect_window, 900, 700)
        
        # Manejar el cierre de la ventana para detener el hilo
        detect_window.protocol("WM_DELETE_WINDOW", lambda: self.stop_camera(detect_window))

        # Frame de la cámara con etiqueta
        camera_frame = ttk.LabelFrame(detect_window, text="Video de Cámara (640x480)", padding=10)
        camera_frame.pack(pady=12, padx=12)

        # Elementos de control y visualización
        self.video_label = tk.Label(camera_frame, width=640, height=480, bg="#E8E8E8", text="Cargando cámara...", font=("Segoe UI", 11))
        self.video_label.pack()

        # Estado
        self.status_detection = tk.StringVar(value="Sistema listo...")
        tk.Label(detect_window, textvariable=self.status_detection, fg="#004990", font=("Segoe UI", 12, "bold")).pack(pady=6)

        # Botones de control: detener y mostrar contador
        controls_frame = tk.Frame(detect_window, bg="#FFFFFF")
        controls_frame.pack(fill="x", pady=(6,12))
        ttk.Button(controls_frame, text="🛑 Detener Escaneo", command=lambda: self.stop_camera(detect_window)).pack(side="left", padx=8)
        self.counter_var = tk.StringVar(value="Placas Conf: 0")
        tk.Label(controls_frame, textvariable=self.counter_var, font=("Segoe UI", 11)).pack(side="right", padx=8)

        # Configuración de los métodos de control
        self.camera_window = detect_window
        self.running_camera = True
        
        # Inicia el hilo de la cámara (el corazón de la detección)
        threading.Thread(target=camera_loop, args=(self,)).start()
        # actualizamos contador cada segundo
        self._update_counter_loop()

    def _update_counter_loop(self):
        try:
            self.counter_var.set(f"Placas Conf: {len(self.detected_plates)}")
            if self.running_camera:
                self.camera_window.after(1000, self._update_counter_loop)
        except Exception:
            pass
        
    def stop_camera(self, window):
        """Detiene la cámara y cierra la ventana."""
        self.running_camera = False # Esto detendrá el bucle 'while' en camera_loop
        try:
            window.destroy()
        except:
            pass

    # ------------------------------
    # VENTANA: BUSCAR PLACA (MODERNA Y FUNCIONAL CON BOTÓN DE SALIR)
    # ------------------------------
    def abrir_buscar(self):
        # Crear nueva ventana
        ventana = tk.Toplevel()
        ventana.title("Consultar Placa")
        ventana.geometry("900x500")
        ventana.configure(bg="#FFFFFF")

        # Colores base (mismo estilo que ventana principal)
        azul = "#004990"
        verde = "#009F40"
        blanco = "#FFFFFF"
        gris_claro = "#F5F6FA"

        # Título
        titulo = tk.Label(
            ventana,
            text="🔍 CONSULTAR PLACA",
            bg=azul,
            fg=blanco,
            font=("Segoe UI", 18, "bold"),
            pady=10
        )
        titulo.pack(fill="x")

        # Marco principal
        marco = tk.Frame(ventana, bg=blanco, bd=2, relief="groove")
        marco.pack(padx=20, pady=20, fill="both", expand=True)

        # --- Sección de búsqueda ---
        tk.Label(
            marco,
            text="Número de Placa:",
            bg=blanco,
            fg=azul,
            font=("Segoe UI", 12, "bold")
        ).grid(row=0, column=0, padx=10, pady=10, sticky="w")

        self.placa_var = tk.StringVar()
        entrada = tk.Entry(
            marco,
            textvariable=self.placa_var,
            font=("Segoe UI", 13),
            width=25,
            bd=2,
            relief="solid"
        )
        entrada.grid(row=0, column=1, padx=10, pady=10)

        # Botón buscar
        btn_buscar = tk.Button(
            marco,
            text="Buscar",
            bg=azul,
            fg=blanco,
            font=("Segoe UI", 11, "bold"),
            activebackground="#0066CC",
            activeforeground=blanco,
            padx=10,
            pady=5,
            cursor="hand2",
            command=lambda: self.buscar_placa_db(ventana)
        )
        btn_buscar.grid(row=0, column=2, padx=10, pady=10)

        # Marco resultado
        self.resultado_frame = tk.Frame(marco, bg=gris_claro, bd=1, relief="solid")
        self.resultado_frame.grid(row=1, column=0, columnspan=3, padx=10, pady=15, sticky="nsew")

        # Texto de resultado
        self.resultado_label = tk.Label(
            self.resultado_frame,
            text="Esperando búsqueda...",
            bg=gris_claro,
            fg="#333333",
            font=("Segoe UI", 11),
            justify="left",
            anchor="w",
            wraplength=600
        )
        self.resultado_label.pack(padx=15, pady=10, fill="x")

        # Vista previa de la imagen
        self.imagen_label = tk.Label(
            self.resultado_frame,
            text="Sin imagen",
            bg="#E0E0E0",
            fg="#555555",
            font=("Segoe UI", 10, "italic"),
            width=40,
            height=10,
            relief="groove"
        )
        self.imagen_label.pack(padx=15, pady=10)

        # --- Botones inferiores ---
        botones_frame = tk.Frame(ventana, bg=blanco)
        botones_frame.pack(pady=10)

        # Botón verde para volver al menú principal
        btn_volver_menu = tk.Button(
            botones_frame,
            text="🏠 Volver al Menú Principal",
            bg=verde,
            fg=blanco,
            font=("Segoe UI", 11, "bold"),
            activebackground="#00B84E",
            activeforeground=blanco,
            padx=15,
            pady=6,
            cursor="hand2",
            relief="flat",
            command=lambda: [ventana.destroy(), self.crear_pantalla_bienvenida("#004990", "#009F40", "#FFFFFF")]
        )
        btn_volver_menu.pack(side="left", padx=10)

# ------------------------------
# EJECUCIÓN DEL PROGRAMA
# ------------------------------
if __name__ == "__main__":
    raiz = tk.Tk()
    app = SistemaALPR(raiz)
    raiz.mainloop()
