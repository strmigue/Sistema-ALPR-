import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime
from bson import ObjectId


class UserManagerWindow:
    def __init__(self, parent, db_manager):
        self.parent = parent
        self.db = db_manager
        
        self.window = tk.Toplevel(parent)
        self.window.title("Gestión de Usuarios")
        self.window.geometry("900x600")
        self.window.configure(bg="#FFFFFF")
        
        self.centrar_ventana(900, 600)
        self.selected_user_id = None
        
        self.crear_interfaz()
        self.cargar_usuarios()
        
    def centrar_ventana(self, ancho, alto):
        self.window.update_idletasks()
        screen_width = self.window.winfo_screenwidth()
        screen_height = self.window.winfo_screenheight()
        x = (screen_width // 2) - (ancho // 2)
        y = (screen_height // 2) - (alto // 2)
        self.window.geometry(f"{ancho}x{alto}+{x}+{y}")

    def crear_interfaz(self):
        # Título
        titulo = tk.Label(
            self.window,
            text="👥 GESTIÓN DE USUARIOS",
            font=("Segoe UI", 18, "bold"),
            bg="#004990",
            fg="#FFFFFF",
            pady=10
        )
        titulo.pack(fill="x")

        # Frame principal
        main_frame = tk.Frame(self.window, bg="#FFFFFF")
        main_frame.pack(fill="both", expand=True, padx=20, pady=20)

        # Panel izquierdo - Formulario
        form_frame = tk.LabelFrame(main_frame, text="Datos del Usuario", 
                                   font=("Segoe UI", 11, "bold"),
                                   bg="#FFFFFF", fg="#004990", padx=10, pady=10)
        form_frame.pack(side="left", fill="y", padx=(0, 10))

        # Campos del formulario
        tk.Label(form_frame, text="Username:", bg="#FFFFFF", 
                font=("Segoe UI", 10)).grid(row=0, column=0, sticky="w", pady=5)
        self.username_entry = tk.Entry(form_frame, font=("Segoe UI", 10), width=25)
        self.username_entry.grid(row=0, column=1, pady=5, padx=5)

        tk.Label(form_frame, text="Contraseña:", bg="#FFFFFF", 
                font=("Segoe UI", 10)).grid(row=1, column=0, sticky="w", pady=5)
        self.password_entry = tk.Entry(form_frame, font=("Segoe UI", 10), 
                                       width=25, show="•")
        self.password_entry.grid(row=1, column=1, pady=5, padx=5)

        tk.Label(form_frame, text="Nombre:", bg="#FFFFFF", 
                font=("Segoe UI", 10)).grid(row=2, column=0, sticky="w", pady=5)
        self.nombre_entry = tk.Entry(form_frame, font=("Segoe UI", 10), width=25)
        self.nombre_entry.grid(row=2, column=1, pady=5, padx=5)

        tk.Label(form_frame, text="Rol:", bg="#FFFFFF", 
                font=("Segoe UI", 10)).grid(row=3, column=0, sticky="w", pady=5)
        self.role_combo = ttk.Combobox(form_frame, values=["admin", "checador"], 
                                        font=("Segoe UI", 10), width=22)
        self.role_combo.grid(row=3, column=1, pady=5, padx=5)
        self.role_combo.set("checador")

        tk.Label(form_frame, text="Inicio Turno:", bg="#FFFFFF", 
                font=("Segoe UI", 10)).grid(row=4, column=0, sticky="w", pady=5)
        self.shift_start_entry = tk.Entry(form_frame, font=("Segoe UI", 10), width=25)
        self.shift_start_entry.insert(0, "05:00")
        self.shift_start_entry.grid(row=4, column=1, pady=5, padx=5)

        tk.Label(form_frame, text="Fin Turno:", bg="#FFFFFF", 
                font=("Segoe UI", 10)).grid(row=5, column=0, sticky="w", pady=5)
        self.shift_end_entry = tk.Entry(form_frame, font=("Segoe UI", 10), width=25)
        self.shift_end_entry.insert(0, "14:00")
        self.shift_end_entry.grid(row=5, column=1, pady=5, padx=5)

        # Checkbox Activo
        self.active_var = tk.BooleanVar(value=True)
        tk.Checkbutton(form_frame, text="Usuario Activo", variable=self.active_var,
                       bg="#FFFFFF", font=("Segoe UI", 10)).grid(row=6, column=0, 
                                                                 columnspan=2, pady=10)

        # Botones del formulario
        btn_frame = tk.Frame(form_frame, bg="#FFFFFF")
        btn_frame.grid(row=7, column=0, columnspan=2, pady=10)

        tk.Button(btn_frame, text="Guardar", bg="#009F40", fg="white",
                 font=("Segoe UI", 10, "bold"), padx=15, pady=5,
                 command=self.guardar_usuario).pack(side="left", padx=5)

        tk.Button(btn_frame, text="Nuevo", bg="#004990", fg="white",
                 font=("Segoe UI", 10, "bold"), padx=15, pady=5,
                 command=self.nuevo_usuario).pack(side="left", padx=5)

        tk.Button(btn_frame, text="Cancelar", bg="#666666", fg="white",
                 font=("Segoe UI", 10, "bold"), padx=15, pady=5,
                 command=self.limpiar_formulario).pack(side="left", padx=5)

        # Panel derecho - Lista de usuarios
        list_frame = tk.LabelFrame(main_frame, text="Usuarios Registrados",
                                   font=("Segoe UI", 11, "bold"),
                                   bg="#FFFFFF", fg="#004990", padx=10, pady=10)
        list_frame.pack(side="right", fill="both", expand=True)

        # Treeview para usuarios
        columns = ("username", "nombre", "rol", "turno", "activo")
        self.tree = ttk.Treeview(list_frame, columns=columns, show="headings", height=15)

        # Definir columnas
        self.tree.heading("username", text="Username")
        self.tree.heading("nombre", text="Nombre")
        self.tree.heading("rol", text="Rol")
        self.tree.heading("turno", text="Turno")
        self.tree.heading("activo", text="Activo")

        self.tree.column("username", width=100)
        self.tree.column("nombre", width=150)
        self.tree.column("rol", width=80)
        self.tree.column("turno", width=100)
        self.tree.column("activo", width=60)

        # Scrollbar
        scrollbar = ttk.Scrollbar(list_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)

        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # Bind selección
        self.tree.bind("<<TreeviewSelect>>", self.on_user_select)

        # Botones de acción
        action_frame = tk.Frame(list_frame, bg="#FFFFFF")
        action_frame.pack(fill="x", pady=10)

        tk.Button(action_frame, text="🗑️ Eliminar", bg="#dc3545", fg="white",
                 font=("Segoe UI", 10, "bold"), padx=15, pady=5,
                 command=self.eliminar_usuario).pack(side="left", padx=5)

        tk.Button(action_frame, text="🔄 Refrescar", bg="#6c757d", fg="white",
                 font=("Segoe UI", 10, "bold"), padx=15, pady=5,
                 command=self.cargar_usuarios).pack(side="left", padx=5)

    def cargar_usuarios(self):
        """Cargar usuarios en el treeview"""
        # Limpiar treeview
        for item in self.tree.get_children():
            self.tree.delete(item)

        # Obtener usuarios
        users = self.db.get_all_users()

        for user in users:
            turno = f"{user.get('shift_start', '')}-{user.get('shift_end', '')}"
            activo = "✅" if user.get("activo", True) else "❌"
            
            self.tree.insert("", "end", iid=str(user["_id"]), values=(
                user["username"],
                user.get("nombre", ""),
                user["role"],
                turno,
                activo
            ))

    def on_user_select(self, event):
        """Evento al seleccionar un usuario"""
        selection = self.tree.selection()
        if not selection:
            return

        user_id = selection[0]
        users = self.db.get_all_users()
        
        for user in users:
            if str(user["_id"]) == user_id:
                self.selected_user_id = user_id
                self.username_entry.delete(0, tk.END)
                self.username_entry.insert(0, user["username"])
                
                self.nombre_entry.delete(0, tk.END)
                self.nombre_entry.insert(0, user.get("nombre", ""))
                
                self.role_combo.set(user["role"])
                
                self.shift_start_entry.delete(0, tk.END)
                self.shift_start_entry.insert(0, user.get("shift_start", "05:00"))
                
                self.shift_end_entry.delete(0, tk.END)
                self.shift_end_entry.insert(0, user.get("shift_end", "14:00"))
                
                self.active_var.set(user.get("activo", True))
                
                # Limpiar contraseña
                self.password_entry.delete(0, tk.END)
                break

    def guardar_usuario(self):
        """Guardar o actualizar usuario"""
        username = self.username_entry.get().strip()
        password = self.password_entry.get()
        nombre = self.nombre_entry.get().strip()
        role = self.role_combo.get()
        shift_start = self.shift_start_entry.get().strip()
        shift_end = self.shift_end_entry.get().strip()

        if not username or not role:
            messagebox.showerror("Error", "Username y Rol son obligatorios")
            return

        if not self.selected_user_id and not password:
            messagebox.showerror("Error", "Contraseña es obligatoria para nuevo usuario")
            return

        user_data = {
            "username": username,
            "nombre": nombre,
            "role": role,
            "shift_start": shift_start,
            "shift_end": shift_end,
            "activo": self.active_var.get()
        }

        if password:
            user_data["password"] = password

        if self.selected_user_id:
            # Actualizar
            result = self.db.update_user(self.selected_user_id, user_data)
            if result.get("success"):
                messagebox.showinfo("Éxito", "Usuario actualizado")
                self.cargar_usuarios()
                self.limpiar_formulario()
            else:
                messagebox.showerror("Error", result.get("error", "Error desconocido"))
        else:
            # Crear nuevo
            result = self.db.create_user(user_data)
            if result.get("success"):
                messagebox.showinfo("Éxito", "Usuario creado")
                self.cargar_usuarios()
                self.limpiar_formulario()
            else:
                messagebox.showerror("Error", result.get("error", "Error desconocido"))

    def eliminar_usuario(self):
        """Eliminar usuario seleccionado"""
        if not self.selected_user_id:
            messagebox.showwarning("Advertencia", "Selecciona un usuario")
            return

        if messagebox.askyesno("Confirmar", "¿Estás seguro de eliminar este usuario?"):
            result = self.db.delete_user(self.selected_user_id)
            if result.get("success"):
                messagebox.showinfo("Éxito", "Usuario eliminado")
                self.cargar_usuarios()
                self.limpiar_formulario()
            else:
                messagebox.showerror("Error", result.get("error", "Error desconocido"))

    def nuevo_usuario(self):
        """Limpiar formulario para nuevo usuario"""
        self.limpiar_formulario()
        self.selected_user_id = None

    def limpiar_formulario(self):
        """Limpiar todos los campos"""
        self.username_entry.delete(0, tk.END)
        self.password_entry.delete(0, tk.END)
        self.nombre_entry.delete(0, tk.END)
        self.role_combo.set("checador")
        self.shift_start_entry.delete(0, tk.END)
        self.shift_start_entry.insert(0, "05:00")
        self.shift_end_entry.delete(0, tk.END)
        self.shift_end_entry.insert(0, "14:00")
        self.active_var.set(True)
        self.selected_user_id = None