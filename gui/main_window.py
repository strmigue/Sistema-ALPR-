import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import threading
import queue
import sys
import os
import time
from PIL import Image, ImageTk, ImageDraw, ImageFont
import cv2
from datetime import datetime
from bson.objectid import ObjectId # Importante para guardar el ID como en tu BD
from pymongo import ReturnDocument
from gui.user_manager import UserManagerWindow

# Añadir el directorio raíz al path de Python
current_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if current_dir not in sys.path:
    sys.path.insert(0, current_dir)

# Importar módulos
from training import train
from training.train import train_model
try:
    from alpr import alpr_system as alprSystem
except ImportError:
    from alpr import alprSystem
from alpr import plate_tracker
from alpr import utils
from server.report_generator import generar_pdf_accesos


class LoginWindow:
    def __init__(self, on_login_success):
        self.on_login_success = on_login_success
        self.window = tk.Toplevel()
        self.window.title("ALPR - Iniciar Sesión")
        self.window.geometry("450x600")
        self.window.configure(bg="#f0f2f5")
        self.window.resizable(False, False)
        self.centrar_ventana(self.window, 450, 600)
        
        # Importar aquí para evitar circular imports
        from database.db_manager import DBManager
        self.db = DBManager()
        
        self.crear_interfaz()
        self.window.mainloop()
    
    def centrar_ventana(self, ventana, ancho, alto):
        ventana.update_idletasks()
        screen_width = ventana.winfo_screenwidth()
        screen_height = ventana.winfo_screenheight()
        x = (screen_width // 2) - (ancho // 2)
        y = (screen_height // 2) - (alto // 2)
        ventana.geometry(f"{ancho}x{alto}+{x}+{y}")
    
    def crear_interfaz(self):
        # Frame principal con sombra
        main_frame = tk.Frame(self.window, bg="#ffffff", bd=0, highlightthickness=1, highlightcolor="#dddddd", highlightbackground="#dddddd")
        main_frame.place(relx=0.5, rely=0.5, anchor="center", width=380, height=520)
        
        # Logo o título con gradiente visual
        titulo_frame = tk.Frame(main_frame, bg="#004990", height=100)
        titulo_frame.pack(fill="x", pady=(0, 30))
        titulo_frame.pack_propagate(False)
        
        tk.Label(titulo_frame, text="🚗", font=("Segoe UI", 40), bg="#004990", fg="white").pack(pady=(10, 0))
        tk.Label(titulo_frame, text="ALPR SYSTEM", font=("Segoe UI", 18, "bold"), bg="#004990", fg="white").pack()
        tk.Label(titulo_frame, text="Reconocimiento Automático de Placas", font=("Segoe UI", 9), bg="#004990", fg="#e0e0e0").pack(pady=(0, 10))
        
        tk.Label(main_frame, text="Iniciar Sesión", font=("Segoe UI", 16, "bold"), bg="#ffffff", fg="#333333").pack(pady=(10, 20))
        
        form_frame = tk.Frame(main_frame, bg="#ffffff")
        form_frame.pack(padx=30, fill="both", expand=True)
        
        tk.Label(form_frame, text="Usuario:", font=("Segoe UI", 11), bg="#ffffff", fg="#004990").pack(anchor="w", pady=(5, 5))
        user_frame = tk.Frame(form_frame, bg="#f0f2f5", bd=1, relief="solid", highlightcolor="#004990")
        user_frame.pack(fill="x", pady=(0, 15))
        tk.Label(user_frame, text="👤", bg="#f0f2f5", font=("Segoe UI", 12)).pack(side="left", padx=8)
        self.usuario_entry = tk.Entry(user_frame, font=("Segoe UI", 11), bd=0, bg="#f0f2f5", highlightthickness=0)
        self.usuario_entry.pack(side="left", fill="x", expand=True, padx=(0, 8), pady=8)
        self.usuario_entry.insert(0, "admin")
        
        tk.Label(form_frame, text="Contraseña:", font=("Segoe UI", 11), bg="#ffffff", fg="#004990").pack(anchor="w", pady=(5, 5))
        pass_frame = tk.Frame(form_frame, bg="#f0f2f5", bd=1, relief="solid")
        pass_frame.pack(fill="x", pady=(0, 20))
        tk.Label(pass_frame, text="🔒", bg="#f0f2f5", font=("Segoe UI", 12)).pack(side="left", padx=8)
        self.password_entry = tk.Entry(pass_frame, font=("Segoe UI", 11), bd=0, bg="#f0f2f5", highlightthickness=0, show="•")
        self.password_entry.pack(side="left", fill="x", expand=True, padx=(0, 8), pady=8)
        self.password_entry.insert(0, "admin123")
        
        self.error_label = tk.Label(form_frame, text="", font=("Segoe UI", 10), bg="#ffffff", fg="#dc3545")
        self.error_label.pack(pady=5)
        
        def on_enter(e): btn_login.config(bg="#008030", cursor="hand2")
        def on_leave(e): btn_login.config(bg="#009F40")
        
        btn_login = tk.Button(form_frame, text="INGRESAR AL SISTEMA", bg="#009F40", fg="white", font=("Segoe UI", 12, "bold"), bd=0, padx=20, pady=12, cursor="hand2", command=self.validar_login)
        btn_login.pack(pady=20, fill="x")
        btn_login.bind("<Enter>", on_enter)
        btn_login.bind("<Leave>", on_leave)
        
        tk.Label(main_frame, text="© 2025 ALPR System - Todos los derechos reservados", font=("Segoe UI", 8), bg="#ffffff", fg="#999999").pack(side="bottom", pady=15)
    
    def validar_login(self):
        usuario = self.usuario_entry.get().strip()
        password = self.password_entry.get().strip()
        
        if not usuario or not password:
            self.error_label.config(text="❌ Complete todos los campos")
            return
        
        user = self.db.authenticate_user(usuario, password)
        
        if user:
            self.window.destroy()
            self.on_login_success(user)
        else:
            self.error_label.config(text="❌ Usuario o contraseña incorrectos")


class SistemaALPR:
    def __init__(self, master, user):
        self.master = master
        self.user = user
        self.role = user["role"]
        self.user_name = user.get("nombre", user["username"])
        self.user_id = user["_id"]
        
        master.title(f"Sistema ALPR - {self.user_name}")
        master.geometry("1200x700")
        self.centrar_ventana(master, 1200, 700)
        master.configure(bg="#f0f2f5")
        master.attributes('-zoomed', True)        
        self.running_camera = False
        self.camera_window = None
        self.detected_plates = {}
        self.cooldown_time = 10

        from database.db_manager import DBManager
        self.db = DBManager()

        self.configurar_estilos()
        self.crear_pantalla_bienvenida()
    
    def configurar_estilos(self):
        self.estilo = ttk.Style()
        try: self.estilo.theme_use("clam")
        except Exception: pass

        self.azul = "#004990"
        self.verde = "#009F40"
        self.blanco = "#FFFFFF"
        self.gris_claro = "#f8f9fa"
        self.gris_borde = "#dee2e6"
        self.texto_oscuro = "#212529"
        self.texto_gris = "#6c757d"
        
        self.estilo.configure("Accent.TButton", background=self.verde, foreground=self.blanco, font=("Segoe UI", 11, "bold"), padding=(20, 10), borderwidth=0, focuscolor="none")
        self.estilo.map("Accent.TButton", background=[("active", "#008030"), ("pressed", "#006020")], foreground=[("active", self.blanco)])
        self.estilo.configure("Secondary.TButton", background=self.blanco, foreground=self.azul, font=("Segoe UI", 11), padding=(20, 10), borderwidth=1, relief="solid")
        self.estilo.map("Secondary.TButton", background=[("active", "#e9ecef")], relief=[("active", "solid")])
        self.estilo.configure("Title.TLabel", font=("Segoe UI", 24, "bold"), foreground=self.azul, background=self.gris_claro)
        self.estilo.configure("Subtitle.TLabel", font=("Segoe UI", 14), foreground=self.texto_gris, background=self.gris_claro)
    
    def update_status(self, message, color="black"):
        try:
            if hasattr(self, 'status_detection') and self.camera_window and self.camera_window.winfo_exists():
                if color == "red": self.status_detection.set(f"❌ {message}")
                elif color == "green": self.status_detection.set(f"✅ {message}")
                elif color == "blue": self.status_detection.set(f"ℹ️ {message}")
                else: self.status_detection.set(f"{message}")
        except: pass

    def update_frame(self, cv2_frame):
        try:
            if not self.camera_window or not self.camera_window.winfo_exists(): return
            if not hasattr(self, 'video_label') or not self.video_label.winfo_exists(): return
            rgb_frame = cv2.cvtColor(cv2_frame, cv2.COLOR_BGR2RGB)
            img_pil = Image.fromarray(rgb_frame)
            img_pil.thumbnail((800, 600), Image.LANCZOS)
            img_tk = ImageTk.PhotoImage(img_pil)
            self.video_label.imgtk = img_tk
            self.video_label.config(image=img_tk, text="")
        except Exception as e:
            if "invalid command name" not in str(e): print(f"Error actualizando frame: {e}")

    def centrar_ventana(self, ventana, ancho, alto):
        ventana.update_idletasks()
        screen_width = ventana.winfo_screenwidth()
        screen_height = ventana.winfo_screenheight()
        x = (screen_width // 2) - (ancho // 2)
        y = (screen_height // 2) - (alto // 2)
        ventana.geometry(f"{ancho}x{alto}+{x}+{y}")

    def crear_pantalla_bienvenida(self):
        for widget in self.master.winfo_children(): widget.destroy()

        main_container = tk.Frame(self.master, bg=self.gris_claro)
        main_container.pack(fill="both", expand=True)

        header = tk.Frame(main_container, bg=self.azul, height=80)
        header.pack(fill="x")
        header.pack_propagate(False)

        header_left = tk.Frame(header, bg=self.azul)
        header_left.pack(side="left", padx=20, pady=10)

        try:
            logo_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logo1.png")
            if os.path.exists(logo_path):
                logo_img = Image.open(logo_path).convert("RGBA")
                logo_img = logo_img.resize((50, 50), Image.LANCZOS)
                self.logo_tk = ImageTk.PhotoImage(logo_img)
                logo_label = tk.Label(header_left, image=self.logo_tk, bg=self.azul)
                logo_label.pack(side="left", padx=(0, 15))
        except Exception:
            tk.Label(header_left, text="🚗", bg=self.azul, fg=self.blanco, font=("Segoe UI", 30)).pack(side="left", padx=(0, 15))

        tk.Label(header_left, text="ALPR SYSTEM", bg=self.azul, fg=self.blanco, font=("Segoe UI", 20, "bold")).pack(side="left")

        header_right = tk.Frame(header, bg=self.azul)
        header_right.pack(side="right", padx=20)

        role_frame = tk.Frame(header_right, bg="#FFD700" if self.role == "admin" else "#6c757d", bd=0, relief="flat")
        role_frame.pack(side="top", anchor="e", pady=(5, 2))
        
        role_text = "ADMINISTRADOR" if self.role == "admin" else "CHECADOR"
        tk.Label(role_frame, text=f"⚡ {role_text}", bg="#FFD700" if self.role == "admin" else "#6c757d", fg="#212529" if self.role == "admin" else self.blanco, font=("Segoe UI", 10, "bold"), padx=12, pady=4).pack()
        tk.Label(header_right, text=f"👤 {self.user_name}", bg=self.azul, fg=self.blanco, font=("Segoe UI", 12)).pack(side="top", anchor="e")
        self.fecha_label = tk.Label(header_right, text=datetime.now().strftime("%d/%m/%Y %H:%M"), bg=self.azul, fg="#e0e0e0", font=("Segoe UI", 10))
        self.fecha_label.pack(side="top", anchor="e", pady=(2, 0))
        self.actualizar_reloj()

        content = tk.Frame(main_container, bg=self.gris_claro)
        content.pack(fill="both", expand=True, padx=30, pady=30)

        welcome_text = f"Bienvenido, {self.user_name}"
        if self.role == "admin": welcome_text += " (Administrador)"
        
        tk.Label(content, text=welcome_text, bg=self.gris_claro, fg=self.azul, font=("Segoe UI", 28, "bold")).pack(anchor="w", pady=(0, 5))
        tk.Label(content, text="Sistema de Reconocimiento Automático de Placas", bg=self.gris_claro, fg=self.texto_gris, font=("Segoe UI", 14)).pack(anchor="w", pady=(0, 30))

        cards_frame = tk.Frame(content, bg=self.gris_claro)
        cards_frame.pack(fill="both", expand=True)

        row1 = tk.Frame(cards_frame, bg=self.gris_claro)
        row1.pack(fill="x", pady=10)

        self.crear_card(row1, "📸", "Detección en Vivo", "Captura y reconoce placas en tiempo real", "#004990", lambda: self.master.after(0, self.abrir_detectar_hilo))
        self.crear_card(row1, "🔍", "Consultar Registros", "Busca placas y consulta historial de detecciones", "#009F40", self.abrir_buscar)
        self.crear_card(row1, "📝", "Registrar Vehículo", "Dar de alta placas y datos del padrón", "#17a2b8", self.abrir_registro_vehiculo)
        self.crear_card(row1, "📅", "Reporte Diario", "Generar PDF con accesos del día", "#e83e8c", self.abrir_reporte_diario)

        row2 = tk.Frame(cards_frame, bg=self.gris_claro)
        row2.pack(fill="x", pady=10)

        if self.role == "admin":
            self.crear_card(row2, "📊", "Reportes Globales", "Estadísticas y reportes del sistema", "#dc3545", self.abrir_reportes, row2)
            self.crear_card(row2, "👥", "Gestionar Usuarios", "Administra usuarios del sistema", "#6f42c1", self.abrir_gestion_usuarios, row2)
            self.crear_card(row2, "🤖", "Entrenar Modelo", "Mejora la precisión del reconocimiento", "#fd7e14", lambda: threading.Thread(target=train_model, args=(self,)).start(), row2)

        row3 = tk.Frame(cards_frame, bg=self.gris_claro)
        row3.pack(fill="x", pady=10)

        self.crear_card(row3, "🚪", "Cerrar Sesión", "Finalizar sesión actual", "#6c757d", self.cerrar_sesion, row3)

        footer = tk.Frame(main_container, bg=self.blanco, height=40)
        footer.pack(fill="x", side="bottom")
        footer.pack_propagate(False)

        tk.Label(footer, text="© 2025 ALPR System - Desarrollado con tecnología de reconocimiento automático", bg=self.blanco, fg=self.texto_gris, font=("Segoe UI", 9)).pack(expand=True)

    def crear_card(self, parent, icono, titulo, descripcion, color, comando, row_frame=None):
        card = tk.Frame(parent if not row_frame else row_frame, bg=self.blanco, bd=1, relief="solid", highlightbackground=self.gris_borde, highlightthickness=1, cursor="hand2")
        card.pack(side="left", padx=10, pady=10, fill="both", expand=True)
        
        def on_enter(e): card.config(bg="#f8f9fa"); icon_label.config(bg="#f8f9fa"); title_label.config(bg="#f8f9fa"); desc_label.config(bg="#f8f9fa")
        def on_leave(e): card.config(bg=self.blanco); icon_label.config(bg=self.blanco); title_label.config(bg=self.blanco); desc_label.config(bg=self.blanco)
        
        card.bind("<Enter>", on_enter); card.bind("<Leave>", on_leave); card.bind("<Button-1>", lambda e: comando())
        icon_label = tk.Label(card, text=icono, font=("Segoe UI", 48), bg=self.blanco, fg=color)
        icon_label.pack(pady=(20, 10)); icon_label.bind("<Button-1>", lambda e: comando())
        title_label = tk.Label(card, text=titulo, font=("Segoe UI", 16, "bold"), bg=self.blanco, fg=color)
        title_label.pack(); title_label.bind("<Button-1>", lambda e: comando())
        desc_label = tk.Label(card, text=descripcion, font=("Segoe UI", 10), bg=self.blanco, fg=self.texto_gris, wraplength=200)
        desc_label.pack(pady=(5, 20)); desc_label.bind("<Button-1>", lambda e: comando())

    def actualizar_reloj(self):
        try:
            if hasattr(self, 'fecha_label') and self.fecha_label.winfo_exists():
                self.fecha_label.config(text=datetime.now().strftime("%d/%m/%Y %H:%M:%S"))
                self._reloj_id = self.master.after(1000, self.actualizar_reloj)
        except Exception: pass

    def cerrar_sesion(self):
        if messagebox.askyesno("Cerrar Sesión", "¿Está seguro que desea cerrar sesión?", icon='question'):
            self.db.end_shift(self.user_id)
            
            # Cancelar reloj pendiente antes de destruir la ventana para evitar bgerror
            try:
                if hasattr(self, '_reloj_id'):
                    self.master.after_cancel(self._reloj_id)
            except Exception: pass
            
            self.master.destroy()
            iniciar_sistema()

    def abrir_gestion_usuarios(self):
        if self.role == "admin":
            UserManagerWindow(self.master, self.db)
            
    # FUNCIÓN PARA REGISTRAR VEHÍCULOS (CON ROL, ID_MIEMBRO Y FECHA)
    def abrir_registro_vehiculo(self):
        ventana = tk.Toplevel(self.master)
        ventana.title("Registrar Vehículo Autorizado")
        ventana.geometry("450x700")
        ventana.configure(bg=self.blanco)
        self.centrar_ventana(ventana, 450, 700)
        
        tk.Label(ventana, text="📝 REGISTRO VEHICULAR", bg=self.azul, fg=self.blanco, font=("Segoe UI", 14, "bold"), pady=15).pack(fill="x")
        
        form_frame = tk.Frame(ventana, bg=self.blanco, padx=30, pady=10)
        form_frame.pack(fill="both", expand=True)
        
        # Nombre Completo (OBLIGATORIO)
        tk.Label(form_frame, text="* Nombre Completo:", bg=self.blanco, font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(5,5))
        nombre_var = tk.StringVar()
        tk.Entry(form_frame, textvariable=nombre_var, font=("Segoe UI", 12), bd=2, relief="solid").pack(fill="x")

        # Placa o Serie (OBLIGATORIO)
        tk.Label(form_frame, text="* Placa o Serie:", bg=self.blanco, font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(5,5))
        placa_var = tk.StringVar()
        tk.Entry(form_frame, textvariable=placa_var, font=("Segoe UI", 12), bd=2, relief="solid").pack(fill="x")
        
        # ID Miembro
        tk.Label(form_frame, text="ID Miembro (Opcional):", bg=self.blanco, font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(10,5))
        id_miembro_var = tk.StringVar()
        tk.Entry(form_frame, textvariable=id_miembro_var, font=("Segoe UI", 12), bd=2, relief="solid").pack(fill="x")

        # Rol del Miembro
        tk.Label(form_frame, text="Rol del Miembro:", bg=self.blanco, font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(10,5))
        rol_var = tk.StringVar(value="Alumno")
        rol_combo = ttk.Combobox(form_frame, textvariable=rol_var, values=["Maestro", "Administrativo", "Alumno", "Personal de limpieza", "Otro"], font=("Segoe UI", 12), state="readonly")
        rol_combo.pack(fill="x")
        
        # Campo extra escondido si eligen "Otro"
        rol_otro_var = tk.StringVar()
        rol_otro_entry = tk.Entry(form_frame, textvariable=rol_otro_var, font=("Segoe UI", 12), bd=2, relief="solid")
        
        def on_rol_change(event):
            if rol_var.get() == "Otro":
                rol_otro_entry.pack(fill="x", pady=(5,0))
                rol_otro_entry.insert(0, "Especifica el rol...")
            else:
                rol_otro_entry.pack_forget()
        rol_combo.bind("<<ComboboxSelected>>", on_rol_change)

        # Teléfono
        tk.Label(form_frame, text="Teléfono (Opcional):", bg=self.blanco, font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(10,5))
        telefono_var = tk.StringVar()
        tk.Entry(form_frame, textvariable=telefono_var, font=("Segoe UI", 12), bd=2, relief="solid").pack(fill="x")
        
        # Tipo de Vehículo
        tk.Label(form_frame, text="Tipo de Vehículo:", bg=self.blanco, font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(10,5))
        tipo_var = tk.StringVar(value="Carro")
        tipo_combo = ttk.Combobox(form_frame, textvariable=tipo_var, values=["Carro", "Motocicleta", "Vehículo Escolar"], font=("Segoe UI", 12), state="readonly")
        tipo_combo.pack(fill="x")
        
        def guardar_vehiculo():
            nombre = nombre_var.get().strip()
            placa = placa_var.get().upper().strip()
            id_miembro = id_miembro_var.get().strip()
            telefono = telefono_var.get().strip()
            tipo = tipo_var.get()
            
            rol = rol_var.get()
            if rol == "Otro":
                rol = rol_otro_var.get().strip()
            
            if not placa or not nombre:
                messagebox.showwarning("Dato Requerido", "Por favor ingresa el Nombre y la Placa.")
                return
                
            try:
                query_persona = {"matricula": id_miembro} if id_miembro else {"nombre_completo": nombre}
                update_persona = {
                    "$set": {"nombre_completo": nombre, "rol": rol.upper(), "telefono": telefono, "esta_activo": True},
                    "$setOnInsert": {"fecha_registro": datetime.utcnow()}
                }
                if id_miembro:
                    update_persona["$set"]["matricula"] = id_miembro
                    
                persona_doc = self.db.db.personas.find_one_and_update(
                    query_persona, update_persona, upsert=True, return_document=ReturnDocument.AFTER
                )
                
                self.db.db.vehiculos.update_one(
                    {"placa": placa},
                    {
                        "$set": {"tipo_vehiculo": tipo, "esta_activo": True, "id_persona": persona_doc["_id"]},
                        "$setOnInsert": {"fecha_alta": datetime.utcnow()}
                    },
                    upsert=True
                )
                messagebox.showinfo("Éxito", f"El vehículo '{placa}' de '{nombre}' ha sido registrado.")
                ventana.destroy()
            except Exception as e:
                messagebox.showerror("Error de Base de Datos", str(e))

        tk.Button(form_frame, text="GUARDAR REGISTRO", bg=self.verde, fg=self.blanco, font=("Segoe UI", 11, "bold"), bd=0, pady=10, cursor="hand2", command=guardar_vehiculo).pack(fill="x", pady=(20,0))

    def abrir_reportes(self):
        ventana = tk.Toplevel(self.master)
        ventana.title("Reportes Globales")
        ventana.geometry("900x600")
        ventana.configure(bg=self.blanco)
        
        tk.Label(ventana, text="📊 REPORTES GLOBALES", bg=self.azul, fg=self.blanco, font=("Segoe UI", 16, "bold"), pady=15).pack(fill="x")
        
        stats_frame = tk.Frame(ventana, bg=self.blanco, padx=20, pady=20)
        stats_frame.pack(fill="both", expand=True)
        
        try:
            total_placas = self.db.plate_logs.count_documents({})
            total_usuarios = self.db.users.count_documents({})
            total_hoy = len(self.db.get_today_detections())
            
            stats_grid = tk.Frame(stats_frame, bg=self.blanco)
            stats_grid.pack(fill="x", pady=20)
            
            def crear_stat_card(parent, titulo, valor, color, fila, columna):
                card = tk.Frame(parent, bg=self.blanco, bd=1, relief="solid", highlightbackground=self.gris_borde)
                card.grid(row=fila, column=columna, padx=10, pady=10, sticky="nsew")
                tk.Label(card, text=titulo, font=("Segoe UI", 12), bg=self.blanco, fg=self.texto_gris).pack(pady=(20, 5))
                tk.Label(card, text=valor, font=("Segoe UI", 28, "bold"), bg=self.blanco, fg=color).pack(pady=(0, 20))
            
            for i in range(3): stats_grid.columnconfigure(i, weight=1)
            
            crear_stat_card(stats_grid, "Total Placas Detectadas", str(total_placas), self.azul, 0, 0)
            crear_stat_card(stats_grid, "Usuarios Activos", str(total_usuarios), self.verde, 0, 1)
            crear_stat_card(stats_grid, "Detecciones Hoy", str(total_hoy), "#dc3545", 0, 2)
            
            tk.Label(stats_frame, text="Últimas Detecciones", font=("Segoe UI", 14, "bold"), bg=self.blanco, fg=self.azul).pack(anchor="w", pady=(20, 10))
            
            columns = ("Placa", "Tipo", "Checador", "Fecha", "Hora")
            tree = ttk.Treeview(stats_frame, columns=columns, show="headings", height=8)
            tree.heading("Placa", text="PLACA"); tree.heading("Tipo", text="TIPO"); tree.heading("Checador", text="CHECADOR"); tree.heading("Fecha", text="FECHA"); tree.heading("Hora", text="HORA")
            tree.column("Placa", width=120, anchor="center"); tree.column("Tipo", width=100, anchor="center"); tree.column("Checador", width=120, anchor="center"); tree.column("Fecha", width=100, anchor="center"); tree.column("Hora", width=80, anchor="center")
            
            scrollbar = ttk.Scrollbar(stats_frame, orient="vertical", command=tree.yview)
            tree.configure(yscrollcommand=scrollbar.set)
            tree.pack(side="left", fill="both", expand=True)
            scrollbar.pack(side="right", fill="y")
            
            ultimos_logs = list(self.db.plate_logs.find().sort("timestamp", -1).limit(20))
            for log in ultimos_logs:
                tree.insert("", "end", values=(log.get("plate", ""), log.get("vehicle_type", ""), log.get("checker_username", ""), log.get("date", ""), log.get("time", "")))
        except Exception as e:
            tk.Label(stats_frame, text=f"Error cargando estadísticas: {e}", bg=self.blanco, fg="red").pack()
        
        ttk.Button(ventana, text="Cerrar", command=ventana.destroy).pack(pady=20)

    def abrir_reporte_diario(self):
        ventana = tk.Toplevel(self.master)
        ventana.title("Reporte Diario de Accesos")
        ventana.geometry("1000x600")
        ventana.configure(bg=self.blanco)
        self.centrar_ventana(ventana, 1000, 600)

        top_frame = tk.Frame(ventana, bg=self.blanco)
        top_frame.pack(fill="x", padx=20, pady=15)

        lbl_titulo = tk.Label(top_frame, text=f"📅 Accesos de Hoy ({datetime.now().strftime('%d/%m/%Y')})", bg=self.blanco, fg=self.azul, font=("Segoe UI", 16, "bold"))
        lbl_titulo.pack(side="left")

        def descargar_pdf():
            try:
                hoy = datetime.now()
                registros = self.db.get_daily_access_report(hoy)
                
                if not registros:
                    messagebox.showwarning("Sin datos", "No hay registros para generar el PDF hoy.")
                    return

                ruta_guardado = filedialog.asksaveasfilename(defaultextension=".pdf", initialfile=f"Reporte_Accesos_{hoy.strftime('%Y%m%d')}.pdf", title="Guardar PDF como...", filetypes=[("Archivos PDF", "*.pdf")])
                if ruta_guardado:
                    with open(ruta_guardado, "wb") as f:
                        f.write(generar_pdf_accesos(registros, hoy))
                    messagebox.showinfo("Éxito", f"✅ PDF descargado correctamente en:\n{ruta_guardado}")
            except Exception as e:
                messagebox.showerror("Error", f"No se pudo generar el PDF: {e}")

        btn_pdf = tk.Button(top_frame, text="📄 Descargar PDF", bg="#dc3545", fg=self.blanco, font=("Segoe UI", 11, "bold"), bd=0, cursor="hand2", padx=15, pady=8, command=descargar_pdf)
        btn_pdf.pack(side="right")

        main_frame = tk.Frame(ventana, bg=self.blanco, padx=20, pady=10)
        main_frame.pack(fill="both", expand=True)

        columnas = ("Hora", "Placa", "Tipo", "Nombre", "Estado")
        tabla = ttk.Treeview(main_frame, columns=columnas, show="headings", height=20)
        
        for col in columnas:
            tabla.heading(col, text=col.upper())
        
        tabla.column("Hora", width=100, anchor="center")
        tabla.column("Placa", width=120, anchor="center")
        tabla.column("Tipo", width=150, anchor="center")
        tabla.column("Nombre", width=300, anchor="w")
        tabla.column("Estado", width=150, anchor="center")
        
        scrollbar = ttk.Scrollbar(main_frame, orient="vertical", command=tabla.yview)
        tabla.configure(yscrollcommand=scrollbar.set)
        
        tabla.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        registros_hoy = self.db.get_daily_access_report(datetime.now())
        
        for r in registros_hoy:
            hora = r.get("hora_entrada").strftime("%H:%M:%S") if r.get("hora_entrada") else "N/A"
            placa = r.get("placa_detectada", "N/A")
            tipo = r.get("tipo", "N/A")
            
            info = r.get("info_adicional", {})
            nombre = info.get("nombre", "No registrado")
            if not nombre: nombre = "No registrado"
            
            estado = "✅ Autorizado" if r.get("fue_autorizado") else f"❌ Denegado ({r.get('motivo_denegacion', '')})"
            
            tabla.insert("", "end", values=(hora, placa, tipo, nombre, estado))

    def abrir_detectar_hilo(self):
        if self.running_camera:
            messagebox.showwarning("Atención", "Ya hay una sesión de detección activa")
            return

        self.camera_window = tk.Toplevel(self.master)
        self.camera_window.title("Detección de Placas en Vivo")
        self.camera_window.geometry("1200x800")
        self.camera_window.configure(bg=self.gris_claro)
        self.centrar_ventana(self.camera_window, 1200, 800)
        self.camera_window.protocol("WM_DELETE_WINDOW", lambda: self.stop_camera())

        main_frame = tk.Frame(self.camera_window, bg=self.gris_claro)
        main_frame.pack(fill="both", expand=True, padx=20, pady=20)

        tk.Label(main_frame, text="📸 DETECCIÓN EN VIVO", bg=self.azul, fg=self.blanco, font=("Segoe UI", 14, "bold"), pady=10).pack(fill="x", pady=(0, 20))

        content_frame = tk.Frame(main_frame, bg=self.gris_claro)
        content_frame.pack(fill="both", expand=True)

        video_panel = tk.Frame(content_frame, bg=self.blanco, bd=1, relief="solid")
        video_panel.pack(side="left", padx=(0, 10), fill="both", expand=True)

        camera_frame = ttk.LabelFrame(video_panel, text="Video en Tiempo Real", padding=10)
        camera_frame.pack(fill="both", expand=True, padx=10, pady=10)

        self.video_label = tk.Label(camera_frame, width=640, height=480, bg="#e9ecef", text="Inicializando cámara...", font=("Segoe UI", 11))
        self.video_label.pack()

        self.status_detection = tk.StringVar(value="🟢 Sistema listo para detectar")
        tk.Label(video_panel, textvariable=self.status_detection, bg=self.blanco, fg=self.azul, font=("Segoe UI", 11, "bold"), pady=10).pack(fill="x")

        right_panel = tk.Frame(content_frame, bg=self.blanco, bd=1, relief="solid", width=500)
        right_panel.pack(side="right", fill="both", expand=False)
        right_panel.pack_propagate(False)

        tk.Label(right_panel, text="📋 PLACAS DETECTADAS", bg=self.azul, fg=self.blanco, font=("Segoe UI", 12, "bold"), pady=8).pack(fill="x")

        counter_frame = tk.Frame(right_panel, bg=self.blanco)
        counter_frame.pack(fill="x", padx=10, pady=10)

        tk.Label(counter_frame, text="Total hoy:", bg=self.blanco, fg=self.texto_gris, font=("Segoe UI", 10)).pack(side="left")
        self.counter_var = tk.StringVar(value="0")
        tk.Label(counter_frame, textvariable=self.counter_var, bg=self.verde, fg=self.blanco, font=("Segoe UI", 14, "bold"), padx=10, pady=2).pack(side="right")

        list_frame = tk.Frame(right_panel, bg=self.blanco)
        list_frame.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        columns = ("Placa", "Hora", "Estado", "Propietario")
        self.plates_tree = ttk.Treeview(list_frame, columns=columns, show="headings", height=15)
        self.plates_tree.heading("Placa", text="PLACA"); self.plates_tree.heading("Hora", text="HORA")
        self.plates_tree.heading("Estado", text="ESTADO"); self.plates_tree.heading("Propietario", text="PROPIETARIO")
        self.plates_tree.column("Placa", width=100, anchor="center"); self.plates_tree.column("Hora", width=70, anchor="center")
        self.plates_tree.column("Estado", width=120, anchor="center"); self.plates_tree.column("Propietario", width=170, anchor="center")
        
        self.plates_tree.tag_configure('autorizado', background='#c8e6c9', foreground='black')
        self.plates_tree.tag_configure('denegado', background='#ffcdd2', foreground='black')
        
        scrollbar = ttk.Scrollbar(list_frame, orient="vertical", command=self.plates_tree.yview)
        self.plates_tree.configure(yscrollcommand=scrollbar.set)
        self.plates_tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        self.cargar_placas_turno()

        # Colas para procesamiento asíncrono
        self.frame_queue = queue.Queue(maxsize=1)
        self.result_queue = queue.Queue(maxsize=1)
        self.current_results = {'vehicles': [], 'confirmed_plates': []}

        controls_frame = tk.Frame(main_frame, bg=self.gris_claro)
        controls_frame.pack(fill="x", pady=(20, 0))

        tk.Button(controls_frame, text="🛑 DETENER ESCANEO", bg="#dc3545", fg=self.blanco, font=("Segoe UI", 11, "bold"), padx=20, pady=10, bd=0, cursor="hand2", command=self.stop_camera).pack(side="left", padx=5)
        tk.Button(controls_frame, text="🔄 NUEVO ESCANEO", bg=self.verde, fg=self.blanco, font=("Segoe UI", 11, "bold"), padx=20, pady=10, bd=0, cursor="hand2", command=self.limpiar_lista_placas).pack(side="left", padx=5)

        tk.Label(controls_frame, text=f"Checador: {self.user_name} | Turno: {datetime.now().strftime('%d/%m/%Y')}", bg=self.gris_claro, fg=self.texto_gris, font=("Segoe UI", 10)).pack(side="right", padx=5)

        self.running_camera = True
        threading.Thread(target=self.camera_loop, daemon=True).start()
        self._update_counter_loop()

    def cargar_placas_turno(self):
        try:
            detecciones = self.db.get_today_detections(self.user_id)
            for item in self.plates_tree.get_children(): self.plates_tree.delete(item)
            for det in detecciones: 
                plate = det.get("plate", "")
                info = self.db.search_plate_data(plate)
                if info:
                    nombre = info.get("nombre", "Desconocido")
                    estado = "✅ Autorizado"
                    tag = 'autorizado'
                else:
                    nombre = "NO REGISTRADO"
                    estado = "❌ Denegado"
                    tag = 'denegado'
                self.plates_tree.insert("", 0, values=(plate, det.get("time", ""), estado, nombre), tags=(tag,))
            self.counter_var.set(str(len(detecciones)))
        except Exception as e: print(f"Error cargando placas del turno: {e}")

    def limpiar_lista_placas(self):
        for item in self.plates_tree.get_children(): self.plates_tree.delete(item)
        self.counter_var.set("0")
        self.detected_plates = {}

    def _update_counter_loop(self):
        try:
            if self.running_camera and self.camera_window and self.camera_window.winfo_exists():
                self.counter_var.set(str(len(self.detected_plates)))
                self._counter_id = self.camera_window.after(1000, self._update_counter_loop)
        except Exception: pass
        
    def process_frames_worker(self, alpr):
        """Hilo en background que procesa el OCR sin trabar la cámara"""
        while self.running_camera and self.camera_window and self.camera_window.winfo_exists():
            try:
                frame = self.frame_queue.get(timeout=1)
                results = alpr.process_frame(frame)
                
                newly_confirmed = results.get('confirmed_plates', [])
                self.master.after(0, lambda: self.update_status("Detectando...", "blue"))
                
                for confirmed_plate in newly_confirmed:
                    plate_text = confirmed_plate['plate']
                    current_time = time.time()
                    
                    should_register = False
                    if plate_text not in self.detected_plates or (current_time - self.detected_plates[plate_text] > self.cooldown_time):
                        should_register = True
                    
                    if should_register:
                        self.detected_plates[plate_text] = current_time
                        self.master.after(0, lambda msg=f"📝 Placa: {plate_text}": self.update_status(msg, "green"))
                        
                        vehicle_type = "Detectado"
                        for vehicle in results['vehicles']:
                            if vehicle.get('plate') == plate_text: vehicle_type = vehicle['type']; break
                                
                        if confirmed_plate.get('crop') is not None:
                            os.makedirs("captures", exist_ok=True)
                            timestamp_str = datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
                            cv2.imwrite(f"captures/{plate_text}_{timestamp_str}.jpg", confirmed_plate['crop'])

                        fecha_actual = datetime.now().strftime("%Y-%m-%d")
                        hora_actual = datetime.now().strftime("%H:%M:%S")
                        self.db.check_and_update_plate(fecha_actual, hora_actual, plate_text, vehicle_type, self.user_id, self.user["username"])
                        
                        info_vehiculo = self.db.search_plate_data(plate_text)
                        if info_vehiculo:
                            nombre = info_vehiculo.get("nombre", "Desconocido")
                            estado = "✅ Autorizado"
                            color_tag = 'autorizado'
                        else:
                            nombre = "NO REGISTRADO"
                            estado = "❌ Denegado"
                            color_tag = 'denegado'
                            
                        self.master.after(0, lambda p=plate_text, h=hora_actual, e=estado, n=nombre, tag=color_tag: self.plates_tree.insert("", 0, values=(p, h, e, n), tags=(tag,)))
                
                # Actualizar los resultados para el dibujo visual
                while not self.result_queue.empty():
                    try: self.result_queue.get_nowait()
                    except queue.Empty: break
                self.result_queue.put(results)
                
            except queue.Empty: continue
            except Exception as e: print(f"Error procesando frame en hilo OCR: {e}")

    def camera_loop(self):
        TRAINED_MODEL_PATH = utils.get_latest_model_path()
        if not TRAINED_MODEL_PATH and not os.path.exists('license_plate_detector.pt'):
            self.master.after(0, lambda: self.update_status("No hay modelo disponible", "red"))
            return
        
        model_to_use = TRAINED_MODEL_PATH if TRAINED_MODEL_PATH else 'license_plate_detector.pt'
        self.master.after(0, lambda: self.update_status("Usando modelo ENTRENADO" if TRAINED_MODEL_PATH else "Usando modelo BASE", "blue"))

        try: alpr = alprSystem.ALPRSystem(plate_model_path=model_to_use, plate_conf=0.5) 
        except Exception as e:
            print(f"❌ Error crítico al inicializar ALPR: {e}")
            self.master.after(0, lambda msg=f"Error ALPR: {e}": self.update_status(msg, "red"))
            return

        # ========================================================
        # CONFIGURACIÓN DE LA CÁMARA (WEBCAM O RTSP DE CASETA)
        # ========================================================
        # Para tu webcam USB usa: 0
        # Para Epcom/Hikvision usa: "rtsp://admin:TuPassword@192.168.1.64:554/Streaming/Channels/101"
        camera_source = "http://10.10.252.3:8080/video"  # <-- IMPORTANTE: Debe ir entre comillas
        
        cap = cv2.VideoCapture(camera_source)
        if not cap.isOpened():
            self.master.after(0, lambda: self.update_status("Error: Cámara no accesible", "red"))
            return

        # cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640) # Removido: Las cámaras IP imponen su propia resolución
        # cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480) 

        # Iniciar el trabajador en Background
        threading.Thread(target=self.process_frames_worker, args=(alpr,), daemon=True).start()
        self.detected_plates = {}

        try:
            while self.running_camera and self.camera_window and self.camera_window.winfo_exists():
                ret, frame = cap.read()
                if not ret or frame is None:
                    print("⚠️ Error leyendo frame de cámara")
                    self.master.after(0, lambda: self.update_status("Error leyendo frame", "red"))
                    break
                
                # 1. Obtener últimos datos resueltos por el hilo asíncrono
                try: self.current_results = self.result_queue.get_nowait()
                except queue.Empty: pass
                
                # 2. Si la cola está vacía, darle el frame actual al Hilo OCR para procesar
                if self.frame_queue.empty():
                    self.frame_queue.put(frame.copy())

                draw_frame = frame.copy()
                for vehicle in self.current_results.get('vehicles', []):
                    x1, y1, x2, y2 = vehicle['bbox']
                    color = (0, 255, 255) if vehicle.get('plate') else (0, 255, 0)
                    
                    # Dibujar esquinas (estilo profesional) en lugar de un rectángulo completo
                    thickness = 2
                    length = 20
                    
                    # Esquina superior izquierda
                    cv2.line(draw_frame, (x1, y1), (x1 + length, y1), color, thickness)
                    cv2.line(draw_frame, (x1, y1), (x1, y1 + length), color, thickness)
                    # Esquina superior derecha
                    cv2.line(draw_frame, (x2, y1), (x2 - length, y1), color, thickness)
                    cv2.line(draw_frame, (x2, y1), (x2, y1 + length), color, thickness)
                    # Esquina inferior izquierda
                    cv2.line(draw_frame, (x1, y2), (x1 + length, y2), color, thickness)
                    cv2.line(draw_frame, (x1, y2), (x1, y2 - length), color, thickness)
                    # Esquina inferior derecha
                    cv2.line(draw_frame, (x2, y2), (x2 - length, y2), color, thickness)
                    cv2.line(draw_frame, (x2, y2), (x2, y2 - length), color, thickness)

                    label = f"{vehicle['type']}"
                    if vehicle.get('plate'): label += f" - {vehicle['plate']}"
                    cv2.putText(draw_frame, label, (x1, y1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
                
                cv2.putText(draw_frame, f"Placas: {len(self.detected_plates)}", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
                cv2.putText(draw_frame, f"Checador: {self.user['username']}", (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
                cv2.putText(draw_frame, datetime.now().strftime("%H:%M:%S"), (10, 90), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
                
                self.master.after(0, lambda f=draw_frame: self.update_frame(f))

        finally:
            cap.release()
            self.running_camera = False
            self.master.after(0, lambda: self.update_status("Detección detenida", "black"))
        
    def stop_camera(self):
        self.running_camera = False
        # Se elimina el time.sleep(0.3) que congelaba la aplicación entera
        try:
            if hasattr(self, '_counter_id') and self.camera_window:
                self.camera_window.after_cancel(self._counter_id)
            
            # Le decimos a Tkinter que cierre la ventana en 300ms de forma asíncrona
            if self.camera_window and self.camera_window.winfo_exists(): 
                self.camera_window.after(300, self.camera_window.destroy)
            self.camera_window = None
        except Exception: pass

    def abrir_buscar(self):
        ventana = tk.Toplevel()
        ventana.title("Consultar Placa")
        ventana.geometry("1000x600")
        ventana.configure(bg=self.gris_claro)
        self.centrar_ventana(ventana, 1000, 600)

        tk.Label(ventana, text="🔍 CONSULTAR PLACA", bg=self.azul, fg=self.blanco, font=("Segoe UI", 16, "bold"), pady=15).pack(fill="x")

        main_frame = tk.Frame(ventana, bg=self.gris_claro, padx=20, pady=20)
        main_frame.pack(fill="both", expand=True)

        search_frame = tk.Frame(main_frame, bg=self.blanco, bd=1, relief="solid")
        search_frame.pack(fill="x", pady=(0, 20))

        search_content = tk.Frame(search_frame, bg=self.blanco, padx=20, pady=20)
        search_content.pack(fill="x")

        tk.Label(search_content, text="Número de Placa:", bg=self.blanco, fg=self.azul, font=("Segoe UI", 12, "bold")).pack(side="left", padx=(0, 10))

        self.placa_var = tk.StringVar()
        entrada = tk.Entry(search_content, textvariable=self.placa_var, font=("Segoe UI", 13), width=20, bd=2, relief="solid", highlightcolor=self.azul, highlightthickness=2)
        entrada.pack(side="left", padx=(0, 10))
        entrada.bind("<Return>", lambda e: self.buscar_placa_db())

        tk.Button(search_content, text="🔍 Buscar", bg=self.azul, fg=self.blanco, font=("Segoe UI", 11, "bold"), padx=15, pady=8, bd=0, cursor="hand2", command=self.buscar_placa_db).pack(side="left")

        notebook = ttk.Notebook(main_frame)
        notebook.pack(fill="both", expand=True)

        results_frame = tk.Frame(notebook, bg=self.blanco)
        notebook.add(results_frame, text="📋 Resultados")

        info_frame = tk.LabelFrame(results_frame, text="Información General", bg=self.blanco, fg=self.azul, font=("Segoe UI", 10, "bold"))
        info_frame.pack(fill="x", padx=10, pady=10)

        self.resultado_text = tk.Text(info_frame, height=6, font=("Segoe UI", 11), bg="#f8f9fa", fg=self.texto_oscuro, wrap="word")
        self.resultado_text.pack(fill="x", padx=10, pady=10)

        history_frame = tk.LabelFrame(results_frame, text="Historial Completo", bg=self.blanco, fg=self.azul, font=("Segoe UI", 10, "bold"))
        history_frame.pack(fill="both", expand=True, padx=10, pady=10)

        columns = ("Fecha", "Hora", "Checador", "Tipo")
        self.history_tree = ttk.Treeview(history_frame, columns=columns, show="headings", height=8)
        self.history_tree.heading("Fecha", text="FECHA"); self.history_tree.heading("Hora", text="HORA"); self.history_tree.heading("Checador", text="CHECADOR"); self.history_tree.heading("Tipo", text="TIPO")
        self.history_tree.column("Fecha", width=100, anchor="center"); self.history_tree.column("Hora", width=80, anchor="center"); self.history_tree.column("Checador", width=150, anchor="center"); self.history_tree.column("Tipo", width=100, anchor="center")
        
        scrollbar = ttk.Scrollbar(history_frame, orient="vertical", command=self.history_tree.yview)
        self.history_tree.configure(yscrollcommand=scrollbar.set)
        self.history_tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        if self.role == "admin":
            all_frame = tk.Frame(notebook, bg=self.blanco)
            notebook.add(all_frame, text="🌐 Todas las Detecciones")

            all_columns = ("Placa", "Fecha", "Hora", "Checador", "Tipo")
            self.all_tree = ttk.Treeview(all_frame, columns=all_columns, show="headings", height=15)
            self.all_tree.heading("Placa", text="PLACA"); self.all_tree.heading("Fecha", text="FECHA"); self.all_tree.heading("Hora", text="HORA"); self.all_tree.heading("Checador", text="CHECADOR"); self.all_tree.heading("Tipo", text="TIPO")
            self.all_tree.column("Placa", width=120, anchor="center"); self.all_tree.column("Fecha", width=100, anchor="center"); self.all_tree.column("Hora", width=80, anchor="center"); self.all_tree.column("Checador", width=150, anchor="center"); self.all_tree.column("Tipo", width=100, anchor="center")
            
            all_scrollbar = ttk.Scrollbar(all_frame, orient="vertical", command=self.all_tree.yview)
            self.all_tree.configure(yscrollcommand=all_scrollbar.set)
            self.all_tree.pack(side="left", fill="both", expand=True, padx=10, pady=10)
            all_scrollbar.pack(side="right", fill="y")

            self.cargar_todas_detecciones()

        buttons_frame = tk.Frame(main_frame, bg=self.gris_claro)
        buttons_frame.pack(fill="x", pady=(20, 0))

        ttk.Button(buttons_frame, text="🏠 Volver al Menú Principal", command=lambda: [ventana.destroy(), self.crear_pantalla_bienvenida()]).pack(side="right", padx=5)

    def cargar_todas_detecciones(self):
        try:
            for item in self.all_tree.get_children(): self.all_tree.delete(item)
            detecciones = list(self.db.plate_logs.find().sort("timestamp", -1).limit(100))
            for det in detecciones: self.all_tree.insert("", "end", values=(det.get("plate", ""), det.get("date", ""), det.get("time", ""), det.get("checker_username", ""), det.get("vehicle_type", "")))
        except Exception as e: print(f"Error cargando todas las detecciones: {e}")

    def buscar_placa_db(self):
        plate = self.placa_var.get().upper().strip()
        if not plate:
            messagebox.showwarning("Atención", "Ingrese un número de placa")
            return
        
        self.resultado_text.delete(1.0, tk.END)
        for item in self.history_tree.get_children(): self.history_tree.delete(item)
        
        stats = self.db.get_plate_statistics(plate)
        history = self.db.search_plate_history(plate, limit=50)
        
        datos_placa = self.db.search_plate_data(plate)
        info_registro = ""
        vehiculo_registrado = False
        
        if datos_placa:
            vehiculo_registrado = True
            nombre = datos_placa.get("nombre", "N/A")
            if datos_placa.get("tipo") == "miembro":
                rol = datos_placa.get("rol", "N/A")
                tipo = datos_placa.get("tipo_vehiculo", "N/A")
                info_registro = f"📋 DUEÑO: {nombre} | ROL: {rol} | Vehículo: {tipo}\n\n"
            else:
                motivo = datos_placa.get("motivo", "N/A")
                info_registro = f"📋 VISITANTE: {nombre} | Motivo: {motivo}\n\n"
        
        if stats:
            info = info_registro + (
                f"✅ Placa: {plate}\n"
                f"📊 Total Detecciones: {stats['total_detections']}\n"
                f"🕐 Primera Vez: {stats['first_seen'].strftime('%Y-%m-%d %H:%M:%S')}\n"
                f"🕐 Última Vez: {stats['last_seen'].strftime('%Y-%m-%d %H:%M:%S')}\n"
                f"👥 Checadores: {len(stats['unique_checkers'])}"
            )
            self.resultado_text.insert(1.0, info)
            
            for det in history: self.history_tree.insert("", "end", values=(det.get("date", ""), det.get("time", ""), det.get("checker_username", ""), det.get("vehicle_type", "")))
        elif vehiculo_registrado:
            self.resultado_text.insert(1.0, info_registro + "⚠️ Registrado en sistema, pero la cámara nunca lo ha detectado.")
        else:
            self.resultado_text.insert(1.0, f"❌ No se encontraron registros para la placa {plate}")


def iniciar_sistema():
    root = tk.Tk()
    root.withdraw()
    def on_login_success(user):
        root.deiconify()
        app = SistemaALPR(root, user)
    LoginWindow(on_login_success)

if __name__ == "__main__":
    iniciar_sistema()