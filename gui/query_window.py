import tkinter as tk
from tkinter import ttk
from PIL import Image, ImageTk
from database.db_manager import DBManager

class ALPRAppQuery:
    def __init__(self, master):
        self.master = master
        self.master.protocol("WM_DELETE_WINDOW", self.master.destroy)
        self.db_manager = DBManager()
        self.font_main = ("Segoe UI", 11)
        self.create_widgets(master)
        
    def create_widgets(self, master):
        master.configure(bg="#FFFFFF")
        marco = ttk.LabelFrame(master, text="Consulta de Placas Registradas", padding="12")
        marco.pack(padx=16, pady=16, fill="both", expand=False)

        ttk.Label(marco, text="Placa a Buscar:", font=self.font_main).grid(row=0, column=0, padx=8, pady=8, sticky="w")

        self.plate_search_var = tk.StringVar()
        entrada = ttk.Entry(marco, textvariable=self.plate_search_var, width=20, font=("Segoe UI", 12))
        entrada.grid(row=0, column=1, padx=8, pady=8)
        ttk.Button(marco, text="🔍 BUSCAR", command=self.perform_search).grid(row=0, column=2, padx=8, pady=8)

        self.result_text = tk.StringVar(value="Esperando consulta...")
        resultado_label = tk.Label(marco, textvariable=self.result_text, justify=tk.LEFT, bg="#EFEFEF", relief="groove",
                                height=6, font=("Segoe UI", 11), anchor="nw")
        resultado_label.grid(row=1, column=0, columnspan=3, pady=8, sticky="ew")

        self.capture_label = tk.Label(marco, borderwidth=2, relief="groove", width=300, height=200, text="Vista previa del vehículo",
                                    font=("Segoe UI", 10, "italic"))
        self.capture_label.grid(row=0, column=3, rowspan=3, padx=12, pady=8, sticky="nsew")

        tabla_frame = tk.Frame(master, bg="#FFFFFF")
        tabla_frame.pack(padx=16, pady=(0,12), fill="both", expand=True)

        columns = ("Placa", "Fecha", "Hora", "Tipo", "Veces")
        self.tabla = ttk.Treeview(tabla_frame, columns=columns, show="headings", height=8)
        for col in columns:
            self.tabla.heading(col, text=col)
            self.tabla.column(col, anchor="center", width=110)
        self.tabla.pack(side="left", fill="both", expand=True, padx=(0,6))

        vsb = ttk.Scrollbar(tabla_frame, orient="vertical", command=self.tabla.yview)
        self.tabla.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")

        controles = tk.Frame(master, bg="#FFFFFF")
        controles.pack(fill="x", padx=16, pady=(0,12))

        ttk.Button(controles, text="🔄 Refrescar", command=self.refresh_table).pack(side="left", padx=6)
        ttk.Button(controles, text="⬅ Volver", command=master.destroy).pack(side="right", padx=6)

        self.refresh_table()

    def refresh_table(self):
        for row in self.tabla.get_children():
            self.tabla.delete(row)

        records = self.db_manager.fetch_recent_records(limit=300)
        for rec in records:
            placa, fecha, hora, tipo, veces = rec
            self.tabla.insert("", "end", values=(placa, fecha, hora, tipo, veces))

    def perform_search(self):
        plate = self.plate_search_var.get().upper().strip()
        
        if not plate:
            self.result_text.set("❌ Ingresa una placa válida para buscar.")
            self.capture_label.config(image='', text="Vista previa del vehículo")
            return
            
        data = self.db_manager.search_plate_data(plate)
        
        if data:
            info = (
                f"✅ Placa Encontrada: {data['placa']}\n"
                f"Tipo de Vehículo: {data['tipo_vehiculo']}\n"
                f"Veces Registrada: {data['veces_registrada']}\n"
                f"Última Detección: {data['fecha']} a las {data['ultima_hora']}"
            )
            self.result_text.set(info)
            
            image_path = self.db_manager.find_latest_capture(plate)
            if image_path:
                try:
                    img_pil = Image.open(image_path)
                    img_pil = img_pil.resize((300, 200), Image.LANCZOS)
                    img_tk = ImageTk.PhotoImage(img_pil)
                    
                    self.capture_label.imgtk = img_tk
                    self.capture_label.config(image=img_tk, text="")
                except Exception as e:
                    self.result_text.set(info + f"\n[Error al cargar imagen: {e}]")
                    self.capture_label.config(image='', text="Error al cargar imagen")
            else:
                self.capture_label.config(image='', text="No se encontró imagen de captura")
        else:
            self.result_text.set(f"❌ La placa {plate} no se encontró en la base de datos.")
            self.capture_label.config(image='', text="Vista previa del vehículo")

    def close(self):
        try:
            self.db_manager.close()
        except:
            pass
        try:
            self.master.destroy()
        except:
            pass