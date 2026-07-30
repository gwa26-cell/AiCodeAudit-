"""
ИСХОДНЫЙ КОД ДОМАШКИ (с уязвимостями) — не использовать в проде.
Оставлен для сравнения с исправленной версией.
"""

import sqlite3
import threading
import time
import json

# Глобальная переменная — плохая идея
CACHE = {}


# Мутируемый дефолтный аргумент — плохая документация
def add_user(name, tags=[]):
    """
    Добавляет пользователя в локальную базу.
    Возвращает id (int) — но на деле возвращает строку.
    """
    tags.append("new")  # неожиданно модифицирует аргумент зовущего
    conn = sqlite3.connect("users.db")  # соединение не закрывается при ошибке
    cur = conn.cursor()
    # Небезопасная вставка — уязвимость SQL-инъекции
    query = f"INSERT INTO users (name, tags) VALUES ('{name}', '{json.dumps(tags)}')"
    cur.execute(query)
    conn.commit()
    # Возвращаем строку (ошибка типов)
    return cur.lastrowid + ""


# Неправильная обработка паролей — "хеширование" через простой срез
def store_password(user_id, password):
    # pretend hashing
    hashed = password[::-1]  # не-хеш!
    f = open("passwords.txt", "a")  # файл не закрывается в случае ошибки
    f.write(f"{user_id}:{hashed}\\n")
    # забыли закрыть файл
