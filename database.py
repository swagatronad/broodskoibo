#!/usr/bin/env python3
# database.py — SQLite storage for builder bot
import sqlite3, time

DB_PATH = 'builder_bot.db'

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY, username TEXT, first_name TEXT,
        joined_at INTEGER, subscription_until INTEGER DEFAULT 0,
        builds_remaining INTEGER DEFAULT 0, total_builds INTEGER DEFAULT 0,
        is_banned INTEGER DEFAULT 0)''')
    c.execute('''CREATE TABLE IF NOT EXISTS payments (
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, username TEXT,
        amount REAL, currency TEXT, method TEXT, status TEXT DEFAULT 'pending',
        created_at INTEGER, confirmed_at INTEGER DEFAULT 0,
        confirmed_by INTEGER DEFAULT 0, tx_hash TEXT DEFAULT '', note TEXT DEFAULT '')''')
    c.execute('''CREATE TABLE IF NOT EXISTS builds (
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, username TEXT,
        binary_name TEXT, binary_size INTEGER, token TEXT, admin_id TEXT, created_at INTEGER)''')
    c.execute('''CREATE TABLE IF NOT EXISTS admin_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT, admin_id INTEGER, action TEXT,
        target_user INTEGER, details TEXT, created_at INTEGER)''')
    conn.commit(); conn.close()

def get_user(uid):
    conn = sqlite3.connect(DB_PATH); conn.row_factory = sqlite3.Row
    c = conn.cursor(); c.execute('SELECT * FROM users WHERE user_id=?',(uid,))
    r = c.fetchone(); conn.close(); return dict(r) if r else None

def create_or_update_user(uid, username='', first_name=''):
    conn = sqlite3.connect(DB_PATH); c = conn.cursor(); now = int(time.time())
    c.execute('INSERT INTO users (user_id,username,first_name,joined_at) VALUES (?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET username=excluded.username, first_name=excluded.first_name',(uid,username,first_name,now))
    conn.commit(); conn.close()

def grant_subscription(uid, days):
    conn = sqlite3.connect(DB_PATH); c = conn.cursor(); now = int(time.time())
    u = get_user(uid); base = u['subscription_until'] if u and u['subscription_until']>now else now
    new = base + days*86400; c.execute('UPDATE users SET subscription_until=? WHERE user_id=?',(new,uid))
    conn.commit(); conn.close(); return new

def grant_builds(uid, count):
    conn = sqlite3.connect(DB_PATH); c = conn.cursor()
    c.execute('UPDATE users SET builds_remaining=builds_remaining+? WHERE user_id=?',(count,uid))
    conn.commit(); conn.close()

def use_build(uid):
    conn = sqlite3.connect(DB_PATH); c = conn.cursor()
    c.execute('SELECT builds_remaining FROM users WHERE user_id=?',(uid,)); r = c.fetchone()
    if not r or r[0]<=0: conn.close(); return False
    c.execute('UPDATE users SET builds_remaining=builds_remaining-1, total_builds=total_builds+1 WHERE user_id=?',(uid,))
    conn.commit(); conn.close(); return True

def can_build(uid):
    u = get_user(uid)
    if not u: return False, 'User not found. Use /start first.'
    if u['is_banned']: return False, 'You are banned.'
    now = int(time.time())
    if u['subscription_until']<=now: return False, 'Subscription expired. Use /buy.'
    if u['builds_remaining']<=0: return False, 'No builds remaining. Use /buy.'
    return True, 'OK'

def create_payment(uid, username, amount, currency, method, tx_hash=''):
    conn = sqlite3.connect(DB_PATH); c = conn.cursor(); now = int(time.time())
    c.execute("INSERT INTO payments (user_id,username,amount,currency,method,status,created_at,tx_hash) VALUES (?,?,?,?,?,'pending',?,?)",(uid,username,amount,currency,method,now,tx_hash))
    conn.commit(); pid = c.lastrowid; conn.close(); return pid

def confirm_payment(pid, admin_id, builds=5, days=30):
    conn = sqlite3.connect(DB_PATH); c = conn.cursor(); now = int(time.time())
    c.execute("UPDATE payments SET status='confirmed', confirmed_at=?, confirmed_by=? WHERE id=?",(now,admin_id,pid))
    c.execute('SELECT user_id FROM payments WHERE id=?',(pid,)); r = c.fetchone()
    if r: grant_subscription(r[0],days); grant_builds(r[0],builds)
    c.execute("INSERT INTO admin_log (admin_id,action,target_user,details,created_at) VALUES (?,'confirm_payment',?,?,?)",(admin_id,r[0] if r else 0,f'pid={pid} builds={builds} days={days}',now))
    conn.commit(); conn.close()

def reject_payment(pid, admin_id, reason=''):
    conn = sqlite3.connect(DB_PATH); c = conn.cursor(); now = int(time.time())
    c.execute("UPDATE payments SET status='rejected', confirmed_at=?, confirmed_by=?, note=? WHERE id=?",(now,admin_id,reason,pid))
    c.execute("INSERT INTO admin_log (admin_id,action,target_user,details,created_at) VALUES (?,'reject_payment',0,?,?)",(admin_id,f'pid={pid} reason={reason}',now))
    conn.commit(); conn.close()

def get_pending_payments():
    conn = sqlite3.connect(DB_PATH); conn.row_factory = sqlite3.Row
    c = conn.cursor(); c.execute("SELECT * FROM payments WHERE status='pending' ORDER BY created_at DESC LIMIT 20")
    r = c.fetchall(); conn.close(); return [dict(x) for x in r]

def log_build(uid, username, name, size, token, admin_id):
    conn = sqlite3.connect(DB_PATH); c = conn.cursor(); now = int(time.time())
    c.execute('INSERT INTO builds (user_id,username,binary_name,binary_size,token,admin_id,created_at) VALUES (?,?,?,?,?,?,?)',(uid,username,name,size,token,admin_id,now))
    conn.commit(); conn.close()

def ban_user(uid, admin_id):
    conn = sqlite3.connect(DB_PATH); c = conn.cursor(); now = int(time.time())
    c.execute('UPDATE users SET is_banned=1 WHERE user_id=?',(uid,))
    c.execute("INSERT INTO admin_log (admin_id,action,target_user,details,created_at) VALUES (?,'ban',?,'',?)",(admin_id,uid,now))
    conn.commit(); conn.close()

def unban_user(uid, admin_id):
    conn = sqlite3.connect(DB_PATH); c = conn.cursor(); now = int(time.time())
    c.execute('UPDATE users SET is_banned=0 WHERE user_id=?',(uid,))
    c.execute("INSERT INTO admin_log (admin_id,action,target_user,details,created_at) VALUES (?,'unban',?,'',?)",(admin_id,uid,now))
    conn.commit(); conn.close()

def get_stats():
    conn = sqlite3.connect(DB_PATH); c = conn.cursor(); now = int(time.time())
    c.execute('SELECT COUNT(*) FROM users'); tu = c.fetchone()[0]
    c.execute('SELECT COUNT(*) FROM users WHERE subscription_until>?',(now,)); ac = c.fetchone()[0]
    c.execute('SELECT COUNT(*) FROM builds'); tb = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM payments WHERE status='confirmed'"); cp = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM payments WHERE status='pending'"); pp = c.fetchone()[0]
    c.execute("SELECT SUM(amount) FROM payments WHERE status='confirmed'"); rv = c.fetchone()[0] or 0
    conn.close(); return {'total_users':tu,'active_subs':ac,'total_builds':tb,'confirmed_payments':cp,'pending_payments':pp,'revenue':rv}

def get_all_users():
    conn = sqlite3.connect(DB_PATH); conn.row_factory = sqlite3.Row
    c = conn.cursor(); c.execute('SELECT * FROM users ORDER BY joined_at DESC')
    r = c.fetchall(); conn.close(); return [dict(x) for x in r]
