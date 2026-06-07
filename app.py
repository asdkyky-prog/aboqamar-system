import os
import uuid
import sqlite3
import csv
import io
import time
import threading
import socket
from datetime import datetime, timedelta
from flask import Flask, request, jsonify, render_template, send_from_directory, Response, g
from werkzeug.utils import secure_filename
from flask_cors import CORS

app = Flask(__name__)
CORS(app)

# ==========================================
# 🔥 نظام الاكتشاف التلقائي للـ IP
# ==========================================
def get_local_ip():
    """اكتشاف IP الحالي تلقائياً"""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except:
        return "127.0.0.1"

def update_config_file():
    """تحديث ملف server_config.ini تلقائياً"""
    try:
        current_ip = get_local_ip()
        config_content = f"""[Server]
url = http://{current_ip}:5000
"""
        config_path = os.path.join(BASE_DIR, 'server_config.ini')
        with open(config_path, 'w', encoding='utf-8') as f:
            f.write(config_content)
        print(f"✅ تم تحديث IP تلقائياً: {current_ip}")
        return current_ip
    except Exception as e:
        print(f"⚠️ خطأ في تحديث config: {e}")
        return None

# ==========================================
# إعدادات المجلدات
# ==========================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'uploads')
SOFTS_FOLDER = os.path.join(UPLOAD_FOLDER, 'softs')
CHANNELS_FOLDER = os.path.join(UPLOAD_FOLDER, 'channels')
CLIENT_FILES_FOLDER = os.path.join(UPLOAD_FOLDER, 'client_files')
DATABASE = os.path.join(BASE_DIR, 'database.db')

ALLOWED_EXTENSIONS = {'zip', 'rar', 'bin', 'txt', 'xml', 'json', 
                      'jpg', 'jpeg', 'png', 'gif', 'webp', 
                      'mp4', 'mkv', 'avi', 'mov', 
                      'pdf', 'doc', 'docx', 'xls', 'xlsx'}

app.config['MAX_CONTENT_LENGTH'] = 500 * 1024 * 1024
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

os.makedirs(SOFTS_FOLDER, exist_ok=True)
os.makedirs(CHANNELS_FOLDER, exist_ok=True)
os.makedirs(CLIENT_FILES_FOLDER, exist_ok=True)

# ==========================================
# قاعدة البيانات
# ==========================================
def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(DATABASE, timeout=10.0)
        g.db.row_factory = sqlite3.Row
        g.db.execute('PRAGMA journal_mode=WAL;')
        g.db.execute('PRAGMA busy_timeout=5000;')
    return g.db

@app.teardown_appcontext
def close_db(exception):
    db = g.pop('db', None)
    if db is not None:
        db.close()

def init_db():
    conn = sqlite3.connect(DATABASE, timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA journal_mode=WAL;')
    conn.execute('PRAGMA busy_timeout=5000;')
    
    try:
        conn.execute('''CREATE TABLE IF NOT EXISTS clients (
            device_name TEXT PRIMARY KEY, name TEXT, job TEXT, phone TEXT, 
            email TEXT, rating INTEGER DEFAULT 0, notes TEXT, 
            is_blocked INTEGER DEFAULT 0, created_at TEXT, updated_at TEXT
        )''')
        conn.execute('''CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT, device_name TEXT, 
            client_message TEXT, admin_reply TEXT, is_read INTEGER DEFAULT 0, 
            is_replied INTEGER DEFAULT 0, auto_replied INTEGER DEFAULT 0, 
            created_at TEXT, replied_at TEXT
        )''')
        conn.execute('''CREATE TABLE IF NOT EXISTS client_files (
            id INTEGER PRIMARY KEY AUTOINCREMENT, device_name TEXT, 
            file_name TEXT, file_path TEXT, file_type TEXT, 
            uploaded_at TEXT, is_downloaded INTEGER DEFAULT 0
        )''')
        conn.execute('''CREATE TABLE IF NOT EXISTS licenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT, license_key TEXT UNIQUE, 
            device_id TEXT, days INTEGER, created_at TEXT, activated_at TEXT, 
            expires_at TEXT, is_active INTEGER DEFAULT 0
        )''')
        conn.execute('''CREATE TABLE IF NOT EXISTS softs (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, version TEXT, 
            file_path TEXT, created_at TEXT
        )''')
        conn.execute('''CREATE TABLE IF NOT EXISTS channels (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, satellite TEXT, 
            file_path TEXT, created_at TEXT
        )''')
        conn.execute('''CREATE TABLE IF NOT EXISTS alert_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT, device_name TEXT, 
            license_id INTEGER, alert_type TEXT, sent_at TEXT
        )''')
        conn.execute('''CREATE TABLE IF NOT EXISTS activity_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT, action TEXT, 
            details TEXT, created_at TEXT
        )''')
        
        conn.execute('CREATE INDEX IF NOT EXISTS idx_messages_device ON messages(device_name);')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_messages_read ON messages(is_read);')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_clients_blocked ON clients(is_blocked);')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_licenses_active ON licenses(is_active);')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_licenses_device ON licenses(device_id);')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_client_files_device ON client_files(device_name);')
        
        conn.commit()
        print("✅ قاعدة البيانات جاهزة")
    except Exception as e:
        print(f"⚠️ خطأ في قاعدة البيانات: {e}")
    finally:
        conn.close()

# ==========================================
# دوال مساعدة
# ==========================================
def log_activity(action, details):
    try:
        conn = sqlite3.connect(DATABASE, timeout=10.0)
        conn.execute('INSERT INTO activity_log (action, details, created_at) VALUES (?, ?, ?)', 
                     (action, details, datetime.now().isoformat()))
        conn.commit()
        conn.close()
    except: pass

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def get_file_type(filename):
    ext = filename.rsplit('.', 1)[1].lower()
    if ext in ['jpg', 'jpeg', 'png', 'gif', 'webp']: return 'صورة'
    if ext in ['mp4', 'mkv', 'avi', 'mov']: return 'فيديو'
    if ext == 'pdf': return 'مستند PDF'
    if ext in ['doc', 'docx']: return 'مستند Word'
    if ext in ['zip', 'rar', 'bin']: return 'أرشيف/سوفت'
    return 'ملف'

# ==========================================
# الرد التلقائي
# ==========================================
def auto_reply_worker():
    while True:
        time.sleep(60)
        try:
            conn = sqlite3.connect(DATABASE, timeout=10.0)
            conn.row_factory = sqlite3.Row
            five_mins_ago = (datetime.now() - timedelta(minutes=5)).isoformat()
            msgs = conn.execute('''SELECT id, device_name FROM messages 
                                   WHERE is_replied = 0 AND auto_replied = 0 AND created_at < ?''', 
                                (five_mins_ago,)).fetchall()
            for msg in msgs:
                client = conn.execute('SELECT name FROM clients WHERE device_name = ?', 
                                     (msg['device_name'],)).fetchone()
                client_name = client['name'] if client and client['name'] else 'عميلنا الكريم'
                auto_msg = f"مرحباً {client_name}، تم استلام رسالتك بنجاح. سيقوم المهندس أبو قمر بمراجعتها والرد عليك في أقرب وقت ممكن."
                conn.execute('''UPDATE messages SET admin_reply = ?, is_replied = 1, 
                               auto_replied = 1, replied_at = ? WHERE id = ?''',
                             (auto_msg, datetime.now().isoformat(), msg['id']))
            if len(msgs) > 0: conn.commit()
            conn.close()
        except: pass

threading.Thread(target=auto_reply_worker, daemon=True).start()

# ==========================================
# المسارات الرئيسية
# ==========================================
@app.route('/')
def index(): 
    return render_template('index.html')

@app.route('/api/stats', methods=['GET'])
def get_stats():
    conn = get_db()
    stats = {
        'total_clients': conn.execute('SELECT COUNT(*) FROM clients WHERE is_blocked = 0').fetchone()[0],
        'unread_messages': conn.execute('SELECT COUNT(*) FROM messages WHERE is_read = 0').fetchone()[0],
        'active_licenses': conn.execute('SELECT COUNT(*) FROM licenses WHERE is_active = 1').fetchone()[0],
        'expiring_licenses': conn.execute('''SELECT COUNT(*) FROM licenses 
                                             WHERE is_active = 1 AND expires_at IS NOT NULL 
                                             AND julianday(expires_at) - julianday('now') <= 7 
                                             AND julianday(expires_at) - julianday('now') >= 0''').fetchone()[0],
        'blocked_clients': conn.execute('SELECT COUNT(*) FROM clients WHERE is_blocked = 1').fetchone()[0]
    }
    return jsonify(stats)

@app.route('/api/register-telemetry', methods=['POST'])
def register_telemetry():
    data = request.json
    device_id = data.get('device_id')
    name = data.get('name', 'مستخدم جديد')
    job = data.get('job', '')
    phone = data.get('phone', '')
    conn = get_db()
    existing = conn.execute('SELECT notes FROM clients WHERE device_name = ?', (device_id,)).fetchone()
    if not existing or 'اشترك' not in (existing['notes'] or ''):
        conn.execute('''INSERT OR REPLACE INTO clients 
                        (device_name, name, job, phone, notes, created_at, updated_at) 
                        VALUES (?, ?, ?, ?, ?, ?, ?)''', 
                     (device_id, name, job, phone, '🟡 مسجل جديد - لم يشترك بعد', 
                      datetime.now().isoformat(), datetime.now().isoformat()))
        conn.commit()
    return jsonify({'status': 'success'}), 200

@app.route('/api/heartbeat', methods=['POST'])
def heartbeat():
    data = request.json
    device_id = data.get('device_id')
    if not device_id:
        return jsonify({'error': 'مطلوب'}), 400
    
    conn = get_db()
    conn.execute('''UPDATE clients SET updated_at = ? WHERE device_name = ?''',
                 (datetime.now().isoformat(), device_id))
    conn.commit()
    
    return jsonify({'status': 'alive', 'timestamp': datetime.now().isoformat()}), 200

@app.route('/api/clients', methods=['GET'])
def get_clients():
    search, filter_type = request.args.get('search', ''), request.args.get('filter', 'all')
    conn = get_db()
    query = '''SELECT c.*, 
               COUNT(CASE WHEN m.is_read = 0 THEN 1 END) as unread_count, 
               COUNT(m.id) as total_messages, 
               COUNT(cf.id) as total_files, 
               l.days as license_days, 
               l.expires_at as license_expires, 
               l.is_active as license_active
               FROM clients c 
               LEFT JOIN messages m ON c.device_name = m.device_name 
               LEFT JOIN client_files cf ON c.device_name = cf.device_name 
               LEFT JOIN licenses l ON c.device_name = l.device_id AND l.is_active = 1 
               WHERE 1=1'''
    params = []
    if filter_type == 'blocked': query += ' AND c.is_blocked = 1'
    else: query += ' AND c.is_blocked = 0'
    if search:
        query += ' AND (c.name LIKE ? OR c.phone LIKE ? OR c.job LIKE ?)'
        params.extend([f'%{search}%', f'%{search}%', f'%{search}%'])
    query += ' GROUP BY c.device_name ORDER BY c.updated_at DESC'
    clients = conn.execute(query, params).fetchall()
    if filter_type == 'unread': 
        clients = [c for c in clients if c['unread_count'] > 0]
    elif filter_type == 'expiring':
        now = datetime.now()
        clients = [c for c in clients if c['license_expires'] and 
                   0 < (datetime.fromisoformat(c['license_expires']) - now).days <= 7]
    return jsonify([dict(ix) for ix in clients])

@app.route('/api/clients/<device_name>', methods=['GET'])
def get_client_details(device_name):
    conn = get_db()
    client = conn.execute('SELECT * FROM clients WHERE device_name = ?', (device_name,)).fetchone()
    return jsonify(dict(client)) if client else (jsonify({'error': 'العميل غير موجود'}), 404)

@app.route('/api/clients/<device_name>', methods=['PUT'])
def update_client(device_name):
    data = request.json
    conn = get_db()
    notes = data.get('notes', '')
    if '🟡 مسجل جديد' in notes: 
        notes = notes.replace('🟡 مسجل جديد - لم يشترك بعد', '').strip()
    conn.execute('''UPDATE clients SET name=?, job=?, phone=?, email=?, rating=?, notes=?, 
                    is_blocked=? WHERE device_name=?''',
                 (data.get('name'), data.get('job'), data.get('phone'), data.get('email'), 
                  data.get('rating', 0), notes, data.get('is_blocked', 0), device_name))
    conn.commit()
    log_activity('تحديث عميل', f'تم تحديث بيانات العميل: {device_name}')
    return jsonify({'message': 'تم التحديث بنجاح'}), 200

@app.route('/api/clients/<device_name>', methods=['DELETE'])
def delete_client(device_name):
    conn = get_db()
    conn.execute('DELETE FROM messages WHERE device_name = ?', (device_name,))
    conn.execute('DELETE FROM client_files WHERE device_name = ?', (device_name,))
    conn.execute('DELETE FROM clients WHERE device_name = ?', (device_name,))
    conn.commit()
    log_activity('حذف عميل', f'تم حذف العميل وجميع بياناته نهائياً: {device_name}')
    return jsonify({'message': 'تم الحذف نهائياً'}), 200

@app.route('/api/clients/unread/count', methods=['GET'])
def get_unread_clients_count():
    conn = get_db()
    count = conn.execute('SELECT COUNT(DISTINCT device_name) FROM messages WHERE is_read = 0').fetchone()[0]
    return jsonify({'count': count})

@app.route('/api/messages', methods=['POST'])
def add_message():
    data = request.json
    device_name = data.get('device_name', 'مجهول')
    name = data.get('name', device_name)
    job = data.get('job', '')
    phone = data.get('phone', '')
    message = data.get('message', '')
    if not message: return jsonify({'error': 'الرسالة فارغة'}), 400
    conn = get_db()
    conn.execute('INSERT INTO messages (device_name, client_message, created_at, is_read) VALUES (?, ?, ?, 0)', 
                 (device_name, message, datetime.now().isoformat()))
    conn.execute('''INSERT OR REPLACE INTO clients (device_name, name, job, phone, updated_at) 
                    VALUES (?, ?, ?, ?, ?)''', 
                 (device_name, name, job, phone, datetime.now().isoformat()))
    conn.commit()
    return jsonify({'message': 'تم الإرسال'}), 201

@app.route('/api/messages/admin', methods=['POST'])
def send_admin_message():
    data = request.json
    device_name = data.get('device_name')
    reply = data.get('reply')
    if not device_name or not reply: return jsonify({'error': 'بيانات ناقصة'}), 400
    conn = get_db()
    conn.execute('''INSERT INTO messages 
                    (device_name, client_message, admin_reply, is_read, is_replied, auto_replied, created_at, replied_at) 
                    VALUES (?, '', ?, 1, 1, 0, ?, ?)''',
                 (device_name, reply, datetime.now().isoformat(), datetime.now().isoformat()))
    conn.commit()
    log_activity('رسالة أدمن', f'أرسل الأدمن رسالة للعميل: {device_name}')
    return jsonify({'message': 'تم الإرسال'}), 201

@app.route('/api/messages', methods=['GET'])
def get_messages():
    conn = get_db()
    msgs = conn.execute('SELECT * FROM messages ORDER BY created_at DESC LIMIT 1000').fetchall()
    return jsonify([dict(ix) for ix in msgs])

@app.route('/api/messages/client', methods=['GET'])
def get_client_messages():
    device_name = request.args.get('device_name', '')
    if not device_name: return jsonify({'error': 'مطلوب'}), 400
    conn = get_db()
    msgs = conn.execute('SELECT * FROM messages WHERE device_name = ? ORDER BY created_at ASC', 
                        (device_name,)).fetchall()
    return jsonify([dict(ix) for ix in msgs])

@app.route('/api/messages/<int:msg_id>/reply', methods=['PUT'])
def reply_to_message(msg_id):
    data = request.json
    if not data.get('reply'): return jsonify({'error': 'الرد فارغ'}), 400
    conn = get_db()
    conn.execute('UPDATE messages SET admin_reply = ?, is_replied = 1, auto_replied = 1, replied_at = ? WHERE id = ?', 
                 (data['reply'], datetime.now().isoformat(), msg_id))
    conn.commit()
    return jsonify({'message': 'تم الرد'}), 200

@app.route('/api/messages/client/<device_name>/read', methods=['PUT'])
def mark_client_messages_as_read(device_name):
    conn = get_db()
    conn.execute('UPDATE messages SET is_read = 1 WHERE device_name = ? AND is_read = 0', (device_name,))
    conn.commit()
    return jsonify({'message': 'تم'}), 200

@app.route('/api/messages/client/<device_name>', methods=['DELETE'])
def delete_client_chat(device_name):
    conn = get_db()
    conn.execute('DELETE FROM messages WHERE device_name = ?', (device_name,))
    conn.commit()
    log_activity('حذف محادثة', f'تم حذف كل رسائل: {device_name}')
    return jsonify({'message': 'تم حذف المحادثة'}), 200

@app.route('/api/licenses', methods=['GET'])
def get_licenses():
    conn = get_db()
    licenses = conn.execute('''SELECT l.*, c.name as client_name FROM licenses l 
                               LEFT JOIN clients c ON l.device_id = c.device_name 
                               ORDER BY l.created_at DESC''').fetchall()
    return jsonify([dict(ix) for ix in licenses])

@app.route('/api/licenses/export', methods=['GET'])
def export_licenses():
    conn = get_db()
    licenses = conn.execute('''SELECT l.license_key, c.name as client_name, l.days, l.is_active, l.expires_at 
                               FROM licenses l LEFT JOIN clients c ON l.device_id = c.device_name''').fetchall()
    si = io.StringIO()
    cw = csv.writer(si)
    cw.writerow(['الكود', 'اسم العميل', 'الأيام', 'الحالة', 'تاريخ الانتهاء'])
    for row in licenses:
        cw.writerow([row['license_key'], row['client_name'] or 'غير مرتبط', row['days'], 
                     'مفعل' if row['is_active'] else 'غير مفعل', row['expires_at']])
    return Response(si.getvalue(), mimetype='text/csv', 
                    headers={"Content-Disposition": "attachment;filename=aboqamar_licenses.csv"})

@app.route('/api/generate-license', methods=['POST'])
def generate_license():
    data = request.json
    days, quantity = int(data.get('days', 3)), int(data.get('quantity', 1))
    keys = []
    conn = get_db()
    for _ in range(quantity):
        key = "AQ-" + uuid.uuid4().hex[:4].upper() + "-" + uuid.uuid4().hex[:4].upper() + "-" + uuid.uuid4().hex[:4].upper()
        conn.execute('INSERT INTO licenses (license_key, days, created_at, is_active) VALUES (?, ?, ?, 0)', 
                     (key, days, datetime.now().isoformat()))
        keys.append(key)
    conn.commit()
    log_activity('توليد أكواد', f'تم توليد {quantity} كود لمدة {days} يوم')
    return jsonify({'message': f'تم توليد {quantity} كود', 'license_keys': keys}), 201

@app.route('/api/activate', methods=['POST'])
def activate_license():
    try:
        data = request.json
        license_key = data.get('license_key', '').strip().upper()
        device_id = data.get('device_id', '').strip()
        real_name = data.get('name', f'عميل ({device_id})')
        job = data.get('job', '')
        phone = data.get('phone', '')

        if not license_key or not device_id: return jsonify({'error': 'بيانات ناقصة'}), 400
        
        conn = get_db()
        lic = conn.execute('SELECT * FROM licenses WHERE license_key = ?', (license_key,)).fetchone()
        if not lic: return jsonify({'error': 'الكود غير صحيح'}), 404
        if lic['is_active'] == 1 and lic['device_id'] != device_id: 
            return jsonify({'error': 'مستخدم على جهاز آخر'}), 403
        if lic['is_active'] == 1: 
            return jsonify({'status': 'active', 'expires_at': lic['expires_at'], 'message': 'مفعل بالفعل'}), 200
        
        now = datetime.now()
        expires_at = now + timedelta(days=lic['days'])
        conn.execute('UPDATE licenses SET device_id = ?, activated_at = ?, expires_at = ?, is_active = 1 WHERE license_key = ?', 
                     (device_id, now.isoformat(), expires_at.isoformat(), license_key))
        
        conn.execute('''INSERT OR REPLACE INTO clients (device_name, name, job, phone, notes, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?)''',
                     (device_id, real_name, job, phone, '✅ اشترك وتفعّل', now.isoformat()))
        
        conn.commit()
        log_activity('تفعيل كود', f'تم تفعيل {license_key} للجهاز {device_id} باسم {real_name}')
        return jsonify({'status': 'activated', 'expires_at': expires_at.isoformat(), 'message': 'تم التفعيل'}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/licenses/<int:lic_id>/deactivate', methods=['PUT'])
def deactivate_license(lic_id):
    conn = get_db()
    conn.execute('UPDATE licenses SET is_active = 0, device_id = NULL WHERE id = ?', (lic_id,))
    conn.commit()
    log_activity('إلغاء تفعيل', f'تم إلغاء تفعيل الترخيص رقم {lic_id}')
    return jsonify({'message': 'تم إلغاء التفعيل'}), 200

@app.route('/api/licenses/<int:lic_id>', methods=['DELETE'])
def delete_license(lic_id):
    conn = get_db()
    conn.execute('DELETE FROM licenses WHERE id = ?', (lic_id,))
    conn.commit()
    log_activity('حذف ترخيص', f'تم حذف الترخيص رقم {lic_id} نهائياً')
    return jsonify({'message': 'تم الحذف نهائياً'}), 200

@app.route('/api/licenses/<int:lic_id>/extend', methods=['PUT'])
def extend_license(lic_id):
    data = request.json
    days_to_add = int(data.get('days', 0))
    if days_to_add <= 0: return jsonify({'error': 'عدد الأيام غير صحيح'}), 400
    conn = get_db()
    lic = conn.execute('SELECT * FROM licenses WHERE id = ?', (lic_id,)).fetchone()
    if not lic: return jsonify({'error': 'غير موجود'}), 404
    current_expires = datetime.fromisoformat(lic['expires_at']) if lic['expires_at'] else datetime.now()
    new_expires = current_expires + timedelta(days=days_to_add)
    conn.execute('UPDATE licenses SET expires_at = ?, days = ? WHERE id = ?', 
                 (new_expires.isoformat(), lic['days'] + days_to_add, lic_id))
    conn.commit()
    log_activity('تمديد اشتراك', f'تم تمديد الترخيص رقم {lic_id} بمقدار {days_to_add} يوم')
    return jsonify({'message': f'تم تمديد الاشتراك ({days_to_add} يوم)'}), 200

@app.route('/api/client-files', methods=['POST'])
def upload_client_file():
    if 'file' not in request.files: return jsonify({'error': 'لا يوجد ملف'}), 400
    file, device_name = request.files['file'], request.form.get('device_name')
    if not device_name or file.filename == '': return jsonify({'error': 'بيانات ناقصة'}), 400
    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        final_filename = datetime.now().strftime("%Y%m%d_%H%M%S_") + filename
        file.save(os.path.join(CLIENT_FILES_FOLDER, final_filename))
        file_type = get_file_type(filename)
        
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute('''INSERT INTO client_files (device_name, file_name, file_path, file_type, uploaded_at) 
                          VALUES (?, ?, ?, ?, ?)''', 
                       (device_name, filename, final_filename, file_type, datetime.now().isoformat()))
        file_id = cursor.lastrowid
        
        file_msg = f"[FILE:{file_id}|{filename}|{file_type}]"
        conn.execute('''INSERT INTO messages (device_name, client_message, created_at, is_read) 
                        VALUES (?, ?, ?, 0)''', (device_name, file_msg, datetime.now().isoformat()))
        
        conn.commit()
        log_activity('إرسال ملف خاص', f'تم إرسال ملف للعميل {device_name}')
        return jsonify({'message': 'تم الإرسال', 'file_path': final_filename, 'file_name': filename, 'type': file_type}), 201
    return jsonify({'error': 'نوع الملف غير مدعوم'}), 400

@app.route('/api/client-files/<device_name>', methods=['GET'])
def get_client_files(device_name):
    conn = get_db()
    files = conn.execute('SELECT * FROM client_files WHERE device_name = ? ORDER BY uploaded_at DESC', 
                         (device_name,)).fetchall()
    return jsonify([dict(ix) for ix in files])

@app.route('/api/client-files/<int:file_id>', methods=['DELETE'])
def delete_client_file(file_id):
    conn = get_db()
    file = conn.execute('SELECT file_path FROM client_files WHERE id = ?', (file_id,)).fetchone()
    if file:
        file_path = os.path.join(CLIENT_FILES_FOLDER, file['file_path'])
        if os.path.exists(file_path): os.remove(file_path)
        conn.execute('DELETE FROM client_files WHERE id = ?', (file_id,))
        conn.commit()
    return jsonify({'message': 'تم الحذف'}), 200

@app.route('/api/client-files/download/<int:file_id>', methods=['GET'])
def download_client_file(file_id):
    conn = get_db()
    file = conn.execute('SELECT * FROM client_files WHERE id = ?', (file_id,)).fetchone()
    if file:
        conn.execute('UPDATE client_files SET is_downloaded = 1 WHERE id = ?', (file_id,))
        conn.commit()
    if file:
        file_path = os.path.join(CLIENT_FILES_FOLDER, file['file_path'])
        if os.path.exists(file_path):
            return send_from_directory(CLIENT_FILES_FOLDER, file['file_path'], 
                                       as_attachment=False, download_name=file['file_name'])
    return jsonify({'error': 'الملف غير موجود'}), 404

@app.route('/api/send-expiration-alerts', methods=['POST'])
def send_expiration_alerts():
    data = request.json
    days_threshold, custom_message = int(data.get('days', 3)), data.get('message', '')
    conn = get_db()
    now = datetime.now()
    licenses = conn.execute('''SELECT l.*, c.name, c.device_name FROM licenses l 
                               LEFT JOIN clients c ON l.device_id = c.device_name 
                               WHERE l.is_active = 1 AND l.expires_at IS NOT NULL''').fetchall()
    alerts_sent = 0
    for lic in licenses:
        if lic['expires_at']:
            days_left = (datetime.fromisoformat(lic['expires_at']) - now).days
            if 0 <= days_left <= days_threshold:
                last_alert = conn.execute('''SELECT id FROM alert_log 
                                             WHERE device_name = ? AND license_id = ? 
                                             AND date(sent_at) = date('now')''', 
                                          (lic['device_id'], lic['id'])).fetchone()
                if not last_alert:
                    alert_msg = custom_message.replace('{name}', lic['name'] or 'عميلنا الكريم').replace('{days}', str(days_left)) if custom_message else f"مرحباً {lic['name'] or 'عميلنا الكريم'}، اشتراكك سينتهي خلال {days_left} يوم."
                    conn.execute('''INSERT INTO messages (device_name, client_message, created_at, is_read) 
                                    VALUES (?, ?, ?, 0)''', 
                                 (lic['device_name'] or lic['device_id'], alert_msg, now.isoformat()))
                    conn.execute('''INSERT INTO alert_log (device_name, license_id, alert_type, sent_at) 
                                    VALUES (?, ?, ?, ?)''', 
                                 (lic['device_id'], lic['id'], 'expiration_warning', now.isoformat()))
                    alerts_sent += 1
    conn.commit()
    log_activity('تنبيهات', f'تم إرسال {alerts_sent} تنبيه')
    return jsonify({'message': f'تم إرسال {alerts_sent} تنبيه', 'count': alerts_sent}), 200

@app.route('/api/alert-log', methods=['GET'])
def get_alert_log():
    conn = get_db()
    logs = conn.execute('SELECT * FROM alert_log ORDER BY sent_at DESC LIMIT 100').fetchall()
    return jsonify([dict(ix) for ix in logs])

@app.route('/api/activity-log', methods=['GET'])
def get_activity_log():
    conn = get_db()
    logs = conn.execute('SELECT * FROM activity_log ORDER BY created_at DESC LIMIT 100').fetchall()
    return jsonify([dict(ix) for ix in logs])

@app.route('/api/broadcast', methods=['POST'])
def send_broadcast():
    data = request.json
    message = data.get('message', '')
    if not message: return jsonify({'error': 'الرسالة فارغة'}), 400
    conn = get_db()
    clients = conn.execute('SELECT device_name FROM clients WHERE is_blocked = 0').fetchall()
    count, now = 0, datetime.now().isoformat()
    
    # تحسين: استخدام executemany للأداء الأفضل
    messages_data = [(client['device_name'], message, now, 0) for client in clients]
    conn.executemany('INSERT INTO messages (device_name, client_message, created_at, is_read) VALUES (?, ?, ?, ?)', messages_data)
    count = len(messages_data)
    
    conn.commit()
    log_activity('رسالة جماعية', f'تم الإرسال إلى {count} عميل')
    return jsonify({'message': 'تم الإرسال', 'count': count}), 200

@app.route('/api/softs', methods=['GET', 'POST'])
def handle_softs():
    conn = get_db()
    if request.method == 'GET':
        softs = conn.execute('SELECT * FROM softs ORDER BY created_at DESC').fetchall()
        return jsonify([dict(ix) for ix in softs])
    file = request.files.get('file')
    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        final_filename = datetime.now().strftime("%Y%m%d_%H%M%S_") + filename
        file.save(os.path.join(SOFTS_FOLDER, final_filename))
        conn.execute('INSERT INTO softs (name, version, file_path, created_at) VALUES (?, ?, ?, ?)', 
                     (request.form.get('name'), request.form.get('version'), final_filename, datetime.now().isoformat()))
        conn.commit()
        return jsonify({'message': 'تم الرفع', 'file_path': final_filename}), 201
    return jsonify({'error': 'خطأ'}), 400

@app.route('/api/softs/<int:soft_id>', methods=['DELETE'])
def delete_soft(soft_id):
    conn = get_db()
    soft = conn.execute('SELECT file_path FROM softs WHERE id = ?', (soft_id,)).fetchone()
    if soft:
        fp = os.path.join(SOFTS_FOLDER, soft['file_path'])
        if os.path.exists(fp): os.remove(fp)
        conn.execute('DELETE FROM softs WHERE id = ?', (soft_id,))
        conn.commit()
    return jsonify({'message': 'تم الحذف'}), 200

@app.route('/api/channels', methods=['GET', 'POST'])
def handle_channels():
    conn = get_db()
    if request.method == 'GET':
        channels = conn.execute('SELECT * FROM channels ORDER BY created_at DESC').fetchall()
        return jsonify([dict(ix) for ix in channels])
    file = request.files.get('file')
    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        final_filename = datetime.now().strftime("%Y%m%d_%H%M%S_") + filename
        file.save(os.path.join(CHANNELS_FOLDER, final_filename))
        conn.execute('INSERT INTO channels (name, satellite, file_path, created_at) VALUES (?, ?, ?, ?)', 
                     (request.form.get('name'), request.form.get('satellite'), final_filename, datetime.now().isoformat()))
        conn.commit()
        return jsonify({'message': 'تم الرفع', 'file_path': final_filename}), 201
    return jsonify({'error': 'خطأ'}), 400

@app.route('/api/channels/<int:channel_id>', methods=['DELETE'])
def delete_channel(channel_id):
    conn = get_db()
    ch = conn.execute('SELECT file_path FROM channels WHERE id = ?', (channel_id,)).fetchone()
    if ch:
        fp = os.path.join(CHANNELS_FOLDER, ch['file_path'])
        if os.path.exists(fp): os.remove(fp)
        conn.execute('DELETE FROM channels WHERE id = ?', (channel_id,))
        conn.commit()
    return jsonify({'message': 'تم الحذف'}), 200

@app.route('/uploads/<folder>/<filename>')
def download_file(folder, filename):
    target = SOFTS_FOLDER if folder == 'softs' else CHANNELS_FOLDER
    return send_from_directory(target, filename, as_attachment=True)

# ==========================================
# تشغيل السيرفر
# ==========================================
if __name__ == '__main__':
    import os
    
    with app.app_context():
        init_db()
    
    port = int(os.environ.get('PORT', 5000))
    
    print("=" * 50)
    print("✅ تم تهيئة قاعدة البيانات بنجاح")
    print(f"🌐 السيرفر يعمل على المنفذ: {port}")
    print("=" * 50)
    
    try:
        from waitress import serve
        print("🚀 يستخدم Waitress لـ 8 Threads متوازية")
        serve(app, host='0.0.0.0', port=port, threads=8)
    except ImportError:
        print("⚠️ Waitress غير مثبتة، استخدام Flask العادي")
        app.run(host='0.0.0.0', port=port)