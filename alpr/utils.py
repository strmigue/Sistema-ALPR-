import os
import re

# Ruta a la raíz del proyecto (la carpeta ALPR)
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def get_latest_model_path():
    """
    Busca el modelo 'best.pt' más reciente en el directorio 'runs/detect'.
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
            model_path = os.path.join(exp_path, 'weights', 'best.pt')
            
            # Verificar si es un directorio y contiene el modelo
            if os.path.isdir(exp_path) and os.path.exists(model_path):
                # Usar el tiempo de modificación del archivo del modelo para más precisión
                model_mtime = os.path.getmtime(model_path)
                experiments.append({'path': model_path, 'mtime': model_mtime})
        
        if not experiments:
            print(f"⚠️ No se encontraron modelos 'best.pt' en '{RUNS_DIR}'.")
            return None
        
        # Ordenar por fecha de modificación (el más nuevo primero)
        experiments.sort(key=lambda x: x['mtime'], reverse=True)
        
        latest_model_path = experiments[0]['path']
        print(f"✅ Modelo más reciente encontrado: {latest_model_path}")
        return latest_model_path
        
    except Exception as e:
        print(f"❌ Error buscando el modelo más reciente: {e}")
        return None