import pytest
import sys
import os

# Añadir el path raíz para que encuentre la carpeta alpr
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from alpr.plate_tracker import PlateTracker

@pytest.fixture
def tracker():
    """Instancia limpia de PlateTracker para cada prueba"""
    return PlateTracker()

def test_es_match_oficial(tracker):
    """Prueba la validación de placas mexicanas mediante Regex"""
    assert tracker.es_match_oficial("AAA123A") == True   # particular_new
    assert tracker.es_match_oficial("AAA123") == True    # particular_old
    assert tracker.es_match_oficial("A12BCD") == True    # cdmx
    assert tracker.es_match_oficial("12ABC") == True     # motorcycle_2
    
    # Placas inválidas
    assert tracker.es_match_oficial("HOLA123") == False
    assert tracker.es_match_oficial("1234567") == False
    assert tracker.es_match_oficial("ABCDEF") == False

def test_normalize_plate_text(tracker):
    """Prueba que el OCR limpie y normalice caracteres mal interpretados"""
    # Reglas posicionales: 3 letras iniciales, luego números
    assert tracker.normalize_plate_text("AQA123A") == "A0A123A" # 'Q' en posición media no la cambia, pero veamos la lógica. 
    
    # Test de reemplazo global (caracteres basura)
    assert tracker.normalize_plate_text("  YPP-409-F. ") == "YPP409F"

def test_is_valid_plate(tracker):
    """Verifica que acepte placas y rechace ruido del OCR"""
    assert tracker.is_valid_plate("YPP409F") == True
    assert tracker.is_valid_plate("A") == False # Muy corto
    assert tracker.is_valid_plate("AAAAA") == False # Sin números
    assert tracker.is_valid_plate("11111") == False # Sin letras

def test_calculate_iou(tracker):
    """Prueba la lógica de intersección sobre unión (Bounding Boxes)"""
    box1 = [0, 0, 10, 10]
    box2 = [0, 0, 10, 10]
    assert tracker.calculate_iou(box1, box2) == 1.0  # Mismo cuadro
    
    box3 = [100, 100, 110, 110]
    assert tracker.calculate_iou(box1, box3) == 0.0  # Sin superposición