import os
import shutil
import subprocess
import threading
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog
from tkinter.scrolledtext import ScrolledText
from PIL import Image, ImageTk

# ------------------------- PATHS -------------------------

# NOT: '__file__' yerine 'file' değişkeni orijinal koddaki gibi bırakılmıştır, 
# bu kod parçası bir dosyadan çalıştırılırken sorun çıkarabilir.
ROOT = os.path.dirname(os.path.abspath(file))
ICONS = os.path.join(ROOT, "Icons")
LUA = os.path.join(ROOT, "Lua")
PROJECTS = os.path.join(ROOT, "Projects")

os.makedirs(PROJECTS, exist_ok=True)
os.makedirs(ICONS, exist_ok=True)
os.makedirs(LUA, exist_ok=True)


# ------------------------- MAIN APP -------------------------

class LuaIDE(tk.Tk):
    def __init__(self):
        super().init()
        self.title("LuaHill IDE")
        self.geometry("1300x700")

        self.current_file = None
        self.icons = {}             # keep references to PhotoImage objects
        self.run_in_external = False

        self._load_default_icons()
        self._make_top_bar()
        self._make_layout()
        self.load_tree()

        self.bind_all("<Control-s>", lambda e: self.save_file())

    # ------------------- ICONS -------------------

    def _load_default_icons(self):
        # Try to load a set of default icons. Missing files won't crash the app.
        for name, size in (("run.png", 32), ("trash.png", 32), ("folder.png", 16), ("file.png", 16), ("save.png", 32)):
            self.icons[name] = self.load_icon(name, size)

    def load_icon(self, name, size):
        path = os.path.join(ICONS, name)
        try:
            img = Image.open(path).convert("RGBA").resize((size, size), Image.LANCZOS)
            return ImageTk.PhotoImage(img)
        except Exception:
            return None

    # ------------------- UI -------------------

    def _make_top_bar(self):
        top = tk.Frame(self, height=48)
        top.pack(fill="x")

        btn_run = tk.Button(top, image=self.icons.get("run.png"), text="Run", compound="left", command=self.run_code)
        btn_run.pack(side="right", padx=6, pady=6)

        btn_save = tk.Button(top, image=self.icons.get("save.png"), text="Save", compound="left", command=self.save_file)
        btn_save.pack(side="right", padx=6, pady=6)

        btn_trash = tk.Button(top, image=self.icons.get("trash.png"), text="Delete", compound="left", command=self.delete_item)
        btn_trash.pack(side="right", padx=6, pady=6)

        # Run mode checkbox
        self.run_mode_var = tk.BooleanVar(value=self.run_in_external)
        chk = tk.Checkbutton(top, text="External console", variable=self.run_mode_var, command=self._toggle_run_mode)
        chk.pack(side="right", padx=10)

        # Menu
        m = tk.Menu(self)
        file_m = tk.Menu(m, tearoff=0)
        file_m.add_command(label="New Lua File", command=self.new_file)
        file_m.add_command(label="New Folder", command=self.new_folder)
        file_m.add_separator()
        file_m.add_command(label="Open Lua executable...", command=self.choose_lua_executable)
        m.add_cascade(label="File", menu=file_m)
        self.config(menu=m)

    def _toggle_run_mode(self):
        self.run_in_external = bool(self.run_mode_var.get())

    def _make_layout(self):
        main = tk.Frame(self)
        main.pack(fill="both", expand=True)

        # Left: file tree
        left = tk.Frame(main, width=300)
        left.pack(side="left", fill="y")

        self.tree = ttk.Treeview(left)
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<Double-1>", self._on_tree_double)
        self.tree.bind("<Button-3>", self._on_tree_right_click)

        scrollbar = ttk.Scrollbar(left, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")

        # Right: code editor
        right = tk.Frame(main)
        right.pack(side="left", fill="both", expand=True)
        self.editor = ScrolledText(right, font=("Consolas", 12), undo=True)
        self.editor.pack(fill="both", expand=True)

        # Status bar
        self.status = tk.Label(self, text="", anchor="w")
        self.status.pack(fill="x")

    # ------------------- TREE -------------------

    def load_tree(self):
        self.tree.delete(*self.tree.get_children())

        def walk(dir_path, parent=""):
            try:
                entries = sorted(os.listdir(dir_path), key=lambda x: (not os.path.isdir(os.path.join(dir_path, x)), x.lower()))
            except PermissionError:
                return
            for name in entries:
                path = os.path.join(dir_path, name)
                is_dir = os.path.isdir(path)
                icon = self.icons.get("folder.png") if is_dir else self.icons.get("file.png")
                if icon is not None:
                    node = self.tree.insert(parent, "end", text=name, values=[path], image=icon)
                else:
                    node = self.tree.insert(parent, "end", text=name, values=[path])
                if is_dir:
                    # insert a dummy child so the folder shows expandable arrow (only if non-empty)
                    try:
                        if any(os.listdir(path)):
                            self.tree.insert(node, "end", text="__dummy__")
                    except Exception:
                        pass

        walk(PROJECTS)

    def _on_tree_double(self, event):
        item = self.tree.focus()
        if not item:
            return
        path = self.tree.item(item, "values")[0]
        if os.path.isdir(path):
            # expand/collapse and populate on demand
            children = self.tree.get_children(item)
            if len(children) == 1 and self.tree.item(children[0], "text") == "__dummy__":
                # remove dummy and populate
                self.tree.delete(children[0])
                self._populate_dir(item, path)
                self.tree.item(item, open=True)
                return
            # toggle open state
            is_open = self.tree.item(item, "open")
            self.tree.item(item, open=not is_open)
            return
        # open file
        self.open_file(item)

    def _populate_dir(self, parent_item, dir_path):
        try:
            entries = sorted(os.listdir(dir_path), key=lambda x: (not os.path.isdir(os.path.join(dir_path, x)), x.lower()))
        except PermissionError:
            return
        for name in entries:
            path = os.path.join(dir_path, name)
            is_dir = os.path.isdir(path)
            icon = self.icons.get("folder.png") if is_dir else self.icons.get("file.png")
            if icon is not None:
                node = self.tree.insert(parent_item, "end", text=name, values=[path], image=icon)
            else:
                node = self.tree.insert(parent_item, "end", text=name, values=[path])
            if is_dir:
                try:
                    if any(os.listdir(path)):
                        self.tree.insert(node, "end", text="__dummy__")
                except Exception:
                    pass

    def _on_tree_right_click(self, event):
        item = self.tree.identify_row(event.y)
        if not item:
            # context menu for root area
            menu = tk.Menu(self, tearoff=0)
            menu.add_command(label="New Lua File", command=self.new_file)
            menu.add_command(label="New Folder", command=self.new_folder)
            menu.post(event.x_root, event.y_root)
            return

        path = self.tree.item(item, "values")[0]
        menu = tk.Menu(self, tearoff=0)
        if os.path.isdir(path):
            menu.add_command(label="New Lua File", command=lambda: self.new_file(parent_path=path))
            menu.add_command(label="New Folder", command=lambda: self.new_folder(parent_path=path))
        menu.add_command(label="Rename", command=lambda: self.rename_item(item))
        menu.add_command(label="Delete", command=lambda: self.delete_item(item))
        if os.path.isfile(path):
            menu.add_command(label="Open", command=lambda: self.open_file(item))
        menu.post(event.x_root, event.y_root)

    # ------------------- FILE ACTIONS -------------------

    def new_file(self, parent_path=None):
        name = simpledialog.askstring("New File", "File name (without extension):")
        if not name:
            return
        if not name.endswith(".lua"):
            name += ".lua"
        base = parent_path if parent_path else PROJECTS
        path = os.path.join(base, name)
        if os.path.exists(path):
            messagebox.showerror("Error", "File already exists.")
            return
        try:
            open(path, "w", encoding="utf-8").close()
        except Exception as e:
            messagebox.showerror("Error", f"Could not create file:\n{e}")
            return
        self.load_tree()

    def new_folder(self, parent_path=None):
        name = simpledialog.askstring("New Folder", "Folder name:")
        if not name:
            return
        base = parent_path if parent_path else PROJECTS
        path = os.path.join(base, name)
        try:
            os.makedirs(path, exist_ok=True)
        except Exception as e:
            messagebox.showerror("Error", f"Could not create folder:\n{e}")
            return
        self.load_tree()

    def rename_item(self, item):
        old_path = self.tree.item(item, "values")[0]
        old_name = os.path.basename(old_path)
        new_name = simpledialog.askstring("Rename", "New name:", initialvalue=old_name)
        if not new_name:
            return
        new_path = os.path.join(os.path.dirname(old_path), new_name)
        try:
            os.rename(old_path, new_path)
        except Exception as e:
            messagebox.showerror("Error", f"Could not rename:\n{e}")
            return
        self.load_tree()

    def delete_item(self, item=None):
        # item may be None if called from top bar -> use current selection
        if item is None:
            item = self.tree.focus()
            if not item:
                messagebox.showerror("Error", "No item selected.")
                return
        path = self.tree.item(item, "values")[0]
        if not os.path.exists(path):
            messagebox.showerror("Error", "Selected path does not exist.")
            self.load_tree()
            return
        if os.path.isdir(path):
            if not messagebox.askyesno("Confirm", f"Delete folder and all contents?\n{path}"):
                return
            try:
                shutil.rmtree(path)
            except Exception as e:
                messagebox.showerror("Error", f"Could not delete folder:\n{e}")
                return
        else:
            if not messagebox.askyesno("Confirm", f"Delete file?\n{path}"):
                return
            try:
                os.remove(path)
            except Exception as e:
                messagebox.showerror("Error", f"Could not delete file:\n{e}")
                return
            # if deleting current open file, clear editor
            if self.current_file == path:
                self.current_file = None
                self.editor.delete("1.0", tk.END)
        self.load_tree()

    # ------------------- OPEN / SAVE -------------------

    def open_file(self, item):
        path = self.tree.item(item, "values")[0]
        if os.path.isdir(path):
            return
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
        except Exception as e:
            messagebox.showerror("Error", f"Could not read file:\n{e}")
            return
        self.current_file = path
        self.editor.delete("1.0", tk.END)
        self.editor.insert("1.0", content)
        self.status.config(text=f"Opened: {path}")

    def save_file(self):
        if not self.current_file:
            # if no current file, ask for location under selected folder or root
            sel = self.tree.focus()
            base = PROJECTS
            if sel:
                sel_path = self.tree.item(sel, "values")[0]
                if os.path.isdir(sel_path):
                    base = sel_path
                else:
                    base = os.path.dirname(sel_path)
            name = simpledialog.askstring("Save As", "File name (include .lua):")
            if not name:
                return
            if not name.endswith(".lua"):
                name += ".lua"
            path = os.path.join(base, name)
            self.current_file = path
        try:
            with open(self.current_file, "w", encoding="utf-8") as f:
                f.write(self.editor.get("1.0", tk.END))
        except Exception as e:
            messagebox.showerror("Error", f"Could not save file:\n{e}")
            return
        self.status.config(text=f"Saved: {self.current_file}")
        self.load_tree()

    # ------------------- RUN -------------------

    def choose_lua_executable(self):
        path = filedialog.askopenfilename(title="Select Lua executable", filetypes=[("Executables", "*.exe;*")])
        if not path:
            return
        try:
            os.makedirs(LUA, exist_ok=True)
            dest = os.path.join(LUA, os.path.basename(path))
            # don't overwrite if same path
            if os.path.abspath(path) != os.path.abspath(dest):
                shutil.copy2(path, dest)
            messagebox.showinfo("Ok", f"Lua executable copied to: {dest}")
        except Exception as e:
            messagebox.showerror("Error", f"Could not copy executable:\n{e}")

    def run_code(self):
        if not self.current_file:
            messagebox.showerror("Error", "No Lua file selected or saved.")
            return
        # save before run
        self.save_file()

        # run in separate thread to keep UI responsive
        t = threading.Thread(target=self._run_and_show_output, daemon=True)
        t.start()

    def _find_lua_executable(self):
        # Prefer a lua54.exe in LUA folder
        candidates = []
        exe_name = "lua54.exe" if os.name == "nt" else "lua"
        path1 = os.path.join(LUA, exe_name)
        if os.path.isfile(path1):
            candidates.append(path1)
        # accept any executable in LUA folder
        try:
            for f in os.listdir(LUA):
                full = os.path.join(LUA, f)
                if os.path.isfile(full) and os.access(full, os.X_OK):
                    candidates.append(full)
        except Exception:
            pass
        # check PATH
        which = shutil.which("lua") or shutil.which("lua5.4") or shutil.which("lua54")
        if which:
            candidates.append(which)
        return candidates[0] if candidates else None

    def _run_and_show_output(self):
        lua_exe = self._find_lua_executable()
        if not lua_exe:
            self.after(0, lambda: messagebox.showerror("Error", f"Lua executable not found.\nPut lua into {LUA} or in PATH."))
            return

        cmd = [lua_exe, self.current_file]

        if self.run_in_external and os.name == "nt":
            # open external console on Windows and keep it open after execution
            full_cmd = f'"{lua_exe}" "{self.current_file}" & pause'
            try:
                subprocess.Popen(['cmd', '/k', full_cmd], creationflags=subprocess.CREATE_NEW_CONSOLE)
                return
            except Exception as e:
                self.after(0, lambda: messagebox.showerror("Error", f"Could not open external console:\n{e}"))
                return
        elif self.run_in_external and os.name != "nt":
            # for non-windows, try to open x-terminal-emulator or gnome-terminal, konsole, etc.
            terminal_cmds = [
                ["x-terminal-emulator", "-e", lua_exe, self.current_file],
                ["gnome-terminal", "--", lua_exe, self.current_file],
                ["konsole", "-e", lua_exe, self.current_file],
                ["xterm", "-e", lua_exe, self.current_file],
            ]
            for tcmd in terminal_cmds:
                try:
                    subprocess.Popen(tcmd)
                    return
                except Exception:
                    continue
            # fallback: show error
            self.after(0, lambda: messagebox.showerror("Error", "Could not open external terminal on this platform."))
            return

        # run and capture output
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            out = proc.stdout or ""
            err = proc.stderr or ""
            rc = proc.returncode
        except subprocess.TimeoutExpired:
            out = ""
            err = "Execution timed out."
            rc = -1
        except Exception as e:
            out = ""
            err = f"Execution failed: {e}"
            rc = -1

        # show output in a new window on the main thread
        def show():
            win = tk.Toplevel(self)
            win.title(f"Lua Output - {os.path.basename(self.current_file)} (rc={rc})")
            txt = ScrolledText(win, width=100, height=30, font=("Consolas", 11))
            txt.pack(fill="both", expand=True)
            if out:
                txt.insert("end", out)
            if err:
                if out:
                    txt.insert("end", "\n\n--- STDERR ---\n")
                txt.insert("end", err)
            txt.configure(state="disabled")
        self.after(0, show)

# ------------------- RUN APP -------------------

if __name__ == "__main__":
    app = LuaIDE()
    app.mainloop()