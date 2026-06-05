import requests
import random
import time
import threading
import sqlite3
import uuid
import re
import os
from datetime import datetime

# ==================== تنظیمات ====================
TOKEN = "1392170754:MRbYgR-OQC9xYtCHTYlp9HXIaL3yGhXYlGE"
BASE_URL = f"https://tapi.bale.ai/bot{TOKEN}"
BOT_USERNAME = "vazhinobot"
# =================================================

PERSIAN_LETTERS = list("ابتجحخدرزسشصعفقکگلمنوهی")
user_games = {}
waiting_queue = []
invite_links = {}

# ==================== بارگذاری دیکشنری ====================
print("📚 در حال بارگذاری دیکشنری کلمات فارسی...")
ALL_WORDS = set()

# ۱. کلمات ۲ حرفی - از فایل words_2.py
try:
    from words_2 import WORDS_2
    ALL_WORDS.update(WORDS_2)
    print(f"✅ {len(WORDS_2)} کلمه ۲ حرفی (از words_2.py)")
except:
    print("⚠️ فایل words_2.py پیدا نشد.")

# ۲. کلمات ۳ حرفی - از فایل words_3.py
try:
    from words_3 import WORDS_3
    ALL_WORDS.update(WORDS_3)
    print(f"✅ {len(WORDS_3)} کلمه ۳ حرفی (از words_3.py)")
except:
    print("⚠️ فایل words_3.py پیدا نشد.")

# ۳. کلمات ۴ تا ۷ حرفی - از دو فایل txt
txt_files = ['persian-words.txt', 'persian_words.txt']
count = 0
for filename in txt_files:
    try:
        if os.path.exists(filename):
            with open(filename, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if line:
                        clean = re.sub(r'<[^>]+>', '', line)
                        clean = re.sub(r'&nbsp;', '', clean)
                        clean = re.sub(r'\s+', ' ', clean).strip()
                        if ' ' in clean:
                            word = clean.split(' ')[0].strip()
                        else:
                            word = clean
                        if word and 4 <= len(word) <= 7:
                            ALL_WORDS.add(word)
                            count += 1
            print(f"✅ {filename} بارگذاری شد.")
    except Exception as e:
        print(f"⚠️ خطا در {filename}: {e}")

print(f"📚 مجموع کل کلمات: {len(ALL_WORDS)}")

# ==================== پایگاه داده SQLite ====================

conn = sqlite3.connect('wordsaz.db', check_same_thread=False)
cursor = conn.cursor()

cursor.executescript('''
    CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        username TEXT,
        display_name TEXT,
        best_score_bot INTEGER DEFAULT 0,
        best_score_random INTEGER DEFAULT 0,
        best_score_friend INTEGER DEFAULT 0,
        total_games INTEGER DEFAULT 0,
        total_wins INTEGER DEFAULT 0,
        created_at TEXT
    );
    
    CREATE TABLE IF NOT EXISTS games (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        mode TEXT,
        score INTEGER,
        opponent_name TEXT,
        won BOOLEAN,
        words_found TEXT,
        played_at TEXT,
        FOREIGN KEY(user_id) REFERENCES users(user_id)
    );
''')
conn.commit()

def db_get_user(user_id):
    cursor.execute('SELECT * FROM users WHERE user_id = ?', (user_id,))
    return cursor.fetchone()

def db_create_user(user_id, username):
    cursor.execute('''
        INSERT OR IGNORE INTO users (user_id, username, display_name, created_at)
        VALUES (?, ?, ?, ?)
    ''', (user_id, username, username, datetime.now().isoformat()))
    conn.commit()
    return db_get_user(user_id)

def db_update_display_name(user_id, new_name):
    cursor.execute('UPDATE users SET display_name = ? WHERE user_id = ?', (new_name, user_id))
    conn.commit()

def db_update_best_score(user_id, mode, score):
    col_map = {'bot': 'best_score_bot', 'random': 'best_score_random', 'friend': 'best_score_friend'}
    col = col_map.get(mode, 'best_score_bot')
    cursor.execute(f'UPDATE users SET {col} = MAX({col}, ?) WHERE user_id = ?', (score, user_id))
    conn.commit()

def db_save_game(user_id, mode, score, opponent_name, won, words_found):
    cursor.execute('''
        INSERT INTO games (user_id, mode, score, opponent_name, won, words_found, played_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    ''', (user_id, mode, score, opponent_name, won, ','.join(words_found), datetime.now().isoformat()))
    cursor.execute('UPDATE users SET total_games = total_games + 1 WHERE user_id = ?', (user_id,))
    if won:
        cursor.execute('UPDATE users SET total_wins = total_wins + 1 WHERE user_id = ?', (user_id,))
    conn.commit()

def db_get_leaderboard(limit=10):
    cursor.execute('''
        SELECT display_name, best_score_random, total_games, total_wins
        FROM users
        WHERE best_score_random > 0
        ORDER BY best_score_random DESC
        LIMIT ?
    ''', (limit,))
    return cursor.fetchall()

def db_get_profile(user_id):
    cursor.execute('''
        SELECT display_name, best_score_bot, best_score_random, best_score_friend, total_games, total_wins
        FROM users WHERE user_id = ?
    ''', (user_id,))
    return cursor.fetchone()

# ==================== توابع API ====================

def api_call(method, data=None):
    url = f"{BASE_URL}/{method}"
    try:
        if data:
            resp = requests.post(url, json=data, timeout=10)
        else:
            resp = requests.get(url, timeout=10)
        return resp.json()
    except Exception as e:
        print(f"❌ خطا {method}: {e}")
        return None

def get_updates(offset=None):
    params = {"timeout": 30, "limit": 1}
    if offset:
        params["offset"] = offset
    url = f"{BASE_URL}/getUpdates"
    try:
        resp = requests.get(url, params=params, timeout=35)
        data = resp.json()
        if data.get("ok"):
            return data["result"]
    except Exception as e:
        print(f"❌ getUpdates: {e}")
    return []

def send_message(chat_id, text, reply_markup=None):
    data = {"chat_id": chat_id, "text": text}
    if reply_markup:
        data["reply_markup"] = reply_markup
    return api_call("sendMessage", data)

def edit_message(chat_id, message_id, text, reply_markup=None):
    data = {"chat_id": chat_id, "message_id": message_id, "text": text}
    if reply_markup:
        data["reply_markup"] = reply_markup
    return api_call("editMessageText", data)

def delete_message(chat_id, message_id):
    return api_call("deleteMessage", {"chat_id": chat_id, "message_id": message_id})

def answer_callback(callback_id, text, show_alert=True):
    data = {"callback_query_id": callback_id, "text": text, "show_alert": show_alert}
    return api_call("answerCallbackQuery", data)

# ==================== کیبوردها ====================

def keyboard_main_menu():
    return {
        "keyboard": [
            ["🧩 بازی با ناشناس"],
            ["🎯 بازی با دوستان"],
            ["🤖 بازی با ربات"],
            ["👤 پروفایل"],
            ["📊 جدول امتیازات"]
        ],
        "resize_keyboard": True
    }

def keyboard_profile():
    return {
        "keyboard": [
            ["✏️ ویرایش نام"],
            ["📈 رکوردهای من"],
            ["🔙 برگشت به منو"]
        ],
        "resize_keyboard": True
    }

def keyboard_back_only():
    return {
        "keyboard": [["🔙 برگشت به منو"]],
        "resize_keyboard": True
    }

def keyboard_remove():
    return {"remove_keyboard": True}

def keyboard_cancel_search():
    return {
        "keyboard": [["❌ انصراف از جستجو"]],
        "resize_keyboard": True
    }

def keyboard_cancel_game():
    return {
        "keyboard": [["🚫 انصراف از بازی"]],
        "resize_keyboard": True
    }

def build_game_keyboard(letters, current_word):
    keyboard = []
    row = []
    for letter in letters:
        row.append({"text": letter, "callback_data": f"l_{letter}"})
        if len(row) == 5:
            keyboard.append(row)
            row = []
    if row:
        keyboard.append(row)
    
    display = " ".join(list(current_word)) if current_word else "✏️"
    keyboard.append([{"text": f"📝 {display}", "callback_data": "noop"}])
    keyboard.append([
        {"text": "⬅ حذف", "callback_data": "del"},
        {"text": "🔄 پاک", "callback_data": "clr"}
    ])
    return {"inline_keyboard": keyboard}

# ==================== منطق بازی ====================

def get_score(length):
    scores = {2: 1, 3: 3, 4: 4, 5: 6, 6: 8, 7: 10}
    return scores.get(length, 0)

def get_random_letters(count=10):
    return random.sample(PERSIAN_LETTERS, min(count, len(PERSIAN_LETTERS)))

def is_valid_persian_word(word):
    return word in ALL_WORDS

def format_game_message(state):
    elapsed = time.time() - state["start_time"]
    rem = max(0, state["duration"] - int(elapsed))
    m, s = divmod(rem, 60)
    text = f"⏰ {m}:{s:02d} | ⭐ {state['score']}\n\n"
    text += f"🧩 {state['current_word'] if state['current_word'] else '...'}\n"
    if state["found_words"]:
        text += f"📋 {', '.join(state['found_words'])}\n"
    
    # نمایش اطلاعات حریف
    if state.get("opponent_id"):
        opp_id = state["opponent_id"]
        if opp_id in user_games:
            opp_state = user_games[opp_id]
            opp_name = opp_state.get("my_name") or state.get("opponent_name", "حریف")
            opp_score = opp_state.get("score", 0)
            opp_words = ', '.join(opp_state.get("found_words", [])) if opp_state.get("found_words") else '...'
            text += f"\n━━━━━━━━━━━━━━━━"
            text += f"\n👤 {opp_name}"
            text += f"\n⭐ {opp_score} | 📋 {opp_words}"
    
    return text

def check_word(word, state):
    if word in state["found_words"]:
        return None, "duplicate"
    if not is_valid_persian_word(word):
        return None, None
    points = get_score(len(word))
    state["found_words"].append(word)
    state["score"] += points
    return points, "valid"

def end_game_bot(user_id, chat_id):
    state = user_games.get(user_id)
    if not state:
        return
    state["active"] = False
    final = f"⏰ زمان تموم شد!\n⭐ امتیاز: {state['score']}\n📋 {', '.join(state['found_words'])}"
    db_update_best_score(user_id, 'bot', state['score'])
    db_save_game(user_id, 'bot', state['score'], None, state['score'] > 0, state['found_words'])
    send_message(chat_id, final, keyboard_main_menu())
    if state.get("message_id"):
        delete_message(chat_id, state["message_id"])
    del user_games[user_id]

def end_game_random(user1_id, user1_chat, user2_id, user2_chat, mode='random'):
    u1 = user_games.get(user1_id)
    u2 = user_games.get(user2_id)
    if not u1 or not u2:
        return
    
    u1["active"] = False
    u2["active"] = False
    
    if u1["score"] > u2["score"]:
        winner_id = user1_id
        is_tie = False
    elif u2["score"] > u1["score"]:
        winner_id = user2_id
        is_tie = False
    else:
        winner_id = None
        is_tie = True
    
    db_update_best_score(user1_id, mode, u1['score'])
    db_update_best_score(user2_id, mode, u2['score'])
    db_save_game(user1_id, mode, u1['score'], u2.get('opponent_name', ''), user1_id == winner_id, u1['found_words'])
    db_save_game(user2_id, mode, u2['score'], u1.get('opponent_name', ''), user2_id == winner_id, u2['found_words'])
    
    name1 = db_get_profile(user1_id)
    name2 = db_get_profile(user2_id)
    display1 = name1[0] if name1 else u1.get("my_name", "تو")
    display2 = name2[0] if name2 else u2.get("my_name", "حریف")
    
    words1 = ', '.join(u1['found_words']) if u1['found_words'] else 'هیچی'
    words2 = ', '.join(u2['found_words']) if u2['found_words'] else 'هیچی'
    
    if is_tie:
        result_text1 = "🤝 مساوی!"
        result_text2 = "🤝 مساوی!"
    elif winner_id == user1_id:
        result_text1 = "🏆 تو برنده شدی! 🎉"
        result_text2 = "😔 باختی!"
    else:
        result_text1 = "😔 باختی!"
        result_text2 = "🏆 تو برنده شدی! 🎉"
    
    final1 = f"{result_text1}\n\n⭐ امتیاز تو: {u1['score']}\n📋 کلمات تو: {words1}\n\n⭐ امتیاز {display2}: {u2['score']}\n📋 کلمات {display2}: {words2}"
    final2 = f"{result_text2}\n\n⭐ امتیاز تو: {u2['score']}\n📋 کلمات تو: {words2}\n\n⭐ امتیاز {display1}: {u1['score']}\n📋 کلمات {display1}: {words1}"
    
    send_message(user1_chat, final1, keyboard_main_menu())
    send_message(user2_chat, final2, keyboard_main_menu())
    
    if u1.get("message_id"):
        delete_message(user1_chat, u1["message_id"])
    if u2.get("message_id"):
        delete_message(user2_chat, u2["message_id"])
    
    if user1_id in user_games:
        del user_games[user1_id]
    if user2_id in user_games:
        del user_games[user2_id]

def generate_invite_link(user_id, chat_id, user_name):
    code = uuid.uuid4().hex[:8].upper()
    invite_links[code] = {
        "host_id": user_id,
        "host_chat": chat_id,
        "host_name": user_name,
        "created_at": time.time()
    }
    link = f"https://ble.ir/{BOT_USERNAME}?start=invite_{code}"
    return link, code

def start_friend_game(host_id, host_chat, host_name, guest_id, guest_chat, guest_name):
    for code in list(invite_links.keys()):
        if invite_links[code]["host_id"] == host_id:
            del invite_links[code]
    start_game_vs_random(host_id, host_chat, host_name, guest_id, guest_chat, guest_name, mode='friend')

def start_game_vs_bot(user_id, chat_id):
    letters = get_random_letters(10)
    state = {
        "letters": letters,
        "current_word": "",
        "found_words": [],
        "score": 0,
        "start_time": time.time(),
        "duration": 300,
        "active": True,
        "message_id": None,
        "mode": "bot",
        "opponent_name": None,
        "opponent_id": None,
        "chat_id": chat_id,
        "my_name": None
    }
    user_games[user_id] = state
    
    txt = format_game_message(state)
    kb = build_game_keyboard(letters, "")
    result = send_message(chat_id, txt, kb)
    if result and result.get("ok"):
        state["message_id"] = result["result"]["message_id"]
    
    # ارسال پیام با دکمه انصراف
    send_message(chat_id, "🎮 بازی شروع شد! برای لغو دکمه زیر رو بزن:", keyboard_cancel_game())
    
    def timer():
        while user_id in user_games and user_games[user_id].get("active"):
            time.sleep(10)
            if user_id not in user_games:
                break
            s = user_games[user_id]
            if not s.get("active"):
                break
            elapsed = time.time() - s["start_time"]
            if elapsed >= s["duration"]:
                end_game_bot(user_id, chat_id)
                break
            txt = format_game_message(s)
            kb = build_game_keyboard(s["letters"], s["current_word"])
            edit_message(chat_id, s["message_id"], txt, kb)
    
    threading.Thread(target=timer, daemon=True).start()

def start_game_vs_random(user1_id, user1_chat, user1_name, user2_id, user2_chat, user2_name, mode='random'):
    letters = get_random_letters(10)
    
    state1 = {
        "letters": letters.copy(), "current_word": "", "found_words": [],
        "score": 0, "start_time": time.time(), "duration": 120,
        "active": True, "message_id": None, "mode": mode,
        "opponent_name": user2_name, "opponent_id": user2_id,
        "chat_id": user1_chat, "my_name": user1_name
    }
    user_games[user1_id] = state1
    
    state2 = {
        "letters": letters.copy(), "current_word": "", "found_words": [],
        "score": 0, "start_time": time.time(), "duration": 120,
        "active": True, "message_id": None, "mode": mode,
        "opponent_name": user1_name, "opponent_id": user1_id,
        "chat_id": user2_chat, "my_name": user2_name
    }
    user_games[user2_id] = state2
    
    txt1 = format_game_message(state1)
    kb1 = build_game_keyboard(letters, "")
    r1 = send_message(user1_chat, txt1, kb1)
    if r1 and r1.get("ok"):
        state1["message_id"] = r1["result"]["message_id"]
    
    txt2 = format_game_message(state2)
    kb2 = build_game_keyboard(letters, "")
    r2 = send_message(user2_chat, txt2, kb2)
    if r2 and r2.get("ok"):
        state2["message_id"] = r2["result"]["message_id"]
    
    # ارسال دکمه انصراف
    send_message(user1_chat, "🎮 بازی شروع شد! برای لغو دکمه زیر رو بزن:", keyboard_cancel_game())
    send_message(user2_chat, "🎮 بازی شروع شد! برای لغو دکمه زیر رو بزن:", keyboard_cancel_game())
    
    def timer():
        while True:
            time.sleep(10)
            u1 = user_games.get(user1_id, {})
            u2 = user_games.get(user2_id, {})
            if not u1.get("active") or not u2.get("active"):
                break
            elapsed = time.time() - u1["start_time"]
            if elapsed >= u1["duration"]:
                end_game_random(user1_id, user1_chat, user2_id, user2_chat, mode)
                break
            txt1 = format_game_message(u1)
            kb1 = build_game_keyboard(u1["letters"], u1["current_word"])
            edit_message(user1_chat, u1["message_id"], txt1, kb1)
            txt2 = format_game_message(u2)
            kb2 = build_game_keyboard(u2["letters"], u2["current_word"])
            edit_message(user2_chat, u2["message_id"], txt2, kb2)
    
    threading.Thread(target=timer, daemon=True).start()

# ==================== حالت انتظار ====================
waiting_for_name = {}

# ==================== پردازش callback ====================

def handle_callback(callback):
    user_id = callback["from"]["id"]
    cb_id = callback["id"]
    data = callback.get("data", "")
    msg = callback.get("message", {})
    chat_id = msg.get("chat", {}).get("id")
    msg_id = msg.get("message_id")
    
    if user_id not in user_games or not user_games[user_id].get("active"):
        return
    
    state = user_games[user_id]
    
    if data.startswith("l_"):
        letter = data[2:]
        state["current_word"] += letter
        word = state["current_word"]
        points, status = check_word(word, state)
        
        if status == "valid":
            answer_callback(cb_id, f"🎉 آفرین! کلمه '{word}' رو درست حدس زدی! ⭐+{points}")
            # فقط اگه کلمه ۴ حرفی یا بیشتر بود، رشته حدس پاک بشه
            if len(word) >= 4:
                state["current_word"] = ""
        elif len(word) >= 7:
            answer_callback(cb_id, "⚠️ حدس پاک شد.")
            state["current_word"] = ""
    
    elif data == "del":
        if state["current_word"]:
            state["current_word"] = state["current_word"][:-1]
    
    elif data == "clr":
        if state["current_word"]:
            state["current_word"] = ""
            answer_callback(cb_id, "⚠️ حدس پاک شد.")
    
    txt = format_game_message(state)
    kb = build_game_keyboard(state["letters"], state["current_word"])
    edit_message(chat_id, msg_id, txt, kb)

# ==================== پردازش پیام‌ها ====================

def handle_message(message):
    user_id = message["from"]["id"]
    username = message["from"].get("username", "")
    first_name = message["from"].get("first_name", "ناشناس")
    chat_id = message["chat"]["id"]
    text = message.get("text", "")
    
    db_create_user(user_id, username)
    
    # حالت ویرایش نام
    if user_id in waiting_for_name and waiting_for_name[user_id]:
        if text == "🔙 برگشت به منو":
            waiting_for_name[user_id] = False
            show_profile(chat_id, user_id)
            return
        
        new_name = text.strip()
        if len(new_name) > 30:
            send_message(chat_id, "❌ نام خیلی طولانیه! حداکثر ۳۰ حرف.", keyboard_back_only())
            return
        if len(new_name) < 1:
            send_message(chat_id, "❌ نام نمی‌تونه خالی باشه.", keyboard_back_only())
            return
        
        db_update_display_name(user_id, new_name)
        waiting_for_name[user_id] = False
        send_message(chat_id, f"✅ نام با موفقیت به '{new_name}' تغییر کرد!", keyboard_profile())
        return
    
    # هندل لینک دعوت
    if text.startswith("/start invite_"):
        code = text.replace("/start invite_", "").strip()
        
        if code in invite_links:
            invite = invite_links[code]
            host_id = invite["host_id"]
            
            if host_id != user_id and host_id not in user_games:
                host_chat = invite["host_chat"]
                host_name = invite["host_name"]
                
                send_message(chat_id, f"🎯 به بازی {host_name} ⚔️پیوستی! دوئل شروع شد.", keyboard_remove())
                send_message(host_chat, f"🎯 {first_name} به بازیت پیوست! بازی شروع شد.", keyboard_remove())
                
                del invite_links[code]
                start_friend_game(host_id, host_chat, host_name, user_id, chat_id, first_name)
                return
            elif host_id == user_id:
                send_message(chat_id, "❌ نمی‌تونی با خودت بازی کنی!", keyboard_main_menu())
                return
            else:
                send_message(chat_id, "❌ این بازی دیگه فعال نیست.", keyboard_main_menu())
                return
        else:
            send_message(chat_id, "❌ لینک دعوت منقضی شده یا نامعتبره.", keyboard_main_menu())
            return
    
    # ========== دکمه انصراف از بازی ==========
    if text == "🚫 انصراف از بازی":
        if user_id in user_games and user_games[user_id].get("active"):
            state = user_games[user_id]
            state["active"] = False
            mode = state.get("mode", "")
            opponent_id = state.get("opponent_id")
            
            if mode in ("random", "friend") and opponent_id and opponent_id in user_games:
                opp_state = user_games[opponent_id]
                opp_state["active"] = False
                opp_chat = opp_state.get("chat_id")
                if opp_chat:
                    send_message(opp_chat, "🚫 حریف از بازی خارج شد. بازی لغو شد.", keyboard_main_menu())
                    if opp_state.get("message_id"):
                        delete_message(opp_chat, opp_state["message_id"])
                if opponent_id in user_games:
                    del user_games[opponent_id]
            
            if state.get("message_id"):
                delete_message(chat_id, state["message_id"])
            del user_games[user_id]
            
            send_message(chat_id, "🚫 بازی لغو شد.", keyboard_main_menu())
        else:
            send_message(chat_id, "🎮 بازی فعالی نداری!", keyboard_main_menu())
        return
    
    # ========== دکمه‌های کیبوردی ==========
    
    if text == "/start" or text == "🔙 برگشت به منو":
        profile = db_get_profile(user_id)
        display = profile[0] if profile else first_name
        send_message(chat_id, f"🎮 سلام {display}به واژینو خوش اومدی!\n🛡️دوست داری با کی دوئل کنی؟⚔️\nاز دکمه های زیر انتخاب کن!", keyboard_main_menu())
        return
    
    elif text == "❌ انصراف از جستجو":
        for i, p in enumerate(waiting_queue):
            if p["user_id"] == user_id:
                waiting_queue.pop(i)
                break
        
        for code in list(invite_links.keys()):
            if invite_links[code]["host_id"] == user_id:
                del invite_links[code]
        
        if user_id in user_games and user_games[user_id].get("mode") in ("random", "friend"):
            state = user_games[user_id]
            state["active"] = False
            opponent_id = state.get("opponent_id")
            
            if opponent_id and opponent_id in user_games:
                opp_state = user_games[opponent_id]
                opp_state["active"] = False
                opp_chat = opp_state.get("chat_id")
                if opp_chat:
                    send_message(opp_chat, "🚫 حریف از بازی خارج شد. بازی لغو شد.", keyboard_main_menu())
                    if opp_state.get("message_id"):
                        delete_message(opp_chat, opp_state["message_id"])
                if opponent_id in user_games:
                    del user_games[opponent_id]
            
            if state.get("message_id"):
                delete_message(chat_id, state["message_id"])
            del user_games[user_id]
        
        send_message(chat_id, "🚫 جستجو لغو شد.", keyboard_main_menu())
        return
    
    elif text == "🧩 بازی با ناشناس":
        waiting_for_name[user_id] = False
        
        for i, p in enumerate(waiting_queue):
            if p["user_id"] == user_id:
                waiting_queue.pop(i)
                break
        
        if waiting_queue:
            opponent = waiting_queue.pop(0)
            if opponent["user_id"] != user_id:
                send_message(chat_id, f"⚔️ حریف پیدا شد! دوئل شروع شد.", keyboard_remove())
                send_message(opponent["chat_id"], f"⚔️ حریف پیدا شد! دوئل شروع شد.", keyboard_remove())
                start_game_vs_random(user_id, chat_id, first_name, opponent["user_id"], opponent["chat_id"], opponent["name"])
                return
        
        waiting_queue.append({"user_id": user_id, "chat_id": chat_id, "name": first_name})
        send_message(chat_id, "🔍 در حال پیدا کردن حریف...", keyboard_cancel_search())
        
        def wait_timer():
            time.sleep(30)
            for i, p in enumerate(waiting_queue):
                if p["user_id"] == user_id:
                    waiting_queue.pop(i)
                    send_message(chat_id, "😕 متاسفانه حریفی پیدا نشد.", keyboard_main_menu())
                    break
        
        threading.Thread(target=wait_timer, daemon=True).start()
        return
    
    elif text == "🤖 بازی با ربات":
        waiting_for_name[user_id] = False
        send_message(chat_id, "🤖 بازی با ربات شروع شد!", keyboard_cancel_game())
        start_game_vs_bot(user_id, chat_id)
        return
    
    elif text == "👤 پروفایل":
        waiting_for_name[user_id] = False
        show_profile(chat_id, user_id)
        return
    
    elif text == "📊 جدول امتیازات":
        waiting_for_name[user_id] = False
        show_leaderboard(chat_id)
        return
    
    elif text == "✏️ ویرایش نام":
        waiting_for_name[user_id] = True
        send_message(chat_id, "✏️ لطفاً نام جدید رو تایپ کن:", keyboard_back_only())
        return
    
    elif text == "📈 رکوردهای من":
        show_records(chat_id, user_id)
        return
    
    elif text == "🎯 بازی با دوستان":
        waiting_for_name[user_id] = False
        
        for code in list(invite_links.keys()):
            if invite_links[code]["host_id"] == user_id:
                del invite_links[code]
        
        link, code = generate_invite_link(user_id, chat_id, first_name)
        
        send_message(chat_id, f"شمارو به دوئل دعوت میکنم!⚔️\n🎯 لینک دعوت به بازیت:\n\n{link}\n\n📋 کد دعوت: {code}\n\nاین لینک رو برای دوستت بفرست تا وارد بازی بشه.\n⏰ اعتبار: ۵ دقیقه\n\nبرای لغو: ❌ انصراف از جستجو", keyboard_cancel_search())
        
        def expire_link():
            time.sleep(300)
            if code in invite_links:
                host_chat = invite_links[code]["host_chat"]
                del invite_links[code]
                send_message(host_chat, "⏰ لینک دعوت منقضی شد.", keyboard_main_menu())
        
        threading.Thread(target=expire_link, daemon=True).start()
        return

def show_profile(chat_id, user_id):
    profile = db_get_profile(user_id)
    if not profile:
        send_message(chat_id, "❌ پروفایل پیدا نشد.", keyboard_main_menu())
        return
    
    display_name, best_bot, best_random, best_friend, games, wins = profile
    text = f"👤 پروفایل {display_name}\n\n"
    text += f"🏆 بهترین رکورد (ربات): {best_bot}\n"
    text += f"🏆 بهترین رکورد (ناشناس): {best_random}\n"
    text += f"🏆 بهترین رکورد (دوستان): {best_friend}\n"
    text += f"🎮 تعداد بازی‌ها: {games}\n"
    text += f"🥇 تعداد بردها: {wins}\n"
    text += f"\nمی‌خوای چیکار کنی؟"
    
    send_message(chat_id, text, keyboard_profile())

def show_records(chat_id, user_id):
    profile = db_get_profile(user_id)
    if not profile:
        send_message(chat_id, "❌ رکوردی پیدا نشد.", keyboard_profile())
        return
    
    display_name, best_bot, best_random, best_friend, games, wins = profile
    
    cursor.execute('''
        SELECT mode, score, opponent_name, won, played_at
        FROM games WHERE user_id = ?
        ORDER BY played_at DESC LIMIT 5
    ''', (user_id,))
    recent = cursor.fetchall()
    
    text = f"📈 رکوردهای {display_name}\n\n"
    text += f"🏆 بهترین (ربات): {best_bot}\n"
    text += f"🏆 بهترین (ناشناس): {best_random}\n"
    text += f"🏆 بهترین (دوستان): {best_friend}\n\n"
    text += "📋 آخرین بازی‌ها:\n"
    
    if recent:
        for mode, score, opp, won, time_played in recent:
            emoji = "✅" if won else "❌"
            mode_text = {"bot": "🤖 ربات", "random": "👤 ناشناس", "friend": "🎯 دوستان"}.get(mode, mode)
            text += f"{emoji} {mode_text}"
            if opp:
                text += f" ({opp})"
            text += f": {score} امتیاز\n"
    else:
        text += "هنوز بازی‌ای انجام ندادی!\n"
    
    send_message(chat_id, text, keyboard_profile())

def show_leaderboard(chat_id):
    leaders = db_get_leaderboard(10)
    
    # مدال‌ها
    medals = {0: "🥇", 1: "🥈", 2: "🥉"}
    
    text = "📊 جدول برترین‌ها (بازی ناشناس):\n\n"
    
    if leaders:
        for i, (name, best_random, games, wins) in enumerate(leaders):
            if i < 3:
                text += f"{medals[i]} "
            else:
                text += f"{i+1}. "
            text += f"{name}: {best_random} امتیاز ({games} بازی)\n"
    else:
        text += "هنوز هیچ بازی‌ای انجام نشده!\n"
    
    send_message(chat_id, text, keyboard_main_menu())

# ==================== حلقه اصلی ====================

def main():
    print("🚀 ربات واژه‌ساز روشن شد!")
    print(f"💾 دیتابیس SQLite آماده‌ست.")
    print(f"📚 {len(ALL_WORDS)} کلمه فارسی در دیکشنری.")
    
    offset = None
    while True:
        updates = get_updates(offset)
        for upd in updates:
            offset = upd["update_id"] + 1
            if "callback_query" in upd:
                handle_callback(upd["callback_query"])
            if "message" in upd:
                handle_message(upd["message"])

if __name__ == "__main__":
    main()