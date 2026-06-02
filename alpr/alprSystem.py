import os
import cv2
import numpy as np
from datetime import datetime
import easyocr
from ultralytics import YOLO
from database.db_manager import DBManager
from .plate_tracker import PlateTracker
from . import utils
from .debug_utils import debug
import re
from Levenshtein import distance as levenshtein_distance
import logging
import threading
import queue
from concurrent.futures import ThreadPoolExecutor

# Desactivar chequeo de conexión a hosters de PaddleOCR para un inicio más rápido
os.environ["PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK"] = "True"
# Desactivar PIR API para evitar el colapso del backend C++ con MKLDNN en CPU
os.environ["FLAGS_enable_pir_api"] = "0"

# Cache global de la ruta del bip para evitar syscalls bloqueantes al disco
_BEEP_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "beep.mp3")
_BEEP_EXISTS = os.path.exists(_BEEP_PATH)
audio_executor = ThreadPoolExecutor(max_workers=1)

# Intentar importar PaddleOCR para uso profesional, fallback a EasyOCR
try:
    from paddleocr import PaddleOCR
    USE_PADDLE = True
except Exception as e:
    print(f"\n⚠️ ERROR AL CARGAR PADDLEOCR: {e}\n")
    import easyocr
    USE_PADDLE = False

def reproducir_beep():
    """Reproduce un sonido de éxito en segundo plano sin pausar el video"""
    try:
        if _BEEP_EXISTS:
            from playsound import playsound
            playsound(_BEEP_PATH)
        else:
            print('\a', end='', flush=True)  # Emite el sonido nativo de la terminal si no hay mp3
    except:
        print('\a', end='', flush=True)

class ALPRSystem:

    def __init__(self, plate_model_path, plate_conf=0.4, vehicle_model_path='yolov8m_openvino_model'):

        debug.log("Inicializando sistema ALPR optimizado...")

        if USE_PADDLE:
            debug.log("✅ Inicializando PaddleOCR (Motor OCR Profesional)...")
            # OPTIMIZACIÓN: use_angle_cls=False evita correr una segunda red neuronal completa 
            # para buscar placas de cabeza (físicamente imposible), ahorrando ~40% de tiempo OCR.
            self.ocr = PaddleOCR(use_angle_cls=False, lang='en', show_log=False)
        else:
            debug.log("⚠️ Inicializando EasyOCR (Motor Básico - Considere instalar paddleocr)...")
            self.ocr = easyocr.Reader(['en'])

        self.vehicle_model = YOLO(vehicle_model_path)
        self.plate_model = YOLO(plate_model_path)

        self.vehicle_conf = 0.4
        self.plate_conf = plate_conf

        os.makedirs("logs", exist_ok=True)
        os.makedirs("captures", exist_ok=True)
        os.makedirs("debug_plates", exist_ok=True)

        debug.log("Modelos cargados correctamente")

        self.db_manager = DBManager()
        self.plate_tracker = PlateTracker()

        # --- Configuración de Cola Asíncrona (Escalabilidad) ---
        self.frame_queue = queue.Queue(maxsize=10) # Límite para no desbordar memoria
        self.result_queue = queue.Queue(maxsize=10)
        self.is_running = True
        
        # Executor dedicado a paralelizar inferencias YOLO simultáneas (Vehículos y Placas)
        self.yolo_executor = ThreadPoolExecutor(max_workers=2)
        
        self.worker_thread = threading.Thread(target=self._processing_worker, daemon=True)
        self.worker_thread.start()
        
    def _processing_worker(self):
        """Hilo worker dedicado a procesar frames sacados de la cola asíncrona."""
        debug.log("Iniciando Worker asíncrono de YOLO/OCR...", "INFO")
        while self.is_running:
            try:
                # Espera hasta 1 segundo por un nuevo frame
                frame_id, frame = self.frame_queue.get(timeout=1.0)
                
                # Procesamiento pesado (síncrono pero en este hilo)
                result = self.process_frame(frame)
                
                # Enviar resultado a la cola de salida para Socket.IO
                if not self.result_queue.full():
                    self.result_queue.put((frame_id, result))
                    
                self.frame_queue.task_done()
            except queue.Empty:
                continue
            except Exception as e:
                debug.log(f"Error en worker de procesamiento asíncrono: {e}", "ERROR")

    def stop_worker(self):
        self.is_running = False
        self.worker_thread.join()

    # -------------------------------------------------------
    # GUARDAR REGISTRO
    # -------------------------------------------------------

    def log_plate(self, plate_text, vehicle_type=None, plate_image=None):

        timestamp = datetime.now()
        fecha_str = timestamp.strftime("%Y-%m-%d")
        hora_str = timestamp.strftime("%H:%M:%S")

        self.db_manager.check_and_update_plate(
            fecha_str,
            hora_str,
            plate_text,
            vehicle_type or "Desconocido"
        )

        if plate_image is not None:

            filename = f"captures/{plate_text}_{timestamp.strftime('%Y-%m-%d_%H-%M-%S')}.jpg"

            if not os.path.exists(filename):
                cv2.imwrite(filename, plate_image)
                debug.log(f"📸 Imagen guardada: {filename}")

    # -------------------------------------------------------
    # DETECCIÓN VEHÍCULOS
    # -------------------------------------------------------

    def detect_vehicles(self, frame):

        results = self.vehicle_model(frame, verbose=False)

        vehicles = []

        vehicle_classes = {
            2: 'car',
            3: 'motorcycle',
            5: 'bus',
            7: 'truck'
        }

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

        if vehicles:
            tipos = [v['type'] for v in vehicles]
            debug.log(f"Vehículos detectados: {len(vehicles)} ({', '.join(tipos)})")
        else:
            debug.log("Vehículos detectados: 0")

        return vehicles

    # -------------------------------------------------------
    # DETECCIÓN PLACAS
    # -------------------------------------------------------

    def detect_plates(self, frame):

        results = self.plate_model(frame, verbose=False)

        plates = []

        for result in results:

            for box in result.boxes:

                conf = box.conf.item()

                if conf > self.plate_conf:

                    x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())

                    plates.append({
                        'bbox': [x1, y1, x2, y2],
                        'confidence': conf
                    })

        debug.log(f"Placas detectadas (bounding boxes): {len(plates)}")

        return plates

    # -------------------------------------------------------
    # RECORTE CON PADDING
    # -------------------------------------------------------

    def crop_plate_with_padding(self, frame, bbox, padding=10, padding_x=None, padding_y=None):

        if padding_x is None: padding_x = padding
        if padding_y is None: padding_y = padding

        x1, y1, x2, y2 = bbox
        h, w = frame.shape[:2]

        x1 = max(0, x1 - padding_x)
        y1 = max(0, y1 - padding_y)
        x2 = min(w, x2 + padding_x)
        y2 = min(h, y2 + padding_y)

        plate_crop = frame[y1:y2, x1:x2]

        return plate_crop, (x1, y1, x2, y2)

    # -------------------------------------------------------
    # MEJORA IMAGEN PARA OCR
    # -------------------------------------------------------

    def deskew_plate(self, img):
        """Corrige la perspectiva de la placa (4 puntos) o inclinación como respaldo"""
        try:
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if len(img.shape) == 3 else img
            
            # --- INTENTO 1: Transformación de Perspectiva (4 esquinas) ---
            blur = cv2.GaussianBlur(gray, (5, 5), 0)
            edged = cv2.Canny(blur, 30, 200)
            contours, _ = cv2.findContours(edged, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            
            if contours:
                contours = sorted(contours, key=cv2.contourArea, reverse=True)[:5]
                for c in contours:
                    peri = cv2.arcLength(c, True)
                    approx = cv2.approxPolyDP(c, 0.02 * peri, True)
                    
                    if len(approx) == 4:
                        pts = approx.reshape(4, 2)
                        rect = np.zeros((4, 2), dtype="float32")
                        
                        s = pts.sum(axis=1)
                        rect[0] = pts[np.argmin(s)]
                        rect[2] = pts[np.argmax(s)]
                        
                        diff = np.diff(pts, axis=1)
                        rect[1] = pts[np.argmin(diff)]
                        rect[3] = pts[np.argmax(diff)]
                        
                        (tl, tr, br, bl) = rect
                        widthA = np.sqrt(((br[0] - bl[0]) ** 2) + ((br[1] - bl[1]) ** 2))
                        widthB = np.sqrt(((tr[0] - tl[0]) ** 2) + ((tr[1] - tl[1]) ** 2))
                        maxWidth = max(int(widthA), int(widthB))
                        
                        heightA = np.sqrt(((tr[0] - br[0]) ** 2) + ((tr[1] - br[1]) ** 2))
                        heightB = np.sqrt(((tl[0] - bl[0]) ** 2) + ((tl[1] - bl[1]) ** 2))
                        maxHeight = max(int(heightA), int(heightB))
                        
                        dst = np.array([
                            [0, 0],
                            [maxWidth - 1, 0],
                            [maxWidth - 1, maxHeight - 1],
                            [0, maxHeight - 1]
                        ], dtype="float32")
                        
                        M = cv2.getPerspectiveTransform(rect, dst)
                        return cv2.warpPerspective(img, M, (maxWidth, maxHeight))
                        
            # --- RESPALDO: Rotación 2D tradicional ---
            thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)[1]
            coords = np.column_stack(np.where(thresh > 0))
            if len(coords) == 0:
                return img
            angle = cv2.minAreaRect(coords)[-1]
            if angle < -45:
                angle = -(90 + angle)
            else:
                angle = -angle
                
            # Ignorar ángulos minúsculos o rotaciones extremas (verticales)
            if abs(angle) < 1.0 or abs(angle) > 25.0:
                return img
                
            (h, w) = img.shape[:2]
            center = (w // 2, h // 2)
            M = cv2.getRotationMatrix2D(center, angle, 1.0)
            return cv2.warpAffine(img, M, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
        except Exception as e:
            debug.log(f"Error deskewing: {e}")
            return img

    def enhance_plate_for_ocr(self, plate_image):

        if plate_image is None or plate_image.size == 0:
            return None
            
        # 1. Corrección de perspectiva/inclinación
        plate_image = self.deskew_plate(plate_image)

        # OPTIMIZACIÓN: Convertir a escala de grises ANTES de escalar. 
        # Redimensionar 1 matriz (grises) cuesta un 66% menos de CPU que 3 matrices (BGR).
        if len(plate_image.shape) == 3:
            gray = cv2.cvtColor(plate_image, cv2.COLOR_BGR2GRAY)
        else:
            gray = plate_image

        height, width = gray.shape[:2]

        # Aumentamos a 600 para dar más resolución a las letras minúsculas (como la 'A' final)
        target_width = 600
        scale_factor = max(2, target_width // width)

        new_width = width * scale_factor
        new_height = height * scale_factor

        gray = cv2.resize(
            gray,
            (new_width, new_height),
            interpolation=cv2.INTER_LINEAR
        )

        debug.log(f"Escalado: {width}x{height} -> {new_width}x{new_height}")

        # filtro para quitar ruido (Gaussian Blur es rápido y preserva mejor los bordes de los caracteres)
        gray = cv2.GaussianBlur(gray, (3, 3), 0)

        # mejorar contraste
        clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))
        enhanced = clahe.apply(gray)


        enhanced = cv2.cvtColor(enhanced, cv2.COLOR_GRAY2BGR)

        return enhanced

    # -------------------------------------------------------
    # LIMPIAR TEXTO OCR (MEJORADO)
    # -------------------------------------------------------

    def clean_ocr_text(self, text):
        """
        Corrige errores comunes OCR
        """
        if not text:
            return ""

        text = text.upper()
        corrected = text

        # Eliminar caracteres no alfanuméricos
        corrected = re.sub(r'[^A-Z0-9]', '', corrected)

        return corrected

    # -------------------------------------------------------
    # OCR
    # -------------------------------------------------------

    def recognize_plate_text(self, plate_image, plate_id=0):

        if plate_image is None:
            return "", 0.0

        try:

            enhanced_plate = self.enhance_plate_for_ocr(plate_image)

            if enhanced_plate is None:
                return "", 0.0

            debug.save_image(enhanced_plate, f"plate_{plate_id}_enhanced", "enhanced")

            candidates = []

            if USE_PADDLE:
                results = self.ocr.ocr(enhanced_plate)
                if results and isinstance(results, list) and results[0] is not None:
                    for line in results[0]:
                        try:
                            if isinstance(line, (list, tuple)) and len(line) >= 2:
                                box = line[0]  # [[x1,y1], [x2,y1], [x2,y2], [x1,y2]]
                                data = line[1]
                                if isinstance(data, (list, tuple)) and len(data) >= 2:
                                    text = str(data[0])
                                    conf = float(data[1])
                                    
                                    text = self.clean_ocr_text(text)
                                    if text and conf > 0.05: # Reducido masivamente para atrapar letras sueltas tenues
                                        h = abs(box[2][1] - box[0][1])  # Altura del texto
                                        x_center = (box[0][0] + box[1][0]) / 2  # Posición horizontal
                                        candidates.append({'text': text, 'conf': conf, 'h': h, 'x': x_center})
                                        debug.log(f"PaddleOCR leyó: {text} (Altura: {h:.1f})")
                        except Exception as e:
                            debug.log(f"Estructura OCR ignorada: {e}", "WARNING")
                            
                    if candidates:
                        
                        # 1. Encontrar el texto más alto (el número de placa principal)
                        # Ignoramos puros textos (ej. "ALTASMONTANAS") para calcular la altura máxima real
                        plate_candidates = [c for c in candidates if any(char.isdigit() for char in c['text'])]
                        if not plate_candidates:
                            plate_candidates = candidates
                        max_h = max(c['h'] for c in plate_candidates)
                        
                        # --- NUEVO: PREVENCIÓN DE FUSIÓN TÓXICA ---
                        for c in sorted(candidates, key=lambda x: x['conf'], reverse=True):
                            # Si el OCR leyó una placa EXACTA y oficial, no la descartamos aunque el 
                            # texto del portaplaca o teléfono sea físicamente más alto. (Bajamos de 60% a 25%)
                            if c['h'] >= max_h * 0.25 and self.plate_tracker.es_match_oficial(c['text']):
                                debug.log(f"⭐ Placa perfecta encontrada sin fusionar: {c['text']} ({c['conf']:.2f})")
                                return c['text'], c['conf']

                        
                        # 2. Filtrar basura de porta-placas y textos pequeños
                        main_texts = []
                        for c in candidates:
                            # Descartar textos largos (porta-placas, concesionarias, estados) si no son el texto principal
                            if len(c['text']) >= 6 and c['h'] < max_h * 0.90:
                                continue
                            
                            # Bajar el umbral al 45% porque las letras finales en placas nuevas 
                            # suelen ser extremadamente pequeñas comparadas con los números.
                            if c['h'] >= max_h * 0.45:
                                main_texts.append(c)
                        
                        # 3. Ordenarlos de izquierda a derecha (por si el OCR dividió la placa)
                        main_texts.sort(key=lambda c: c['x'])
                        
                        # 4. Unir los fragmentos
                        best_text = "".join(c['text'] for c in main_texts)
                        best_conf = sum(c['conf'] for c in main_texts) / len(main_texts)
                        
                        debug.log(f"Mejor OCR fusionado: {best_text} ({best_conf:.2f})")
                        return best_text, best_conf
            else:
                results = self.ocr.readtext(
                    enhanced_plate,
                    allowlist='ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789',
                    detail=1,
                    paragraph=False
                )
                for det in results:
                    text, conf = det[1], det[2]
                    text = self.clean_ocr_text(text)
                    if text and conf > 0.30: # Bajamos el filtro de EasyOCR (antes 0.45)
                        debug.log(f"EasyOCR candidato: {text} ({conf:.2f})")
                        candidates.append((text, conf))

            if not candidates:
                return "", 0.0

            candidates.sort(key=lambda x: x[1], reverse=True)

            best_text, best_conf = candidates[0]

            debug.log(f"Mejor OCR: {best_text}")

            return best_text, best_conf

        except Exception as e:

            debug.log(f"Error OCR: {e}", "ERROR")

            return "", 0.0

    # -------------------------------------------------------
    # FUSIONAR PLACAS SIMILARES (NUEVA FUNCIÓN)
    # -------------------------------------------------------

    def merge_similar_plates(self, plate_list):
        """
        Fusiona placas similares usando distancia Levenshtein
        """
        merged = []

        for plate in plate_list:
            found = False

            for i, existing in enumerate(merged):
                dist = levenshtein_distance(plate, existing)

                if dist <= 2:  # tolerancia
                    merged[i] = existing
                    found = True
                    break

            if not found:
                merged.append(plate)

        return merged

    # -------------------------------------------------------
    # ASOCIAR VEHÍCULOS
    # -------------------------------------------------------

    def associate_vehicle_plate(self, vehicles, plates):

        for vehicle in vehicles:
            vehicle['plate'] = None
            vehicle['plate_bbox'] = None
            vehicle['plate_crop'] = None

        for plate in plates:

            px1, py1, px2, py2 = plate['bbox']

            for vehicle in vehicles:

                vx1, vy1, vx2, vy2 = vehicle['bbox']

                inside = (
                    px1 >= vx1 and
                    px2 <= vx2 and
                    py1 >= vy1 and
                    py2 <= vy2
                )

                if inside:

                    vehicle['plate'] = plate['text']
                    vehicle['plate_bbox'] = plate['bbox']
                    vehicle['plate_crop'] = plate['crop']

        return vehicles

    # -------------------------------------------------------
    # PROCESAMIENTO DE FRAME
    # -------------------------------------------------------

    def enqueue_frame_for_processing(self, frame_id, frame):
        """Agrega un frame a la cola. Úsalo desde tu servidor web."""
        if not self.frame_queue.full():
            self.frame_queue.put((frame_id, frame))
            return True
        return False

    def get_async_result(self):
        """Recupera el último resultado procesado (no bloqueante)."""
        try:
            return self.result_queue.get_nowait()
        except queue.Empty:
            return None

    def process_frame(self, frame):

        debug.print_separator()
        debug.log("PROCESANDO FRAME")

        try:
            # 🔥 EJECUCIÓN PARALELA: Dispara ambas inferencias YOLO al mismo tiempo
            future_vehicles = self.yolo_executor.submit(self.detect_vehicles, frame)
            future_plates = self.yolo_executor.submit(self.detect_plates, frame)
            
            # Esperamos el resultado de ambas simultáneamente
            vehicles = future_vehicles.result()
            plate_bboxes = future_plates.result()
        except RuntimeError:
            # Evita el error "cannot schedule new futures" al cerrar con Ctrl+C
            return {'vehicles': [], 'plate_bboxes': [], 'processed_plates': [], 'confirmed_plates': []}

        processed_plates = []

        for idx, plate_bbox_info in enumerate(plate_bboxes):
            
            x1, y1, x2, y2 = plate_bbox_info['bbox']
            w = x2 - x1
            h = y2 - y1
            
            # MEJORA 1: FILTRO DE TAMAÑO MÍNIMO (Resolution Gating)
            # Si la placa es muy pequeña, no malgastar CPU en el OCR
            if w < 80 or h < 25:
                debug.log(f"Placa ignorada por tamaño minúsculo para un análisis fiable: {w}x{h}")
                continue

            # MEJORA 2: PADDING DINÁMICO PROPORCIONAL
            # Usamos el 15% del ancho y 10% del alto, adaptándose a si el auto está lejos o cerca
            plate_crop, _ = self.crop_plate_with_padding(
                frame,
                plate_bbox_info['bbox'],
                padding_x=int(w * 0.35),  # 35% de margen horizontal para asegurar las letras escurridizas
                padding_y=int(h * 0.15)
            )

            plate_text, conf = self.recognize_plate_text(
                plate_crop,
                idx
            )

            if plate_text:

                # Aplicar clean_ocr_text antes de normalizar
                cleaned_text = self.clean_ocr_text(plate_text)

                normalized = self.plate_tracker.normalize_plate_text(
                    cleaned_text
                )

                # Enviamos TODAS las placas al procesador, 
                # el Tracker (con el seguimiento espacial IoU) agrupará la basura del OCR con lecturas limpias
                processed_plates.append({
                    'bbox': plate_bbox_info['bbox'],
                    'text': normalized,
                    'crop': plate_crop
                })

        # 🔥 ACTUALIZACIÓN MEJORADA DEL TRACKER (ESPACIAL + TEXTO)
        if processed_plates:
            self.plate_tracker.update(processed_plates)

        confirmed = self.plate_tracker.get_confirmed_plates(
            return_details=True
        )
        
        if confirmed:
            # Evitamos crear hilos nativos constantemente, usamos el pool dedicado
            audio_executor.submit(reproducir_beep)

        for plate in confirmed:

            text = plate['plate']

            match = next(
                (p for p in processed_plates if p['text'] == text),
                None
            )

            plate['crop'] = match['crop'] if match else None

        vehicles = self.associate_vehicle_plate(
            vehicles,
            processed_plates
        )

        return {
            'vehicles': vehicles,
            'plate_bboxes': plate_bboxes,
            'processed_plates': processed_plates,
            'confirmed_plates': confirmed
        }