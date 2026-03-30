import tkinter as tk
from tkinter import ttk, messagebox
import threading
import sys
import os
import time
from PIL import Image, ImageTk, ImageDraw, ImageFont
import cv2
from datetime import datetime
from user_manager import UserManagerWindow

# Añadir el directorio raíz al path de Python
current_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if current_dir not in sys.path:
    sys.path.insert(0, current_dir)

# Importar módulos
import train
from train import train_model
import alprSystem
import plate_tracker
import utils


class LoginWindow:
    def __init__(self, on_login_success):
        self.on_login_success = on_login_success
        self.window = tk.Tk()
        self.window.title("ALPR - Iniciar Sesión")
        self.window.geometry("450x600")
        self.window.configure(bg="#f0f2f5")
        self.window.resizable(False, False)
        self.centrar_ventana(self.window, 450, 600)
        
        # Importar aquí para evitar circular imports
        from db_manager import DBManager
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
        
        # Icono de carro
        tk.Label(
            titulo_frame,
            text="🚗",
            font=("Segoe UI", 40),
            bg="#004990",
            fg="white"
        ).pack(pady=(10, 0))
        
        tk.Label(
            titulo_frame,
            text="ALPR SYSTEM",
            font=("Segoe UI", 18, "bold"),
            bg="#004990",
            fg="white"
        ).pack()
        
        tk.Label(
            titulo_frame,
            text="Reconocimiento Automático de Placas",
            font=("Segoe UI", 9),
            bg="#004990",
            fg="#e0e0e0"
        ).pack(pady=(0, 10))
        
        # Subtítulo
        tk.Label(
            main_frame,
            text="Iniciar Sesión",
            font=("Segoe UI", 16, "bold"),
            bg="#ffffff",
            fg="#333333"
        ).pack(pady=(10, 20))
        
        # Frame para el formulario
        form_frame = tk.Frame(main_frame, bg="#ffffff")
        form_frame.pack(padx=30, fill="both", expand=True)
        
        # Usuario
        tk.Label(
            form_frame,
            text="Usuario:",
            font=("Segoe UI", 11),
            bg="#ffffff",
            fg="#004990"
        ).pack(anchor="w", pady=(5, 5))
        
        # Frame para input con ícono
        user_frame = tk.Frame(form_frame, bg="#f0f2f5", bd=1, relief="solid", highlightcolor="#004990")
        user_frame.pack(fill="x", pady=(0, 15))
        
        tk.Label(user_frame, text="👤", bg="#f0f2f5", font=("Segoe UI", 12)).pack(side="left", padx=8)
        
        self.usuario_entry = tk.Entry(
            user_frame,
            font=("Segoe UI", 11),
            bd=0,
            bg="#f0f2f5",
            highlightthickness=0
        )
        self.usuario_entry.pack(side="left", fill="x", expand=True, padx=(0, 8), pady=8)
        self.usuario_entry.insert(0, "admin")
        
        # Contraseña
        tk.Label(
            form_frame,
            text="Contraseña:",
            font=("Segoe UI", 11),
            bg="#ffffff",
            fg="#004990"
        ).pack(anchor="w", pady=(5, 5))
        
        # Frame para input con ícono
        pass_frame = tk.Frame(form_frame, bg="#f0f2f5", bd=1, relief="solid")
        pass_frame.pack(fill="x", pady=(0, 20))
        
        tk.Label(pass_frame, text="🔒", bg="#f0f2f5", font=("Segoe UI", 12)).pack(side="left", padx=8)
        
        self.password_entry = tk.Entry(
            pass_frame,
            font=("Segoe UI", 11),
            bd=0,
            bg="#f0f2f5",
            highlightthickness=0,
            show="•"
        )
        self.password_entry.pack(side="left", fill="x", expand=True, padx=(0, 8), pady=8)
        self.password_entry.insert(0, "admin123")
        
        # Mensaje de error
        self.error_label = tk.Label(
            form_frame,
            text="",
            font=("Segoe UI", 10),
            bg="#ffffff",
            fg="#dc3545"
        )
        self.error_label.pack(pady=5)
        
        # Botón de login con efecto hover
        def on_enter(e):
            btn_login.config(bg="#008030", cursor="hand2")
        
        def on_leave(e):
            btn_login.config(bg="#009F40")
        
        btn_login = tk.Button(
            form_frame,
            text="INGRESAR AL SISTEMA",
            bg="#009F40",
            fg="white",
            font=("Segoe UI", 12, "bold"),
            bd=0,
            padx=20,
            pady=12,
            cursor="hand2",
            command=self.validar_login
        )
        btn_login.pack(pady=20, fill="x")
        btn_login.bind("<Enter>", on_enter)
        btn_login.bind("<Leave>", on_leave)
        
        # Footer
        tk.Label(
            main_frame,
            text="© 2025 ALPR System - Todos los derechos reservados",
            font=("Segoe UI", 8),
            bg="#ffffff",
            fg="#999999"
        ).pack(side="bottom", pady=15)
    
    def validar_login(self):
        usuario = self.usuario_entry.get().strip()
        password = self.password_entry.get().strip()
        
        if not usuario or not password:
            self.error_label.config(text="❌ Complete todos los campos")
            return
        
        # Autenticar contra MongoDB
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
        
        # Diccionario para control por tiempo
        self.detected_plates = {}  # {placa: timestamp}
        
        # Tiempo de cooldown en segundos
        self.cooldown_time = 10

        # Inicializar DB
        from db_manager import DBManager
        self.db = DBManager()

        # Configurar estilos
        self.configurar_estilos()
        
        self.crear_pantalla_bienvenida()
    
    def configurar_estilos(self):
        self.estilo = ttk.Style()
        try:
            self.estilo.theme_use("clam")
        except Exception:
            pass

        # Colores corporativos
        self.azul = "#004990"
        self.verde = "#009F40"
        self.blanco = "#FFFFFF"
        self.gris_claro = "#f8f9fa"
        self.gris_borde = "#dee2e6"
        self.texto_oscuro = "#212529"
        self.texto_gris = "#6c757d"
        
        # Estilo para botones principales
        self.estilo.configure("Accent.TButton",
                            background=self.verde,
                            foreground=self.blanco,
                            font=("Segoe UI", 11, "bold"),
                            padding=(20, 10),
                            borderwidth=0,
                            focuscolor="none")
        self.estilo.map("Accent.TButton",
                        background=[("active", "#008030"), ("pressed", "#006020")],
                        foreground=[("active", self.blanco)])
        
        # Estilo para botones secundarios
        self.estilo.configure("Secondary.TButton",
                            background=self.blanco,
                            foreground=self.azul,
                            font=("Segoe UI", 11),
                            padding=(20, 10),
                            borderwidth=1,
                            relief="solid")
        self.estilo.map("Secondary.TButton",
                        background=[("active", "#e9ecef")],
                        relief=[("active", "solid")])
        
        # Estilo para labels
        self.estilo.configure("Title.TLabel",
                            font=("Segoe UI", 24, "bold"),
                            foreground=self.azul,
                            background=self.gris_claro)
        
        self.estilo.configure("Subtitle.TLabel",
                            font=("Segoe UI", 14),
                            foreground=self.texto_gris,
                            background=self.gris_claro)
    
    def update_status(self, message, color="black"):
        if hasattr(self, 'status_detection'):
            if color == "red":
                self.status_detection.set(f"❌ {message}")
            elif color == "green":
                self.status_detection.set(f"✅ {message}")
            elif color == "blue":
                self.status_detection.set(f"ℹ️ {message}")
            else:
                self.status_detection.set(f"{message}")

    def update_frame(self, cv2_frame):
        try:
            rgb_frame = cv2.cvtColor(cv2_frame, cv2.COLOR_BGR2RGB)
            img_pil = Image.fromarray(rgb_frame)
            
            # Redimensionar manteniendo aspecto
            img_pil.thumbnail((800, 600), Image.LANCZOS)
            
            img_tk = ImageTk.PhotoImage(img_pil)
            
            self.video_label.imgtk = img_tk
            self.video_label.config(image=img_tk, text="")
        except Exception as e:
            print(f"Error actualizando frame: {e}")

    def centrar_ventana(self, ventana, ancho, alto):
        ventana.update_idletasks()
        screen_width = ventana.winfo_screenwidth()
        screen_height = ventana.winfo_screenheight()
        x = (screen_width // 2) - (ancho // 2)
        y = (screen_height // 2) - (alto // 2)
        ventana.geometry(f"{ancho}x{alto}+{x}+{y}")

    def crear_pantalla_bienvenida(self):
        # Limpiar ventana
        for widget in self.master.winfo_children():
            widget.destroy()

        # Frame principal
        main_container = tk.Frame(self.master, bg=self.gris_claro)
        main_container.pack(fill="both", expand=True)

        # === HEADER ===
        header = tk.Frame(main_container, bg=self.azul, height=80)
        header.pack(fill="x")
        header.pack_propagate(False)

        # Logo y título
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
            tk.Label(header_left, text="🚗", bg=self.azul, fg=self.blanco, 
                    font=("Segoe UI", 30)).pack(side="left", padx=(0, 15))

        tk.Label(
            header_left,
            text="ALPR SYSTEM",
            bg=self.azul,
            fg=self.blanco,
            font=("Segoe UI", 20, "bold")
        ).pack(side="left")

        # Información del usuario
        header_right = tk.Frame(header, bg=self.azul)
        header_right.pack(side="right", padx=20)

        # Badge de rol
        role_frame = tk.Frame(header_right, bg="#FFD700" if self.role == "admin" else "#6c757d", 
                             bd=0, relief="flat")
        role_frame.pack(side="top", anchor="e", pady=(5, 2))
        
        role_text = "ADMINISTRADOR" if self.role == "admin" else "CHECADOR"
        tk.Label(
            role_frame,
            text=f"⚡ {role_text}",
            bg="#FFD700" if self.role == "admin" else "#6c757d",
            fg="#212529" if self.role == "admin" else self.blanco,
            font=("Segoe UI", 10, "bold"),
            padx=12,
            pady=4
        ).pack()

        tk.Label(
            header_right,
            text=f"👤 {self.user_name}",
            bg=self.azul,
            fg=self.blanco,
            font=("Segoe UI", 12)
        ).pack(side="top", anchor="e")

        # Fecha y hora
        self.fecha_label = tk.Label(
            header_right,
            text=datetime.now().strftime("%d/%m/%Y %H:%M"),
            bg=self.azul,
            fg="#e0e0e0",
            font=("Segoe UI", 10)
        )
        self.fecha_label.pack(side="top", anchor="e", pady=(2, 0))
        self.actualizar_reloj()

        # === CONTENIDO PRINCIPAL ===
        content = tk.Frame(main_container, bg=self.gris_claro)
        content.pack(fill="both", expand=True, padx=30, pady=30)

        # Título de bienvenida
        welcome_text = f"Bienvenido, {self.user_name}"
        if self.role == "admin":
            welcome_text += " (Administrador)"
        
        tk.Label(
            content,
            text=welcome_text,
            bg=self.gris_claro,
            fg=self.azul,
            font=("Segoe UI", 28, "bold")
        ).pack(anchor="w", pady=(0, 5))

        tk.Label(
            content,
            text="Sistema de Reconocimiento Automático de Placas",
            bg=self.gris_claro,
            fg=self.texto_gris,
            font=("Segoe UI", 14)
        ).pack(anchor="w", pady=(0, 30))

        # === CARDS DE ACCIONES ===
        cards_frame = tk.Frame(content, bg=self.gris_claro)
        cards_frame.pack(fill="both", expand=True)

        # Fila 1 de cards
        row1 = tk.Frame(cards_frame, bg=self.gris_claro)
        row1.pack(fill="x", pady=10)

        # Card Detección en Vivo
        self.crear_card(
            row1, 
            "📸", 
            "Detección en Vivo",
            "Captura y reconoce placas en tiempo real",
            "#004990",
            lambda: threading.Thread(target=self.abrir_detectar_hilo).start()
        )

        # Card Consultar Registros
        self.crear_card(
            row1, 
            "🔍", 
            "Consultar Registros",
            "Busca placas y consulta historial de detecciones",
            "#009F40",
            self.abrir_buscar
        )

        # Card Reportes (solo admin)
        if self.role == "admin":
            self.crear_card(
                row1, 
                "📊", 
                "Reportes Globales",
                "Estadísticas y reportes del sistema",
                "#dc3545",
                self.abrir_reportes
            )

        # Fila 2 de cards
        row2 = tk.Frame(cards_frame, bg=self.gris_claro)
        row2.pack(fill="x", pady=10)

        if self.role == "admin":
            # Card Gestionar Usuarios (solo admin)
            self.crear_card(
                row2, 
                "👥", 
                "Gestionar Usuarios",
                "Administra usuarios del sistema",
                "#6f42c1",
                self.abrir_gestion_usuarios
            )

            # Card Entrenar Modelo (solo admin)
            self.crear_card(
                row2, 
                "🤖", 
                "Entrenar Modelo",
                "Mejora la precisión del reconocimiento",
                "#fd7e14",
                lambda: threading.Thread(target=train_model, args=(self,)).start()
            )

        # Card Cerrar Sesión (siempre visible)
        self.crear_card(
            row2, 
            "🚪", 
            "Cerrar Sesión",
            "Finalizar sesión actual",
            "#6c757d",
            self.cerrar_sesion,
            row2
        )

        # Footer
        footer = tk.Frame(main_container, bg=self.blanco, height=40)
        footer.pack(fill="x", side="bottom")
        footer.pack_propagate(False)

        tk.Label(
            footer,
            text="© 2025 ALPR System - Desarrollado con tecnología de reconocimiento automático",
            bg=self.blanco,
            fg=self.texto_gris,
            font=("Segoe UI", 9)
        ).pack(expand=True)

    def crear_card(self, parent, icono, titulo, descripcion, color, comando, row_frame=None):
        """Crear una tarjeta de acción con diseño profesional"""
        card = tk.Frame(
            parent if not row_frame else row_frame,
            bg=self.blanco,
            bd=1,
            relief="solid",
            highlightbackground=self.gris_borde,
            highlightthickness=1,
            cursor="hand2"
        )
        card.pack(side="left", padx=10, pady=10, fill="both", expand=True)
        
        # Efecto hover
        def on_enter(e):
            card.config(bg="#f8f9fa")
            icon_label.config(bg="#f8f9fa")
            title_label.config(bg="#f8f9fa")
            desc_label.config(bg="#f8f9fa")
        
        def on_leave(e):
            card.config(bg=self.blanco)
            icon_label.config(bg=self.blanco)
            title_label.config(bg=self.blanco)
            desc_label.config(bg=self.blanco)
        
        card.bind("<Enter>", on_enter)
        card.bind("<Leave>", on_leave)
        card.bind("<Button-1>", lambda e: comando())

        # Contenido de la card
        icon_label = tk.Label(
            card,
            text=icono,
            font=("Segoe UI", 48),
            bg=self.blanco,
            fg=color
        )
        icon_label.pack(pady=(20, 10))
        icon_label.bind("<Button-1>", lambda e: comando())

        title_label = tk.Label(
            card,
            text=titulo,
            font=("Segoe UI", 16, "bold"),
            bg=self.blanco,
            fg=color
        )
        title_label.pack()
        title_label.bind("<Button-1>", lambda e: comando())

        desc_label = tk.Label(
            card,
            text=descripcion,
            font=("Segoe UI", 10),
            bg=self.blanco,
            fg=self.texto_gris,
            wraplength=200
        )
        desc_label.pack(pady=(5, 20))
        desc_label.bind("<Button-1>", lambda e: comando())

    def actualizar_reloj(self):
        """Actualizar la hora en el header"""
        try:
            self.fecha_label.config(text=datetime.now().strftime("%d/%m/%Y %H:%M:%S"))
            self.master.after(1000, self.actualizar_reloj)
        except:
            pass

    def cerrar_sesion(self):
        """Cerrar sesión y volver al login"""
        result = messagebox.askyesno(
            "Cerrar Sesión",
            "¿Está seguro que desea cerrar sesión?",
            icon='question'
        )
        if result:
            # Finalizar turno si hay uno activo
            self.db.end_shift(self.user_id)
            self.master.destroy()
            iniciar_sistema()

    def abrir_gestion_usuarios(self):
        """Abrir ventana de gestión de usuarios (solo admin)"""
        if self.role == "admin":
            UserManagerWindow(self.master, self.db)

    def abrir_reportes(self):
        """Abrir ventana de reportes globales (solo admin)"""
        ventana = tk.Toplevel(self.master)
        ventana.title("Reportes Globales")
        ventana.geometry("900x600")
        ventana.configure(bg=self.blanco)
        
        # Título
        tk.Label(
            ventana,
            text="📊 REPORTES GLOBALES",
            bg=self.azul,
            fg=self.blanco,
            font=("Segoe UI", 16, "bold"),
            pady=15
        ).pack(fill="x")
        
        # Frame para estadísticas
        stats_frame = tk.Frame(ventana, bg=self.blanco, padx=20, pady=20)
        stats_frame.pack(fill="both", expand=True)
        
        # Obtener estadísticas generales
        try:
            total_placas = self.db.plate_logs.count_documents({})
            total_usuarios = self.db.users.count_documents({})
            total_hoy = len(self.db.get_today_detections())
            
            # Mostrar estadísticas
            stats_grid = tk.Frame(stats_frame, bg=self.blanco)
            stats_grid.pack(fill="x", pady=20)
            
            # Card estadística
            def crear_stat_card(parent, titulo, valor, color, fila, columna):
                card = tk.Frame(parent, bg=self.blanco, bd=1, relief="solid", 
                              highlightbackground=self.gris_borde)
                card.grid(row=fila, column=columna, padx=10, pady=10, sticky="nsew")
                
                tk.Label(
                    card,
                    text=titulo,
                    font=("Segoe UI", 12),
                    bg=self.blanco,
                    fg=self.texto_gris
                ).pack(pady=(20, 5))
                
                tk.Label(
                    card,
                    text=valor,
                    font=("Segoe UI", 28, "bold"),
                    bg=self.blanco,
                    fg=color
                ).pack(pady=(0, 20))
            
            # Configurar grid
            for i in range(3):
                stats_grid.columnconfigure(i, weight=1)
            
            crear_stat_card(stats_grid, "Total Placas Detectadas", str(total_placas), self.azul, 0, 0)
            crear_stat_card(stats_grid, "Usuarios Activos", str(total_usuarios), self.verde, 0, 1)
            crear_stat_card(stats_grid, "Detecciones Hoy", str(total_hoy), "#dc3545", 0, 2)
            
            # Últimas detecciones
            tk.Label(
                stats_frame,
                text="Últimas Detecciones",
                font=("Segoe UI", 14, "bold"),
                bg=self.blanco,
                fg=self.azul
            ).pack(anchor="w", pady=(20, 10))
            
            # Treeview para últimas detecciones
            columns = ("Placa", "Tipo", "Checador", "Fecha", "Hora")
            tree = ttk.Treeview(stats_frame, columns=columns, show="headings", height=8)
            
            # Configurar columnas
            tree.heading("Placa", text="PLACA")
            tree.heading("Tipo", text="TIPO")
            tree.heading("Checador", text="CHECADOR")
            tree.heading("Fecha", text="FECHA")
            tree.heading("Hora", text="HORA")
            
            tree.column("Placa", width=120, anchor="center")
            tree.column("Tipo", width=100, anchor="center")
            tree.column("Checador", width=120, anchor="center")
            tree.column("Fecha", width=100, anchor="center")
            tree.column("Hora", width=80, anchor="center")
            
            # Scrollbar
            scrollbar = ttk.Scrollbar(stats_frame, orient="vertical", command=tree.yview)
            tree.configure(yscrollcommand=scrollbar.set)
            
            tree.pack(side="left", fill="both", expand=True)
            scrollbar.pack(side="right", fill="y")
            
            # Cargar datos
            ultimos_logs = list(self.db.plate_logs.find().sort("timestamp", -1).limit(20))
            for log in ultimos_logs:
                tree.insert("", "end", values=(
                    log.get("plate", ""),
                    log.get("vehicle_type", ""),
                    log.get("checker_username", ""),
                    log.get("date", ""),
                    log.get("time", "")
                ))
                
        except Exception as e:
            tk.Label(
                stats_frame,
                text=f"Error cargando estadísticas: {e}",
                bg=self.blanco,
                fg="red"
            ).pack()
        
        # Botón cerrar
        ttk.Button(
            ventana,
            text="Cerrar",
            command=ventana.destroy
        ).pack(pady=20)

    def abrir_detectar_hilo(self):
        if self.running_camera:
            messagebox.showwarning("Atención", "Ya hay una sesión de detección activa")
            return

        detect_window = tk.Toplevel(self.master)
        detect_window.title("Detección de Placas en Vivo")
        detect_window.geometry("1200x800")
        detect_window.configure(bg=self.gris_claro)
        self.centrar_ventana(detect_window, 1200, 800)
        
        detect_window.protocol("WM_DELETE_WINDOW", lambda: self.stop_camera(detect_window))

        # Frame principal
        main_frame = tk.Frame(detect_window, bg=self.gris_claro)
        main_frame.pack(fill="both", expand=True, padx=20, pady=20)

        # Título
        tk.Label(
            main_frame,
            text="📸 DETECCIÓN EN VIVO",
            bg=self.azul,
            fg=self.blanco,
            font=("Segoe UI", 14, "bold"),
            pady=10
        ).pack(fill="x", pady=(0, 20))

        # Frame para video y placas detectadas
        content_frame = tk.Frame(main_frame, bg=self.gris_claro)
        content_frame.pack(fill="both", expand=True)

        # Panel izquierdo - Video
        video_panel = tk.Frame(content_frame, bg=self.blanco, bd=1, relief="solid")
        video_panel.pack(side="left", padx=(0, 10), fill="both", expand=True)

        camera_frame = ttk.LabelFrame(video_panel, text="Video en Tiempo Real", padding=10)
        camera_frame.pack(fill="both", expand=True, padx=10, pady=10)

        self.video_label = tk.Label(
            camera_frame, 
            width=640, 
            height=480, 
            bg="#e9ecef", 
            text="Inicializando cámara...", 
            font=("Segoe UI", 11)
        )
        self.video_label.pack()

        # Estado
        self.status_detection = tk.StringVar(value="🟢 Sistema listo para detectar")
        status_label = tk.Label(
            video_panel,
            textvariable=self.status_detection,
            bg=self.blanco,
            fg=self.azul,
            font=("Segoe UI", 11, "bold"),
            pady=10
        )
        status_label.pack(fill="x")

        # Panel derecho - Placas detectadas
        right_panel = tk.Frame(content_frame, bg=self.blanco, bd=1, relief="solid", width=300)
        right_panel.pack(side="right", fill="both", expand=False)
        right_panel.pack_propagate(False)

        # Título del panel
        tk.Label(
            right_panel,
            text="📋 PLACAS DETECTADAS",
            bg=self.azul,
            fg=self.blanco,
            font=("Segoe UI", 12, "bold"),
            pady=8
        ).pack(fill="x")

        # Contador
        counter_frame = tk.Frame(right_panel, bg=self.blanco)
        counter_frame.pack(fill="x", padx=10, pady=10)

        tk.Label(
            counter_frame,
            text="Total hoy:",
            bg=self.blanco,
            fg=self.texto_gris,
            font=("Segoe UI", 10)
        ).pack(side="left")

        self.counter_var = tk.StringVar(value="0")
        tk.Label(
            counter_frame,
            textvariable=self.counter_var,
            bg=self.verde,
            fg=self.blanco,
            font=("Segoe UI", 14, "bold"),
            padx=10,
            pady=2
        ).pack(side="right")

        # Lista de placas detectadas
        list_frame = tk.Frame(right_panel, bg=self.blanco)
        list_frame.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        # Treeview para placas
        columns = ("Placa", "Hora")
        self.plates_tree = ttk.Treeview(list_frame, columns=columns, show="headings", height=15)
        
        self.plates_tree.heading("Placa", text="PLACA")
        self.plates_tree.heading("Hora", text="HORA")
        
        self.plates_tree.column("Placa", width=120, anchor="center")
        self.plates_tree.column("Hora", width=80, anchor="center")
        
        # Scrollbar
        scrollbar = ttk.Scrollbar(list_frame, orient="vertical", command=self.plates_tree.yview)
        self.plates_tree.configure(yscrollcommand=scrollbar.set)
        
        self.plates_tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # Cargar placas del turno actual si existen
        self.cargar_placas_turno()

        # Panel de controles
        controls_frame = tk.Frame(main_frame, bg=self.gris_claro)
        controls_frame.pack(fill="x", pady=(20, 0))

        btn_detener = tk.Button(
            controls_frame,
            text="🛑 DETENER ESCANEO",
            bg="#dc3545",
            fg=self.blanco,
            font=("Segoe UI", 11, "bold"),
            padx=20,
            pady=10,
            bd=0,
            cursor="hand2",
            command=lambda: self.stop_camera(detect_window)
        )
        btn_detener.pack(side="left", padx=5)

        btn_nuevo = tk.Button(
            controls_frame,
            text="🔄 NUEVO ESCANEO",
            bg=self.verde,
            fg=self.blanco,
            font=("Segoe UI", 11, "bold"),
            padx=20,
            pady=10,
            bd=0,
            cursor="hand2",
            command=self.limpiar_lista_placas
        )
        btn_nuevo.pack(side="left", padx=5)

        # Información del checador
        info_label = tk.Label(
            controls_frame,
            text=f"Checador: {self.user_name} | Turno: {datetime.now().strftime('%d/%m/%Y')}",
            bg=self.gris_claro,
            fg=self.texto_gris,
            font=("Segoe UI", 10)
        )
        info_label.pack(side="right", padx=5)

        self.camera_window = detect_window
        self.running_camera = True
        
        threading.Thread(target=self.camera_loop, daemon=True).start()
        self._update_counter_loop()

    def cargar_placas_turno(self):
        """Cargar placas detectadas en el turno actual"""
        try:
            # Obtener detecciones del usuario actual
            detecciones = self.db.get_today_detections(self.user_id)
            
            # Limpiar treeview
            for item in self.plates_tree.get_children():
                self.plates_tree.delete(item)
            
            # Insertar detecciones
            for det in detecciones:
                self.plates_tree.insert("", 0, values=(
                    det.get("plate", ""),
                    det.get("time", "")
                ))
            
            # Actualizar contador
            self.counter_var.set(str(len(detecciones)))
            
        except Exception as e:
            print(f"Error cargando placas del turno: {e}")

    def limpiar_lista_placas(self):
        """Limpiar lista de placas detectadas"""
        for item in self.plates_tree.get_children():
            self.plates_tree.delete(item)
        self.counter_var.set("0")
        self.detected_plates = {}

    def _update_counter_loop(self):
        try:
            # Actualizar contador con el tamaño del diccionario de placas detectadas
            total = len(self.detected_plates)
            self.counter_var.set(str(total))
            if self.running_camera:
                self.camera_window.after(1000, self._update_counter_loop)
        except Exception:
            pass

    def camera_loop(self):
        TRAINED_MODEL_PATH = utils.get_latest_model_path()
        
        if TRAINED_MODEL_PATH:
            model_to_use = TRAINED_MODEL_PATH
            self.master.after(0, lambda: self.update_status("Usando modelo ENTRENADO", "blue"))
        else:
            model_to_use = 'license_plate_detector.pt'
            self.master.after(0, lambda: self.update_status("Usando modelo BASE", "blue"))

        try:
            alpr = alprSystem.ALPRSystem(plate_model_path=model_to_use, plate_conf=0.5) 
        except Exception as e:
            self.master.after(0, lambda: self.update_status(f"Error ALPR: {e}", "red"))
            return

        # Abrir cámara
        cap = cv2.VideoCapture(0)
        
        if not cap.isOpened():
            self.master.after(0, lambda: self.update_status("Error: Cámara no accesible", "red"))
            return

        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)  
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480) 

        frames_to_skip = 4
        frame_counter = 0
        last_results = {'vehicles': [], 'confirmed_plates': []}
        
        # Limpiar diccionario al iniciar nueva detección
        self.detected_plates = {}

        try:
            while self.running_camera: 
                ret, frame = cap.read()
                if not ret or frame is None:
                    print("⚠️ Error leyendo frame de cámara")
                    self.master.after(0, lambda: self.update_status("Error leyendo frame", "red"))
                    break
                
                frame_counter += 1

                if frame_counter % frames_to_skip == 0:
                    results = alpr.process_frame(frame)
                    last_results = results
                    newly_confirmed = results.get('confirmed_plates', [])
                    self.master.after(0, lambda: self.update_status("Detectando...", "blue"))
                else:
                    results = last_results
                    newly_confirmed = []
                
                # Registrar detecciones confirmadas
                for confirmed_plate in newly_confirmed:
                    plate_text = confirmed_plate['plate']
                    current_time = time.time()
                    
                    should_register = False
                    
                    if plate_text not in self.detected_plates:
                        should_register = True
                    else:
                        tiempo_desde_ultimo = current_time - self.detected_plates[plate_text]
                        if tiempo_desde_ultimo > self.cooldown_time:
                            should_register = True
                    
                    if should_register:
                        self.detected_plates[plate_text] = current_time
                        
                        mensaje = f"📝 Placa: {plate_text}"
                        self.master.after(0, lambda msg=mensaje: self.update_status(msg, "green"))
                        print(f"[{time.strftime('%H:%M:%S')}] {mensaje}")
                        
                        vehicle_type = "Detectado"
                        for vehicle in results['vehicles']:
                            if vehicle.get('plate') == plate_text:
                                vehicle_type = vehicle['type']
                                break
                                
                        # Guardar imagen de la placa capturada
                        if confirmed_plate.get('crop') is not None:
                            # Crear directorio si no existe
                            os.makedirs("captures", exist_ok=True)
                            timestamp_str = datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
                            filename = f"captures/{plate_text}_{timestamp_str}.jpg"
                            cv2.imwrite(filename, confirmed_plate['crop'])

                        # Registrar en base de datos con el usuario actual
                        self.db.log_plate_detection(
                            plate_text, 
                            vehicle_type, 
                            self.user_id,
                            self.user["username"]
                        )
                        
                        # Actualizar lista de placas en la interfaz
                        hora_actual = datetime.now().strftime("%H:%M:%S")
                        self.master.after(0, lambda p=plate_text, h=hora_actual: 
                                        self.plates_tree.insert("", 0, values=(p, h)))

                # Dibujar resultados
                draw_frame = frame.copy()
                for vehicle in results['vehicles']:
                    x1, y1, x2, y2 = vehicle['bbox']
                    color = (0, 255, 255) if vehicle.get('plate') else (0, 255, 0)
                    cv2.rectangle(draw_frame, (x1, y1), (x2, y2), color, 2)
                    label = f"{vehicle['type']}"
                    if vehicle.get('plate'):
                        label += f" - {vehicle['plate']}"
                    cv2.putText(draw_frame, label, (x1, y1 - 10), 
                               cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
                
                # Información en el video
                cv2.putText(draw_frame, f"Placas: {len(self.detected_plates)}", (10, 30),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
                cv2.putText(draw_frame, f"Checador: {self.user['username']}", (10, 60),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
                cv2.putText(draw_frame, datetime.now().strftime("%H:%M:%S"), (10, 90),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
                
                self.master.after(0, lambda f=draw_frame: self.update_frame(f))

        finally:
            cap.release()
            self.running_camera = False
            self.master.after(0, lambda: self.update_status("Detección detenida", "black"))
        
    def stop_camera(self, window):
        self.running_camera = False
        try:
            window.destroy()
        except:
            pass

    def abrir_buscar(self):
        ventana = tk.Toplevel()
        ventana.title("Consultar Placa")
        ventana.geometry("1000x600")
        ventana.configure(bg=self.gris_claro)
        self.centrar_ventana(ventana, 1000, 600)

        # Título
        titulo = tk.Label(
            ventana,
            text="🔍 CONSULTAR PLACA",
            bg=self.azul,
            fg=self.blanco,
            font=("Segoe UI", 16, "bold"),
            pady=15
        )
        titulo.pack(fill="x")

        # Frame principal
        main_frame = tk.Frame(ventana, bg=self.gris_claro, padx=20, pady=20)
        main_frame.pack(fill="both", expand=True)

        # Panel de búsqueda
        search_frame = tk.Frame(main_frame, bg=self.blanco, bd=1, relief="solid")
        search_frame.pack(fill="x", pady=(0, 20))

        search_content = tk.Frame(search_frame, bg=self.blanco, padx=20, pady=20)
        search_content.pack(fill="x")

        tk.Label(
            search_content,
            text="Número de Placa:",
            bg=self.blanco,
            fg=self.azul,
            font=("Segoe UI", 12, "bold")
        ).pack(side="left", padx=(0, 10))

        self.placa_var = tk.StringVar()
        entrada = tk.Entry(
            search_content,
            textvariable=self.placa_var,
            font=("Segoe UI", 13),
            width=20,
            bd=2,
            relief="solid",
            highlightcolor=self.azul,
            highlightthickness=2
        )
        entrada.pack(side="left", padx=(0, 10))
        entrada.bind("<Return>", lambda e: buscar_placa())

        btn_buscar = tk.Button(
            search_content,
            text="🔍 Buscar",
            bg=self.azul,
            fg=self.blanco,
            font=("Segoe UI", 11, "bold"),
            padx=15,
            pady=8,
            bd=0,
            cursor="hand2",
            command=self.buscar_placa_db
        )
        btn_buscar.pack(side="left")

        # Notebook para pestañas
        notebook = ttk.Notebook(main_frame)
        notebook.pack(fill="both", expand=True)

        # Pestaña de resultados
        results_frame = tk.Frame(notebook, bg=self.blanco)
        notebook.add(results_frame, text="📋 Resultados")

        # Información de la placa
        info_frame = tk.LabelFrame(results_frame, text="Información General", 
                                 bg=self.blanco, fg=self.azul, 
                                 font=("Segoe UI", 10, "bold"))
        info_frame.pack(fill="x", padx=10, pady=10)

        self.resultado_text = tk.Text(
            info_frame,
            height=5,
            font=("Segoe UI", 11),
            bg="#f8f9fa",
            fg=self.texto_oscuro,
            wrap="word"
        )
        self.resultado_text.pack(fill="x", padx=10, pady=10)

        # Historial completo
        history_frame = tk.LabelFrame(results_frame, text="Historial Completo",
                                     bg=self.blanco, fg=self.azul,
                                     font=("Segoe UI", 10, "bold"))
        history_frame.pack(fill="both", expand=True, padx=10, pady=10)

        # Treeview para historial
        columns = ("Fecha", "Hora", "Checador", "Tipo")
        self.history_tree = ttk.Treeview(history_frame, columns=columns, show="headings", height=8)
        
        self.history_tree.heading("Fecha", text="FECHA")
        self.history_tree.heading("Hora", text="HORA")
        self.history_tree.heading("Checador", text="CHECADOR")
        self.history_tree.heading("Tipo", text="TIPO")
        
        self.history_tree.column("Fecha", width=100, anchor="center")
        self.history_tree.column("Hora", width=80, anchor="center")
        self.history_tree.column("Checador", width=150, anchor="center")
        self.history_tree.column("Tipo", width=100, anchor="center")
        
        # Scrollbar
        scrollbar = ttk.Scrollbar(history_frame, orient="vertical", command=self.history_tree.yview)
        self.history_tree.configure(yscrollcommand=scrollbar.set)
        
        self.history_tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # Pestaña de todas las detecciones (solo para admin)
        if self.role == "admin":
            all_frame = tk.Frame(notebook, bg=self.blanco)
            notebook.add(all_frame, text="🌐 Todas las Detecciones")

            # Treeview para todas las detecciones
            all_columns = ("Placa", "Fecha", "Hora", "Checador", "Tipo")
            self.all_tree = ttk.Treeview(all_frame, columns=all_columns, show="headings", height=15)
            
            self.all_tree.heading("Placa", text="PLACA")
            self.all_tree.heading("Fecha", text="FECHA")
            self.all_tree.heading("Hora", text="HORA")
            self.all_tree.heading("Checador", text="CHECADOR")
            self.all_tree.heading("Tipo", text="TIPO")
            
            self.all_tree.column("Placa", width=120, anchor="center")
            self.all_tree.column("Fecha", width=100, anchor="center")
            self.all_tree.column("Hora", width=80, anchor="center")
            self.all_tree.column("Checador", width=150, anchor="center")
            self.all_tree.column("Tipo", width=100, anchor="center")
            
            # Scrollbar
            all_scrollbar = ttk.Scrollbar(all_frame, orient="vertical", command=self.all_tree.yview)
            self.all_tree.configure(yscrollcommand=all_scrollbar.set)
            
            self.all_tree.pack(side="left", fill="both", expand=True, padx=10, pady=10)
            all_scrollbar.pack(side="right", fill="y")

            # Cargar todas las detecciones
            self.cargar_todas_detecciones()

        # Botones de acción
        buttons_frame = tk.Frame(main_frame, bg=self.gris_claro)
        buttons_frame.pack(fill="x", pady=(20, 0))

        ttk.Button(
            buttons_frame,
            text="🏠 Volver al Menú Principal",
            command=lambda: [ventana.destroy(), self.crear_pantalla_bienvenida()]
        ).pack(side="right", padx=5)

    def cargar_todas_detecciones(self):
        """Cargar todas las detecciones (solo admin)"""
        try:
            # Limpiar treeview
            for item in self.all_tree.get_children():
                self.all_tree.delete(item)
            
            # Obtener todas las detecciones
            detecciones = list(self.db.plate_logs.find().sort("timestamp", -1).limit(100))
            
            # Insertar en treeview
            for det in detecciones:
                self.all_tree.insert("", "end", values=(
                    det.get("plate", ""),
                    det.get("date", ""),
                    det.get("time", ""),
                    det.get("checker_username", ""),
                    det.get("vehicle_type", "")
                ))
        except Exception as e:
            print(f"Error cargando todas las detecciones: {e}")

    def buscar_placa_db(self):
        """Buscar placa en la base de datos"""
        plate = self.placa_var.get().upper().strip()
        
        if not plate:
            messagebox.showwarning("Atención", "Ingrese un número de placa")
            return
        
        # Limpiar resultado anterior
        self.resultado_text.delete(1.0, tk.END)
        for item in self.history_tree.get_children():
            self.history_tree.delete(item)
        
        # Obtener estadísticas
        stats = self.db.get_plate_statistics(plate)
        history = self.db.search_plate_history(plate, limit=50)
        
        if stats:
            # Mostrar información general
            info = (
                f"✅ Placa: {plate}\n"
                f"📊 Total Detecciones: {stats['total_detections']}\n"
                f"🕐 Primera Vez: {stats['first_seen'].strftime('%Y-%m-%d %H:%M:%S')}\n"
                f"🕐 Última Vez: {stats['last_seen'].strftime('%Y-%m-%d %H:%M:%S')}\n"
                f"👥 Checadores: {len(stats['unique_checkers'])}"
            )
            self.resultado_text.insert(1.0, info)
            
            # Mostrar historial
            for det in history:
                self.history_tree.insert("", "end", values=(
                    det.get("date", ""),
                    det.get("time", ""),
                    det.get("checker_username", ""),
                    det.get("vehicle_type", "")
                ))
        else:
            self.resultado_text.insert(1.0, f"❌ No se encontraron registros para la placa {plate}")


# Función para iniciar el sistema con login
def iniciar_sistema():
    def on_login_success(user):
        root = tk.Tk()
        app = SistemaALPR(root, user)
        root.mainloop()
    
    login = LoginWindow(on_login_success)


# Punto de entrada principal
if __name__ == "__main__":
    iniciar_sistema()