"""
Utilidades de depuración para el sistema ALPR
"""
import cv2
import os
from datetime import datetime

class Debugger:
    def __init__(self, enabled=True, save_images=True):
        self.enabled = enabled
        self.save_images = save_images
        self.debug_dir = "debug_output"
        
        if self.save_images and not os.path.exists(self.debug_dir):
            os.makedirs(self.debug_dir)
    
    def log(self, message, level="INFO"):
        """Imprimir mensaje de depuración con timestamp"""
        if self.enabled:
            timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
            print(f"🔍 [{timestamp}] [{level}] {message}")
    
    def save_image(self, image, name, stage=""):
        """Guardar imagen para inspección visual"""
        if self.save_images and image is not None:
            timestamp = datetime.now().strftime("%H%M%S")
            filename = f"{self.debug_dir}/{stage}_{name}_{timestamp}.jpg"
            cv2.imwrite(filename, image)
            self.log(f"Imagen guardada: {filename}")
    
    def print_separator(self, char="=", length=50):
        """Imprimir separador visual"""
        if self.enabled:
            print(char * length)
    
    def print_dict(self, data, title="Diccionario"):
        """Imprimir diccionario de forma legible"""
        if self.enabled:
            print(f"\n📋 {title}:")
            for key, value in data.items():
                print(f"   {key}: {value}")

# Instancia global para usar en todo el sistema
debug = Debugger(enabled=True, save_images=True)