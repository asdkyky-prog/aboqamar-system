import os, sys, time, json, uuid, base64, requests, threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime, timedelta

try:
    import pyttsx3
    import winsound
    TTS_AVAILABLE = True
except ImportError:
    TTS_AVAILABLE = False

SERVER_URL = "http://localhost:5000"
FREE_TRIAL_DAYS = 3
POLL_INTERVAL = 8
MAX_FILE_SIZE_MB = 500

ALLOWED_EXTENSIONS = {'zip', 'rar', 'bin', 'txt', 'xml', 'json', 'jpg', 'jpeg', 'png', 'gif', 'webp', 'mp4', 'mkv', 'avi', 'mov', 'pdf', 'doc', 'docx', 'xls', 'xlsx'}

if getattr(sys, 'frozen', False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

PROFILE_FILE = os.path.join(BASE_DIR, "profile.json")
LICENSE_FILE = os.path.join(BASE_DIR, ".license.dat")
UPDATES_DIR = os.path.join(BASE_DIR, "تحديثات AboQamar")
RECEIVED_FILES_DIR = os.path.join(BASE_DIR, "ملفات مستلمة")

BG = "#0f172a"
CARD = "#1e293b"
ACCENT = "#334155"
PRIMARY = "#3b82f6"
SUCCESS = "#22c55e"
DANGER = "#ef4444"
WARNING = "#eab308"
TEXT = "#f8fafc"
SUBTEXT = "#94a3b8"
INPUT_BG = "#0f172a"

def get_device_id():
    try:
        mac = uuid.getnode()
        return f"AQ-{mac:012X}"
    except:
        return "AQ-UNKNOWN"

def get_file_type(filename):
    ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
    if ext in ['jpg', 'jpeg', 'png', 'gif', 'webp']: return 'صورة'
    if ext in ['mp4', 'mkv', 'avi', 'mov']: return 'فيديو'
    if ext == 'pdf': return 'مستند PDF'
    if ext in ['doc', 'docx']: return 'مستند Word'
    if ext in ['zip', 'rar', 'bin']: return 'أرشيف/سوفت'
    return 'ملف'

def is_valid_file(file_path):
    if not os.path.exists(file_path): return False, "الملف غير موجود"
    size_mb = os.path.getsize(file_path) / (1024 * 1024)
    if size_mb > MAX_FILE_SIZE_MB: return False, f"حجم الملف ({size_mb:.1f}MB) يتجاوز الحد الأقصى ({MAX_FILE_SIZE_MB}MB)"
    ext = file_path.rsplit('.', 1)[-1].lower() if '.' in file_path else ''
    if ext not in ALLOWED_EXTENSIONS: return False, f"نوع الملف (.{ext}) غير مدعوم"
    return True, "صالح"

def save_profile(name, job, phone):
    profile = {'name': name, 'job': job, 'phone': phone, 'device_id': get_device_id()}
    with open(PROFILE_FILE, 'w', encoding='utf-8') as f:
        json.dump(profile, f, ensure_ascii=False)

def load_profile():
    if os.path.exists(PROFILE_FILE):
        with open(PROFILE_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return None

def save_license(license_key, expires_at, activated_at=None, days=None):
    data = {'license_key': license_key, 'expires_at': expires_at, 'activated_at': activated_at or datetime.now().isoformat(), 'days': days}
    with open(LICENSE_FILE, 'w') as f:
        f.write(base64.b64encode(json.dumps(data).encode()).decode())

def load_license():
    if not os.path.exists(LICENSE_FILE): return None
    try:
        with open(LICENSE_FILE, 'r') as f:
            return json.loads(base64.b64decode(f.read()).decode())
    except: return None

def check_license():
    data = load_license()
    if not data:
        exp = (datetime.now() + timedelta(days=FREE_TRIAL_DAYS)).isoformat()
        save_license("FREE_TRIAL", exp, datetime.now().isoformat(), FREE_TRIAL_DAYS)
        return {'status': 'active', 'days_left': FREE_TRIAL_DAYS, 'expires_at': exp, 'activated_at': datetime.now().isoformat(), 'days': FREE_TRIAL_DAYS}
    try:
        exp = datetime.fromisoformat(data['expires_at'])
        if datetime.now() > exp:
            return {'status': 'expired', 'days_left': 0, 'expires_at': data['expires_at'], 'activated_at': data.get('activated_at', ''), 'days': data.get('days', 0)}
        return {'status': 'active', 'days_left': (exp - datetime.now()).days + 1, 'expires_at': data['expires_at'], 'activated_at': data.get('activated_at', ''), 'days': data.get('days', 0)}
    except: return {'status': 'expired', 'days_left': 0}

def activate_license(key):
    try:
        profile = load_profile()
        payload = {
            'license_key': key.strip().upper(),
            'device_id': get_device_id(),
            'name': profile['name'] if profile else 'عميل',
            'job': profile['job'] if profile else '',
            'phone': profile['phone'] if profile else ''
        }
        res = requests.post(f"{SERVER_URL}/api/activate", json=payload, timeout=10)
        if res.status_code == 200:
            d = res.json()
            exp_date = datetime.fromisoformat(d['expires_at'])
            days = (exp_date - datetime.now()).days + 1
            save_license(key.strip().upper(), d['expires_at'], datetime.now().isoformat(), days)
            return {'success': True, 'message': d.get('message')}
        return {'success': False, 'error': res.json().get('error', 'خطأ')}
    except Exception as e: return {'success': False, 'error': str(e)}

def send_message(device_id, message, name, job, phone):
    try:
        res = requests.post(f"{SERVER_URL}/api/messages", json={"device_name": device_id, "name": name, "message": message, "job": job, "phone": phone}, timeout=10)
        return res.status_code == 201
    except: return False

def send_file_to_admin(device_id, file_path, callback):
    try:
        callback('uploading', f"جاري رفع {os.path.basename(file_path)}...")
        with open(file_path, 'rb') as f:
            files = {'file': (os.path.basename(file_path), f)}
            data = {'device_name': device_id}
            res = requests.post(f"{SERVER_URL}/api/client-files", data=data, files=files, timeout=300)
            if res.status_code == 201:
                result = res.json()
                callback('success', f"✅ تم إرسال {result.get('type', 'الملف')} بنجاح")
                return True
            else:
                callback('error', f"❌ {res.json().get('error', 'فشل الإرسال')}")
                return False
    except requests.exceptions.Timeout:
        callback('error', "❌ انتهت مهلة الاتصال")
        return False
    except requests.exceptions.ConnectionError:
        callback('error', "❌ لا يوجد اتصال بالسيرفر")
        return False
    except Exception as e:
        callback('error', f"❌ خطأ: {str(e)}")
        return False

def get_messages(device_id):
    try:
        res = requests.get(f"{SERVER_URL}/api/messages/client?device_name={device_id}", timeout=10)
        if res.status_code == 200: return res.json()
    except: pass
    return []

def get_received_files(device_id):
    try:
        res = requests.get(f"{SERVER_URL}/api/client-files/{device_id}", timeout=10)
        if res.status_code == 200: return res.json()
    except: pass
    return []

def download_received_file(file_id, file_name):
    try:
        os.makedirs(RECEIVED_FILES_DIR, exist_ok=True)
        res = requests.get(f"{SERVER_URL}/api/client-files/download/{file_id}", timeout=120, stream=True)
        if res.status_code == 200:
            save_path = os.path.join(RECEIVED_FILES_DIR, file_name)
            with open(save_path, 'wb') as f:
                for chunk in res.iter_content(8192): f.write(chunk)
            return True, save_path
    except Exception as e:
        return False, str(e)
    return False, "فشل التحميل"

def has_new_content(old_msgs, new_msgs):
    if len(old_msgs) != len(new_msgs): return True
    if old_msgs and new_msgs:
        if old_msgs[-1].get('replied_at') != new_msgs[-1].get('replied_at'): return True
    return False

def check_server_status():
    try:
        res = requests.get(f"{SERVER_URL}/", timeout=3)
        return res.status_code == 200
    except: return False

class RegistrationScreen:
    def __init__(self, root, on_complete):
        self.root, self.on_complete = root, on_complete
        self.root.title("تسجيل البيانات - نظام أبو قمر")
        self.root.geometry("450x500")
        self.root.configure(bg=BG)
        self.root.resizable(False, False)
        self.build_ui()

    def build_ui(self):
        tk.Label(self.root, text="🚀 نظام المهندس أبو قمر", font=("Segoe UI", 20, "bold"), bg=BG, fg=PRIMARY).pack(pady=30)
        frame = tk.Frame(self.root, bg=CARD, highlightbackground=ACCENT, highlightthickness=1)
        frame.pack(fill="x", padx=30, pady=10)
        for lbl, ent in [(" الاسم الكامل:", "name"), ("💼 المهنة:", "job"), ("📱 الهاتف:", "phone")]:
            tk.Label(frame, text=lbl, font=("Segoe UI", 11), bg=CARD, fg=TEXT).pack(anchor="w", padx=15, pady=(10,5))
            e = tk.Entry(frame, font=("Segoe UI", 11), bg=INPUT_BG, fg=TEXT)
            e.pack(fill="x", padx=15, pady=5, ipady=5)
            setattr(self, f"{ent}_entry", e)
        tk.Button(self.root, text="حفظ ومتابعة", font=("Segoe UI", 12, "bold"), bg=SUCCESS, fg="white", height=2, command=self.save).pack(pady=20, fill="x", padx=20)

    def save(self):
        n, j, p = self.name_entry.get().strip(), self.job_entry.get().strip(), self.phone_entry.get().strip()
        if not n or not j or not p: return messagebox.showwarning("تنبيه", "املأ كل الحقول")
        save_profile(n, j, p)
        self.root.destroy()
        self.on_complete({'name': n, 'job': j, 'phone': p})

class MainInterface:
    def __init__(self, root, profile, license_info):
        self.root = root
        self.profile = profile
        self.license_info = license_info
        self.messages = []
        self.received_files = []
        self.current_tab = "support"
        self.polling_active = True
        self.is_online = False
        self.is_uploading = False
        self.update_badge_active = False

        self.root.title(f"نظام أبو قمر - {profile['name']}")
        self.root.geometry("1000x700")
        self.root.configure(bg=BG)
        self.root.minsize(900, 600)

        os.makedirs(UPDATES_DIR, exist_ok=True)
        os.makedirs(os.path.join(UPDATES_DIR, "سوفتات"), exist_ok=True)
        os.makedirs(os.path.join(UPDATES_DIR, "ملفات القنوات"), exist_ok=True)
        os.makedirs(RECEIVED_FILES_DIR, exist_ok=True)

        self.tts_engine = None
        if TTS_AVAILABLE:
            try:
                self.tts_engine = pyttsx3.init()
                self.tts_engine.setProperty('rate', 140)
                self.tts_engine.setProperty('volume', 1.0)
                voices = self.tts_engine.getProperty('voices')
                for voice in voices:
                    if 'arabic' in voice.name.lower() or 'ar' in voice.id.lower():
                        self.tts_engine.setProperty('voice', voice.id)
                        break
            except Exception:
                pass

        def send_telemetry():
            try:
                requests.post(f"{SERVER_URL}/api/register-telemetry", 
                              json={'device_id': get_device_id(), 'name': self.profile['name'], 'job': self.profile['job'], 'phone': self.profile['phone']}, 
                              timeout=5)
            except:
                pass
        threading.Thread(target=send_telemetry, daemon=True).start()

        self.build_ui()
        self.load_messages()
        self.check_online_status()
        self.start_polling()
        self.check_for_updates() # ✅ فحص التحديثات عند البدء

    def play_voice_alert(self, message_text):
        def _alert_worker():
            try:
                try:
                    winsound.MessageBeep(winsound.MB_ICONASTERISK)
                except Exception:
                    pass
                time.sleep(0.6)
                if self.tts_engine:
                    self.tts_engine.say(message_text)
                    self.tts_engine.runAndWait()
            except Exception:
                pass
        threading.Thread(target=_alert_worker, daemon=True).start()

    def build_ui(self):
        header = tk.Frame(self.root, bg=CARD, height=60)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(header, text="🚀 نظام أبو قمر", font=("Segoe UI", 14, "bold"), bg=CARD, fg=PRIMARY).pack(side="left", padx=15)
        self.online_indicator = tk.Label(header, text="🔴 غير متصل", font=("Segoe UI", 10), bg=CARD, fg=DANGER)
        self.online_indicator.pack(side="left", padx=10)
        info_frame = tk.Frame(header, bg=CARD)
        info_frame.pack(side="right", padx=15)
        tk.Label(info_frame, text=self.profile['name'], font=("Segoe UI", 11, "bold"), bg=CARD, fg=TEXT).pack(side="right", padx=5)
        tk.Label(info_frame, text=f" {self.profile['job']}", font=("Segoe UI", 9), bg=CARD, fg=SUBTEXT).pack(side="right", padx=5)

        main_container = tk.Frame(self.root, bg=BG)
        main_container.pack(fill="both", expand=True)
        sidebar = tk.Frame(main_container, bg=CARD, width=220)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)
        tk.Label(sidebar, text=self.profile['name'], font=("Segoe UI", 12, "bold"), bg=CARD, fg=PRIMARY).pack(pady=15)
        tk.Label(sidebar, text=self.profile['job'], font=("Segoe UI", 10), bg=CARD, fg=SUBTEXT).pack()
        tk.Label(sidebar, text=self.profile['phone'], font=("Segoe UI", 10), bg=CARD, fg=SUBTEXT).pack(pady=5)
        tk.Frame(sidebar, bg=ACCENT, height=1).pack(fill="x", pady=10)

        self.btn_support = tk.Button(sidebar, text="💬 الدعم الفني", font=("Segoe UI", 11, "bold"), bg=ACCENT, fg=SUCCESS, height=2, command=lambda: self.switch_tab("support"))
        self.btn_support.pack(fill="x", padx=10, pady=5)
        
        # ✅ زر التحديثات مع شارة التنبيه
        self.btn_updates = tk.Button(sidebar, text="📥 التحديثات", font=("Segoe UI", 11), bg=CARD, fg=TEXT, height=2, command=lambda: self.switch_tab("updates"))
        self.btn_updates.pack(fill="x", padx=10, pady=5)
        
        self.btn_files = tk.Button(sidebar, text="📁 ملفاتي", font=("Segoe UI", 11), bg=CARD, fg=TEXT, height=2, command=lambda: self.switch_tab("files"))
        self.btn_files.pack(fill="x", padx=10, pady=5)
        days = self.license_info.get('days_left', 0)
        self.btn_license = tk.Button(sidebar, text=f"🔑 التفعيل ({days} يوم)", font=("Segoe UI", 11), bg=CARD, fg=TEXT, height=2, command=lambda: self.switch_tab("license"))
        self.btn_license.pack(fill="x", padx=10, pady=5)

        self.content = tk.Frame(main_container, bg=BG)
        self.content.pack(side="right", fill="both", expand=True)
        self.build_support_tab()
        self.build_updates_tab()
        self.build_files_tab()
        self.build_license_tab()
        self.switch_tab("support")

    def check_online_status(self):
        def check():
            while self.polling_active:
                try:
                    self.is_online = check_server_status()
                    if self.is_online:
                        self.root.after(0, lambda: self.online_indicator.config(text="🟢 متصل", fg=SUCCESS))
                    else:
                        self.root.after(0, lambda: self.online_indicator.config(text="🔴 غير متصل", fg=DANGER))
                except: pass
                time.sleep(10)
        threading.Thread(target=check, daemon=True).start()

    def build_support_tab(self):
        self.support_frame = tk.Frame(self.content, bg=BG)
        header = tk.Frame(self.support_frame, bg=CARD, height=50)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(header, text="💬 الدعم الفني - المهندس أبو قمر", font=("Segoe UI", 12, "bold"), bg=CARD, fg=SUCCESS).pack(pady=15)
        msg_frame = tk.Frame(self.support_frame, bg=BG)
        msg_frame.pack(fill="both", expand=True, padx=10, pady=10)
        self.chat_canvas = tk.Canvas(msg_frame, bg=BG, highlightthickness=0)
        scrollbar = ttk.Scrollbar(msg_frame, orient="vertical", command=self.chat_canvas.yview)
        self.messages_container = tk.Frame(self.chat_canvas, bg=BG)
        self.messages_container.bind("<Configure>", lambda e: self.chat_canvas.configure(scrollregion=self.chat_canvas.bbox("all")))
        self.chat_canvas.create_window((0, 0), window=self.messages_container, anchor="nw")
        self.chat_canvas.configure(yscrollcommand=scrollbar.set)
        def _on_mousewheel(event): self.chat_canvas.yview_scroll(int(-1*(event.delta/120)), "units")
        self.chat_canvas.bind_all("<MouseWheel>", _on_mousewheel)
        self.chat_canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        self.upload_status_frame = tk.Frame(self.support_frame, bg=CARD, height=30)
        self.upload_status_frame.pack(fill="x", padx=10)
        self.upload_status_frame.pack_propagate(False)
        self.upload_status_label = tk.Label(self.upload_status_frame, text="", font=("Segoe UI", 10), bg=CARD, fg=TEXT)
        self.upload_status_label.pack(pady=5)

        input_frame = tk.Frame(self.support_frame, bg=CARD, height=70)
        input_frame.pack(fill="x", padx=10, pady=10)
        input_frame.pack_propagate(False)
        attach_btn = tk.Button(input_frame, text="📎", font=("Segoe UI", 14), bg=ACCENT, fg=PRIMARY, width=3, relief="flat", command=self.attach_file)
        attach_btn.pack(side="left", padx=5, pady=10)
        self.msg_entry = tk.Text(input_frame, height=2, font=("Segoe UI", 11), bg=INPUT_BG, fg=TEXT, insertbackground=TEXT, relief="flat", wrap="word")
        self.msg_entry.pack(side="left", fill="both", expand=True, padx=5, pady=10)
        self.msg_entry.bind("<Return>", self.on_enter_pressed)
        self.msg_entry.bind("<Shift-Return>", self.on_shift_enter_pressed)
        send_btn = tk.Button(input_frame, text="📤 إرسال", font=("Segoe UI", 12, "bold"), bg=SUCCESS, fg="white", width=12, height=2, command=self.send_message)
        send_btn.pack(side="right", padx=10, pady=10)

    def on_enter_pressed(self, event):
        self.send_message()
        return "break"
    def on_shift_enter_pressed(self, event):
        return None

    def attach_file(self):
        if self.is_uploading:
            messagebox.showwarning("تنبيه", "يوجد رفع قيد التنفيذ حالياً، انتظر حتى ينتهي")
            return
        file_types = [("كل الملفات المدعومة", "*.jpg *.jpeg *.png *.gif *.mp4 *.mkv *.zip *.rar *.pdf *.doc *.docx *.txt"), ("الصور", "*.jpg *.jpeg *.png *.gif"), ("الفيديو", "*.mp4 *.mkv *.avi"), ("المستندات", "*.pdf *.doc *.docx *.txt"), ("الأرشيف", "*.zip *.rar"), ("كل الملفات", "*.*")]
        file_path = filedialog.askopenfilename(title="اختر ملف للإرسال للأدمن", filetypes=file_types)
        if not file_path: return
        is_valid, msg = is_valid_file(file_path)
        if not is_valid:
            messagebox.showerror("ملف غير صالح", msg)
            return
        file_name = os.path.basename(file_path)
        file_size_mb = os.path.getsize(file_path) / (1024 * 1024)
        if not messagebox.askyesno("تأكيد الإرسال", f"هل تريد إرسال الملف:\n\n📄 {file_name}\n📦 الحجم: {file_size_mb:.2f} MB\n\nإلى المهندس أبو قمر؟"):
            return
        self.is_uploading = True
        self.upload_status_label.config(text=f"⏳ جاري رفع {file_name}...", fg=WARNING)
        def upload_worker():
            def callback(status, message):
                self.root.after(0, lambda: self.upload_status_label.config(text=message, fg=SUCCESS if status == 'success' else (DANGER if status == 'error' else WARNING)))
            success = send_file_to_admin(get_device_id(), file_path, callback)
            self.is_uploading = False
            if success:
                self.root.after(0, self.load_messages_after_upload)
            self.root.after(5000, lambda: self.upload_status_label.config(text=""))
        threading.Thread(target=upload_worker, daemon=True).start()

    def load_messages_after_upload(self):
        self.messages = get_messages(get_device_id())
        self.render_messages()

    def build_updates_tab(self):
        self.updates_frame = tk.Frame(self.content, bg=BG)
        header = tk.Frame(self.updates_frame, bg=CARD, height=50)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(header, text="📥 التحديثات", font=("Segoe UI", 12, "bold"), bg=CARD, fg=PRIMARY).pack(pady=15)
        self.progress_frame = tk.Frame(self.updates_frame, bg=BG, height=60)
        self.progress_frame.pack(fill="x", padx=10, pady=5)
        self.progress_frame.pack_propagate(False)
        self.progress_label = tk.Label(self.progress_frame, text="", font=("Segoe UI", 11), bg=BG, fg=SUBTEXT)
        self.progress_label.pack(pady=5)
        self.progress_bar = ttk.Progressbar(self.progress_frame, mode='determinate', length=900)
        self.progress_bar.pack(pady=5)
        canvas_frame = tk.Frame(self.updates_frame, bg=BG)
        canvas_frame.pack(fill="both", expand=True, padx=10, pady=10)
        self.updates_canvas = tk.Canvas(canvas_frame, bg=BG, highlightthickness=0)
        scrollbar = ttk.Scrollbar(canvas_frame, orient="vertical", command=self.updates_canvas.yview)
        self.updates_container = tk.Frame(self.updates_canvas, bg=BG)
        self.updates_container.bind("<Configure>", lambda e: self.updates_canvas.configure(scrollregion=self.updates_canvas.bbox("all")))
        self.updates_canvas.create_window((0, 0), window=self.updates_container, anchor="nw")
        self.updates_canvas.configure(yscrollcommand=scrollbar.set)
        self.updates_canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

    def build_files_tab(self):
        self.files_frame = tk.Frame(self.content, bg=BG)
        header = tk.Frame(self.files_frame, bg=CARD, height=50)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(header, text="📁 ملفاتي المستلمة", font=("Segoe UI", 12, "bold"), bg=CARD, fg=PRIMARY).pack(pady=15)
        canvas_frame = tk.Frame(self.files_frame, bg=BG)
        canvas_frame.pack(fill="both", expand=True, padx=10, pady=10)
        self.files_canvas = tk.Canvas(canvas_frame, bg=BG, highlightthickness=0)
        scrollbar = ttk.Scrollbar(canvas_frame, orient="vertical", command=self.files_canvas.yview)
        self.files_container = tk.Frame(self.files_canvas, bg=BG)
        self.files_container.bind("<Configure>", lambda e: self.files_canvas.configure(scrollregion=self.files_canvas.bbox("all")))
        self.files_canvas.create_window((0, 0), window=self.files_container, anchor="nw")
        self.files_canvas.configure(yscrollcommand=scrollbar.set)
        self.files_canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

    def build_license_tab(self):
        self.license_frame = tk.Frame(self.content, bg=BG)
        header = tk.Frame(self.license_frame, bg=CARD, height=50)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(header, text="🔑 التفعيل", font=("Segoe UI", 12, "bold"), bg=CARD, fg=PRIMARY).pack(pady=15)
        card = tk.Frame(self.license_frame, bg=CARD)
        card.pack(fill="x", padx=20, pady=20)
        status = self.license_info.get('status', 'expired')
        status_text = "✅ مفعل" if status == 'active' else "❌ منتهي"
        status_color = SUCCESS if status == 'active' else DANGER
        tk.Label(card, text=f"الحالة: {status_text}", font=("Segoe UI", 14, "bold"), bg=CARD, fg=status_color).pack(pady=15)
        tk.Label(card, text=f" الأيام المتبقية: {self.license_info.get('days_left', 0)} يوم", font=("Segoe UI", 12), bg=CARD, fg=TEXT).pack(pady=5)
        activated = self.license_info.get('activated_at', '')
        if activated:
            try: activated = datetime.fromisoformat(activated).strftime("%Y/%m/%d %I:%M %p")
            except: pass
        tk.Label(card, text=f"📅 تاريخ التفعيل: {activated}", font=("Segoe UI", 11), bg=CARD, fg=SUBTEXT).pack(pady=5)
        tk.Label(card, text=f"📆 المدة: {self.license_info.get('days', 0)} يوم", font=("Segoe UI", 11), bg=CARD, fg=SUBTEXT).pack(pady=5)
        expires = self.license_info.get('expires_at', '')
        if expires:
            try: expires = datetime.fromisoformat(expires).strftime("%Y/%m/%d %I:%M %p")
            except: pass
        tk.Label(card, text=f"⏳ تاريخ الانتهاء: {expires}", font=("Segoe UI", 11), bg=CARD, fg=WARNING).pack(pady=5)
        tk.Frame(card, bg=ACCENT, height=1).pack(fill="x", pady=15)
        tk.Label(card, text="📟 ID جهازك:", font=("Segoe UI", 11), bg=CARD, fg=TEXT).pack(pady=5)
        id_frame = tk.Frame(card, bg=CARD)
        id_frame.pack(fill="x", padx=20, pady=5)
        id_entry = tk.Entry(id_frame, font=("Segoe UI", 10), bg=INPUT_BG, fg=PRIMARY, readonlybackground=INPUT_BG, state="readonly", justify="center")
        id_entry.insert(0, get_device_id())
        id_entry.pack(side="left", fill="x", expand=True, ipady=5)
        copy_id_btn = tk.Button(id_frame, text="📋 نسخ", font=("Segoe UI", 9), bg=ACCENT, fg=TEXT, relief="flat", command=lambda: self.copy_to_clipboard(get_device_id(), copy_id_btn))
        copy_id_btn.pack(side="right", padx=5)
        tk.Label(card, text="🔑 كود التفعيل:", font=("Segoe UI", 11), bg=CARD, fg=TEXT).pack(pady=5)
        lic_frame = tk.Frame(card, bg=CARD)
        lic_frame.pack(fill="x", padx=20, pady=5)
        self.license_entry = tk.Entry(lic_frame, font=("Segoe UI", 11), bg=INPUT_BG, fg=TEXT, justify="center")
        self.license_entry.pack(side="left", fill="x", expand=True, ipady=8)
        paste_btn = tk.Button(lic_frame, text="📥 لصق", font=("Segoe UI", 9), bg=ACCENT, fg=TEXT, relief="flat", command=lambda: self.paste_from_clipboard(self.license_entry))
        paste_btn.pack(side="right", padx=5)
        activate_btn = tk.Button(card, text="✅ تفعيل البرنامج", font=("Segoe UI", 12, "bold"), bg=SUCCESS, fg="white", height=2, command=self.do_activate)
        activate_btn.pack(pady=15, fill="x", padx=20)
        self.license_status = tk.Label(card, text="", font=("Segoe UI", 10), bg=CARD, fg=TEXT)
        self.license_status.pack(pady=10)

    def switch_tab(self, tab):
        self.current_tab = tab
        self.support_frame.pack_forget()
        self.updates_frame.pack_forget()
        self.files_frame.pack_forget()
        self.license_frame.pack_forget()
        self.btn_support.config(bg=CARD, fg=TEXT)
        self.btn_files.config(bg=CARD, fg=TEXT)
        self.btn_license.config(bg=CARD, fg=TEXT)
        
        if tab == "support":
            self.support_frame.pack(fill="both", expand=True)
            self.btn_support.config(bg=ACCENT, fg=SUCCESS)
        elif tab == "updates":
            self.updates_frame.pack(fill="both", expand=True)
            self.btn_updates.config(bg=ACCENT, fg=SUCCESS)
            self.refresh_updates()
            # ✅ إلغاء شارة التنبيه عند فتح التبويب
            self.update_badge_active = False
            self.btn_updates.config(text="📥 التحديثات")
        elif tab == "files":
            self.files_frame.pack(fill="both", expand=True)
            self.btn_files.config(bg=ACCENT, fg=SUCCESS)
            self.refresh_files()
        elif tab == "license":
            self.license_frame.pack(fill="both", expand=True)
            self.btn_license.config(bg=ACCENT, fg=SUCCESS)

    def load_messages(self):
        self.messages = get_messages(get_device_id())
        self.render_messages()

    def render_messages(self):
        for widget in self.messages_container.winfo_children(): widget.destroy()
        if not self.messages:
            tk.Label(self.messages_container, text="💬 لا توجد رسائل بعد", font=("Segoe UI", 12), bg=BG, fg=SUBTEXT).pack(pady=30)
            return
        for msg in self.messages:
            if msg.get('client_message') and not msg['client_message'].startswith('[FILE:'):
                bubble = tk.Frame(self.messages_container, bg=SUCCESS)
                bubble.pack(fill="x", pady=5, padx=10, anchor="e")
                tk.Label(bubble, text=msg['client_message'], font=("Segoe UI", 11), bg=SUCCESS, fg="white", wraplength=500, justify="right").pack(padx=10, pady=8)
                try: time_str = datetime.fromisoformat(msg['created_at']).strftime("%I:%M %p")
                except: time_str = ""
                tk.Label(bubble, text=f"{time_str} ✓✓", font=("Segoe UI", 8), bg=SUCCESS, fg="#e0e0e0").pack(anchor="se", padx=5, pady=(0, 5))
            elif msg.get('client_message') and msg['client_message'].startswith('[FILE:'):
                file_info = msg['client_message'].replace('[FILE:', '').replace(']', '')
                parts = file_info.split('|')
                file_name = parts[1] if len(parts) > 1 else 'ملف'
                file_type = parts[2] if len(parts) > 2 else 'ملف'
                icon = "🖼️" if file_type == "صورة" else ("🎥" if file_type == "فيديو" else "📦")
                bubble = tk.Frame(self.messages_container, bg=PRIMARY)
                bubble.pack(fill="x", pady=5, padx=10, anchor="e")
                tk.Label(bubble, text=f"{icon} تم إرسال {file_type}", font=("Segoe UI", 11, "bold"), bg=PRIMARY, fg="white").pack(padx=10, pady=(8, 2))
                tk.Label(bubble, text=f"📄 {file_name}", font=("Segoe UI", 10), bg=PRIMARY, fg="#e0e0e0").pack(padx=10, pady=(0, 8))
                try: time_str = datetime.fromisoformat(msg['created_at']).strftime("%I:%M %p")
                except: time_str = ""
                tk.Label(bubble, text=f"{time_str} ✓✓", font=("Segoe UI", 8), bg=PRIMARY, fg="#e0e0e0").pack(anchor="se", padx=5, pady=(0, 5))
            if msg.get('admin_reply'):
                bubble = tk.Frame(self.messages_container, bg=CARD)
                bubble.pack(fill="x", pady=5, padx=10, anchor="w")
                if msg.get('auto_replied'):
                    tk.Label(bubble, text="🤖 رد تلقائي", font=("Segoe UI", 8, "italic"), bg=CARD, fg=WARNING).pack(anchor="nw", padx=10, pady=(5, 0))
                tk.Label(bubble, text=msg['admin_reply'], font=("Segoe UI", 11), bg=CARD, fg="white", wraplength=500, justify="left").pack(padx=10, pady=8)
                try: time_str = datetime.fromisoformat(msg['replied_at']).strftime("%I:%M %p") if msg.get('replied_at') else ""
                except: time_str = ""
                tk.Label(bubble, text=f"المهندس أبو قمر  {time_str}", font=("Segoe UI", 8), bg=CARD, fg=SUBTEXT).pack(anchor="sw", padx=5, pady=(0, 5))
        self.messages_container.update_idletasks()
        self.chat_canvas.yview_moveto(1.0)

    def send_message(self):
        msg = self.msg_entry.get("1.0", "end").strip()
        if not msg: return
        self.msg_entry.delete("1.0", "end")
        if send_message(get_device_id(), msg, self.profile['name'], self.profile['job'], self.profile['phone']):
            self.messages = get_messages(get_device_id())
            self.render_messages()
        else:
            messagebox.showerror("خطأ", "فشل في الإرسال - تأكد من الاتصال بالسيرفر")

    def refresh_updates(self):
        for widget in self.updates_container.winfo_children(): widget.destroy()
        self.progress_label.config(text="⏳ جاري فحص التحديثات...")
        self.progress_bar['value'] = 0
        def auto_download():
            try:
                softs_res = requests.get(f"{SERVER_URL}/api/softs", timeout=10)
                channels_res = requests.get(f"{SERVER_URL}/api/channels", timeout=10)
                softs = softs_res.json() if softs_res.status_code == 200 else []
                channels = channels_res.json() if channels_res.status_code == 200 else []
                total = len(softs) + len(channels)
                if total == 0:
                    self.root.after(0, lambda: self.progress_label.config(text="✅ لا توجد تحديثات"))
                    self.root.after(0, lambda: tk.Label(self.updates_container, text="✅ لا توجد تحديثات جديدة", font=("Segoe UI", 12), bg=BG, fg=SUCCESS).pack(pady=30))
                    return
                self.root.after(0, lambda: self.progress_label.config(text=f"📦 جاري تحميل {total} ملف..."))
                self.root.after(0, lambda: self.display_updates_auto(softs, channels))
            except Exception as e:
                self.root.after(0, lambda: self.progress_label.config(text=f"❌ خطأ: {e}", fg=DANGER))
        threading.Thread(target=auto_download, daemon=True).start()

    def display_updates_auto(self, softs, channels):
        if softs:
            tk.Label(self.updates_container, text="━━━ 📦 السوفتات ━━", font=("Segoe UI", 11, "bold"), bg=BG, fg=TEXT).pack(anchor="w", padx=10, pady=(15, 5))
            for i, soft in enumerate(softs): self.add_auto_update_item(soft, "سوفتات", i+1, len(softs)+len(channels))
        if channels:
            tk.Label(self.updates_container, text="━━━ 📡 ملفات القنوات ━━━", font=("Segoe UI", 11, "bold"), bg=BG, fg=TEXT).pack(anchor="w", padx=10, pady=(15, 5))
            for i, channel in enumerate(channels): self.add_auto_update_item(channel, "ملفات القنوات", len(softs)+i+1, len(softs)+len(channels))
        self.updates_container.update_idletasks()

    def add_auto_update_item(self, item, category, current, total):
        frame = tk.Frame(self.updates_container, bg=CARD)
        frame.pack(fill="x", padx=10, pady=5)
        name = item.get('name', 'غير معروف')
        version = item.get('version', item.get('satellite', ''))
        file_path = item.get('file_path', '')
        orig_name = file_path.split('_', 1)[1] if '_' in file_path else file_path
        save_dir = os.path.join(UPDATES_DIR, category)
        save_path = os.path.join(save_dir, orig_name)
        info = tk.Frame(frame, bg=CARD)
        info.pack(side="left", fill="x", expand=True, padx=10, pady=10)
        tk.Label(info, text=f"📄 {name}", font=("Segoe UI", 11, "bold"), bg=CARD, fg=TEXT).pack(anchor="w")
        if version: tk.Label(info, text=f"الإصدار: {version}", font=("Segoe UI", 9), bg=CARD, fg=SUBTEXT).pack(anchor="w")
        status_lbl = tk.Label(frame, text="⏳ جاري...", font=("Segoe UI", 10, "bold"), bg=CARD, fg=WARNING, width=15, anchor="center")
        status_lbl.pack(side="right", padx=15, pady=10)
        def auto_download():
            try:
                if os.path.exists(save_path) and os.path.getsize(save_path) > 0:
                    self.root.after(0, lambda: status_lbl.config(text="✅ موجود", fg=SUCCESS))
                    self.root.after(0, lambda: self.update_progress(current, total))
                    return
                os.makedirs(save_dir, exist_ok=True)
                folder = 'softs' if category == "سوفتات" else 'channels'
                url = f"{SERVER_URL}/uploads/{folder}/{file_path}"
                res = requests.get(url, timeout=120, stream=True)
                if res.status_code == 200 and len(res.content) > 0:
                    with open(save_path, 'wb') as f: f.write(res.content)
                    if os.path.exists(save_path) and os.path.getsize(save_path) > 0:
                        self.root.after(0, lambda: status_lbl.config(text="✅ تم", fg=SUCCESS))
                        update_type = "سوفت وير جديد" if category == "سوفتات" else "ملف قنوات جديد"
                        self.root.after(0, lambda: self.play_voice_alert(f"تنبيه: {update_type} متاح الآن وتم تحميله"))
                    else:
                        self.root.after(0, lambda: status_lbl.config(text="❌ فشل", fg=DANGER))
                else:
                    self.root.after(0, lambda: status_lbl.config(text="❌ فشل", fg=DANGER))
                self.root.after(0, lambda: self.update_progress(current, total))
            except Exception as e:
                self.root.after(0, lambda: status_lbl.config(text="❌ خطأ", fg=DANGER))
                self.root.after(0, lambda: self.update_progress(current, total))
        threading.Thread(target=auto_download, daemon=True).start()

    def update_progress(self, current, total):
        percent = int((current / total) * 100)
        self.progress_bar['value'] = percent
        self.progress_label.config(text=f"📊 التقدم: {percent}% ({current}/{total})")

    def refresh_files(self):
        for widget in self.files_container.winfo_children(): widget.destroy()
        def load():
            files = get_received_files(get_device_id())
            self.root.after(0, lambda: self.display_files(files))
        threading.Thread(target=load, daemon=True).start()

    def display_files(self, files):
        if not files:
            tk.Label(self.files_container, text="📭 لا توجد ملفات مستلمة", font=("Segoe UI", 12), bg=BG, fg=SUBTEXT).pack(pady=30)
            return
        for file in files:
            frame = tk.Frame(self.files_container, bg=CARD)
            frame.pack(fill="x", padx=10, pady=5)
            info = tk.Frame(frame, bg=CARD)
            info.pack(side="left", fill="x", expand=True, padx=10, pady=10)
            file_type = file['file_type']
            icon = "🖼️" if file_type == "صورة" else ("🎥" if file_type == "فيديو" else "📄")
            tk.Label(info, text=f"{icon} {file['file_name']}", font=("Segoe UI", 11, "bold"), bg=CARD, fg=TEXT).pack(anchor="w")
            tk.Label(info, text=f"النوع: {file['file_type']} | {datetime.fromisoformat(file['uploaded_at']).strftime('%Y/%m/%d')}", font=("Segoe UI", 9), bg=CARD, fg=SUBTEXT).pack(anchor="w")
            btn_frame = tk.Frame(frame, bg=CARD)
            btn_frame.pack(side="right", padx=10, pady=10)
            status_lbl = tk.Label(btn_frame, text="جاهز", font=("Segoe UI", 9), bg=CARD, fg=SUBTEXT)
            status_lbl.pack()
            def download(fid=file['id'], fname=file['file_name'], lbl=status_lbl):
                lbl.config(text="جاري...", fg=WARNING)
                success, path = download_received_file(fid, fname)
                if success:
                    lbl.config(text="✅ تم", fg=SUCCESS)
                    messagebox.showinfo("تم", f"تم حفظ الملف في:\n{path}")
                else:
                    lbl.config(text="❌ فشل", fg=DANGER)
            tk.Button(btn_frame, text="📥 تحميل", font=("Segoe UI", 10, "bold"), bg=SUCCESS, fg="white", command=lambda: threading.Thread(target=download, daemon=True).start()).pack()

    def do_activate(self):
        key = self.license_entry.get().strip()
        if not key:
            self.license_status.config(text="❌ أدخل كود التفعيل", fg=DANGER)
            return
        self.license_status.config(text="⏳ جاري التفعيل...", fg=WARNING)
        result = activate_license(key)
        if result['success']:
            self.license_status.config(text=f"✅ {result['message']}", fg=SUCCESS)
            messagebox.showinfo("تم", "تم التفعيل بنجاح! سيتم إعادة تشغيل البرنامج.")
            self.root.destroy()
            os.execl(sys.executable, sys.executable, *sys.argv)
        else:
            self.license_status.config(text=f"❌ {result['error']}", fg=DANGER)

    def copy_to_clipboard(self, text, btn=None):
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            if btn:
                original = btn['text']
                btn.config(text="✅ تم!", bg=SUCCESS)
                btn.after(2000, lambda: btn.config(text=original, bg=ACCENT))
        except: pass

    def paste_from_clipboard(self, entry):
        try:
            text = self.root.clipboard_get()
            entry.delete(0, tk.END)
            entry.insert(0, text)
        except: pass

    # ✅ فحص التحديثات في الخلفية وإظهار الشارة
    def check_for_updates(self):
        def _check():
            while self.polling_active:
                try:
                    time.sleep(30) # فحص كل 30 ثانية
                    softs_res = requests.get(f"{SERVER_URL}/api/softs", timeout=5)
                    channels_res = requests.get(f"{SERVER_URL}/api/channels", timeout=5)
                    if softs_res.status_code == 200 and channels_res.status_code == 200:
                        softs = softs_res.json()
                        channels = channels_res.json()
                        if len(softs) > 0 or len(channels) > 0:
                            if not self.update_badge_active and self.current_tab != "updates":
                                self.update_badge_active = True
                                self.root.after(0, lambda: self.btn_updates.config(text="📥 التحديثات 🔔 جديد"))
                except:
                    pass
        threading.Thread(target=_check, daemon=True).start()

    def start_polling(self):
        def poll():
            while self.polling_active:
                try:
                    time.sleep(POLL_INTERVAL)
                    if self.current_tab == "support":
                        new_msgs = get_messages(get_device_id())
                        if has_new_content(self.messages, new_msgs):
                            # ✅ تنبيه صوتي عند وصول رسالة جديدة من الأدمن
                            has_new_admin_msg = False
                            for new_msg in new_msgs:
                                if new_msg.get('admin_reply') or (not new_msg.get('client_message') and new_msg.get('admin_reply')):
                                    has_new_admin_msg = True
                                    break
                            
                            self.messages = new_msgs
                            self.root.after(0, self.render_messages)
                            
                            if has_new_admin_msg:
                                self.root.after(0, lambda: self.play_voice_alert("لديك رسالة جديدة من المهندس أبو قمر"))
                                
                    elif self.current_tab == "files":
                        new_files = get_received_files(get_device_id())
                        if len(new_files) != len(self.received_files):
                            self.received_files = new_files
                            self.root.after(0, self.refresh_files)
                except: pass
        threading.Thread(target=poll, daemon=True).start()

    def on_closing(self):
        self.polling_active = False
        self.root.destroy()

def main_app(profile):
    license_info = check_license()
    root = tk.Tk()
    app = MainInterface(root, profile, license_info)
    root.protocol("WM_DELETE_WINDOW", app.on_closing)
    root.mainloop()

if __name__ == "__main__":
    try:
        os.makedirs(BASE_DIR, exist_ok=True)
        profile = load_profile()
        if not profile:
            root = tk.Tk()
            RegistrationScreen(root, main_app)
            root.mainloop()
        else:
            main_app(profile)
    except Exception as e:
        print(f"خطأ: {e}")
        import traceback
        traceback.print_exc()
        input("اضغط Enter...")