import telebot
import sqlite3
import random
import re
import datetime
import time

# ⚠️ УКАЖИТЕ ЗДЕСЬ СВОЙ ТОКЕН И ID АДМИНА
TOKEN = '8797624510:AAE2tnDZMZRGjn6MUBhMS3EitY60YA_DO6o'
ADMIN_ID = 7769421786 # Поставьте сюда ваш Telegram ID (без кавычек)

bot = telebot.TeleBot('8797624510:AAE2tnDZMZRGjn6MUBhMS3EitY60YA_DO6o')

# --- БАЗА ДАННЫХ (SQLite) ---
def init_db():
    conn = sqlite3.connect('casino_bot.db')
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            balance INTEGER DEFAULT 1000,
            warns INTEGER DEFAULT 0,
            muted INTEGER DEFAULT 0
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS bonuses (
            user_id INTEGER PRIMARY KEY,
            last_bonus_time TEXT
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS promo_codes (
            name TEXT PRIMARY KEY,
            reward INTEGER,
            max_uses INTEGER,
            current_uses INTEGER DEFAULT 0
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS promo_history (
            user_id INTEGER,
            promo_name TEXT,
            PRIMARY KEY (user_id, promo_name)
        )
    ''')
    conn.commit()
    conn.close()

def get_user(user_id):
    conn = sqlite3.connect('casino_bot.db')
    cursor = conn.cursor()
    cursor.execute('SELECT balance, warns, muted FROM users WHERE user_id = ?', (user_id,))
    row = cursor.fetchone()
    if not row:
        cursor.execute('INSERT INTO users (user_id) VALUES (?)', (user_id,))
        conn.commit()
        row = (1000, 0, 0)
    conn.close()
    return {"balance": row[0], "warns": row[1], "muted": row[2]}

def update_balance(user_id, amount):
    conn = sqlite3.connect('casino_bot.db')
    cursor = conn.cursor()
    cursor.execute('UPDATE users SET balance = balance + ? WHERE user_id = ?', (amount, user_id))
    conn.commit()
    conn.close()

def set_balance(user_id, amount):
    conn = sqlite3.connect('casino_bot.db')
    cursor = conn.cursor()
    cursor.execute('UPDATE users SET balance = ? WHERE user_id = ?', (amount, user_id))
    conn.commit()
    conn.close()

def update_admin_status(user_id, field, value):
    conn = sqlite3.connect('casino_bot.db')
    cursor = conn.cursor()
    cursor.execute(f'UPDATE users SET {field} = ? WHERE user_id = ?', (value, user_id))
    conn.commit()
    conn.close()

# Кэш для активных игр и ставок
active_mines = {}
last_bets = {}

# Генерация интерактивных кнопок для Мины
def get_mines_keyboard(user_id):
    game = active_mines[user_id]
    markup = telebot.types.InlineKeyboardMarkup(row_width=5)
    buttons = []
    for i in range(25):
        if i in game['opened']:
            icon = "💣" if game['grid'][i] == 1 else "💎"
        else:
            icon = "🟩"
        buttons.append(telebot.types.InlineKeyboardButton(icon, callback_data=f"mine_click_{i}"))
    markup.add(*buttons)
    markup.add(telebot.types.InlineKeyboardButton(f"💰 Забрать деньги (x{round(game['coef'], 2)})", callback_data="mine_cashout"))
    return markup

# --- СИСТЕМА ИГРЫ В МИНЫ (КНОПКИ) ---
@bot.callback_query_handler(func=lambda call: call.data.startswith('mine_'))
def handle_mine_clicks(call):
    user_id = call.from_user.id
    if user_id not in active_mines:
        bot.answer_callback_query(call.id, "❌ У вас нет активной игры. Напишите: мины [сумма]", show_alert=True)
        return

    game = active_mines[user_id]
    
    if call.data.startswith("mine_click_"):
        cell_index = int(call.data.split("_")[2])
        if cell_index in game['opened']: return
            
        game['opened'].append(cell_index)
        
        # Наступил на мину
        if game['grid'][cell_index] == 1:
            markup = telebot.types.InlineKeyboardMarkup(row_width=5)
            buttons = [telebot.types.InlineKeyboardButton("💣" if game['grid'][i] == 1 else "💎", callback_data="none") for i in range(25)]
            markup.add(*buttons)
            bot.edit_message_text(f"💥 БУМ! Вы наступили на мину и потеряли свою ставку в {game['bet']} грамм!", 
                                  call.message.chat.id, call.message.message_id, reply_markup=markup)
            del active_mines[user_id]
            return
        
        # Нашел кристалл
        crystals_found = len(game['opened'])
        game['coef'] += 0.25 * crystals_found
        
        if crystals_found == 20:
            win_amount = int(game['bet'] * game['coef'])
            update_balance(user_id, win_amount)
            bot.edit_message_text(f"🏆 Великолепно! Вы нашли все кристаллы и выиграли {win_amount} грамм!", 
                                  call.message.chat.id, call.message.message_id)
            del active_mines[user_id]
            return
            
        bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=get_mines_keyboard(user_id))

    elif call.data == "mine_cashout":
        win_amount = int(game['bet'] * game['coef'])
        update_balance(user_id, win_amount)
        bot.edit_message_text(f"💰 Вы забрали выигрыш! +{win_amount} грамм (Множитель: x{round(game['coef'], 2)}).", 
                              call.message.chat.id, call.message.message_id)
        del active_mines[user_id]

# --- ТЕКСТОВЫЕ КОМАНДЫ ---
@bot.message_handler(func=lambda message: True, content_types=['text'])
def handle_commands(message):
    user_id = message.from_user.id
    user = get_user(user_id)
    
    if user["warns"] >= 3:
        bot.reply_to(message, "❌ ВЫ ЗАБАНЕНЫ! Вы были автоматически заблокированы (3/3 варнов).")
        return

    text = message.text.lower().strip()
    
    # --- СТАРТ ---
    if text == '/start':
        bot.reply_to(message, "👋 Привет! Добро пожаловать в игровой бот Gramshikk!\n\n"
                             "💰 Напишите **б** или **баланс**, чтобы проверить счет.\n"
                             "🎁 Напишите **бонус**, чтобы получить бесплатные 2500 грамм каждые 5 часов.\n"
                             "🎰 Игры: **мины [сумма]**, **джокер [сумма]**, **кубы [сумма]**, **орёл [сумма]** или ставки на рулетку (например: **100 красное**).")
        return

    # --- БАЛАНС ---
    if text in ['б', 'баланс']:
        bot.reply_to(message, f"💰 Ваш баланс: {user['balance']} грамм.")
        return

    # --- ПЕРЕВОД С ЛИМИТОМ ДО 50К ---
    if text.startswith('п ') or text.startswith('перевод '):
        try:
            parts = text.split()
            target_id = int(parts[1])
            amount = int(parts[2])
            if amount <= 0: raise ValueError
            
            if amount > 50000:
                bot.reply_to(message, "❌ Лимит превышен! Максимальная сумма одного перевода составляет **50 000 грамм**.")
                return
                
            if user['balance'] < amount:
                bot.reply_to(message, "❌ Недостаточно средств на балансе!")
                return
            
            get_user(target_id)
            update_balance(user_id, -amount)
            update_balance(target_id, amount)
            bot.reply_to(message, f"✅ Перевод успешно выполнен! {amount} грамм отправлено пользователю ID {target_id}.")
        except:
            bot.reply_to(message, "📝 Шаблон: п [ID] [сумма] (Максимум 50 000 за раз).")
        return

    # --- БОНУС 2500 ГРАММ (КАЖДЫЕ 5 ЧАСОВ) ---
    if text in ['бонус', 'награда']:
        conn = sqlite3.connect('casino_bot.db')
        cursor = conn.cursor()
        cursor.execute('SELECT last_bonus_time FROM bonuses WHERE user_id = ?', (user_id,))
        row = cursor.fetchone()
        now = datetime.datetime.now()
        
        if row:
            last_time = datetime.datetime.strptime(row[0], '%Y-%m-%d %H:%M:%S.%f')
            time_passed = now - last_time
            hours_passed = time_passed.total_seconds() / 3600
            
            if hours_passed < 5:
                time_left = datetime.timedelta(hours=5) - time_passed
                minutes_left = int(time_left.total_seconds() / 60)
                bot.reply_to(message, f"⏳ Бонус недоступен! Подождите еще **{minutes_left // 60} ч. и {minutes_left % 60} мин.**")
                conn.close()
                return
        
        update_balance(user_id, 2500)
        cursor.execute('INSERT OR REPLACE INTO bonuses (user_id, last_bonus_time) VALUES (?, ?)', (user_id, str(now)))
        conn.commit()
        conn.close()
        bot.reply_to(message, "🎁 Награда! Ваш баланс пополнен на **2500 грамм**! 🎉")
        return

    # --- ПРОМОКОДЫ ---
    if text.startswith('промокод '):
        try:
            parts = message.text.split()
            promo_name = parts[1]
            conn = sqlite3.connect('casino_bot.db')
            cursor = conn.cursor()
            cursor.execute('SELECT reward, max_uses, current_uses FROM promo_codes WHERE name = ?', (promo_name,))
            promo = cursor.fetchone()
            
            if not promo:
                bot.reply_to(message, "❌ Такого промокода не существует!")
                conn.close()
                return
            reward, max_uses, current_uses = promo
            if current_uses >= max_uses:
                bot.reply_to(message, "❌ Срок действия промокода истек!")
                conn.close()
                return
            cursor.execute('SELECT 1 FROM promo_history WHERE user_id = ? AND promo_name = ?', (user_id, promo_name))
            if cursor.fetchone():
                bot.reply_to(message, "❌ Вы уже активировали этот промокод!")
                conn.close()
                return
            cursor.execute('INSERT INTO promo_history (user_id, promo_name) VALUES (?, ?)', (user_id, promo_name))
            cursor.execute('UPDATE promo_codes SET current_uses = current_uses + 1 WHERE name = ?', (promo_name,))
            conn.commit()
            conn.close()
            update_balance(user_id, reward)
            bot.reply_to(message, f"✅ Успешно! Вам начислено: **{reward} грамм** 🎁")
        except: bot.reply_to(message, "Шаблон: промокод [название]")
        return

    # --- АДМИН-ПАНЕЛЬ ---
    if text.startswith('/') and user_id != ADMIN_ID:
        bot.reply_to(message, "❌ Команда доступна только администратору!")
        return

    if text == '/admin':
        bot.reply_to(message, "👑 Админ-панель:\n/add [ID] [сумма]\n/set [ID] [сумма]\n/ban [ID]\n/unban [ID]\n/warn [ID]\n/chiter\n/создатьпромо [код] [сумма] [кол-во]")
        return

    if text.startswith('/создатьпромо '):
        try:
            parts = message.text.split()
            conn = sqlite3.connect('casino_bot.db')
            cursor = conn.cursor()
            cursor.execute('INSERT OR REPLACE INTO promo_codes (name, reward, max_uses, current_uses) VALUES (?, ?, ?, 0)', (parts[1], int(parts[2]), int(parts[3])))
            conn.commit()
            conn.close()
            bot.reply_to(message, f"✅ Промокод {parts[1]} на {parts[2]} грамм успешно создан.")
        except: bot.reply_to(message, "Шаблон: /создатьпромо [код] [сумма] [кол-во]")
        return

    if text.startswith('/add '):
        try:
            _, t_id, amt = text.split()
            update_balance(int(t_id), int(amt))
            bot.reply_to(message, f"✅ Начислено {amt} грамм для ID {t_id}.")
        except: pass
        return

    if text.startswith('/set '):
        try:
            _, t_id, amt = text.split()
            set_balance(int(t_id), int(amt))
            bot.reply_to(message, f"✅ Баланс ID {t_id} изменен на {amt} грамм.")
        except: pass
        return

    if text.startswith('/warn '):
        try:
            t_id = int(text.split()[1])
            t_user = get_user(t_id)
            new_warns = t_user['warns'] + 1
            update_admin_status(t_id, 'warns', new_warns)
            bot.reply_to(message, f"⚠️ Выдан варн ID {t_id} ({new_warns}/3).")
        except: pass
        return

    if text.startswith('/ban '):
        try: update_admin_status(int(text.split()[1]), 'warns', 3); bot.reply_to(message, "🚫 Забанен.")
        except: pass
        return

    if text.startswith('/unban '):
        try: update_admin_status(int(text.split()[1]), 'warns', 0); bot.reply_to(message, "🔓 Разбанен.")
        except: pass
        return

    if text == '/chiter':
        if not active_mines:
            bot.reply_to(message, "❌ Нет активных игр в Мины.")
            return
        view_all = "🕵️‍♂️ Локация бомб (Режим Читера):\n\n"
        for u_id, game in active_mines.items():
            view = f"Игрок {u_id}:\n"
            for i, val in enumerate(game['grid']):
                view += "💣 " if val == 1 else "🟩 "
                if (i + 1) % 5 == 0: view += "\n"
            view_all += view + "\n"
        bot.reply_to(message, view_all)
        return

    # --- ИГРА: МИНЫ ---
    if text.startswith('мины '):
        try:
            amt = int(text.split()[1])
            if user['balance'] < amt or amt <= 0:
                bot.reply_to(message, "❌ Недостаточно средств на балансе.")
                return
            
            if user_id in active_mines:
                bot.reply_to(message, "❌ У вас уже запущена игра! Сначала завершите её.")
                return
                
            # ИСПРАВЛЕННЫЙ СИНТАКСИС (Добавлены квадратные скобки)
            grid = [1]*5 + [0]*20
            random.shuffle(grid)
            active_mines[user_id] = {'grid': grid, 'bet': amt, 'opened': [], 'coef': 1.0}
            update_balance(user_id, -amt)
            
            bot.send_message(message.chat.id, "💣 **Игра «Мины» началась!**\nНажимайте на клетки ниже. Не подорвитесь на бомбе!", 
                             reply_markup=get_mines_keyboard(user_id), parse_mode="Markdown")
        except: bot.reply_to(message, "Шаблон: мины [сумма]")
        return

    # --- ИГРА: ДЖОКЕР ---
    if text.startswith('джокер '):
        try:
            amt = int(text.split()[1])
            if user['balance'] < amt or amt <= 0: return
            update_balance(user_id, -amt)
            win_card = random.choice(['Джокер', 'Туз', 'Король', 'Дама'])
            if win_card == 'Джокер':
                update_balance(user_id, amt * 5)
                bot.reply_to(message, f"🃏 Выпал: ДЖОКЕР! Вы выиграли {amt * 5} грамм! 🎉")
            else: bot.reply_to(message, f"🃏 Выпала карта: {win_card}. Вы проиграли.")
        except: pass
        return

    # --- ИГРА: ОРЁЛ И РЕШКА ---
    if text.startswith('орёл ') or text.startswith('решка '):
        try:
            parts = text.split()
            choice = 'орёл' if 'орёл' in parts[0] else 'решка'
            amt = int(parts[1])
            if user['balance'] < amt or amt <= 0: return
            update_balance(user_id, -amt)
            flip = random.choice(['орёл', 'решка'])
            if choice == flip:
                update_balance(user_id, amt * 2)
                bot.reply_to(message, f"🪙 Выпало: {flip.upper()}! Вы выиграли {amt * 2} грамм! 🏆")
            else: bot.reply_to(message, f"🪙 Выпало: {flip.upper()}! Вы проиграли.")
        except: pass
        return

    # --- ИГРА: КУБИКИ ---
    if text.startswith('кубик ') or text.startswith('кубы '):
        try:
            amt = int(text.split()[1])
            if user['balance'] < amt or amt <= 0: return
            update_balance(user_id, -amt)
            b_s, u_s = random.randint(1, 6), random.randint(1, 6)
            res = f"🎲 Вы: {u_s} | Бот: {b_s}\n"
            if u_s > b_s: update_balance(user_id, amt * 2); bot.reply_to(message, res + "🏆 Вы выиграли!")
            elif u_s < b_s: bot.reply_to(message, res + "❌ Вы проиграли.")
            else: update_balance(user_id, amt); bot.reply_to(message, res + "🤝 Ничья! Ставка возвращена.")
        except: pass
        return

    # --- ИГРА: РУЛЕТКА ---
    match = re.match(r"^(\d+)\s+(красное|черное|0|odd|even|\d+-\d+|\d+)$", text)
    if match:
        amt = int(match.group(1))
        b_type = match.group(2)
        if user['balance'] < amt or amt <= 0: return
        update_balance(user_id, -amt)
        last_bets[user_id] = {'amt': amt, 'type': b_type}
        spin = random.randint(0, 36)
        red_numbers = [1,3,5,7,9,12,14,16,18,19,21,23,25,27,30,32,34,36]
        spin_color = "зеро" if spin == 0 else ("красное" if spin in red_numbers else "черное")
        win = False
        mult = 2
        if b_type == "красное" and spin_color == "красное": win = True
        elif b_type == "черное" and spin_color == "черное": win = True
        elif b_type == "0" and spin == 0: win = True; mult = 35
        elif b_type == "odd" and spin != 0 and spin % 2 != 0: win = True
        elif b_type == "even" and spin != 0 and spin % 2 == 0: win = True
        elif "-" in b_type:
            s, e = map(int, b_type.split('-'))
            if s <= spin <= e: win = True; mult = 3
        elif b_type.isdigit() and int(b_type) == spin: win = True; mult = 35
        
        if win: update_balance(user_id, amt * mult); bot.reply_to(message, f"🎰 Выпало: {spin} ({spin_color}). Вы выиграли {amt * mult} грамм!")
        else: bot.reply_to(message, f"🎰 Выпало: {spin} ({spin_color}). Вы проиграли.")
        return

    if text == 'отменить' and user_id in last_bets:
        update_balance(user_id, last_bets[user_id]['amt']); del last_bets[user_id]; bot.reply_to(message, "✅ Ставка успешно отменена.")

if __name__ == '__main__':
    init_db()
    print("Бот успешно запущен и готов к работе...")
    while True:
        try:
            bot.infinity_polling(timeout=10, long_polling_timeout=5)
        except Exception as e:
            time.sleep(5)
  
