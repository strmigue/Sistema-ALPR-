from Levenshtein import distance as levenshtein_distance
from collections import Counter, defaultdict
import re
import numpy as np
from debug_utils import debug

class PlateTracker:
    # Patrones de placas mexicanas actualizadas (para validación)
    MEXICAN_PLATE_PATTERNS = {
        'particular_new': r'^[A-Z]{3}[0-9]{3}[A-Z0-9]$',  # AAA123A o AAA1234
        'particular_old': r'^[A-Z]{3}[0-9]{3}$',          # AAA123
        'motorcycle': r'^[A-Z]{2}[0-9]{4}$',              # AA1234
        'public': r'^[0-9]{3}[A-Z]{3}$',                   # 123AAA
        'trailer': r'^[0-9]{5}[A-Z]{2}$',                  # 12345AA
        'diplomatic': r'^[A-Z]{2}[0-9]{5}$',               # AA12345
    }

    POSITION_WEIGHTS = [
        {'letter': 1.0, 'number': 0.3},  # Pos 1: letra
        {'letter': 1.0, 'number': 0.3},  # Pos 2: letra
        {'letter': 1.0, 'number': 0.3},  # Pos 3: letra
        {'letter': 0.4, 'number': 1.0},  # Pos 4: número
        {'letter': 0.4, 'number': 1.0},  # Pos 5: número
        {'letter': 0.4, 'number': 1.0},  # Pos 6: número
        {'letter': 0.6, 'number': 0.8},  # Pos 7: puede ser letra o número
    ]

    def __init__(self, max_frames_to_live=15, similarity_threshold=2, min_confidence=0.6):
        self.tracked_plates = []
        self.max_frames_to_live = max_frames_to_live
        self.similarity_threshold = similarity_threshold # Distancia Levenshtein (número de cambios)
        self.min_confidence = min_confidence
        self.stats = {
            'total_detections': 0,
            'valid_plates': 0,
            'invalid_plates': 0
        }

    def normalize_plate_text(self, text):
        """
        Limpia y normaliza el texto de una placa detectada.
        - Convierte a mayúsculas.
        - Elimina caracteres no alfanuméricos.
        - Aplica correcciones comunes de OCR.
        """
        if not text:
            return ""
        
        # 1. Limpieza básica
        clean_text = re.sub(r'[^A-Z0-9]', '', text.upper().strip())

        # 2. Eliminar caracteres repetidos al inicio o final
        if len(clean_text) > 6:
            clean_text = re.sub(r'^(I|1)+', '', clean_text)
            clean_text = re.sub(r'(I|1)+$', '', clean_text)

        # 3. Corrección posicional inteligente
        result = list(clean_text)
        for i, char in enumerate(result):
            # Primeras posiciones (0, 1, 2) suelen ser LETRAS (Ej: AAD)
            if i < 3:
                if char == '0': result[i] = 'O'
                elif char == '1': result[i] = 'I'
                elif char == '2': result[i] = 'Z'
                elif char == '5': result[i] = 'S'
                elif char == '8': result[i] = 'B'
            
            # Posiciones medias (3, 4, 5) suelen ser NÚMEROS (Ej: 456)
            elif 3 <= i <= 5:
                if char == 'O' or char == 'Q': result[i] = '0'
                elif char == 'I' or char == 'L': result[i] = '1'
                elif char == 'Z': result[i] = '2'
                elif char == 'S': result[i] = '5'
                elif char == 'B': result[i] = '8'
                elif char == 'G': result[i] = '6'
                
            # El último caracter (índice 6) lo dejamos intacto (puede ser 'B' o '8')

        return "".join(result)

    # ===== VALIDACIÓN MÁS FLEXIBLE =====
    def is_valid_plate(self, text):
        """
        Validación flexible de placas mexicanas
        """
        if not text:
            return False

        is_valid = False
        clean_text = text.strip().replace('-', '')
        
        # Validar longitud (aceptar 6-8 caracteres)
        if not (5 <= len(clean_text) <= 8):
            is_valid = False
        # Verificar que tenga una mezcla de letras y números
        elif not (any(c.isalpha() for c in clean_text) and any(c.isdigit() for c in clean_text)):
            is_valid = False
        else:
            is_valid = True # Asumimos válido por ahora y filtramos por confianza

        # Validar contra patrones conocidos (más estricto)
        matched_pattern = None
        
        for pattern_name, pattern in self.MEXICAN_PLATE_PATTERNS.items():
            if re.match(pattern, clean_text):
                is_valid = True
                matched_pattern = pattern_name
                break
        
        # Si no coincide con patrones exactos pero tiene estructura razonable
        if not matched_pattern:
            # Patrón genérico: letras seguidas de números
            if re.match(r'^[A-Z]{2,4}[0-9]{2,5}$', clean_text):
                is_valid = True # Es una estructura válida
            # Patrón genérico: números seguidos de letras
            elif re.match(r'^[0-9]{2,5}[A-Z]{2,4}$', clean_text):
                is_valid = True # Es una estructura válida
        
        # Validación adicional de confianza
        if is_valid:
            confidence = self.calculate_plate_confidence(clean_text)
            if confidence >= self.min_confidence:
                self.stats['valid_plates'] += 1
                return True
            else:
                debug.log(f"⚠️ Placa '{text}' descartada por baja confianza: {confidence:.2f}")
        
        # Si llega aquí, no es válida
        self.stats['invalid_plates'] += 1
        return False

    def calculate_plate_confidence(self, text):
        if not text:
            return 0.0
        
        clean_text = text.replace('-', '')
        confidence = 1.0
        penalties = 0
        
        for i, char in enumerate(clean_text):
            if i >= len(self.POSITION_WEIGHTS):
                penalties += 0.1
                continue
                
            pos_weight = self.POSITION_WEIGHTS[i]
            should_be_letter = pos_weight['letter'] > pos_weight['number']
            
            if should_be_letter and char.isdigit():
                penalties += 0.15
            elif not should_be_letter and char.isalpha():
                penalties += 0.15
        
        confidence = max(0.3, 1.0 - penalties)
        return confidence

    def update(self, detected_texts):
        debug.log(f"Actualizando tracker con {len(detected_texts)} textos")
        
        for plate in self.tracked_plates:
            plate['frames_since_seen'] += 1

        self.stats['total_detections'] += len(detected_texts)

        for text in detected_texts:
            debug.log(f"Procesando texto: '{text}'")
            
            normalized_text = self.normalize_plate_text(text) 
            
            if not self.is_valid_plate(normalized_text):
                debug.log(f"  → Texto '{normalized_text}' no es válido")
                continue

            confidence = self.calculate_plate_confidence(normalized_text)
            debug.log(f"  → Válido con confianza: {confidence:.2f}")
            
            best_match = None
            min_dist = float('inf')

            for plate in self.tracked_plates:
                if abs(len(normalized_text) - len(plate['most_frequent_text'])) > 2:
                    continue # Ignorar si la longitud es muy diferente

                dist = levenshtein_distance(
                    normalized_text, 
                    plate['most_frequent_text']
                )

                if dist < min_dist:
                    min_dist = dist
                    best_match = plate

            if min_dist <= self.similarity_threshold and best_match:
                best_match['readings'].append(normalized_text)
                best_match['frames_since_seen'] = 0
                best_match['confidences'].append(confidence)

                counts = Counter(best_match['readings'])
                best_match['most_frequent_text'] = counts.most_common(1)[0][0]
                best_match['avg_confidence'] = np.mean(best_match['confidences'])
                debug.log(f"  → Actualizado tracker existente")

            else:
                self.tracked_plates.append({
                    'readings': [normalized_text],
                    'most_frequent_text': normalized_text,
                    'confidences': [confidence],
                    'avg_confidence': confidence,
                    'frames_since_seen': 0,
                    'confirmed': False,
                    'first_seen': len(self.tracked_plates)
                })
                debug.log(f"  → Nuevo tracker creado")

        # Eliminar placas que ya no aparecen
        self.tracked_plates = [
            p for p in self.tracked_plates
            if p['frames_since_seen'] < self.max_frames_to_live
        ]

    def get_confirmed_plates(self, confirmation_threshold=5, min_confidence=0.7, return_details=False):
        """
        Obtener placas confirmadas
        Args:
            confirmation_threshold: mínimo de lecturas para confirmar
            min_confidence: confianza mínima requerida
            return_details: si es True, retorna diccionarios con detalles
        Returns:
            Lista de strings con las placas confirmadas (por defecto)
            o lista de diccionarios con detalles (si return_details=True)
        """
        confirmed = []
        confirmed_details = []

        for plate in self.tracked_plates:
            enough_readings = len(plate['readings']) >= confirmation_threshold
            high_confidence = plate['avg_confidence'] >= min_confidence
            not_confirmed_yet = not plate['confirmed']
            
            unique_readings = len(set(plate['readings']))
            consistent = unique_readings <= confirmation_threshold // 2

            if enough_readings and high_confidence and not_confirmed_yet and consistent:
                plate['confirmed'] = True
                
                final_text = self.get_best_reading(plate['readings'])
                
                # Para compatibilidad con código existente
                confirmed.append(final_text)
                
                confirmed_details.append({
                    'plate': final_text,
                    'confidence': plate['avg_confidence'],
                    'readings_count': len(plate['readings'])
                })
                
                debug.log(f"✅ Placa confirmada: '{final_text}' ({len(plate['readings'])} lecturas)")

        if return_details:
            return confirmed_details
        return confirmed

    def get_best_reading(self, readings):
        """
        Determina la mejor lectura de una lista de detecciones para la misma placa.
        Combina el texto más común con una reconstrucción por posición de caracteres.
        """
        if not readings:
            return ""
        
        counter = Counter(readings)
        most_common_plate = counter.most_common(1)[0][0]
        
        # Reconstrucción por posición de caracter más frecuente
        max_len = len(most_common_plate)
        result = []
        for i in range(max_len):
            chars_at_pos = [r[i] for r in readings if i < len(r)]
            if chars_at_pos:
                char_counter = Counter(chars_at_pos)
                best_char = char_counter.most_common(1)[0][0]
                result.append(best_char)

        reconstructed_plate = "".join(result)
        return reconstructed_plate

    def get_stats(self):
        accuracy = 0
        if self.stats['total_detections'] > 0:
            accuracy = self.stats['valid_plates'] / self.stats['total_detections']
        
        return {
            **self.stats,
            'accuracy': accuracy,
            'active_trackers': len(self.tracked_plates)
        }

    def reset(self):
        self.tracked_plates = []
        self.stats = {
            'total_detections': 0,
            'valid_plates': 0,
            'invalid_plates': 0
        }