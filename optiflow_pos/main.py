# -*- coding: utf-8 -*-
"""
OptiFlow POS – Punto de entrada principal.
Instancia la ventana raíz de Tkinter y coordina el ciclo de vida de la aplicación.

Python 3.9+  |  Dependencias: Pillow (opcional, solo para el logo)  ->  pip install pillow
Usuarios de prueba:  admin / admin123   |   empleado / venta123

Ejecutar:  python -m optiflow_pos.main
"""

import tkinter as tk

from optiflow_pos.config import SOFTWARE_NAME, LOGIN_SIZE, MAIN_SIZE, MAIN_MIN_SIZE, f
from optiflow_pos.database import obtener_conexion
from optiflow_pos.models.usuario_model import crear_tabla_usuarios, seed_usuarios
from optiflow_pos.models.paciente_model import crear_tablas_pacientes, seed_pacientes
from optiflow_pos.models.venta_model import crear_tabla_boletas
from optiflow_pos.models.configuracion_model import crear_tabla_configuracion, inicializar_configuracion
from optiflow_pos.views.login_view import LoginFrame, center_window, configure_styles


class App(tk.Tk):
    """Controlador principal de la aplicación."""

    def __init__(self):
        super().__init__()
        self.title(SOFTWARE_NAME)

        # Conexión centralizada: todos los módulos comparten self.conn
        self.conn = obtener_conexion()

        # Inicializar esquema y datos semilla
        crear_tabla_usuarios(self.conn)
        crear_tablas_pacientes(self.conn)
        crear_tabla_boletas(self.conn)
        crear_tabla_configuracion(self.conn)
        seed_usuarios(self.conn)
        seed_pacientes(self.conn)
        inicializar_configuracion(self.conn)

        # Estilos TTK globales
        configure_styles(self)
        self.option_add("*Font", f(11))

        self.frame = None
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.show_login()

    def _swap(self, new_frame):
        """Reemplaza el frame actual por uno nuevo."""
        if self.frame is not None:
            self.frame.destroy()
        self.frame = new_frame
        self.frame.pack(fill="both", expand=True)

    def show_login(self):
        """Muestra la pantalla de inicio de sesión."""
        self.title(f"Iniciar sesión · {SOFTWARE_NAME}")
        self.minsize(0, 0)
        self._swap(LoginFrame(self))
        w, h = LOGIN_SIZE
        self.geometry(f"{w}x{h}")
        center_window(self, w, h)

    def show_main(self, user):
        """Muestra el shell principal tras autenticación exitosa."""
        try:
            from optiflow_pos.views.ventas_view import MainShell
            self.title(f"{SOFTWARE_NAME} · {user['usuario']} ({user['rol']})")
            shell = MainShell(self, user)
            self._swap(shell)
            screen_w, screen_h = self.winfo_screenwidth(), self.winfo_screenheight()
            w = min(MAIN_SIZE[0], max(800, screen_w - 20))
            h = min(MAIN_SIZE[1], max(500, screen_h - 80))
            self.minsize(min(MAIN_MIN_SIZE[0], w), min(MAIN_MIN_SIZE[1], h))
            self.geometry(f"{w}x{h}")
            center_window(self, w, h)
        except Exception as e:
            import traceback
            import tkinter.messagebox as mb
            err = traceback.format_exc()
            print("ERROR AL CARGAR MAIN SHELL:\n", err)
            mb.showerror("Error al cargar pantalla", f"Ocurrió un error al cargar la vista:\n\n{err}")

    def on_close(self):
        """Cierra la conexión y destruye la ventana."""
        try:
            self.conn.close()
        except Exception:
            pass
        self.destroy()


if __name__ == "__main__":
    App().mainloop()
