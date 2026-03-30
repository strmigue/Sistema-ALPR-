#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sys
import os
import atexit

# Añadir el directorio actual al path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gui.main_window import iniciar_sistema
from db_manager import DBManager

# Instancia global de DBManager para cerrar al final
db_manager_global = None

def cleanup():
    """Función que se ejecuta al cerrar la aplicación"""
    global db_manager_global
    if db_manager_global:
        print("🛑 Cerrando aplicación...")
        db_manager_global.close()

# Registrar la función de limpieza
atexit.register(cleanup)

if __name__ == "__main__":
    # Crear instancia global de DBManager
    db_manager_global = DBManager()
    iniciar_sistema()