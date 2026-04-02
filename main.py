#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sys
import os
import atexit
import threading # <-- Importamos threading para la multitarea

# Añadir el directorio actual al path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gui.main_window import iniciar_sistema
from database.db_manager import DBManager

# Importamos tu servidor web desde mobile_app.py
from server.app import app as flask_app 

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

def arrancar_servidor_movil():
    """Función que ejecuta Flask en segundo plano"""
    # IMPORTANTE: debug=False y use_reloader=False son obligatorios 
    # cuando corres Flask dentro de un hilo, sino causará un error.
    flask_app.run(host='0.0.0.0', port=5000, debug=False, use_reloader=False)

if __name__ == "__main__":
    # Crear instancia global de DBManager
    db_manager_global = DBManager()
    
    # 1. Arrancar el servidor para los checadores en un hilo en segundo plano
    print("🌐 Iniciando servidor para celulares en el puerto 5000...")
    hilo_web = threading.Thread(target=arrancar_servidor_movil)
    hilo_web.daemon = True # Esto hace que si cierras la ventana de escritorio, el servidor web muera con ella (no se quede como zombie)
    hilo_web.start()

    # 2. Arrancar la interfaz gráfica principal en tu computadora
    print("💻 Iniciando sistema de escritorio...")
    iniciar_sistema()