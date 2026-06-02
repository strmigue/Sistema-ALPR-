#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sys
import os
import atexit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from server.app import app as flask_app, db_manager, socketio

def cleanup():
    if db_manager:
        print("🛑 Cerrando aplicación...")
        db_manager.close()

atexit.register(cleanup)

if __name__ == "__main__":

    print("🌐 Iniciando servidor Web ALPR en http://localhost:5000 ...")
    socketio.run(flask_app, host='0.0.0.0', port=5000, debug=True, use_reloader=False)