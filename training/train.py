from ultralytics import YOLO

def train_model(app_instance=None):

    # Mensaje en la interfaz si existe
    if app_instance:
        app_instance.update_status(
            "🚀 ENTRENANDO MODELO... No cierres la consola.",
            "orange"
        )

    try:
        # 1️⃣ Cargar modelo base (ligero)
        model = YOLO("yolov8n.pt")

        # 2️⃣ Iniciar entrenamiento
        results = model.train(

            # dataset
            data="config/placas_mexico.yaml",

            # entrenamiento
            epochs=35,
            imgsz=512,
            batch=4,

            # optimización CPU
            workers=2,
            device="cpu",

            # detener si deja de mejorar
            patience=20,

            # DATA AUGMENTATION (mejora detección real)
            hsv_h=0.015,
            hsv_s=0.7,
            hsv_v=0.4,

            degrees=5,
            translate=0.1,
            scale=0.5,

            shear=0.0,
            perspective=0.0005,

            flipud=0.0,
            fliplr=0.5,

            mosaic=1.0,

            # nombre del experimento
            name="alpr_v3_nano"
        )

        # 3️⃣ Mensaje éxito
        if app_instance:
            app_instance.update_status(
                "✅ ENTRENAMIENTO FINALIZADO. Modelo listo.",
                "green"
            )

        print("\n✅ ENTRENAMIENTO FINALIZADO.")
        print("📂 Ruta del modelo:")
        print("runs/detect/alpr_v3_nano/weights/best.pt")

        return results

    except Exception as e:

        if app_instance:
            app_instance.update_status(
                f"❌ ERROR durante el entrenamiento: {e}",
                "red"
            )

        print("\n❌ ERROR durante el entrenamiento.")
        print(e)