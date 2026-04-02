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

# Desactivar chequeo de conexión a hosters de PaddleOCR para un inicio más rápido
os.environ["PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK"] = "True"
# Desactivar PIR API para evitar el colapso del backend C++ con MKLDNN en CPU
os.environ["FLAGS_enable_pir_api"] = "0"

# Intentar importar PaddleOCR para uso profesional, fallback a EasyOCR
try:
    from paddleocr import PaddleOCR
    USE_PADDLE = True
except ImportError:
    import easyocr
    USE_PADDLE = False

class ALPRSystem:

    def __init__(self, plate_model_path, plate_conf=0.4, vehicle_model_path='yolov8m.pt'):

        debug.log("Inicializando sistema ALPR optimizado...")

        if USE_PADDLE:
            debug.log("✅ Inicializando PaddleOCR (Motor OCR Profesional)...")
            # Dependemos únicamente de la bandera PIR (línea 18) para evitar el crash del backend
            self.ocr = PaddleOCR(use_angle_cls=True, lang='en')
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

        debug.log(f"Vehículos detectados: {len(vehicles)}")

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

    def crop_plate_with_padding(self, frame, bbox, padding=30):

        x1, y1, x2, y2 = bbox
        h, w = frame.shape[:2]

        x1 = max(0, x1 - padding)
        y1 = max(0, y1 - padding)
        x2 = min(w, x2 + padding)
        y2 = min(h, y2 + padding)

        plate_crop = frame[y1:y2, x1:x2]

        return plate_crop, (x1, y1, x2, y2)

    # -------------------------------------------------------
    # MEJORA IMAGEN PARA OCR
    # -------------------------------------------------------

    def deskew_plate(self, img):
        """Corrige la inclinación de la placa (Perspectiva rotacional)"""
        try:
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if len(img.shape) == 3 else img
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
            rotated = cv2.warpAffine(img, M, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
            return rotated
        except Exception as e:
            debug.log(f"Error deskewing: {e}")
            return img

    def enhance_plate_for_ocr(self, plate_image):

        if plate_image is None or plate_image.size == 0:
            return None
            
        # 1. Corrección de perspectiva/inclinación
        plate_image = self.deskew_plate(plate_image)

        height, width = plate_image.shape[:2]

        target_width = 400
        scale_factor = max(2, target_width // width)

        new_width = width * scale_factor
        new_height = height * scale_factor

        enlarged = cv2.resize(
            plate_image,
            (new_width, new_height),
            interpolation=cv2.INTER_CUBIC
        )

        debug.log(f"Escalado: {width}x{height} -> {new_width}x{new_height}")

        if len(enlarged.shape) == 3:
            gray = cv2.cvtColor(enlarged, cv2.COLOR_BGR2GRAY)
        else:
            gray = enlarged

        # filtro para quitar ruido
        gray = cv2.bilateralFilter(gray, 11, 17, 17)

        # mejorar contraste
        clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))
        enhanced = clahe.apply(gray)

        # MEJORA NUEVA
        enhanced = cv2.adaptiveThreshold(
            enhanced,
            255,
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY,
            11,
            2
        )
        
        # PaddleOCR espera una imagen con 3 canales (Shape HxWxC)
        # Si enviamos la de 1 canal, fallará intentando leer img.shape[2] y dará "tuple index out of range"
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

        replacements = {
            "0": "O",
            "1": "I",
            "8": "B",
            "5": "S"
        }

        text = text.upper()

        corrected = ""

        for c in text:
            corrected += replacements.get(c, c)

        # Eliminar caracteres no alfanuméricos
        corrected = re.sub(r'[^A-Z0-9]', '', corrected)

        if len(corrected) < 6:
            return ""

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
                                data = line[1]
                                if isinstance(data, (list, tuple)) and len(data) >= 2:
                                    text = str(data[0])
                                    conf = float(data[1])
                                    
                                    text = self.clean_ocr_text(text)
                                    if text and conf > 0.40:
                                        debug.log(f"PaddleOCR candidato: {text} ({conf:.2f})")
                                        candidates.append((text, conf))
                        except Exception as e:
                            debug.log(f"Estructura OCR ignorada: {e}", "WARNING")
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
                    if text and conf > 0.45:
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

    def process_frame(self, frame):

        debug.print_separator()
        debug.log("PROCESANDO FRAME")

        vehicles = self.detect_vehicles(frame)

        plate_bboxes = self.detect_plates(frame)

        detected_texts = []

        processed_plates = []

        for idx, plate_bbox_info in enumerate(plate_bboxes):

            plate_crop, _ = self.crop_plate_with_padding(
                frame,
                plate_bbox_info['bbox'],
                padding=30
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

                if self.plate_tracker.is_valid_plate(normalized):

                    debug.log(f"Placa válida: {normalized}")

                    detected_texts.append(normalized)

                    processed_plates.append({
                        'bbox': plate_bbox_info['bbox'],
                        'text': normalized,
                        'crop': plate_crop
                    })

                else:

                    debug.log(f"Placa inválida descartada: {normalized}", "WARNING")

        # 🔥 ACTUALIZACIÓN MEJORADA DEL TRACKER
        if detected_texts:

            # Fusionar placas similares antes del tracker
            filtered = self.merge_similar_plates(detected_texts)

            debug.log(f"Placas después de fusionar: {filtered}")

            self.plate_tracker.update(filtered)

        confirmed = self.plate_tracker.get_confirmed_plates(
            return_details=True
        )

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
            'confirmed_plates': confirmed
        }