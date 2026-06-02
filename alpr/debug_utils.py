"""
Utilidades de depuración para el sistema ALPR
"""
import cv2
import os
import logging
from logging.handlers import RotatingFileHandler
from datetime import datetime

class Debugger:
    def __init__(self, enabled=True, save_images=True):
        self.enabled = enabled
        self.save_images = save_images
        self.debug_dir = "debug_output"
        self.log_dir = "logs"
        
        if self.save_images and not os.path.exists(self.debug_dir):
            os.makedirs(self.debug_dir)
            
        if not os.path.exists(self.log_dir):
            os.makedirs(self.log_dir)
            
        # Configurar logging estándar de Python
        self.logger = logging.getLogger("ALPR_System")
        self.logger.setLevel(logging.DEBUG)
        
        # Formato del log
        formatter = logging.Formatter('🔍 [%(asctime)s] [%(levelname)s] %(message)s', datefmt='%H:%M:%S')

        # Consola
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(formatter)
        
        # Archivo rotativo (máx 5MB por archivo, guarda 3 respaldos)
        file_handler = RotatingFileHandler(
            os.path.join(self.log_dir, "alpr_system.log"), 
            maxBytes=5*1024*1024, 
            backupCount=3
        )
        file_handler.setFormatter(formatter)

        # Evitar duplicados si se instancia varias veces
        if not self.logger.handlers:
            self.logger.addHandler(console_handler)
            self.logger.addHandler(file_handler)
    
    def log(self, message, level="INFO"):
        """Imprimir mensaje de depuración con timestamp"""
        if self.enabled:
            if level == "INFO":
                self.logger.info(message)
            elif level == "WARNING":
                self.logger.warning(message)
            elif level == "ERROR":
                self.logger.error(message)
            elif level == "DEBUG":
                self.logger.debug(message)
            else:
                self.logger.info(message)
    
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

# Instancia global para usar en todo el sistema. 
# OPTIMIZACIÓN: Apagado en producción por defecto para evitar Lock() de hilos al escribir en el disco.
# CAMBIO: Activado por defecto ("True") para depurar por qué fallan las detecciones
is_debug_mode = os.environ.get("DEBUG_ALPR", "True").lower() == "true"
debug = Debugger(enabled=is_debug_mode, save_images=False)