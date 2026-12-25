import sqlite3

OLD_DB = "users.old.db"
NEW_DB = "users.new.db"

sql_s = "SELECT id,type,admin,mailing,timezone,today,tomorrow FROM users"
sql_iu = "INSERT INTO users (id, platform, admin, mailing, timezone) VALUES (?,?,?,?,?)"
sql_im = "INSERT INTO mailings (id, platform, content_type, day_type, hour_utc) VALUES (?,?,?,?,?)"

def main():
    conn = sqlite3.connect(OLD_DB)
    cur = conn.cursor()
    c = cur.execute(sql_s)
    usesrs = c.fetchall()
    conn = sqlite3.connect(NEW_DB)
    cur = conn.cursor()
    for user in usesrs:
        cur.execute(sql_iu, user[:-2])
        if user[5]:
            cur.execute(sql_im, (user[0],user[1],1,1,user[5]))
        if user[6]:
            cur.execute(sql_im, (user[0],user[1],2,2,user[6]))
    conn.commit()