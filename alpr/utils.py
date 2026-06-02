import os
import re

# Ruta a la raíz del proyecto (la carpeta ALPR)
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def get_latest_model_path():
    """
    Busca el modelo 'best_openvino_model' o 'best.pt' más reciente en 'runs/detect'.
    Elige el modelo del experimento modificado más recientemente.
    """
    RUNS_DIR = os.path.join(PROJECT_ROOT, 'runs', 'detect')
    if not os.path.exists(RUNS_DIR):
        print(f"⚠️ Directorio de entrenamiento '{RUNS_DIR}' no encontrado.")
        return None
    
    try:
        experiments = []
        # Listar todos los directorios de experimentos
        for exp_name in os.listdir(RUNS_DIR):
            exp_path = os.path.join(RUNS_DIR, exp_name)
            openvino_path = os.path.join(exp_path, 'weights', 'best_openvino_model')
            pt_path = os.path.join(exp_path, 'weights', 'best.pt')
            
            if os.path.isdir(exp_path):
                # Dar prioridad al modelo de OpenVINO si existe
                if os.path.exists(openvino_path):
                    model_mtime = os.path.getmtime(openvino_path)
                    experiments.append({'path': openvino_path, 'mtime': model_mtime})
                # Respaldo: usar el modelo .pt estándar
                elif os.path.exists(pt_path):
                    model_mtime = os.path.getmtime(pt_path)
                    experiments.append({'path': pt_path, 'mtime': model_mtime})
        
        if not experiments:
            print(f"⚠️ No se encontraron modelos en '{RUNS_DIR}'.")
            return None
        
        # Ordenar por fecha de modificación (el más nuevo primero)
        experiments.sort(key=lambda x: x['mtime'], reverse=True)
        
        latest_model_path = experiments[0]['path']
        print(f"✅ Modelo más reciente encontrado: {latest_model_path}")
        return latest_model_path
        
    except Exception as e:
        print(f"❌ Error buscando el modelo más reciente: {e}")
        return None