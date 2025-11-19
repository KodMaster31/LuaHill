import os
import shutil
import subprocess
import threading
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog
from tkinter.scrolledtext import ScrolledText
from PIL import Image, ImageTk

# ------------------------- GLOBAL PATHS -------------------------

# Çalışan scriptin dizinini ROOT olarak kullan
# Not: __file__ yerine daha güvenli bir yöntemle ROOT'u belirliyoruz.
# Ancak bu kod parçası bir modül içinde çalışıyorsa __file__ kullanılmalı.
# Şu anki varsayım, dosyanın bulunduğu dizin proje köküdür.
# Eğer tam bir .py dosyası olsaydı 'os.path.abspath(__file__)' kullanılırdı.
# Şu anki haliyle kodun çalıştığı dizini alıyoruz:
ROOT = os.getcwd() 

ICONS = os.path.join(ROOT, "Icons")
LUA_BIN = os.path.join(ROOT, "LuaBin") # 'LUA' yerine 'LUA_BIN' daha açıklayıcı
PROJECTS = os.path.join(ROOT, "Projects")

# Gerekli klasörleri oluştur
os.makedirs(PROJECTS, exist_ok=True)
os.makedirs(ICONS, exist_ok=True)
os.makedirs(LUA_BIN, exist_ok=True)


# ------------------------- MAIN APPLICATION -------------------------

class LuaIDE(tk.Tk):
    """LuaHill IDE ana uygulaması."""
    def __init__(self):
        super().__init__()
        self.title("LuaHill IDE - Blok Evren")
        self.geometry("1300x700")

        # --- Durum Değişkenleri ---
        self.current_file = None
        self.icons = {}             # PhotoImage referanslarını tutar
        self.run_in_external = False
        self.lua_exe_path = None    # Seçilen Lua executable yolu

        self._load_default_icons()
        self._make_top_bar()
        self._make_layout()
        self.load_tree(PROJECTS) # PROJECTS klasörünü kök olarak yükle

        # Klavye kısayolları
        self.bind_all("<Control-s>", lambda e: self.save_file())
        self.bind_all("<F5>", lambda e: self.run_code())
        self.protocol("WM_DELETE_WINDOW", self._on_closing)

    def _on_closing(self):
        # Uygulama kapatılırken çalışacak temizleme kodları buraya eklenebilir
        self.destroy()

    # ------------------- ICONS -------------------
    def _load_default_icons(self):
        """Varsayılan ikon setini yükler."""
        icon_specs = (
            ("run.png", 32), ("trash.png", 32), ("folder.png", 16),
            ("file.png", 16), ("save.png", 32)
        )
        for name, size in icon_specs:
            self.icons[name] = self._load_icon(name, size)

    def _load_icon(self, name, size):
        """Belirtilen boyutta bir ikonu yükler ve döndürür."""
        path = os.path.join(ICONS, name)
        try:
            # Image.LANCZOS artık PIL'de Image.Resampling.LANCZOS olarak kullanılır
            img = Image.open(path).convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)
            return ImageTk.PhotoImage(img)
        except Exception:
            # İkon yüklenemezse None döndür
            return None

    # ------------------- UI -------------------
    def _make_top_bar(self):
        """Üstteki buton ve menü çubuğunu oluşturur."""
        top = tk.Frame(self, height=48, bd=1, relief=tk.RAISED)
        top.pack(fill="x")

        # Butonlar
        btn_run = tk.Button(top, image=self.icons.get("run.png"), text="Run (F5)", compound="left", command=self.run_code)
        btn_run.pack(side="left", padx=6, pady=6) # Butonları sola aldım

        btn_save = tk.Button(top, image=self.icons.get("save.png"), text="Save (Ctrl+S)", compound="left", command=self.save_file)
        btn_save.pack(side="left", padx=6, pady=6)

        btn_trash = tk.Button(top, image=self.icons.get("trash.png"), text="Delete", compound="left", command=self.delete_item)
        btn_trash.pack(side="left", padx=6, pady=6)
        
        # Çalıştırma Modu Checkbox'ı
        self.run_mode_var = tk.BooleanVar(value=self.run_in_external)
        chk = tk.Checkbutton(top, text="External Console", variable=self.run_mode_var, command=self._toggle_run_mode)
        chk.pack(side="left", padx=10)

        # Menü
        m = tk.Menu(self)
        file_m = tk.Menu(m, tearoff=0)
        file_m.add_command(label="New Lua File", command=self.new_file)
        file_m.add_command(label="New Folder", command=self.new_folder)
        file_m.add_separator()
        file_m.add_command(label="Open Lua Executable...", command=self.choose_lua_executable)
        file_m.add_separator()
        file_m.add_command(label="Exit", command=self._on_closing)
        m.add_cascade(label="File", menu=file_m)
        self.config(menu=m)

    def _toggle_run_mode(self):
        """Harici konsol modunu ayarlar."""
        self.run_in_external = bool(self.run_mode_var.get())

    def _make_layout(self):
        """Ana pencere düzenini (Treeview, Editor) oluşturur."""
        main = tk.PanedWindow(self, orient=tk.HORIZONTAL, sashrelief=tk.RAISED) # PanedWindow kullanmak daha iyi
        main.pack(fill="both", expand=True)

        # Sol: Dosya Ağacı (Treeview)
        left = tk.Frame(main, width=300)
        main.add(left)

        # Treeview'ı ve Scrollbar'ı Frame içine yerleştirme
        tree_frame = tk.Frame(left)
        tree_frame.pack(fill="both", expand=True)

        self.tree = ttk.Treeview(tree_frame)
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<Double-1>", self._on_tree_double)
        self.tree.bind("<Button-3>", self._on_tree_right_click)

        scrollbar = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        
        # Sağ: Kod Editörü
        right = tk.Frame(main)
        main.add(right) # PanedWindow'a ekle

        self.editor = ScrolledText(right, font=("Consolas", 12), undo=True, tabstyle="word")
        self.editor.pack(fill="both", expand=True)

        # Durum Çubuğu
        self.status = tk.Label(self, text="Ready", anchor="w", bd=1, relief=tk.SUNKEN)
        self.status.pack(fill="x")

    # ------------------- TREE -------------------
    def load_tree(self, root_dir):
        """Verilen dizindeki dosya ağacını yükler."""
        self.tree.delete(*self.tree.get_children())

        # Kök düğüm (Proje Klasörü)
        root_node = self.tree.insert("", "end", text=os.path.basename(root_dir), values=[root_dir], image=self.icons.get("folder.png"), open=True)
        self._populate_dir(root_node, root_dir)

    def _on_tree_double(self, event):
        """Treeview'da çift tıklama olayını yönetir."""
        item = self.tree.focus()
        if not item:
            return
        path = self.tree.item(item, "values")[0]
        
        if os.path.isdir(path):
            # Klasör: Genişlet/Daralt
            children = self.tree.get_children(item)
            # Dummy child varsa ve açıksa, içeriği yükle
            if children and self.tree.item(children[0], "text") == "__dummy__":
                self.tree.delete(children[0])
                self._populate_dir(item, path)
                self.tree.item(item, open=True)
            elif self.tree.item(item, "open"):
                self.tree.item(item, open=False)
            else:
                self.tree.item(item, open=True)
            return
            
        # Dosya: Aç
        self.open_file(item)

    def _populate_dir(self, parent_item, dir_path):
        """Bir klasörün içeriğini Treeview'a yükler."""
        try:
            # Klasörler önce, sonra dosyalar, hepsi alfabetik
            entries = sorted(os.listdir(dir_path), 
                             key=lambda x: (not os.path.isdir(os.path.join(dir_path, x)), x.lower()))
        except PermissionError:
            return
            
        for name in entries:
            path = os.path.join(dir_path, name)
            # Gizli dosyaları/klasörleri atla
            if name.startswith('.'):
                continue

            is_dir = os.path.isdir(path)
            icon_key = "folder.png" if is_dir else "file.png"
            icon = self.icons.get(icon_key)
            
            node = self.tree.insert(parent_item, "end", text=name, values=[path], image=icon)
            
            if is_dir:
                # Klasörün genişletilebilir okunu göstermek için dummy child ekle
                try:
                    if any(f for f in os.listdir(path) if not f.startswith('.')):
                        self.tree.insert(node, "end", text="__dummy__")
                except Exception:
                    pass

    def _on_tree_right_click(self, event):
        """Treeview'da sağ tıklama menüsünü açar."""
        item = self.tree.identify_row(event.y)
        menu = tk.Menu(self, tearoff=0)
        
        if not item:
            # Kök alanına sağ tık
            menu.add_command(label="New Lua File", command=self.new_file)
            menu.add_command(label="New Folder", command=self.new_folder)
        else:
            # Öğe üzerine sağ tık
            path = self.tree.item(item, "values")[0]
            if os.path.isdir(path):
                menu.add_command(label="New Lua File", command=lambda: self.new_file(parent_path=path))
                menu.add_command(label="New Folder", command=lambda: self.new_folder(parent_path=path))
                menu.add_separator()
            
            if os.path.isfile(path):
                menu.add_command(label="Open", command=lambda: self.open_file(item))
                menu.add_separator()

            menu.add_command(label="Rename", command=lambda: self.rename_item(item))
            menu.add_command(label="Delete", command=lambda: self.delete_item(item))
            
        menu.post(event.x_root, event.y_root)

    # ------------------- FILE ACTIONS -------------------
    def new_file(self, parent_path=None):
        """Yeni Lua dosyası oluşturur."""
        name = simpledialog.askstring("New File", "File name (without extension):")
        if not name:
            return
        if not name.endswith(".lua"):
            name += ".lua"
        
        base = parent_path if parent_path else PROJECTS
        path = os.path.join(base, name)
        
        # Hata kontrolü ve dosya oluşturma
        if os.path.exists(path):
            messagebox.showerror("Error", "File already exists.")
            return
        try:
            open(path, "w", encoding="utf-8").close()
            self.load_tree(PROJECTS) # Ağacı yeniden yükle
        except Exception as e:
            messagebox.showerror("Error", f"Could not create file:\n{e}")

    def new_folder(self, parent_path=None):
        """Yeni klasör oluşturur."""
        name = simpledialog.askstring("New Folder", "Folder name:")
        if not name:
            return
        
        base = parent_path if parent_path else PROJECTS
        path = os.path.join(base, name)
        
        try:
            os.makedirs(path, exist_ok=True)
            self.load_tree(PROJECTS) # Ağacı yeniden yükle
        except Exception as e:
            messagebox.showerror("Error", f"Could not create folder:\n{e}")

    def rename_item(self, item):
        """Seçili öğeyi yeniden adlandırır."""
        old_path = self.tree.item(item, "values")[0]
        old_name = os.path.basename(old_path)
        new_name = simpledialog.askstring("Rename", "New name:", initialvalue=old_name)
        if not new_name or new_name == old_name:
            return
            
        new_path = os.path.join(os.path.dirname(old_path), new_name)
        try:
            os.rename(old_path, new_path)
            self.load_tree(PROJECTS) # Ağacı yeniden yükle
        except Exception as e:
            messagebox.showerror("Error", f"Could not rename:\n{e}")

    def delete_item(self, item=None):
        """Seçili dosya veya klasörü siler."""
        # item'i üst çubuktan çağrıldıysa seçili öğeden al
        if item is None:
            item = self.tree.focus()
            if not item:
                messagebox.showerror("Error", "No item selected.")
                return
                
        path = self.tree.item(item, "values")[0]
        if not os.path.exists(path):
            messagebox.showerror("Error", "Selected path does not exist.")
            self.load_tree(PROJECTS)
            return
        
        # Onay ve Silme İşlemi
        is_dir = os.path.isdir(path)
        confirm_msg = f"Delete folder and all contents?\n{path}" if is_dir else f"Delete file?\n{path}"
        
        if not messagebox.askyesno("Confirm Deletion", confirm_msg):
            return
            
        try:
            if is_dir:
                shutil.rmtree(path)
            else:
                os.remove(path)
                if self.current_file == path:
                    self.current_file = None
                    self.editor.delete("1.0", tk.END)
        except Exception as e:
            messagebox.showerror("Error", f"Could not delete:\n{e}")
            return
            
        self.load_tree(PROJECTS) # Ağacı yeniden yükle

    # ------------------- OPEN / SAVE -------------------
    def open_file(self, item):
        """Seçili dosyayı editöre yükler."""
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
        self.status.config(text=f"Opened: {os.path.basename(path)} ({path})")

    def save_file(self):
        """Açık olan dosyayı kaydeder veya 'Farklı Kaydet' işlevi yapar."""
        if not self.current_file:
            # Yeni dosya olarak kaydetme mantığı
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
                # Sondaki fazla yeni satırı kaldır
                content = self.editor.get("1.0", tk.END)
                if content.endswith('\n'):
                    content = content[:-1]
                f.write(content)
        except Exception as e:
            messagebox.showerror("Error", f"Could not save file:\n{e}")
            return
            
        self.status.config(text=f"Saved: {os.path.basename(self.current_file)} ({self.current_file})")
        self.load_tree(PROJECTS) # Yeni dosyayı göstermek için ağacı yenile

    # ------------------- RUN -------------------
    def choose_lua_executable(self):
        """Kullanıcının Lua yorumlayıcısını seçmesini sağlar ve LuaBin'e kopyalar."""
        path = filedialog.askopenfilename(title="Select Lua executable", filetypes=[("Executables", "*.exe;*"), ("All Files", "*.*")])
        if not path:
            return
            
        exe_name = os.path.basename(path)
        dest = os.path.join(LUA_BIN, exe_name)
        
        try:
            # Aynı dosyaysa kopyalamaya gerek yok
            if os.path.abspath(path) != os.path.abspath(dest):
                shutil.copy2(path, dest)
                
            self.lua_exe_path = dest
            messagebox.showinfo("Success", f"Lua executable set to: {self.lua_exe_path}")
        except Exception as e:
            messagebox.showerror("Error", f"Could not copy or set executable:\n{e}")

    def run_code(self):
        """Seçili dosyayı kaydeder ve yeni bir thread'de çalıştırır."""
        if not self.current_file:
            messagebox.showerror("Error", "No Lua file selected or saved to run.")
            return
            
        # Çalıştırmadan önce kaydet
        self.save_file()

        # Thread'de çalıştırma
        t = threading.Thread(target=self._run_and_show_output, daemon=True)
        t.start()

    def _find_lua_executable(self):
        """Lua yorumlayıcısını LUA_BIN klasöründe veya PATH'te arar."""
        
        # 1. Kullanıcı tarafından seçilmiş yol
        if self.lua_exe_path and os.path.isfile(self.lua_exe_path):
             return self.lua_exe_path
        
        candidates = []
        
        # 2. LUA_BIN klasöründeki tüm yürütülebilir dosyalar
        try:
            for f in os.listdir(LUA_BIN):
                full = os.path.join(LUA_BIN, f)
                if os.path.isfile(full) and os.access(full, os.X_OK):
                    candidates.append(full)
        except Exception:
            pass
            
        # 3. PATH'teki yaygın isimler
        which = shutil.which("lua") or shutil.which("lua5.4") or shutil.which("lua54")
        if which:
            candidates.append(which)
            
        return candidates[0] if candidates else None

    def _run_and_show_output(self):
        """Lua kodunu çalıştırır ve çıktıyı gösterir."""
        lua_exe = self._find_lua_executable()
        if not lua_exe:
            self.after(0, lambda: messagebox.showerror("Error", f"Lua executable not found.\nUse 'File -> Open Lua Executable...' or put 'lua.exe' into {LUA_BIN}."))
            return

        # Lua çalıştırılabilir dosyasının dizinini DLL'ler için CWD olarak ayarla
        lua_dir = os.path.dirname(lua_exe) 
        
        cmd = [lua_exe, os.path.basename(self.current_file)] # Çalışma dizini değişeceği için dosya adını kullan
        
        # Harici konsolda çalıştırma
        if self.run_in_external:
            # Windows'ta harici konsolu açık tutma
            if os.name == "nt":
                full_cmd = f'"{lua_exe}" "{os.path.basename(self.current_file)}" & pause'
                try:
                    subprocess.Popen(['cmd', '/k', full_cmd], cwd=lua_dir, creationflags=subprocess.CREATE_NEW_CONSOLE)
                    return
                except Exception as e:
                    self.after(0, lambda: messagebox.showerror("Error", f"Could not open external console:\n{e}"))
                    return
            # Linux/Mac'te harici terminal
            else:
                terminal_cmds = [ # Mevcut kodundaki terminal komutları
                    ["x-terminal-emulator", "-e", lua_exe, self.current_file],
                    ["gnome-terminal", "--", lua_exe, self.current_file],
                    ["konsole", "-e", lua_exe, self.current_file],
                ]
                for tcmd in terminal_cmds:
                    try:
                        subprocess.Popen(tcmd, cwd=lua_dir)
                        return
                    except Exception:
                        continue
                self.after(0, lambda: messagebox.showerror("Error", "Could not open external terminal on this platform."))
                return

        # Dahili çıktıyı yakalama (run and capture output)
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30, cwd=lua_dir, encoding="utf-8")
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

        # Çıktıyı ana thread'de yeni bir pencerede göster
        def show():
            win = tk.Toplevel(self)
            win.title(f"Lua Output - {os.path.basename(self.current_file)} (rc={rc})")
            txt = ScrolledText(win, width=100, height=30, font=("Consolas", 11), bg="#1E1E1E", fg="#00FF00")
            txt.pack(fill="both", expand=True)
            
            # Çıktı ve Hata (STDERR) ekleme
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