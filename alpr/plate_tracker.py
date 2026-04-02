from Levenshtein import distance as levenshtein_distance
from collections import Counter, defaultdict
import re
import numpy as np
from .debug_utils import debug

class PlateTracker:
    # Patrones de placas mexicanas actualizadas y expandidas (para validación)
    MEXICAN_PLATE_PATTERNS = {
        'particular_new': r'^[A-Z]{3}[0-9]{3}[A-Z0-9]$',        # AAA123A o AAA1234
        'particular_old': r'^[A-Z]{3}[0-9]{3,4}$',              # AAA123 o AAA1234
        'motorcycle_1': r'^[A-Z0-9]{2}[0-9]{2}[A-Z0-9]{1,2}$',  # Motos: W23MZ, 12AB3
        'motorcycle_2': r'^[A-Z][0-9]{2,4}[A-Z]{0,2}$',         # Motos: A123, AB1234
        'motorcycle_3': r'^[0-9]{1,2}[A-Z]{1,2}[0-9]{1,2}$',    # Motos: 12AB3
        'public': r'^[0-9]{3,4}[A-Z]{2,3}$',                    # 123AAA, 1234AA
        'trailer': r'^[0-9]{1,2}[A-Z]{2}[0-9]{3,4}$',           # Federales: 1AB234
        'diplomatic': r'^[A-Z]{2}[0-9]{4,5}$',                  # AA12345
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

    def __init__(self, max_frames_to_live=15, similarity_threshold=2, min_confidence=0.4, confirmation_threshold=2):
        self.tracked_plates = []
        self.max_frames_to_live = max_frames_to_live
        self.similarity_threshold = similarity_threshold  # Distancia Levenshtein (número de cambios)
        self.min_confidence = min_confidence
        self.confirmation_threshold = confirmation_threshold  # Número de repeticiones para confirmar
        self.historial_placas = []  # Historial temporal para confirmación
        self.stats = {
            'total_detections': 0,
            'valid_plates': 0,
            'invalid_plates': 0
        }

    def limpiar_ocr(self, texto):
        """
        Limpia errores típicos del OCR antes de validar
        """
        reemplazos = {
            'O': '0',
            'I': '1',
            'S': '5'
        }
        
        for k, v in reemplazos.items():
            texto = texto.replace(k, v)
        
        return texto

    def validar_placa(self, placa):
        """
        Validación de formato de placa mexicana con regex optimizado
        Acepta: AAA123 y AAA123A
        """
        if not placa:
            return False
        
        # Validar contra todos los patrones oficiales (Autos, Motos, Públicos)
        for pattern in self.MEXICAN_PLATE_PATTERNS.values():
            if re.match(pattern, placa):
                return True
                
        # Patrones genéricos flexibles (respaldo)
        if re.match(r'^[A-Z]{2,4}[0-9]{2,5}$', placa): return True
        if re.match(r'^[0-9]{2,5}[A-Z]{2,4}$', placa): return True
        
        return False

    def mejor_placa_ponderada(self, lecturas, confidencias):
        """
        Votación ponderada por confianza para obtener la mejor placa,
        transfiriendo puntos de recortes (substrings) a las placas completas.
        """
        if not lecturas:
            return ""
        
        score = defaultdict(float)
        
        for text, conf in zip(lecturas, confidencias):
            score[text] += conf
            
        # Transferencia de puntos: si un texto es substring de otro (ej. YPP409 y YPP409A),
        # asumimos que el corto es un recorte de cámara y sumamos sus puntos al largo.
        textos = list(score.keys())
        for t1 in textos:
            for t2 in textos:
                if t1 != t2 and t1 in t2:
                    score[t2] += score[t1]
                    score[t1] = 0
        
        return max(score, key=score.get)

    def mejor_placa(self, lecturas):
        """
        Votación simple para obtener la placa más común
        """
        if not lecturas:
            return ""
        
        conteo = Counter(lecturas)
        return conteo.most_common(1)[0][0]

    def truncar_inteligente(self, texto):
        """
        Trunca texto de forma inteligente manteniendo estructura válida
        Ejemplos:
        YPP409FA → YPP409F
        YPP409A → YPP409A
        """
        if len(texto) <= 7:
            return texto
        
        # Mantener base (primeros 6 caracteres: AAA123)
        base = texto[:6]
        extra = texto[6:]
        
        # SOLUCIÓN 1: Tomar el último carácter en lugar del primero para evitar que la basura del OCR tape la letra final real.
        if extra and extra[-1].isalpha():
            return base + extra[-1]
        else:
            return base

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
        
        # 2. Corrección de caracteres comunes (reemplazos básicos)
        replacements = {
            'O': '0',
            'I': '1',
            'Z': '2',
            'S': '5',
            'B': '8',
            'Q': '0',
            'L': '1',
            'G': '6'
        }
        
        # 3. Corrección posicional inteligente
        result = list(clean_text)
        
        # Solo aplicamos forzosamente estos reemplazos de auto estándar (AAA-123) 
        # si la placa tiene al menos 6 caracteres (no estropeamos las placas cortas de motos)
        if len(clean_text) >= 6:
            for i, char in enumerate(result):
                # Primeras posiciones (0, 1, 2) suelen ser LETRAS
                if i < 3:
                    if char in ['0', '1', '2', '5', '8']:
                        if char == '0': result[i] = 'O'
                        elif char == '1': result[i] = 'I'
                        elif char == '2': result[i] = 'Z'
                        elif char == '5': result[i] = 'S'
                        elif char == '8': result[i] = 'B'
                
                # Posiciones medias (3, 4, 5) suelen ser NÚMEROS
                elif 3 <= i <= 5:
                    if char in ['O', 'Q', 'I', 'L', 'Z', 'S', 'B', 'G']:
                        if char in ['O', 'Q']: result[i] = '0'
                        elif char in ['I', 'L']: result[i] = '1'
                        elif char == 'Z': result[i] = '2'
                        elif char == 'S': result[i] = '5'
                        elif char == 'B': result[i] = '8'
                        elif char == 'G': result[i] = '6'
                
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
            is_valid = True  # Asumimos válido por ahora y filtramos por confianza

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
                is_valid = True  # Es una estructura válida
            # Patrón genérico: números seguidos de letras
            elif re.match(r'^[0-9]{2,5}[A-Z]{2,4}$', clean_text):
                is_valid = True  # Es una estructura válida
        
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
        
        # 1. Si hace match PERFECTO con patrones oficiales, es 1.0 (Placa ideal)
        for pattern in self.MEXICAN_PLATE_PATTERNS.values():
            if re.match(pattern, clean_text):
                return 1.0
                
        # 2. Penalizaciones base si no es un match perfecto
        confidence = 0.8
        penalties = 0
        
        for i, char in enumerate(clean_text):
            if i >= len(self.POSITION_WEIGHTS):
                penalties += 0.1
                continue
                
            pos_weight = self.POSITION_WEIGHTS[i]
            should_be_letter = pos_weight['letter'] > pos_weight['number']
            should_be_number = pos_weight['number'] > pos_weight['letter']
            
            if should_be_letter and char.isdigit():
                penalties += 0.15
            elif should_be_number and char.isalpha():
                penalties += 0.15
        
        confidence = max(0.3, 1.0 - penalties)
        return confidence

    def update(self, detected_texts):
        """
        Actualiza el tracker con nuevas detecciones de OCR
        """
        debug.log(f"Actualizando tracker con {len(detected_texts)} textos")
        
        for plate in self.tracked_plates:
            plate['frames_since_seen'] += 1

        self.stats['total_detections'] += len(detected_texts)

        for text in detected_texts:
            debug.log(f"Procesando texto: '{text}'")
            
            # PASO 1: Limpiar errores típicos de OCR
            cleaned_text = self.limpiar_ocr(text)
            
            # PASO 2: Normalizar texto (SÓLO UNA VEZ)
            normalized_text = self.normalize_plate_text(cleaned_text)
            
            # Eliminado: Truncado inteligente (destruía dígitos clave)
            # Ahora la lógica de substrings en 'mejor_placa_ponderada' lo resuelve mejor.
            
            # PASO 4: Validación flexible primero (deja que el tracker aprenda)
            if not self.is_valid_plate(normalized_text):
                debug.log(f"  → ❌ DESCARTADA por validación flexible: {normalized_text}")
                continue

            confidence = self.calculate_plate_confidence(normalized_text)
            debug.log(f"  → ✅ Válido con confianza: {confidence:.2f}")
            
            # PASO 5: Buscar coincidencia con placas existentes
            best_match = None
            min_dist = float('inf')

            for plate in self.tracked_plates:
                if abs(len(normalized_text) - len(plate['most_frequent_text'])) > 2:
                    continue  # Ignorar si la longitud es muy diferente

                dist = levenshtein_distance(
                    normalized_text, 
                    plate['most_frequent_text']
                )

                if dist < min_dist:
                    min_dist = dist
                    best_match = plate

            # PASO 6: Actualizar tracker existente o crear nuevo
            if min_dist <= self.similarity_threshold and best_match:
                best_match['readings'].append(normalized_text)
                best_match['frames_since_seen'] = 0
                best_match['confidences'].append(confidence)

                # Usar votación PONDERADA por confianza para obtener la mejor lectura
                best_match['most_frequent_text'] = self.mejor_placa_ponderada(
                    best_match['readings'],
                    best_match['confidences']
                )
                best_match['avg_confidence'] = np.mean(best_match['confidences'])
                
                debug.log(f"  → Actualizado tracker existente")
                debug.log(f"     Lecturas: {len(best_match['readings'])}")
                debug.log(f"     Mejor placa ponderada: {best_match['most_frequent_text']}")

            else:
                # Crear nuevo tracker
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

    def get_confirmed_plates(self, confirmation_threshold=None, min_confidence=0.45, return_details=False):
        """
        Obtener placas confirmadas basado en repeticiones
        Args:
            confirmation_threshold: mínimo de lecturas para confirmar
            min_confidence: confianza mínima requerida
            return_details: si es True, retorna diccionarios con detalles
        Returns:
            Lista de strings con las placas confirmadas (por defecto)
            o lista de diccionarios con detalles (si return_details=True)
        """
        if confirmation_threshold is None:
            confirmation_threshold = self.confirmation_threshold
            
        confirmed = []
        confirmed_details = []

        for plate in self.tracked_plates:
            enough_readings = len(plate['readings']) >= confirmation_threshold
            high_confidence = plate['avg_confidence'] >= min_confidence
            not_confirmed_yet = not plate['confirmed']
            
            # Consistencia: Ya que nuestro algoritmo agrupa por Levenshtein, sabemos que 
            # son del mismo auto. No exigiremos copias exactas en ráfagas tan cortas (2 frames).
            conteo = Counter(plate['readings'])
            consistent = bool(conteo)

            if enough_readings and high_confidence and not_confirmed_yet and consistent:
                plate['confirmed'] = True
                
                # Usar votación ponderada para obtener la mejor lectura
                final_text = self.mejor_placa_ponderada(
                    plate['readings'],
                    plate['confidences']
                )
                
                # Verificar formato con validación estricta
                if self.validar_placa(final_text):
                    confirmed.append(final_text)
                    
                    confirmed_details.append({
                        'plate': final_text,
                        'confidence': plate['avg_confidence'],
                        'readings_count': len(plate['readings']),
                        'unique_readings': len(set(plate['readings']))
                    })
                    
                    debug.log(f"✅ Placa CONFIRMADA: '{final_text}' ({len(plate['readings'])} lecturas)")
                else:
                    debug.log(f"⚠️ Placa '{final_text}' no pasa validación final")

        if return_details:
            return confirmed_details
        return confirmed

    def get_best_reading(self, readings):
        """
        Determina la mejor lectura de una lista de detecciones para la misma placa.
        """
        if not readings:
            return ""
        
        # Usar votación simple (para compatibilidad)
        return self.mejor_placa(readings)

    def get_stats(self):
        accuracy = 0
        if self.stats['total_detections'] > 0:
            accuracy = self.stats['valid_plates'] / self.stats['total_detections']
        
        # Contar placas confirmadas
        confirmed_count = sum(1 for p in self.tracked_plates if p.get('confirmed', False))
        
        return {
            **self.stats,
            'accuracy': accuracy,
            'active_trackers': len(self.tracked_plates),
            'confirmed_plates': confirmed_count
        }

    def reset(self):
        self.tracked_plates = []
        self.historial_placas = []
        self.stats = {
            'total_detections': 0,
            'valid_plates': 0,
            'invalid_plates': 0
        }