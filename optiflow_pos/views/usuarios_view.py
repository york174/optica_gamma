# -*- coding: utf-8 -*-
"""Administración de cuentas y roles del sistema."""

import sqlite3
import tkinter as tk
from tkinter import ttk, messagebox

from optiflow_pos.config import BG, CARD, BORDER, TEXT, MUTED, EMERALD, SLATE, SLATE_LIGHT, f
from optiflow_pos.models.usuario_model import (
    listar_usuarios, crear_usuario, cambiar_rol_usuario,
    cambiar_estado_usuario, eliminar_usuario,
)
from optiflow_pos.views.login_view import RoundedButton, ModalDialog, center_window, labeled_entry, make_tree


_ROLE_LABELS = {"admin": "Administrador", "trabajador": "Empleado"}
_ROLE_VALUES = {"Administrador": "admin", "Empleado": "trabajador"}


class CrearUsuarioDialog(tk.Toplevel):
    """Formulario modal para crear cuentas."""

    def __init__(self, parent, conn, on_created):
        super().__init__(parent)
        self.parent, self.conn, self.on_created = parent, conn, on_created
        self.title("Crear usuario · OptiFlow POS")
        self.configure(bg=CARD, padx=28, pady=24)
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())

        tk.Label(self, text="Crear usuario", bg=CARD, fg=TEXT, font=f(16, "bold")).pack(anchor="w")
        tk.Label(self, text="Configura sus credenciales y permisos de acceso.",
                 bg=CARD, fg=MUTED, font=f(10)).pack(anchor="w", pady=(3, 14))

        self.v_user, self.v_password = tk.StringVar(), tk.StringVar()
        self.v_role = tk.StringVar(value="Empleado")
        box, self.ent_user = labeled_entry(self, "NOMBRE DE USUARIO (3–32 CARACTERES)", 32, self.v_user, bg=CARD)
        box.pack(fill="x", pady=(0, 10))
        tk.Label(self, text="CONTRASEÑA (MÍNIMO 8 CARACTERES)", bg=CARD, fg=MUTED,
                 font=f(9, "bold"), anchor="w").pack(fill="x")
        ttk.Entry(self, textvariable=self.v_password, show="•", style="Big.TEntry").pack(fill="x", pady=(3, 10))
        tk.Label(self, text="ROL", bg=CARD, fg=MUTED, font=f(9, "bold"), anchor="w").pack(fill="x")
        ttk.Combobox(self, textvariable=self.v_role, values=tuple(_ROLE_VALUES),
                     state="readonly", style="Big.TCombobox").pack(fill="x", pady=(3, 14))

        buttons = tk.Frame(self, bg=CARD)
        buttons.pack(fill="x")
        RoundedButton(buttons, "Crear cuenta", self.save, width=170, height=42,
                      bg=EMERALD, parent_bg=CARD).pack(side="left", padx=(0, 8))
        RoundedButton(buttons, "Cancelar", self.destroy, width=120, height=42,
                      bg=SLATE_LIGHT, hover=SLATE, parent_bg=CARD).pack(side="left")
        self.bind("<Return>", lambda _event: self.save())
        center_window(self)
        self.grab_set()
        self.ent_user.focus_set()

    def save(self):
        try:
            crear_usuario(
                self.conn, self.v_user.get(), self.v_password.get(),
                _ROLE_VALUES.get(self.v_role.get(), ""),
            )
        except ValueError as exc:
            ModalDialog(self, "Revisa los datos", str(exc), "warn")
            return
        except sqlite3.IntegrityError:
            ModalDialog(self, "Usuario existente", "Ya existe una cuenta con ese nombre.", "error")
            return
        except sqlite3.Error as exc:
            ModalDialog(self, "Error al crear usuario", str(exc), "error")
            return
        self.destroy()
        self.on_created()
        ModalDialog(self.parent, "Usuario creado", "La cuenta se creó correctamente.", "success")


class UsuariosPage(tk.Frame):
    """Panel administrativo para crear y gestionar usuarios."""

    def __init__(self, parent, app, user):
        super().__init__(parent, bg=BG, padx=32, pady=28)
        self.app, self.conn, self.user = app, app.conn, user
        self.selected_id = None

        heading = tk.Frame(self, bg=BG)
        heading.pack(fill="x", pady=(0, 18))
        title_box = tk.Frame(heading, bg=BG)
        title_box.pack(side="left", fill="x", expand=True)
        tk.Label(title_box, text="Gestión de usuarios", bg=BG, fg=TEXT,
                 font=f(22, "bold"), anchor="w").pack(fill="x")
        tk.Label(title_box, text="Crea cuentas, asigna roles y controla el acceso al sistema.",
                 bg=BG, fg=MUTED, font=f(11), anchor="w").pack(fill="x", pady=(3, 0))
        RoundedButton(heading, "＋ Crear usuario", self.create_user, width=190, height=44,
                      bg=EMERALD, parent_bg=BG, font=f(10, "bold")).pack(side="right", padx=(12, 0))

        table_box = tk.Frame(self, bg=CARD, highlightbackground=BORDER, highlightthickness=1, padx=10, pady=10)
        table_box.pack(fill="both", expand=True)
        tk.Label(table_box, text="Cuentas registradas", bg=CARD, fg=TEXT,
                 font=f(12, "bold"), anchor="w").pack(fill="x", pady=(0, 8))
        wrap, self.tree = make_tree(table_box, [
            ("usuario", "Usuario", 240, "w"),
            ("rol", "Rol", 180, "w"),
            ("estado", "Estado", 140, "center"),
        ], height=12)
        wrap.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self.on_select)

        controls = tk.Frame(self, bg=BG)
        controls.pack(fill="x", pady=(14, 0))
        role_box = tk.Frame(controls, bg=BG)
        role_box.pack(side="left")
        tk.Label(role_box, text="ROL DEL USUARIO SELECCIONADO", bg=BG, fg=MUTED,
                 font=f(8, "bold"), anchor="w").pack(fill="x")
        self.v_role = tk.StringVar()
        self.role_combo = ttk.Combobox(role_box, textvariable=self.v_role,
                                       values=tuple(_ROLE_VALUES), state="readonly", width=18)
        self.role_combo.pack(side="left", pady=(4, 0))
        RoundedButton(role_box, "Guardar rol", self.save_role, width=130, height=38,
                      bg=SLATE_LIGHT, hover=SLATE, parent_bg=BG, font=f(9, "bold")
                      ).pack(side="left", padx=(8, 0), pady=(4, 0))

        action_box = tk.Frame(controls, bg=BG)
        action_box.pack(side="right", anchor="e")
        self.btn_toggle = RoundedButton(action_box, "Suspender", self.toggle_status, width=150, height=40,
                                        bg="#d97706", hover="#b45309", parent_bg=BG, font=f(9, "bold"))
        self.btn_toggle.pack(side="left", padx=(0, 8))
        RoundedButton(action_box, "Eliminar", self.delete_user, width=120, height=40,
                      bg="#dc2626", hover="#b91c1c", parent_bg=BG, font=f(9, "bold")).pack(side="left")

        self.lbl_hint = tk.Label(self, text="Selecciona una cuenta para cambiar su rol o estado.",
                                 bg=BG, fg=MUTED, font=f(9), anchor="w")
        self.lbl_hint.pack(fill="x", pady=(8, 0))
        self.on_show()

    def on_show(self):
        self.refresh()

    def refresh(self):
        previous = self.selected_id
        children = self.tree.get_children()
        if children:
            self.tree.delete(*children)
        self.selected_id = None
        for account in listar_usuarios(self.conn):
            user_id = int(account["id"])
            self.tree.insert(
                "", "end", iid=str(user_id),
                values=(
                    account["usuario"],
                    _ROLE_LABELS.get(account["rol"], account["rol"]),
                    "Activo" if account["activo"] else "Suspendido",
                ),
            )
        if previous is not None and self.tree.exists(str(previous)):
            self.tree.selection_set(str(previous))
            self.tree.focus(str(previous))
            self.on_select()

    def on_select(self, _event=None):
        selection = self.tree.selection()
        if not selection:
            self.selected_id = None
            return
        self.selected_id = int(selection[0])
        values = self.tree.item(selection[0], "values")
        self.v_role.set(values[1])
        status = values[2]
        self.btn_toggle.set_text("Suspender" if status == "Activo" else "Reactivar")
        if self.selected_id == self.user["id"]:
            self.lbl_hint.config(text="Tu propia cuenta no se puede suspender, eliminar ni cambiar de rol.")
        else:
            self.lbl_hint.config(text="El último administrador activo siempre debe conservar acceso.")

    def create_user(self):
        CrearUsuarioDialog(self, self.conn, self.refresh)

    def save_role(self):
        if self.selected_id is None:
            ModalDialog(self, "Selecciona un usuario", "Elige una cuenta de la lista primero.", "warn")
            return
        role = _ROLE_VALUES.get(self.v_role.get())
        if role is None:
            ModalDialog(self, "Rol no válido", "Selecciona Administrador o Empleado.", "warn")
            return
        try:
            cambiar_rol_usuario(self.conn, self.selected_id, role, self.user["id"])
        except ValueError as exc:
            ModalDialog(self, "No se pudo cambiar el rol", str(exc), "warn")
            return
        except sqlite3.Error as exc:
            ModalDialog(self, "Error al cambiar el rol", str(exc), "error")
            return
        self.refresh()
        ModalDialog(self, "Rol actualizado", "El rol del usuario se actualizó.", "success")

    def toggle_status(self):
        if self.selected_id is None:
            ModalDialog(self, "Selecciona un usuario", "Elige una cuenta de la lista primero.", "warn")
            return
        values = self.tree.item(str(self.selected_id), "values")
        active = values[2] == "Activo"
        try:
            cambiar_estado_usuario(self.conn, self.selected_id, not active, self.user["id"])
        except ValueError as exc:
            ModalDialog(self, "No se pudo cambiar el estado", str(exc), "warn")
            return
        except sqlite3.Error as exc:
            ModalDialog(self, "Error al cambiar el estado", str(exc), "error")
            return
        self.refresh()
        ModalDialog(self, "Estado actualizado",
                    "La cuenta fue suspendida." if active else "La cuenta fue reactivada.", "success")

    def delete_user(self):
        if self.selected_id is None:
            ModalDialog(self, "Selecciona un usuario", "Elige una cuenta de la lista primero.", "warn")
            return
        values = self.tree.item(str(self.selected_id), "values")
        username = values[0]
        if not messagebox.askyesno(
            "Eliminar usuario",
            f"¿Seguro que deseas eliminar la cuenta «{username}»? Esta acción no se puede deshacer.",
            parent=self,
        ):
            return
        try:
            eliminar_usuario(self.conn, self.selected_id, self.user["id"])
        except ValueError as exc:
            ModalDialog(self, "No se pudo eliminar", str(exc), "warn")
            return
        except sqlite3.Error as exc:
            ModalDialog(self, "Error al eliminar usuario", str(exc), "error")
            return
        self.refresh()
        ModalDialog(self, "Usuario eliminado", f"La cuenta «{username}» fue eliminada.", "success")
