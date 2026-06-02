from Levenshtein import distance as levenshtein_distance
from collections import Counter, defaultdict
import re
import numpy as np
from .debug_utils import debug

class PlateTracker:
    # Letras válidas en México (NOM-001-SCT-2-2016 excluye I, O, Q). 
    # Se declaran las bases internas para no romper la sintaxis de las clases Regex.
    C = r'A-HJ-NPR-Z'  
    L = rf'[{C}]'      # Solo letras
    LN = rf'[{C}0-9]'  # Letras o números
    
    MEXICAN_PLATE_PATTERNS = {
        'particular_new': rf'^{L}{{3}}[0-9]{{3}}{L}$',           # AAA123A (Automóviles nuevos)
        'particular_old': rf'^{L}{{3}}[0-9]{{3,4}}$',              # AAA123 o AAA1234
        'cdmx': rf'^{L}[0-9]{{2}}{L}{{3}}$',                     # Formato CDMX: A12BCD
        'commercial_new': rf'^{L}{{2}}[0-9]{{4}}{L}$',             # XX1234A (Carga comercial, ej: Veracruz XU8256A)
        'commercial_old': rf'^{L}{{2}}[0-9]{{5}}$',                # XX12345 (Carga estatal)
        'motorcycle_1': rf'^{L}[0-9]{{3}}{L}$',                  # A123B (Motos de varios estados)
        'motorcycle_2': rf'^[0-9]{{2}}{L}{{3}}$',                # 12ABC
        'motorcycle_3': rf'^{L}{{2}}[0-9]{{3,4}}$',              # AB123 o AB1234
        'motorcycle_4': rf'^[0-9]{L}[0-9]{L}$',                  # 1A2B (CDMX motos)
        'motorcycle_5': rf'^[0-9]{{2}}{L}{{2}}[0-9]$',           # 12AB3 (Edomex motos)
        'public': rf'^[0-9]{{3,4}}{L}{{2,3}}$',                    # 123AAA, 1234AA
        'public_2': rf'^[0-9]{{5,6}}{L}$',                       # 12345A, 123456A (Transporte público/Taxis)
        'public_3': rf'^{L}[0-9]{{5,6}}$',                       # A12345, A123456 (Transporte metropolitano)
        'trailer': rf'^[0-9]{{1,2}}{L}{{2}}[0-9]{{3,4}}$',         # Federales: 1AB234
        'diplomatic': rf'^{L}{{2}}[0-9]{{4,5}}$',                  # AA12345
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

    # Constantes para Temporal Gating (Retraso de confirmación)
    READINGS_FOR_NORMAL_PLATE = 2
    READINGS_FOR_SHORT_PLATE = 3
    READINGS_FOR_AMBIGUOUS_PLATE = 6

    # Reducimos confirmation_threshold de 6 a 3 para compensar los 5 FPS de procesamiento
    def __init__(self, max_frames_to_live=15, similarity_threshold=2, min_confidence=0.3, confirmation_threshold=3):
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
        
        # Pre-compilar Regex para máximo rendimiento
        self.COMPILED_PATTERNS = {
            name: re.compile(pattern)
            for name, pattern in self.MEXICAN_PLATE_PATTERNS.items()
        }
        
        # OPTIMIZACIÓN: Unificar todos los patrones en uno solo para que C evalúe en O(1) sin bucles en Python
        self.MASTER_REGEX = re.compile('|'.join(f'({pattern})' for pattern in self.MEXICAN_PLATE_PATTERNS.values()))
        
        self.GENERIC_MATCH_1 = re.compile(rf'^{self.L}{{2,4}}[0-9]{{2,5}}$')
        self.GENERIC_MATCH_2 = re.compile(rf'^[0-9]{{2,5}}{self.L}{{2,4}}$')
        self.GENERIC_SEARCH_1 = re.compile(rf'{self.L}{{2,4}}[0-9]{{2,5}}')
        self.GENERIC_SEARCH_2 = re.compile(rf'[0-9]{{2,5}}{self.L}{{2,4}}')
        self.GENERIC_MATCH_3 = re.compile(rf'^{self.L}{{1,3}}[0-9]{{2,4}}{self.L}$')  # Placas nuevas parciales (ej. YR175A)
        self.GENERIC_SEARCH_3 = re.compile(rf'{self.L}{{1,3}}[0-9]{{2,4}}{self.L}')
        self.CLEAN_REGEX = re.compile(r'[^A-Z0-9]') # Pre-compilar limpieza básica de OCR

    def es_subcadena_difusa(self, corto, largo, max_errores=1):
        if len(corto) >= len(largo):
            return False
        min_dist = float('inf')
        for i in range(len(largo) - len(corto) + 1):
            sub_largo = largo[i:i+len(corto)]
            d = levenshtein_distance(corto, sub_largo)
            if d < min_dist:
                min_dist = d
        return min_dist <= max_errores

    def es_match_oficial(self, placa):
        """Verifica si la placa coincide exactamente con un formato oficial estricto"""
        if not placa: return False
        return bool(self.MASTER_REGEX.match(placa))

    def limpiar_ocr(self, texto):
        return texto

    def validar_placa(self, placa):
        """
        Validación de formato de placa mexicana con regex optimizado
        Acepta: AAA123 y AAA123A
        """
        if not placa:
            return False
        
        if self.es_match_oficial(placa):
            return True
                
        # Patrones genéricos flexibles (respaldo) usando re.search
        if self.GENERIC_SEARCH_1.search(placa): return True
        if self.GENERIC_SEARCH_2.search(placa): return True
        
        return False

    def mejor_placa_ponderada(self, lecturas, confidencias):
        """
        Votación ponderada por confianza para obtener la mejor placa,
        transfiriendo puntos de recortes (substrings) a las placas completas.
        """
        if not lecturas:
            return ""
        
        score = defaultdict(float)
        n = len(lecturas)
        
        for i, (text, conf) in enumerate(zip(lecturas, confidencias)):
            # Dar un bono masivo a lecturas que cumplen exactamente un formato oficial
            es_valida = self.es_match_oficial(text)
            
            # Ponderación temporal: las lecturas más recientes valen hasta un 50% más
            peso_temporal = 1.0 + (i / n) * 0.5
            puntos = (conf * 2.0) if es_valida else conf
            score[text] += puntos * peso_temporal
            
        # --- SÍNTESIS CRUZADA (Cross-Synthesis) ---
        # Combina fragmentos desfasados para formar una placa perfecta. 
        # Ej: YSY6481 + SY648A = YSY648A  o  YBF475 + BF475A = YBF475A
        textos_originales = list(score.keys())
        for t1 in textos_originales:
            for t2 in textos_originales:
                if score[t1] <= 0 or score[t2] <= 0 or t1 == t2:
                    continue
                    
                sintesis = None
                
                # Caso 1: t1 es un carácter más largo (ej. YSY6481 y SY648A)
                if len(t1) == len(t2) + 1:
                    if levenshtein_distance(t1[1:], t2) <= 1:
                        sintesis = t1[0] + t2
                    elif levenshtein_distance(t1[:-1], t2) <= 1:
                        sintesis = t2 + t1[-1]
                        
                # Caso 2: Misma longitud pero desfasados (ej. YBF475 y BF475A)
                elif len(t1) == len(t2):
                    if levenshtein_distance(t1[1:], t2[:-1]) <= 1:
                        sintesis = t1[0] + t2

                if sintesis and self.es_match_oficial(sintesis):
                    score[sintesis] += score[t1] + score[t2]
                    score[t1] *= 0.1
                    score[t2] *= 0.1
        
        textos = list(score.keys())
        # Ordenamos por longitud descendente para que los textos largos absorban primero
        textos.sort(key=len, reverse=True)
        
        for t_corto in textos:
            for t_largo in textos:
                if len(t_corto) < len(t_largo):
                    es_exacta = t_corto in t_largo
                    es_difusa = self.es_subcadena_difusa(t_corto, t_largo, max_errores=1)
                    
                    if es_exacta or es_difusa:
                        # PROTECCIÓN: Evitar que un error de 1 frame absorba una placa consistente
                        if not es_exacta and score[t_corto] > score[t_largo] * 3:
                            continue
                            
                        largo_valido = self.es_match_oficial(t_largo)
                        corto_valido = self.es_match_oficial(t_corto)
                        
                        if largo_valido:
                            score[t_largo] += score[t_corto]
                            score[t_corto] *= 0.1
                        elif corto_valido and not largo_valido:
                            score[t_corto] += score[t_largo] * 0.5
                        else:
                            score[t_largo] += score[t_corto] * 0.8
                elif len(t_corto) == len(t_largo) and t_corto != t_largo:
                    # Mismo tamaño, si uno es oficial y el otro no, transferir puntos al oficial
                    if self.es_match_oficial(t_largo) and not self.es_match_oficial(t_corto):
                        if levenshtein_distance(t_corto, t_largo) <= 2:
                            score[t_largo] += score[t_corto]
                            score[t_corto] *= 0.1
        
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
        clean_text = self.CLEAN_REGEX.sub('', text.upper().strip())
        
        # Reemplazos globales seguros para placas mexicanas (No usan I, O, Q)
        safe_text = clean_text.replace('I', '1').replace('O', '0').replace('Q', '0')
        
        if self.es_match_oficial(safe_text):
            return safe_text
            
        if self.es_match_oficial(clean_text):
            return clean_text

        # Diccionario de confusiones comunes
        ocr_confusions = {
            '0': ['D', 'C'], 'D': ['0'], 'C': ['0'],
            '1': ['T', 'J', 'Y'], 'T': ['1'], 'J': ['1'], 'Y': ['1'],
            '2': ['Z'], 'Z': ['2'],
            '5': ['S'], 'S': ['5'],
            '8': ['B'], 'B': ['8'],
            '6': ['G'], 'G': ['6']
        }
        
        # Búsqueda de un solo cambio para hacerlo oficial
        for i in range(len(safe_text)):
            char = safe_text[i]
            if char in ocr_confusions:
                for replacement in ocr_confusions[char]:
                    test_text = safe_text[:i] + replacement + safe_text[i+1:]
                    if self.es_match_oficial(test_text):
                        return test_text
                        
        # Búsqueda de dos cambios si tiene la longitud típica (7)
        if len(safe_text) == 7:
            for i in range(len(safe_text)):
                for j in range(i+1, len(safe_text)):
                    c1, c2 = safe_text[i], safe_text[j]
                    if c1 in ocr_confusions and c2 in ocr_confusions:
                        for r1 in ocr_confusions[c1]:
                            for r2 in ocr_confusions[c2]:
                                t_text = list(safe_text)
                                t_text[i] = r1
                                t_text[j] = r2
                                if self.es_match_oficial("".join(t_text)):
                                    return "".join(t_text)
                                    
        return safe_text

    # ===== VALIDACIÓN MÁS FLEXIBLE =====
    def is_valid_plate(self, text):
        """
        Validación flexible de placas mexicanas
        """
        if not text:
            return False

        is_valid = False
        clean_text = text.strip().replace('-', '')
        
        # OPTIMIZACIÓN: Rechazo ultra-rápido de basura del OCR
        # Si la cadena es absurdamente larga o corta, ni siquiera perdemos tiempo validando
        if len(clean_text) < 4 or len(clean_text) > 9:
            self.stats['invalid_plates'] += 1
            return False
            
        # Validar longitud (aceptar 6-8 caracteres)
        if not (5 <= len(clean_text) <= 8):
            is_valid = False
        # Verificar que tenga una mezcla de letras y números
        elif not (any(c.isalpha() for c in clean_text) and any(c.isdigit() for c in clean_text)):
            self.stats['invalid_plates'] += 1
            return False  # <--- Rechazo ABSOLUTO INMEDIATO si no tiene letras y números

        # BUG SOLUCIONADO: Ya no asumimos que es válido por defecto.
        is_valid = False

        if self.MASTER_REGEX.match(clean_text):
            is_valid = True
        elif self.GENERIC_MATCH_1.match(clean_text):
            is_valid = True
        elif self.GENERIC_MATCH_2.match(clean_text):
            is_valid = True
        elif hasattr(self, 'GENERIC_MATCH_3') and self.GENERIC_MATCH_3.match(clean_text):
            is_valid = True
        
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
        if self.es_match_oficial(clean_text):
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

    def calculate_iou(self, boxA, boxB):
        """ Calcula la Intersección sobre Unión (IoU) de dos bounding boxes """
        if not boxA or not boxB: return 0.0
        
        xA, yA = max(boxA[0], boxB[0]), max(boxA[1], boxB[1])
        xB, yB = min(boxA[2], boxB[2]), min(boxA[3], boxB[3])
        
        interArea = max(0, xB - xA) * max(0, yB - yA)
        if interArea == 0: return 0.0
        
        boxAArea = (boxA[2] - boxA[0]) * (boxA[3] - boxA[1])
        boxBArea = (boxB[2] - boxB[0]) * (boxB[3] - boxB[1])
        return interArea / float(boxAArea + boxBArea - interArea)

    def update(self, detected_plates):
        """
        Actualiza el tracker con nuevas detecciones de OCR (ahora recibe diccionarios con bbox y texto)
        """
        debug.log(f"Actualizando tracker con {len(detected_plates)} placas")
        
        for plate in self.tracked_plates:
            plate['frames_since_seen'] += 1

        self.stats['total_detections'] += len(detected_plates)

        for p_data in detected_plates:
            text = p_data.get('text', '')
            bbox = p_data.get('bbox', None)
            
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
            max_iou = 0.0

            for plate in self.tracked_plates:
                # 1. Criterio Espacial (IoU): ¿Es la misma caja física?
                iou = self.calculate_iou(bbox, plate.get('last_bbox'))
                if iou > 0.4:
                    # PROTECCIÓN ANTI-MERGE FANTASMA: Si un auto nuevo tapa al anterior, el IoU será alto
                    # pero el texto será radicalmente distinto. Evitamos fusionarlos.
                    if plate.get('most_frequent_text'):
                        dist_check = levenshtein_distance(normalized_text, plate['most_frequent_text'])
                        es_sub = normalized_text in plate['most_frequent_text'] or plate['most_frequent_text'] in normalized_text
                        if dist_check > 4 and not es_sub:
                            continue  # Rechazar la fusión por espacio, es un vehículo diferente

                    best_match = plate
                    max_iou = iou
                    break  # Coincidencia directa por espacio, ignorar distancia de texto
                
                # 2. Criterio de Texto (Fallback si IoU falla)
                # Permitir la fusión si es una subcadena (ej. 'ABC1' y 'ABC1234')
                es_subcadena = (
                    normalized_text in plate['most_frequent_text'] or 
                    plate['most_frequent_text'] in normalized_text or
                    self.es_subcadena_difusa(normalized_text, plate['most_frequent_text'], max_errores=1) or
                    self.es_subcadena_difusa(plate['most_frequent_text'], normalized_text, max_errores=1)
                )
                if abs(len(normalized_text) - len(plate['most_frequent_text'])) > 2 and not es_subcadena:
                    continue  # Ignorar si la longitud es muy diferente

                dist = levenshtein_distance(
                    normalized_text, 
                    plate['most_frequent_text']
                )

                if dist < min_dist:
                    min_dist = dist
                    best_match = plate

            # Tolerancia dinámica basada en la longitud de la lectura actual
            dynamic_threshold = 1 if len(normalized_text) <= 5 else self.similarity_threshold

            # PASO 6: Actualizar tracker existente o crear nuevo
            if best_match and (max_iou > 0.4 or min_dist <= dynamic_threshold):
                best_match['readings'].append(normalized_text)
                best_match['frames_since_seen'] = 0
                best_match['confidences'].append(confidence)
                best_match['last_bbox'] = bbox

                # Usar votación PONDERADA por confianza para obtener la mejor lectura
                best_match['most_frequent_text'] = self.mejor_placa_ponderada(
                    best_match['readings'],
                    best_match['confidences']
                )
                
                # EMA (Promedio Móvil Exponencial): 40% a la nueva lectura, asumiendo que el auto está más cerca
                alpha = 0.4
                best_match['avg_confidence'] = (alpha * confidence) + ((1 - alpha) * best_match['avg_confidence'])
                
                debug.log(f"  → Actualizado tracker (IoU: {max_iou:.2f}, Dist: {min_dist})")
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
                    'first_seen': len(self.tracked_plates),
                    'last_bbox': bbox
                })
                debug.log(f"  → Nuevo tracker creado")

        # Eliminar placas que ya no aparecen
        self.tracked_plates = [
            p for p in self.tracked_plates
            if p['frames_since_seen'] < self.max_frames_to_live
        ]

    def get_confirmed_plates(self, confirmation_threshold=None, min_confidence=0.35, return_details=False):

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
                # Usar votación ponderada para obtener la mejor lectura
                final_text = self.mejor_placa_ponderada(
                    plate['readings'],
                    plate['confidences']
                )
                
                # Verificar formato con validación estricta
                if self.validar_placa(final_text):
                    
                    # TEMPORAL GATING: Retrasar confirmación para evitar capturas borrosas o lejanas.
                    # Exigimos al menos 5 lecturas para placas perfectas (7 caracteres) y 6 para cortas.
                    es_corta = len(final_text) < 7
                    
                    # ANTICIPACIÓN DE LETRA FINAL: Si es formato AAA123, es muy probable que sea AAA123A cortado.
                    # Retrasamos la confirmación exigiendo 9 lecturas para darle tiempo al auto a acercarse.
                    if len(final_text) == 6 and final_text[:3].isalpha() and final_text[3:6].isdigit():
                        lecturas_minimas = confirmation_threshold + self.READINGS_FOR_AMBIGUOUS_PLATE
                    else:
                        lecturas_minimas = confirmation_threshold + self.READINGS_FOR_SHORT_PLATE if es_corta else confirmation_threshold + self.READINGS_FOR_NORMAL_PLATE

                    if len(plate['readings']) < lecturas_minimas:
                        debug.log(f"⏳ Placa '{final_text}' requiere más lecturas ({len(plate['readings'])}/{lecturas_minimas})...")
                        continue

                    # ESTABILIDAD: El texto ganador debe estar entre las últimas 2 lecturas,
                    # a menos que estemos perdiendo de vista la placa (frames_since_seen > 0).
                    # Si el auto se acerca, la lectura cambia a algo más nítido (ej. 0 -> C). 
                    # Esto evita confirmar prematuramente una mala lectura lejana.
                    if plate['frames_since_seen'] == 0 and final_text not in plate['readings'][-2:]:
                        debug.log(f"⏳ Placa '{final_text}' inestable. OCR leyendo: {plate['readings'][-2:]}")
                        continue

                    # Mover la confirmación AQUÍ, asegurando que realmente alcanzó el mínimo de lecturas
                    plate['confirmed'] = True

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