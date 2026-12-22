
import os, re, time, sqlite3, zipfile, io, logging
from pathlib import Path
from datetime import datetime, timedelta
import telebot
from telebot import types

TOKEN = os.getenv("9083131980:AAFsTWbVkrTs0D0khvzouU_JpPv-iMelcNc", "").strip()
ADMIN_ID = int(os.getenv("9264725420", "0") or 0)
CHANNEL = os.getenv("https://t.me/DZ_EFOTBALL_24_X", "").strip()
OWNER = os.getenv("@XTl_K", "").strip()
NAME = os.getenv("BOT_NAME", "Hosting")
if not TOKEN or not ADMIN_ID:
    raise RuntimeError("Set BOT_TOKEN and ADMIN_ID in Railway Variables")

bot = telebot.TeleBot(TOKEN, parse_mode="HTML")
logging.basicConfig(level=logging.INFO)
log = logging.getLogger("hosting")
DATA = Path(os.getenv("DATA_DIR", "data"))
UPLOADS = DATA / "uploads"
UPLOADS.mkdir(parents=True, exist_ok=True)
DB = DATA / "hosting.db"

PLANS = {
 "free": ("🟢 Free — مجاني", "مجاني", "128 MB", "10%", "128 MB", 2),
 "light": ("⚡ Light", "150 ⭐ / 30 يوم", "256 MB", "25%", "512 MB", 5),
 "pro": ("🔥 Pro", "250 ⭐ / 30 يوم", "1 GB", "50%", "2 GB", 10),
 "elite": ("⚾ Elite", "600 ⭐ / 30 يوم", "2 GB", "100%", "3.95 GB", 20),
}
state = {}

def db():
    c = sqlite3.connect(DB, timeout=20)
    c.row_factory = sqlite3.Row
    return c

def init():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT, name TEXT, banned INTEGER DEFAULT 0, ref INTEGER);
        CREATE TABLE IF NOT EXISTS subs(id INTEGER PRIMARY KEY, expiry TEXT);
        CREATE TABLE IF NOT EXISTS servers(id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER, name TEXT, plan TEXT, status TEXT, created TEXT);
        CREATE TABLE IF NOT EXISTS files(id INTEGER PRIMARY KEY AUTOINCREMENT, sid INTEGER, uid INTEGER, name TEXT, path TEXT, size INTEGER, created TEXT);
        """)
init()

def admin(uid): return uid == ADMIN_ID
def banned(uid):
    with db() as c:
        r = c.execute("SELECT banned FROM users WHERE id=?", (uid,)).fetchone()
    return bool(r and r["banned"])

def subscribed(uid):
    if not CHANNEL: return True
    try:
        m = bot.get_chat_member(CHANNEL, uid)
        return m.status in ("member", "administrator", "creator")
    except Exception: return False

def paid(uid):
    if admin(uid): return True
    with db() as c:
        r = c.execute("SELECT expiry FROM subs WHERE id=?", (uid,)).fetchone()
    return bool(r and datetime.fromisoformat(r["expiry"]) > datetime.utcnow())

def home_kb(uid):
    k = types.InlineKeyboardMarkup(row_width=2)
    k.add(types.InlineKeyboardButton("🖥 إنشاء سيرفر", callback_data="create"))
    k.add(types.InlineKeyboardButton("📂 سيرفراتي", callback_data="servers"),
          types.InlineKeyboardButton("👤 حسابي", callback_data="account"))
    k.add(types.InlineKeyboardButton("🔗 رابط الإحالة", callback_data="ref"),
          types.InlineKeyboardButton("📌 حالة الخطة", callback_data="plan"))
    k.add(types.InlineKeyboardButton("📌 خطط السيرفرات", callback_data="plans"))
    if OWNER: k.add(types.InlineKeyboardButton("🧑‍💻 المطور", url="https://t.me/"+OWNER.lstrip("@")))
    if CHANNEL: k.add(types.InlineKeyboardButton("📣 القناة", url="https://t.me/"+CHANNEL.lstrip("@")))
    if admin(uid): k.add(types.InlineKeyboardButton("🛠 لوحة المطور", callback_data="admin"))
    return k

def home(chat, uid, first=""):
    bot.send_message(chat, f"⭐ أهلاً {first or 'بك'} في <b>{NAME}</b>\\nأنشئ سيرفرك وارفع ملفاتك وتابعها من القائمة.\\n\\nتنبيه: هذا الإصدار يحفظ الملفات ويديرها، ولا يشغّل كود المستخدمين داخل خدمة البوت.", reply_markup=home_kb(uid))

def gate(call):
    uid = call.from_user.id
    if banned(uid):
        bot.answer_callback_query(call.id, "حسابك محظور", show_alert=True); return False
    if not subscribed(uid):
        k = types.InlineKeyboardMarkup()
        k.add(types.InlineKeyboardButton("📣 اشترك", url="https://t.me/"+CHANNEL.lstrip("@")))
        k.add(types.InlineKeyboardButton("✅ تحقق", callback_data="check"))
        bot.send_message(call.message.chat.id, "اشترك في القناة أولاً.", reply_markup=k); return False
    return True

def valid_name(s):
    s = re.sub(r"[^A-Za-z0-9_\\- ء-ي]", "", s or "").strip()[:24]
    return s if len(s) >= 2 else None

def owned(uid, sid):
    with db() as c: return c.execute("SELECT * FROM servers WHERE id=? AND uid=?", (sid, uid)).fetchone()

def server_kb(sid):
    k = types.InlineKeyboardMarkup(row_width=2)
    k.add(types.InlineKeyboardButton("📤 رفع ملف", callback_data=f"upload:{sid}"))
    k.add(types.InlineKeyboardButton("📂 ملفاتي", callback_data=f"files:{sid}"),
          types.InlineKeyboardButton("📌 الحالة", callback_data=f"status:{sid}"))
    k.add(types.InlineKeyboardButton("⬅️ القائمة", callback_data="servers"))
    return k

@bot.message_handler(commands=["start"])
def start(m):
    args = (m.text or "").split(maxsplit=1)
    ref = None
    if len(args)>1 and args[1].startswith("ref_"):
        try: ref = int(args[1][4:])
        except: pass
    with db() as c:
        c.execute("INSERT OR IGNORE INTO users(id,username,name,ref) VALUES(?,?,?,?)",
                  (m.from_user.id, m.from_user.username or "", m.from_user.first_name or "", ref))
    if banned(m.from_user.id): return bot.reply_to(m, "⛔ حسابك محظور.")
    if not subscribed(m.from_user.id):
        k=types.InlineKeyboardMarkup()
        k.add(types.InlineKeyboardButton("📣 اشترك",url="https://t.me/"+CHANNEL.lstrip("@")))
        k.add(types.InlineKeyboardButton("✅ تحقق",callback_data="check"))
        return bot.send_message(m.chat.id,"يجب الاشتراك في القناة أولاً.",reply_markup=k)
    home(m.chat.id,m.from_user.id,m.from_user.first_name)

@bot.callback_query_handler(func=lambda c:c.data=="check")
def check(c):
    if subscribed(c.from_user.id): home(c.message.chat.id,c.from_user.id,c.from_user.first_name)
    else: bot.answer_callback_query(c.id,"لم يتم العثور على الاشتراك",show_alert=True)

@bot.callback_query_handler(func=lambda c:c.data=="plans")
def plans(c):
    if not gate(c): return
    msg="🧩 <b>خطط السيرفرات</b>\\n\\n"
    for p in PLANS.values():
        msg += f"{p[0]} — {p[1]}\\n◇ RAM {p[2]} • CPU {p[3]} • Disk {p[4]}\\n◇ حد الملفات: {p[5]}\\n\\n"
    msg += "الموارد المعروضة حدود تنظيمية داخل البوت وليست موارد فعلية مخصصة من Railway."
    bot.send_message(c.message.chat.id,msg)

@bot.callback_query_handler(func=lambda c:c.data=="create")
def create(c):
    if not gate(c): return
    state[c.from_user.id]={"step":"name"}
    bot.send_message(c.message.chat.id,"🖥 أرسل اسم السيرفر (2 إلى 24 حرفاً).")

@bot.message_handler(func=lambda m:m.from_user.id in state and state[m.from_user.id].get("step")=="name",content_types=["text"])
def getname(m):
    n=valid_name(m.text)
    if not n: return bot.reply_to(m,"الاسم غير صالح، حاول مجدداً.")
    state[m.from_user.id]={"step":"plan","name":n}
    k=types.InlineKeyboardMarkup(row_width=1)
    for key,p in PLANS.items(): k.add(types.InlineKeyboardButton(p[0]+" — "+p[1],callback_data="pick:"+key))
    k.add(types.InlineKeyboardButton("🚫 إلغاء",callback_data="cancel"))
    bot.send_message(m.chat.id,f"✅ الاسم: <b>{n}</b>\\nاختر الخطة:",reply_markup=k)

@bot.callback_query_handler(func=lambda c:c.data.startswith("pick:"))
def pick(c):
    if not gate(c): return
    s=state.get(c.from_user.id); key=c.data.split(":",1)[1]
    if not s or s.get("step")!="plan" or key not in PLANS: return bot.answer_callback_query(c.id,"ابدأ من جديد",show_alert=True)
    if key != "free" and not paid(c.from_user.id):
        return bot.answer_callback_query(c.id,"هذه الخطة تحتاج تفعيل اشتراك من المطور.",show_alert=True)
    s.update(step="confirm",plan=key); p=PLANS[key]
    k=types.InlineKeyboardMarkup()
    k.add(types.InlineKeyboardButton("✅ تأكيد إنشاء السيرفر",callback_data="confirm"))
    k.add(types.InlineKeyboardButton("🚫 إلغاء",callback_data="cancel"))
    bot.send_message(c.message.chat.id,f"🖥 <b>{s['name']}</b>\\n{p[0]}\\nRAM {p[2]} • CPU {p[3]} • Disk {p[4]}\\nالتكلفة: {p[1]}\\n\\nتأكيد؟",reply_markup=k)

@bot.callback_query_handler(func=lambda c:c.data=="confirm")
def confirm(c):
    if not gate(c): return
    s=state.get(c.from_user.id)
    if not s or s.get("step")!="confirm": return bot.answer_callback_query(c.id,"ابدأ من جديد",show_alert=True)
    with db() as d:
        cur=d.execute("INSERT INTO servers(uid,name,plan,status,created) VALUES(?,?,?,?,?)",
                      (c.from_user.id,s["name"],s["plan"],"Created",datetime.utcnow().isoformat()))
        sid=cur.lastrowid
    state.pop(c.from_user.id,None)
    bot.send_message(c.message.chat.id,f"✅ تم إنشاء سجل السيرفر <b>{s['name']}</b>\\nالحالة: 📦 تم الإنشاء\\nيمكنك رفع ملفات المشروع.",reply_markup=server_kb(sid))

@bot.callback_query_handler(func=lambda c:c.data=="cancel")
def cancel(c):
    state.pop(c.from_user.id,None); home(c.message.chat.id,c.from_user.id)

@bot.callback_query_handler(func=lambda c:c.data=="servers")
def servers(c):
    if not gate(c): return
    with db() as d: rows=d.execute("SELECT * FROM servers WHERE uid=? ORDER BY id DESC",(c.from_user.id,)).fetchall()
    if not rows: return bot.send_message(c.message.chat.id,"ليس لديك سيرفرات بعد.")
    for s in rows:
        k=types.InlineKeyboardMarkup()
        k.add(types.InlineKeyboardButton("فتح وإدارة ⚙️",callback_data=f"open:{s['id']}"))
        bot.send_message(c.message.chat.id,f"🖥 <b>{s['name']}</b>\\nالخطة: {PLANS[s['plan']][0]}\\nالحالة: {s['status']}",reply_markup=k)

@bot.callback_query_handler(func=lambda c:c.data.startswith("open:"))
def open_server(c):
    sid=int(c.data.split(":")[1]); s=owned(c.from_user.id,sid)
    if not s: return bot.answer_callback_query(c.id,"السيرفر غير موجود",show_alert=True)
    p=PLANS[s["plan"]]
    bot.send_message(c.message.chat.id,f"🖥 <b>{s['name']}</b>\\nRAM {p[2]} • CPU {p[3]} • Disk {p[4]}\\nالحالة: {s['status']}",reply_markup=server_kb(sid))

@bot.callback_query_handler(func=lambda c:c.data.startswith(("upload:","files:","status:")))
def server_ops(c):
    action,raw=c.data.split(":"); sid=int(raw); s=owned(c.from_user.id,sid)
    if not s: return bot.answer_callback_query(c.id,"السيرفر غير موجود",show_alert=True)
    if action=="upload":
        state[c.from_user.id]={"step":"upload","sid":sid}
        bot.send_message(c.message.chat.id,"📤 أرسل ملف .py أو .zip أو .php (حتى 20MB). سيُحفظ فقط ولن يُنفّذ داخل خدمة البوت.")
    elif action=="status":
        bot.send_message(c.message.chat.id,f"📌 الحالة: {s['status']}\\nهذا إصدار إدارة ملفات، لا توجد عملية تشغيل فعلية.")
    else:
        with db() as d: rows=d.execute("SELECT name,size FROM files WHERE sid=? AND uid=?",(sid,c.from_user.id)).fetchall()
        bot.send_message(c.message.chat.id,"📂 الملفات:\\n"+("\\n".join(f"• {r['name']} — {r['size']} bytes" for r in rows) if rows else "لا توجد ملفات."))

@bot.message_handler(content_types=["document"])
def upload(m):
    s=state.get(m.from_user.id)
    if not s or s.get("step")!="upload": return bot.reply_to(m,"افتح سيرفرك واضغط رفع ملف أولاً.")
    sid=s["sid"]
    if not owned(m.from_user.id,sid): return bot.reply_to(m,"السيرفر غير موجود.")
    name=Path(m.document.file_name or "file").name
    ext=Path(name).suffix.lower()
    if ext not in (".py",".zip",".php"): return bot.reply_to(m,"المسموح: PY وZIP وPHP.")
    if m.document.file_size>20*1024*1024: return bot.reply_to(m,"الحد 20MB.")
    try:
        fi=bot.get_file(m.document.file_id); data=bot.download_file(fi.file_path)
        if ext==".zip":
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                total=0
                for x in z.infolist():
                    p=Path(x.filename)
                    if p.is_absolute() or ".." in p.parts: return bot.reply_to(m,"ZIP يحتوي مساراً غير آمن.")
                    total+=x.file_size
                    if total>100*1024*1024 or len(z.infolist())>300: return bot.reply_to(m,"ZIP أكبر من الحدود.")
        folder=UPLOADS/str(m.from_user.id)/str(sid); folder.mkdir(parents=True,exist_ok=True)
        stored=f"{int(time.time())}_{re.sub(r'[^A-Za-z0-9_.-]','_',name)}"
        path=folder/stored; path.write_bytes(data)
        with db() as d:
            d.execute("INSERT INTO files(sid,uid,name,path,size,created) VALUES(?,?,?,?,?,?)",
                      (sid,m.from_user.id,name,str(path),len(data),datetime.utcnow().isoformat()))
        state.pop(m.from_user.id,None)
        bot.reply_to(m,f"✅ تم حفظ <b>{name}</b> في السيرفر #{sid}.\\nالحجم: {len(data)} bytes\\nلم يتم تشغيل الملف.")
    except zipfile.BadZipFile: bot.reply_to(m,"ملف ZIP غير صالح.")
    except Exception:
        log.exception("upload error"); bot.reply_to(m,"فشل رفع الملف.")

@bot.callback_query_handler(func=lambda c:c.data=="account")
def account(c):
    with db() as d:
        ns=d.execute("SELECT COUNT(*) n FROM servers WHERE uid=?",(c.from_user.id,)).fetchone()["n"]
        nf=d.execute("SELECT COUNT(*) n FROM files WHERE uid=?",(c.from_user.id,)).fetchone()["n"]
    bot.send_message(c.message.chat.id,f"👤 حسابك\\nID: <code>{c.from_user.id}</code>\\nالاشتراك: {'مفعّل' if paid(c.from_user.id) else 'غير مفعّل'}\\nالسيرفرات: {ns}\\nالملفات: {nf}")

@bot.callback_query_handler(func=lambda c:c.data=="ref")
def ref(c):
    me=bot.get_me(); bot.send_message(c.message.chat.id,f"🔗 رابط الإحالة:\\n<code>https://t.me/{me.username}?start=ref_{c.from_user.id}</code>")

@bot.callback_query_handler(func=lambda c:c.data=="plan")
def plan(c): bot.send_message(c.message.chat.id,"📌 حالة الاشتراك: "+("مفعّل" if paid(c.from_user.id) else "غير مفعّل"))

@bot.callback_query_handler(func=lambda c:c.data=="admin")
def admin_panel(c):
    if not admin(c.from_user.id): return
    bot.send_message(c.message.chat.id,"🛠 لوحة المطور\\n/add_subscription USER_ID DAYS\\n/remove_subscription USER_ID\\n/ban USER_ID\\n/unban USER_ID\\n/broadcast نص")

@bot.message_handler(commands=["add_subscription","remove_subscription"])
def subs_cmd(m):
    if not admin(m.from_user.id): return
    try:
        p=m.text.split(); uid=int(p[1])
        with db() as d:
            if p[0]=="/add_subscription":
                days=max(1,min(int(p[2]),3650)); expiry=datetime.utcnow()+timedelta(days=days)
                d.execute("INSERT OR REPLACE INTO subs(id,expiry) VALUES(?,?)",(uid,expiry.isoformat()))
                bot.reply_to(m,f"✅ تم تفعيل الاشتراك {days} يوم.")
            else:
                d.execute("DELETE FROM subs WHERE id=?",(uid,)); bot.reply_to(m,"تم حذف الاشتراك.")
    except: bot.reply_to(m,"صيغة الإضافة: /add_subscription USER_ID DAYS أو /remove_subscription USER_ID")

@bot.message_handler(commands=["ban","unban"])
def ban_cmd(m):
    if not admin(m.from_user.id): return
    try:
        uid=int(m.text.split()[1])
        with db() as d: d.execute("UPDATE users SET banned=? WHERE id=?",(1 if m.text.startswith("/ban ") else 0,uid))
        bot.reply_to(m,"✅ تم تحديث الحظر.")
    except: bot.reply_to(m,"اكتب /ban USER_ID أو /unban USER_ID")

@bot.message_handler(commands=["broadcast"])
def broadcast(m):
    if not admin(m.from_user.id): return
    msg=m.text.partition(" ")[2].strip()
    if not msg: return bot.reply_to(m,"اكتب /broadcast نص الرسالة")
    with db() as d: ids=[x["id"] for x in d.execute("SELECT id FROM users")]
    sent=0
    for uid in ids:
        try: bot.send_message(uid,msg); sent+=1
        except: pass
    bot.reply_to(m,f"تم الإرسال إلى {sent} مستخدم.")

if __name__=="__main__":
    log.info("Starting hosting manager")
    bot.infinity_polling(skip_pending=True,timeout=30,long_polling_timeout=30)
