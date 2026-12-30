#!/usr/bin/env python3
# Однофайловый Telegram-бот квеста «Похищение Рика» (Python + aiogram 3 + SQLite)
# Зависимость:   pip install aiogram>=3.13.0
# Настройки:     лежат в отдельном файле tokens.py рядом с этим скриптом
# Инициализация: python katya.py --init  (создаст tokens.py, папки, scenario.json и TXT-заглушки)
# Запуск бота:   python katya.py

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import random
import re
import sqlite3
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path    
from typing import Any, Protocol

logger = logging.getLogger("rick_quest_bot")
CAPTION_LIMIT = 1024
IMG_EXTS = (".jpg", ".jpeg", ".png", ".webp")
VID_EXTS = (".mp4", ".mov", ".m4v", ".mkv")

TOKENS_TEMPLATE = (
    "# Конфигурация Telegram-бота квеста «Похищение Рика»\n"
    "# Заполните значения ниже перед запуском katya.py\n\n"
    'BOT_TOKEN = "1234567890:REPLACE_WITH_REAL_BOT_TOKEN"\n'
    "AUTHOR_TELEGRAM_ID = 123456789\n"
    "MEDIA_CACHE_CHAT_ID = -1001234567890\n"
    'ADMIN_PASSWORD = "change_me_12345"\n\n'
    'DB_PATH = "data/quest_bot.sqlite3"\n'
    'SCENARIO_PATH = "config/scenario.json"\n'
    'LOG_LEVEL = "INFO"\n'
)


# ======================== 1. СЦЕНАРИЙ, РЕКВИЗИТ И ЗАГЛУШКИ ========================

def _qs(prefix: str, media_prefix: str, n: int = 3) -> list[dict[str, Any]]:
    return [
        {
            "id": f"{prefix}_q{i}",
            "question_text": f"content/texts/q_{prefix}_{i}.txt",
            "answer_text": f"content/texts/a_{prefix}_{i}.txt",
            "answer_media": f"{media_prefix}_{i}",
        }
        for i in range(1, n + 1)
    ]


def build_default_scenario() -> dict[str, Any]:
    media_rows = [
        ("cover", "photo", "content/images/cover.jpeg", "Обложка игры"),
        ("saves_menu", "photo", "content/images/saves_menu.png", "картинка для меню сохранений"),
        ("author_photo", "photo", "content/images/author_photo.jpeg", "фотка автора"),
        ("map_1", "photo", "content/images/map_1.png", "Карта №1"),
        ("garage", "photo", "content/images/garage.jpeg", "фото гаража"),
        ("garage_bike", "photo", "content/images/garage_bike.jpeg", "фото велосипед"),
        ("garage_table", "photo", "content/images/garage_table.jpeg", "фото стола"),
        ("garage_shelf", "photo", "content/images/garage_shelf.jpeg", "фото стелажа"),
        ("garage_mindblowers", "photo", "content/images/garage_mindblowers.jpeg", "комната мозговыносшек"),
        ("rick_kidnapping", "video", "content/videos/rick_kidnapping.mp4", "похищение рика"),
        ("room_summer", "photo", "content/images/room_summer.png", "комната Саммер"),
        ("summer_1", "photo", "content/images/summer_1.png", "Саммер 1"),
        ("summer_2", "photo", "content/images/summer_2.jpeg", "Саммер 2"),
        ("summer_3", "photo", "content/images/summer_3.jpeg", "Саммер 3"),
        ("room_morty", "photo", "content/images/room_morty.jpeg", "Комната Морти"),
        ("morty_1", "photo", "content/images/morty_1.jpeg", "Морти 1"),
        ("morty_2", "photo", "content/images/morty_2.jpeg", "Мотри 2"),
        ("morty_3", "photo", "content/images/morty_3.jpeg", "Морти 3"),
        ("room_beth", "photo", "content/images/room_beth.jpeg", "комната Бэт"),
        ("beth_1", "photo", "content/images/beth_1.jpeg", "Бэт 1"),
        ("beth_2", "photo", "content/images/beth_2.jpeg", "Бэт 2"),
        ("ricks_appear", "photo", "content/images/ricks_appear.jpeg", "Появление Рика-1 и Рика-2"),
        ("map_2", "photo", "content/images/map_2.jpeg", "Карта №2"),
        ("citadel_bar", "photo", "content/images/citadel_bar.jpeg", "бар цитадели"),
        ("nursery", "photo", "content/images/nursery.jpeg", "фото питомника"),
        ("nursery_argument", "photo", "content/images/nursery_argument.jpeg", "Спор в питомнике"),
        ("science_center", "photo", "content/images/science_center.jpeg", "фото научного центра"),
        ("sc_ads", "photo", "content/images/sc_ads.jpeg", "фото обявлений"),
        ("sc_computers", "photo", "content/images/sc_computers.jpeg", "фото компьютеров"),
        ("sc_toilet", "photo", "content/images/sc_toilet.jpeg", "фото туалета"),
        ("site", "photo", "content/images/site.jpeg", "сайт"),
        ("rick200_house", "photo", "content/images/rick200_house.jpeg", "Дом Рика-200"),
        ("finale_house", "photo", "content/images/finale_house.jpeg", "Дом в конце"),
        ("victory", "photo", "content/images/victory.jpeg", "Победа"),
        ("defeat", "photo", "content/images/defeat.jpeg", "Поражение"),
    ]
    for pref, title, extension in [
        ("rick1", "Рик-1", "jpeg"),
        ("rick2", "Рик-2", "jpeg"),
        ("rick46", "Рик-46", "jpeg"),
        ("rick_p", "Рик-П", "jpeg"),
        ("rick200", "Рик-200", "jpeg"),
    ]:
        for i in range(4):
            media_rows.append((f"{pref}_{i}", "photo", f"content/images/{pref}_{i}.{extension}", f"{title} {i}"))

    rick1_qs = _qs("rick1", "rick1")
    rick1_qs[2].update({"interrupt_to": "ch2_menu", "set_flag": "rick1_closed"})

    beth_qs = _qs("beth", "beth", 2) + [
        {
            "id": "beth_q3",
            "question_text": "content/texts/q_beth_3.txt",
            "transition_scene": "ch1_beth_q3_event",
            "close_chapter_1": True,
        }
    ]

    return {
        "meta": {"quest_title": "Похищение Рика", "source_workbook": "КАтя.xlsx"},
        "ui_texts": {
            k: f"content/texts/{v}"
            for k, v in {
                "greeting": "greeting.txt",
                "saves_menu": "saves_menu.txt",
                "saves_empty": "saves_empty.txt",
                "reviews_empty": "reviews_empty.txt",
                "review_choose_mode": "review_choose_mode.txt",
                "review_prompt": "review_prompt.txt",
                "review_thanks": "review_thanks.txt",
                "author_words": "author_words.txt",
                "author_message_sent": "author_message_sent.txt",
                "bar_replies": "bar_replies.txt",
                "rick1_closed": "ch2_rick1_closed.txt",
            }.items()
        },
        "media": {k: {"type": t, "path": p, "excel_title": title} for k, t, p, title in media_rows},
        "secret_commands": {
            "command_1": {
                "phrases": ["MOZG0412"],
                "allowed_chapters": [1],
                "allowed_scenes": ["ch1_garage_mindblowers"],
                "required_clues": [],
                "target_scene": "ch1_mindblowers_video",
                "push_return_scene": False,
            },
            "command_2": {
                "phrases": ["https://nauch.konf.rik"],
                "target_scene": "ch2_site",
                "push_return_scene": True,
            },
            "command_3": {
                "phrases": ["200nidekonf@binis.com"],
                "target_scene": "ch2_rick200_reply",
                "push_return_scene": True,
            },
            "command_4": {
                "phrases": ["Цитадель, 45LNu8, дом 22"],
                "target_scene": "ch2_rick200_house",
                "push_return_scene": True,
            },
        },
        "finale": {
            "accepted_answers": ["Рик-46"],
            "prompt_scene": "finale_prompt",
            "win_scene": "finale_win",
            "lose_scene": "finale_lose",
        },
        "scenes": {
            # Старая кнопка «Карта №1» продолжает работать в уже открытых чатах.
            "ch1_menu": {
                "chapter": 1, "kind": "standard", "media": None, "text": None,
                "buttons": [{"label": "Карта №1", "target": "ch1_map"}],
            },
            "ch1_map": {
                "chapter": 1, "kind": "standard", "media": "map_1", "text": None,
                "buttons": [
                    {"label": "Исследовать гараж", "target": "ch1_garage"},
                    {"label": "Допросить Саммер", "target": "ch1_summer", "room_label": "Зайти в комнату Саммер"},
                    {"label": "Допросить Морти", "target": "ch1_morty", "room_label": "Зайти к Морти"},
                    {"label": "Допросить Бэт", "target": "ch1_beth"},
                    {"label": "Уйти", "action": "main_menu"},
                ],
            },
            "ch1_garage": {
                "chapter": 1, "kind": "standard", "media": "garage", "text": "content/texts/ch1_garage_intro.txt",
                "buttons": [
                    {"label": "Подойти к велосипеду", "target": "ch1_garage_bike"},
                    {"label": "Подойти к столу", "target": "ch1_garage_table"},
                    {"label": "Исследовать стеллаж", "target": "ch1_garage_shelf"},
                    {"label": "Что за дверь", "target": "ch1_garage_mindblowers"},
                    {"label": "Уйти", "target": "ch1_map"},
                ],
            },
            "ch1_garage_bike": {
                "chapter": 1, "kind": "standard", "media": "garage_bike",
                "text": "content/texts/ch1_garage_bike.txt",
                "buttons": [{"label": "Назад", "target": "ch1_garage"}],
            },
            "ch1_garage_table": {
                "chapter": 1, "kind": "standard", "media": "garage_table",
                "text": "content/texts/ch1_garage_table.txt", "grants_clue": "envelope_111",
                "buttons": [{"label": "Назад", "target": "ch1_garage"}],
            },
            "ch1_garage_shelf": {
                "chapter": 1, "kind": "standard", "media": "garage_shelf",
                "text": "content/texts/ch1_garage_shelf.txt", "grants_clue": "garage_shelf",
                "buttons": [{"label": "Назад", "target": "ch1_garage"}],
            },
            "ch1_garage_mindblowers": {
                "chapter": 1, "kind": "standard", "media": "garage_mindblowers",
                "text": "content/texts/ch1_garage_mindblowers.txt",
                "buttons": [{"label": "Назад", "target": "ch1_garage"}],
            },
            "ch1_mindblowers_video": {
                "grants_clue": "video_rick_kidnapping",
                "chapter": 1, "kind": "standard", "media": "rick_kidnapping",
                "text": None,
                "buttons": [{"label": "Назад", "target": "ch1_garage"}],
            },
            "ch1_summer": {
                "after_interrogation": {"scene": "ch1_summer", "text": None},
                "chapter": 1, "kind": "interrogation", "media": "room_summer",
                "text": "content/texts/ch1_summer_intro.txt", "exit_label": "Уйти",
                "exit_target": "ch1_map", "questions": _qs("summer", "summer"),
            },
            "ch1_morty": {
                "after_interrogation": {"scene": "ch1_morty", "text": None},
                "chapter": 1, "kind": "interrogation", "media": "room_morty",
                "text": "content/texts/ch1_morty_intro.txt", "exit_label": "Уйти",
                "exit_target": "ch1_map", "questions": _qs("morty", "morty"),
            },
            "ch1_beth": {
                "chapter": 1, "kind": "interrogation", "media": "room_beth",
                "text": "content/texts/ch1_beth_intro.txt", "exit_label": "Уйти",
                "exit_target": "ch1_map", "questions": beth_qs,
            },
            "ch1_beth_q3_event": {
                "chapter": 1, "kind": "standard", "media": "ricks_appear",
                "text": "content/texts/ch1_beth_q3_event.txt",
                "buttons": [{"label": "Перейти далее", "target": "ch2_menu", "set_chapter": 2}],
            },
            "ch2_menu": {
                "chapter": 2, "kind": "standard", "media": None, "text": "content/texts/ch2_menu.txt",
                "clear_return_stack": True,
                "buttons": [
                    {"label": "Карта №2", "target": "ch2_map"},
                    {"label": "Допросить Рика-1", "target": "ch2_rick1"},
                    {"label": "Допросить Рика-2", "target": "ch2_rick2"},
                    {"label": "Завершить расследование", "target": "finale_prompt"},
                ],
            },
            "ch2_rick1": {
                "chapter": 2, "kind": "interrogation", "media": "rick1_0",
                "text": None, "lock_flag": "rick1_closed",
                "locked_text": "content/texts/ch2_rick1_closed.txt", "locked_fallback_scene": "ch2_menu",
                "exit_label": "Уйти", "exit_target": "ch2_menu", "questions": rick1_qs,
            },
            "ch2_rick2": {
                "chapter": 2, "kind": "interrogation", "media": "rick2_0",
                "text": None, "exit_label": "Уйти",
                "exit_target": "ch2_menu", "questions": _qs("rick2", "rick2"),
            },
            "ch2_map": {
                "chapter": 2, "kind": "standard", "media": "map_2", "text": None,
                "clear_return_stack": True,
                "buttons": [
                    {"label": "Пойти в Бар", "target": "ch2_bar"},
                    {"label": "Пойти в питомник Риков", "target": "ch2_nursery"},
                    {"label": "Пойти в научный центр", "target": "ch2_science_center"},
                    {"label": "Вернуться домой", "target": "ch2_menu", "text": "content/texts/ch2_home_return.txt"},
                ],
            },
            "ch2_bar": {
                "chapter": 2, "kind": "bar", "media": "citadel_bar", "text": "content/texts/ch2_bar_intro.txt",
                "replies_file": "content/texts/bar_replies.txt", "exit_label": "Уйти", "exit_target": "ch2_map",
                "visitors": [
                    {"id": "red_hat_rick", "label": "Спросить Рика в красной шапке"},
                    {"id": "heels_rick", "label": "Спросить Рика на каблуках"},
                    {"id": "ducks_rick", "label": "Спросить Рика в уточках"},
                    {"id": "gardener_rick", "label": "Спросить Рика садовника"},
                    {"id": "miner_rick", "label": "Спросить Рика шахтёра"},
                    {"id": "fashion_rick", "label": "Спросить Рика модника"},
                    {"id": "ordinary_rick", "label": "Спросить обычного Рика"},
                    {"id": "other_ordinary_rick", "label": "Спросить другого обычного Рика"},
                ],
            },
            "ch2_nursery": {
                "chapter": 2, "kind": "standard", "media": "nursery_argument",
                "text": "content/texts/ch2_nursery_intro.txt",
                "after_interrogation": {
                    "scene": "ch2_rick46", "media": "nursery", "text": "content/texts/ch2_nursery_after.txt",
                },
                "buttons": [
                    {"label": "Поговорить со странным Риком", "target": "ch2_rick46"},
                    {"label": "Поговорить с заведующим Риком", "target": "ch2_rick_p"},
                    {"label": "Уйти", "target": "ch2_map"},
                ],
            },
            "ch2_rick46": {
                "chapter": 2, "kind": "interrogation", "media": "rick46_0",
                "text": None, "exit_label": "Уйти",
                "exit_target": "ch2_nursery", "questions": _qs("rick46", "rick46"),
            },
            "ch2_rick_p": {
                "chapter": 2, "kind": "interrogation", "media": "rick_p_0",
                "text": None, "exit_label": "Уйти",
                "exit_target": "ch2_nursery", "questions": _qs("rick_p", "rick_p"),
            },
            "ch2_science_center": {
                "chapter": 2, "kind": "standard", "media": "science_center",
                "text": "content/texts/ch2_science_center_intro.txt",
                "buttons": [
                    {"label": "Подойти к объявлениям", "target": "ch2_sc_ads"},
                    {"label": "Подойти к компьютерам", "target": "ch2_sc_computers"},
                    {"label": "Зайти в туалет", "target": "ch2_sc_toilet"},
                    {"label": "Уйти", "target": "ch2_map"},
                ],
            },
            "ch2_sc_ads": {
                "chapter": 2, "kind": "standard", "media": "sc_ads", "text": "content/texts/ch2_sc_ads.txt",
                "grants_clue": "newspaper_articles",
                "buttons": [{"label": "Назад", "target": "ch2_science_center"}],
            },
            "ch2_sc_computers": {
                "chapter": 2, "kind": "standard", "media": "sc_computers",
                "text": "content/texts/ch2_sc_computers.txt", "grants_clue": "computers_site_and_command2",
                "buttons": [{"label": "Назад", "target": "ch2_science_center"}],
            },
            "ch2_sc_toilet": {
                "chapter": 2, "kind": "standard", "media": "sc_toilet",
                "text": "content/texts/ch2_sc_toilet.txt", "grants_clue": "regulation_envelope",
                "buttons": [{"label": "Назад", "target": "ch2_science_center"}],
            },
            "ch2_site": {
                "keep_chapter": True,
                "grants_clue": "command_2_site",
                "chapter": 2, "kind": "standard", "media": "site", "text": "content/texts/ch2_site.txt",
                "buttons": [{"label": "Назад", "action": "pop_return", "fallback_target": "ch2_science_center"}],
            },
            "ch2_rick200_reply": {
                "keep_chapter": True,
                "explore_once": True,
                "grants_clue": "command_3_reply",
                "chapter": 2, "kind": "standard", "media": None,
                "text": "content/texts/ch2_rick200_reply.txt",
                "buttons": [{"label": "Назад", "action": "pop_return", "fallback_target": "ch2_site"}],
            },
            "ch2_rick200_house": {
                "keep_chapter": True,
                "explore_once": True,
                "grants_clue": "command_4_house",
                "chapter": 2, "kind": "standard", "media": "rick200_house",
                "text": "content/texts/ch2_rick200_house.txt",
                "buttons": [
                    {"label": "Поговорить с Риком-200", "target": "ch2_rick200_talk", "push_return": True},
                    {"label": "Назад", "action": "pop_return", "fallback_target": "ch2_map",
                     "skip_return_scene": "ch2_rick200_reply"},
                ],
            },
            "ch2_rick200_talk": {
                "keep_chapter": True,
                "chapter": 2, "kind": "interrogation", "media": "rick200_0",
                "text": None, "exit_label": "Уйти",
                "exit_action": "pop_return", "exit_target": "ch2_rick200_house",
                "questions": _qs("rick200", "rick200"),
            },
            "finale_prompt": {
                "chapter": 2, "kind": "finale_input", "media": "finale_house",
                "text": "content/texts/finale_question.txt",
                "buttons": [{"label": "Назад", "target": "ch2_menu"}],
            },
            "finale_win": {
                "chapter": 2, "kind": "standard", "media": "victory", "text": "content/texts/finale_win.txt",
                "buttons": [{"label": "Вернуться в главное меню", "action": "main_menu"}],
            },
            "finale_lose": {
                "chapter": 2, "kind": "standard", "media": "defeat", "text": "content/texts/finale_lose.txt",
                "buttons": [
                    {"label": "Повторить попытку назвать похитителя", "target": "finale_prompt"},
                    {"label": "Вернуться в главное меню", "action": "main_menu"},
                ],
            },
        },
    }


def build_default_physical_materials() -> dict[str, Any]:
    return {
        "description": "Физический реквизит из коробки («Похищение Рика»)",
        "items": [
            {"id": "box", "name": "Коробка", "chapter": 0, "used_in_scenes": ["ch1_menu"]},
            {"id": "god_note", "name": "Стартовая записка Бога", "chapter": 0, "used_in_scenes": ["ch1_menu"],
             "text_reference": "content/texts/physical/god_note.txt"},
            {"id": "investigation_folder", "name": "Папка расследования", "chapter": 1,
             "used_in_scenes": ["ch1_menu", "ch1_map"], "contents": [
                 {"name": "Описание дела", "text_reference": "content/texts/physical/case_description.txt"},
                 {"name": "Показания Морти", "text_reference": "content/texts/physical/morty_testimony.txt"},
                 {"name": "Показания Бэт", "text_reference": "content/texts/physical/beth_testimony.txt"},
             ]},
            {"id": "black_folder_1", "name": "Папка 1 чёрная", "chapter": 1, "used_in_scenes": ["ch1_menu"]},
            {"id": "black_folder_2", "name": "Папка 2 чёрная", "chapter": 2,
             "used_in_scenes": ["ch1_beth_q3_event", "ch2_menu"]},
            {"id": "red_mindblower", "name": "Красная мозговыносяшка", "chapter": 1,
             "used_in_scenes": ["ch1_garage_mindblowers"]},
            {"id": "envelope_111", "name": "Конверт №111", "chapter": 1, "used_in_scenes": ["ch1_garage_table"]},
            {"id": "newspaper_articles", "name": "Газета со статьями", "chapter": 2, "used_in_scenes": ["ch2_sc_ads"]},
            {"id": "regulation_envelope", "name": "Конверт с регламентом", "chapter": 2,
             "used_in_scenes": ["ch2_sc_toilet"]},
        ],
    }


def build_default_texts() -> dict[str, str]:
    texts = {
        "greeting.txt": "[Приветствие в главном меню квеста «Похищение Рика»]\nВыберите действие кнопками ниже.",
        "saves_menu.txt": "Выберите прохождение, чтобы продолжить.",
        "saves_empty.txt": "У вас пока нет сохранённых игр. Нажмите «Начать новую игру».",
        "reviews_empty.txt": "Отзывов пока нет. Нажмите «Написать отзыв», чтобы стать первым.",
        "review_choose_mode.txt": "Как опубликовать ваш отзыв?\n\nВыберите, указать ли ваше имя в списке отзывов или остаться анонимным.",
        "review_prompt.txt": "Напишите ваш отзыв одним сообщением — он появится в списке отзывов.",
        "review_thanks.txt": "[Благодарность за отзыв]\nСпасибо! Ваш отзыв сохранён.",
        "author_words.txt": "[Слова от автора]\nНапишите сообщение в чат — бот перешлёт его автору, а ответ придёт сюда.",
        "author_message_sent.txt": "Сообщение отправлено автору. Ответ придёт в этот чат.",
        "ch1_menu.txt": "[Меню Главы 1: Дом Рика]\n[РЕКВИЗИТ: достаньте «Стартовую записку Бога», «Папку расследования» (описание дела, показания Морти и Бэт) и «Чёрную папку №1».]\nНажмите «Карта №1».",
        "ch1_map.txt": "[Карта №1 — Начало расследования]\nПеред вами дом Рика в разрезе. Выберите локацию или допрос.",
        "ch1_garage_intro.txt": "[Попадание в гараж Рика]\nОсмотрите объекты в гараже или вернитесь на карту.",
        "ch1_garage_bike.txt": "[Велосипед в гараже — описание без улики]",
        "ch1_garage_table.txt": "[Стол в гараже]\n[РЕКВИЗИТ: откройте физический «Конверт №111» — внутри бумаги со стола Рика и зашифрованная записка.]",
        "ch1_garage_shelf.txt": "[Стеллаж в гараже — описание стеллажа]",
        "ch1_garage_mindblowers.txt": "[Комната мозговыносяшек]\nВведите код с красной мозговыносяшки.",
        "ch1_summer_intro.txt": "[Попадание в комнату Саммер — вступление к допросу]",
        "ch1_morty_intro.txt": "[Попадание в комнату Морти — вступление к допросу]",
        "ch1_beth_intro.txt": "[Попадание в комнату Бэт — вступление к допросу]",
        "ch1_beth_q3_event.txt": "[Событие после 3-го вопроса Бэт — появление Рика-1 и Рика-2]\nДоступ к Главе 1 закрыт. Нажмите «Перейти далее».",
        "ch2_menu.txt": "Откройте «Чёрную папку №2».\nВыберите действие ниже.",
        "ch2_map.txt": "[Карта №2 — Цитадель Риков]\nВыберите локацию.",
        "ch2_home_return.txt": "Семья Рика ждёт окончания исследования",
        "ch2_rick1_closed.txt": "Допрос Рика-1 прерван после третьего вопроса и больше недоступен.",
        "ch2_bar_intro.txt": "[При входе в бар Цитадели]\nРасспросите посетителей за стойкой.",
        "bar_replies.txt": "\n".join(
            f"[Реплика в баре {i}: {t}]"
            for i, t in enumerate(
                [
                    "Отвали, я пью!",
                    "Не мешай, сыщик!",
                    "Иди куда шёл, ничего не видел!",
                    "Ещё слово — и в портал!",
                    "Мне нет дела до пропавшего Рика!",
                ],
                1,
            )
        ),
        "ch2_nursery_intro.txt": "Войдя в жуткое помещение вы увидели как какой-то Рик ругается с заведующим этим странным местом",
        "ch2_nursery_after.txt": "В питомнике остался заведующий.",
        "ch2_science_center_intro.txt": "[Описание научного центра Цитадели]",
        "ch2_sc_ads.txt": "[Объявления в научном центре]\n[РЕКВИЗИТ: возьмите физическую «Газету со статьями».]",
        "ch2_sc_computers.txt": "[Компьютеры в научном центре]\nЗацепка к адресу Рика-200 и сайту научного центра.",
        "ch2_sc_toilet.txt": "[Туалет научного центра]\n[РЕКВИЗИТ: в мусорке найден «Конверт с регламентом».]",
        "ch2_site.txt": "[Сайт научного центра]",
        "ch2_rick200_reply.txt": "[Ответ Рика-200 с адресом его дома]",
        "ch2_rick200_house.txt": "[Дом Рика-200]",
        "finale_question.txt": "Кто оказался похитителем Рика?\n\nВведите имя похитителя текстовым сообщением.",
        "finale_win.txt": "[Победа — финальный текст]\nВы верно вычислили похитителя Рика!",
        "finale_lose.txt": "[Поражение — неверный ответ]\nПопробуйте ещё раз или вернитесь в главное меню.",
        "physical/god_note.txt": "[Реквизит: Стартовая записка Бога]",
        "physical/case_description.txt": "[Реквизит: Описание дела (папка расследования)]",
        "physical/morty_testimony.txt": "[Реквизит: Показания Морти (папка расследования)]",
        "physical/beth_testimony.txt": "[Реквизит: Показания Бэт (папка расследования)]",
    }
    ords = {1: "первый", 2: "второй", 3: "третий"}
    for pref, wq, wa, has3 in [
        ("summer", "Саммер", "Саммер", True),
        ("morty", "Морти", "Морти", True),
        ("beth", "Бэт", "Бэт", False),
        ("rick1", "Рику-1", "Рика-1", True),
        ("rick2", "Рику-2", "Рика-2", True),
        ("rick46", "Рику-46", "Рика-46", True),
        ("rick_p", "Рику-П", "Рика-П", True),
        ("rick200", "Рику-200", "Рика-200", True),
    ]:
        for i in (1, 2, 3):
            texts[f"q_{pref}_{i}.txt"] = f"[Вопрос {wq} №{i}]"
            if i < 3 or has3:
                extra = " — допрос немедленно прерывается!" if (pref == "rick1" and i == 3) else ""
                texts[f"a_{pref}_{i}.txt"] = f"[Ответ {wa} на {ords[i]} вопрос{extra}]"
    return texts


def bootstrap_workspace(base_dir: Path) -> dict[str, int]:
    base_dir = Path(base_dir).resolve()
    for d in ("config", "content/texts/physical", "content/images", "content/videos", "data"):
        (base_dir / d).mkdir(parents=True, exist_ok=True)
    created = {"configs": 0, "texts": 0}
    for rel, body in [
        ("quest_settings.py", TOKENS_TEMPLATE),
        ("config/scenario.json", json.dumps(build_default_scenario(), ensure_ascii=False, indent=2) + "\n"),
        ("config/physical_materials.json", json.dumps(build_default_physical_materials(), ensure_ascii=False, indent=2) + "\n"),
    ]:
        p = base_dir / rel
        if not p.exists():
            p.write_text(body, encoding="utf-8")
            created["configs"] += 1
    for rel, body in build_default_texts().items():
        p = base_dir / "content" / "texts" / rel
        if not p.exists():
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body + "\n", encoding="utf-8")
            created["texts"] += 1
    return created


# ======================== 2. КОНФИГ ИЗ tokens.py И SQLITE ========================

def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _fmt_dt(iso_str: str | None) -> str:
    if not iso_str:
        return "—"
    return iso_str[:16].replace("T", " ") + " UTC"


@dataclass(frozen=True)
class Settings:
    bot_token: str
    author_telegram_id: int
    media_cache_chat_id: int
    admin_password: str
    base_dir: Path
    db_path: Path
    scenario_path: Path
    log_level: str = "INFO"

    @classmethod
    def from_tokens_module(cls, base_dir: Path | None = None) -> "Settings":
        import importlib.util

        root = (base_dir or Path(__file__).resolve().parent).resolve()
        tokens_file = root / "quest_settings.py"
        if not tokens_file.is_file():
            raise FileNotFoundError(
                f"Не найден файл настроек {tokens_file}. Запустите: python katya.py --init"
            )
        spec = importlib.util.spec_from_file_location("tokens", str(tokens_file))
        if spec is None or spec.loader is None:
            raise RuntimeError(f"Не удалось загрузить {tokens_file}")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        tok = str(getattr(mod, "BOT_TOKEN", "")).strip()
        if not tok or "REPLACE_WITH" in tok:
            raise ValueError("Заполните BOT_TOKEN в файле tokens.py")

        admin_pwd = str(getattr(mod, "ADMIN_PASSWORD", "")).strip()
        if not admin_pwd:
            raise ValueError("Заполните ADMIN_PASSWORD в файле tokens.py")

        db_p = Path(str(getattr(mod, "DB_PATH", "data/quest_bot.sqlite3")).strip())
        sc_p = Path(str(getattr(mod, "SCENARIO_PATH", "config/scenario.json")).strip())
        return cls(
            bot_token=tok,
            author_telegram_id=int(getattr(mod, "AUTHOR_TELEGRAM_ID")),
            media_cache_chat_id=int(getattr(mod, "MEDIA_CACHE_CHAT_ID")),
            admin_password=admin_pwd,
            base_dir=root,
            db_path=db_p if db_p.is_absolute() else root / db_p,
            scenario_path=sc_p if sc_p.is_absolute() else root / sc_p,
            log_level=str(getattr(mod, "LOG_LEVEL", "INFO")).strip().upper(),
        )


@dataclass
class UserProfile:
    user_id: int
    username: str | None
    full_name: str
    first_seen_at: str
    last_seen_at: str

    @property
    def display_sig(self) -> str:
        return f"{self.full_name} (@{self.username})" if self.username else self.full_name


@dataclass
class GameRecord:
    id: int
    user_id: int
    game_number: int
    chapter: int
    current_scene: str
    asked_questions: list[str] = field(default_factory=list)
    clues: list[str] = field(default_factory=list)
    flags: dict[str, Any] = field(default_factory=dict)
    return_stack: list[str] = field(default_factory=list)
    outcome: str | None = None
    created_at: str = ""
    updated_at: str = ""

    @property
    def display_title(self) -> str:
        return f"Игра {self.game_number}"


@dataclass
class UserState:
    user_id: int
    active_game_id: int | None = None
    ui_mode: str = "menu"
    review_index: int = 0
    replying_ticket_id: int | None = None


@dataclass
class MediaCacheEntry:
    bot_id: int
    media_key: str
    media_type: str
    rel_path: str
    file_hash: str
    file_id: str


@dataclass
class ReviewRecord:
    id: int
    user_id: int
    author_label: str
    real_author_label: str
    is_anonymous: bool
    text: str
    created_at: str


@dataclass
class AuthorTicket:
    id: int
    user_id: int
    username: str | None
    full_name: str
    message_text: str
    author_chat_message_id: int | None
    reply_text: str | None
    replied_at: str | None
    created_at: str


SCHEMA_SQL = (
    "CREATE TABLE IF NOT EXISTS users ("
    "user_id INTEGER PRIMARY KEY, username TEXT, full_name TEXT NOT NULL, "
    "first_seen_at TEXT NOT NULL, last_seen_at TEXT NOT NULL);"
    "CREATE TABLE IF NOT EXISTS admin_sessions ("
    "user_id INTEGER PRIMARY KEY, username TEXT, full_name TEXT NOT NULL, authorized_at TEXT NOT NULL);"
    "CREATE TABLE IF NOT EXISTS games ("
    "id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, game_number INTEGER NOT NULL, "
    "chapter INTEGER NOT NULL DEFAULT 1, current_scene TEXT NOT NULL, "
    "asked_questions_json TEXT NOT NULL DEFAULT '[]', clues_json TEXT NOT NULL DEFAULT '[]', "
    "flags_json TEXT NOT NULL DEFAULT '{}', return_stack_json TEXT NOT NULL DEFAULT '[]', "
    "outcome TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, UNIQUE(user_id, game_number));"
    "CREATE TABLE IF NOT EXISTS user_state ("
    "user_id INTEGER PRIMARY KEY, active_game_id INTEGER, ui_mode TEXT NOT NULL DEFAULT 'menu', "
    "review_index INTEGER NOT NULL DEFAULT 0, replying_ticket_id INTEGER, updated_at TEXT NOT NULL, "
    "FOREIGN KEY (active_game_id) REFERENCES games(id) ON DELETE SET NULL);"
    "CREATE TABLE IF NOT EXISTS media_cache ("
    "bot_id INTEGER NOT NULL, media_key TEXT NOT NULL, media_type TEXT NOT NULL, "
    "rel_path TEXT NOT NULL, file_hash TEXT NOT NULL, file_id TEXT NOT NULL, updated_at TEXT NOT NULL, "
    "PRIMARY KEY (bot_id, media_key, media_type));"
    "CREATE TABLE IF NOT EXISTS reviews ("
    "id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, "
    "author_label TEXT NOT NULL, real_author_label TEXT NOT NULL DEFAULT '', "
    "is_anonymous INTEGER NOT NULL DEFAULT 0, text TEXT NOT NULL, created_at TEXT NOT NULL);"
    "CREATE TABLE IF NOT EXISTS author_messages ("
    "id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, username TEXT, "
    "full_name TEXT NOT NULL, message_text TEXT NOT NULL, author_chat_message_id INTEGER, "
    "reply_text TEXT, replied_at TEXT, created_at TEXT NOT NULL);"
    "CREATE INDEX IF NOT EXISTS idx_author_msg ON author_messages(author_chat_message_id);"
)


class Database:
    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.execute("PRAGMA foreign_keys=ON;")
        self._conn.executescript(SCHEMA_SQL)
        self._migrate()
        self._conn.commit()

    def _migrate(self) -> None:
        rev_cols = {r["name"] for r in self._conn.execute("PRAGMA table_info(reviews)").fetchall()}
        if "real_author_label" not in rev_cols:
            self._conn.execute("ALTER TABLE reviews ADD COLUMN real_author_label TEXT NOT NULL DEFAULT ''")
        if "is_anonymous" not in rev_cols:
            self._conn.execute("ALTER TABLE reviews ADD COLUMN is_anonymous INTEGER NOT NULL DEFAULT 0")
        st_cols = {r["name"] for r in self._conn.execute("PRAGMA table_info(user_state)").fetchall()}
        if "replying_ticket_id" not in st_cols:
            self._conn.execute("ALTER TABLE user_state ADD COLUMN replying_ticket_id INTEGER")

    def close(self) -> None:
        self._conn.close()

    def touch_user(self, uid: int, username: str | None, full_name: str) -> None:
        now = _utc_now()
        name = (full_name or "Игрок").strip()
        self._conn.execute(
            "INSERT INTO users (user_id, username, full_name, first_seen_at, last_seen_at) "
            "VALUES (?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET "
            "username=excluded.username, full_name=excluded.full_name, last_seen_at=excluded.last_seen_at",
            (uid, username, name, now, now),
        )
        self._conn.commit()

    def get_user_profile(self, uid: int) -> UserProfile | None:
        r = self._conn.execute("SELECT * FROM users WHERE user_id=?", (uid,)).fetchone()
        return UserProfile(r["user_id"], r["username"], r["full_name"], r["first_seen_at"], r["last_seen_at"]) if r else None

    def list_users(self, limit: int = 8, offset: int = 0) -> tuple[list[UserProfile], int]:
        total = int(self._conn.execute("SELECT COUNT(*) FROM users").fetchone()[0])
        rows = self._conn.execute(
            "SELECT * FROM users ORDER BY last_seen_at DESC LIMIT ? OFFSET ?", (limit, offset)
        ).fetchall()
        return [UserProfile(r["user_id"], r["username"], r["full_name"], r["first_seen_at"], r["last_seen_at"]) for r in rows], total

    def grant_admin(self, uid: int, username: str | None, full_name: str) -> None:
        self._conn.execute(
            "INSERT INTO admin_sessions (user_id, username, full_name, authorized_at) VALUES (?,?,?,?) "
            "ON CONFLICT(user_id) DO UPDATE SET username=excluded.username, full_name=excluded.full_name, "
            "authorized_at=excluded.authorized_at",
            (uid, username, (full_name or "Админ").strip(), _utc_now()),
        )
        self._conn.commit()

    def revoke_admin(self, uid: int) -> None:
        self._conn.execute("DELETE FROM admin_sessions WHERE user_id=?", (uid,))
        self._conn.commit()

    def is_admin(self, uid: int) -> bool:
        return self._conn.execute("SELECT 1 FROM admin_sessions WHERE user_id=?", (uid,)).fetchone() is not None

    def list_admins(self) -> list[sqlite3.Row]:
        return self._conn.execute("SELECT * FROM admin_sessions ORDER BY authorized_at DESC").fetchall()

    def get_user_state(self, uid: int) -> UserState:
        r = self._conn.execute(
            "SELECT user_id, active_game_id, ui_mode, review_index, replying_ticket_id FROM user_state WHERE user_id=?",
            (uid,),
        ).fetchone()
        if not r:
            return self.set_user_mode(uid, "menu", None, 0, None)
        return UserState(r["user_id"], r["active_game_id"], r["ui_mode"], r["review_index"], r["replying_ticket_id"])

    def set_user_mode(
        self,
        uid: int,
        mode: str,
        active_game_id: Any = ...,
        review_index: int | None = None,
        replying_ticket_id: Any = ...,
    ) -> UserState:
        r = self._conn.execute(
            "SELECT active_game_id, review_index, replying_ticket_id FROM user_state WHERE user_id=?", (uid,)
        ).fetchone()
        gid = (r["active_game_id"] if r else None) if active_game_id is ... else active_game_id
        ridx = (r["review_index"] if r else 0) if review_index is None else review_index
        rtid = (r["replying_ticket_id"] if r else None) if replying_ticket_id is ... else replying_ticket_id
        self._conn.execute(
            "INSERT INTO user_state (user_id, active_game_id, ui_mode, review_index, replying_ticket_id, updated_at) "
            "VALUES (?,?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET "
            "active_game_id=excluded.active_game_id, ui_mode=excluded.ui_mode, "
            "review_index=excluded.review_index, replying_ticket_id=excluded.replying_ticket_id, "
            "updated_at=excluded.updated_at",
            (uid, gid, mode, ridx, rtid, _utc_now()),
        )
        self._conn.commit()
        return UserState(uid, gid, mode, ridx, rtid)

    @staticmethod
    def _to_game(r: sqlite3.Row) -> GameRecord:
        return GameRecord(
            r["id"], r["user_id"], r["game_number"], r["chapter"], r["current_scene"],
            json.loads(r["asked_questions_json"]), json.loads(r["clues_json"]),
            json.loads(r["flags_json"]), json.loads(r["return_stack_json"]), r["outcome"],
            r["created_at"], r["updated_at"],
        )

    def create_game(self, uid: int, scene: str = "ch1_map") -> GameRecord:
        num = int(self._conn.execute(
            "SELECT COALESCE(MAX(game_number),0) FROM games WHERE user_id=?", (uid,)
        ).fetchone()[0]) + 1
        now = _utc_now()
        cur = self._conn.execute(
            "INSERT INTO games (user_id, game_number, chapter, current_scene, created_at, updated_at) VALUES (?,?,1,?,?,?)",
            (uid, num, scene, now, now),
        )
        self._conn.commit()
        gid = int(cur.lastrowid)
        self.set_user_mode(uid, "game", gid)
        return self.get_game(gid)  # type: ignore[return-value]

    def get_game(self, gid: int) -> GameRecord | None:
        r = self._conn.execute("SELECT * FROM games WHERE id=?", (gid,)).fetchone()
        return self._to_game(r) if r else None

    def get_user_game(self, uid: int, gid: int) -> GameRecord | None:
        r = self._conn.execute("SELECT * FROM games WHERE id=? AND user_id=?", (gid, uid)).fetchone()
        return self._to_game(r) if r else None

    def list_user_games(self, uid: int) -> list[GameRecord]:
        rows = self._conn.execute("SELECT * FROM games WHERE user_id=? ORDER BY game_number", (uid,)).fetchall()
        return [self._to_game(r) for r in rows]

    def update_game(self, g: GameRecord) -> None:
        g.updated_at = _utc_now()
        self._conn.execute(
            "UPDATE games SET chapter=?, current_scene=?, asked_questions_json=?, clues_json=?, "
            "flags_json=?, return_stack_json=?, outcome=?, updated_at=? WHERE id=?",
            (
                g.chapter, g.current_scene,
                json.dumps(g.asked_questions, ensure_ascii=False),
                json.dumps(g.clues, ensure_ascii=False),
                json.dumps(g.flags, ensure_ascii=False),
                json.dumps(g.return_stack, ensure_ascii=False),
                g.outcome, g.updated_at, g.id,
            ),
        )
        self._conn.commit()

    def get_media_cache(self, bot_id: int, key: str, mtype: str) -> MediaCacheEntry | None:
        r = self._conn.execute(
            "SELECT * FROM media_cache WHERE bot_id=? AND media_key=? AND media_type=?",
            (bot_id, key, mtype),
        ).fetchone()
        if not r:
            return None
        return MediaCacheEntry(r["bot_id"], r["media_key"], r["media_type"], r["rel_path"], r["file_hash"], r["file_id"])

    def upsert_media_cache(self, bot_id: int, key: str, mtype: str, rel: str, h: str, fid: str) -> None:
        self._conn.execute(
            "INSERT INTO media_cache (bot_id, media_key, media_type, rel_path, file_hash, file_id, updated_at) "
            "VALUES (?,?,?,?,?,?,?) ON CONFLICT(bot_id, media_key, media_type) DO UPDATE SET "
            "rel_path=excluded.rel_path, file_hash=excluded.file_hash, "
            "file_id=excluded.file_id, updated_at=excluded.updated_at",
            (bot_id, key, mtype, rel, h, fid, _utc_now()),
        )
        self._conn.commit()

    def count_media_cache(self, bot_id: int) -> int:
        return int(self._conn.execute("SELECT COUNT(*) FROM media_cache WHERE bot_id=?", (bot_id,)).fetchone()[0])

    @staticmethod
    def _to_review(r: sqlite3.Row) -> ReviewRecord:
        return ReviewRecord(
            r["id"], r["user_id"], r["author_label"],
            r["real_author_label"] or r["author_label"],
            bool(r["is_anonymous"]), r["text"], r["created_at"],
        )

    def add_review(self, uid: int, real_label: str, text: str, is_anonymous: bool) -> ReviewRecord:
        public_label = "Аноним" if is_anonymous else real_label
        now = _utc_now()
        cur = self._conn.execute(
            "INSERT INTO reviews (user_id, author_label, real_author_label, is_anonymous, text, created_at) "
            "VALUES (?,?,?,?,?,?)",
            (uid, public_label, real_label, int(is_anonymous), text, now),
        )
        self._conn.commit()
        return ReviewRecord(int(cur.lastrowid), uid, public_label, real_label, is_anonymous, text, now)

    def list_reviews(self) -> list[ReviewRecord]:
        rows = self._conn.execute("SELECT * FROM reviews ORDER BY id ASC").fetchall()
        return [self._to_review(r) for r in rows]

    def list_user_reviews(self, uid: int) -> list[ReviewRecord]:
        rows = self._conn.execute("SELECT * FROM reviews WHERE user_id=? ORDER BY id DESC", (uid,)).fetchall()
        return [self._to_review(r) for r in rows]

    def delete_review(self, rev_id: int) -> bool:
        cur = self._conn.execute("DELETE FROM reviews WHERE id=?", (rev_id,))
        self._conn.commit()
        return cur.rowcount > 0

    @staticmethod
    def _to_ticket(r: sqlite3.Row) -> AuthorTicket:
        return AuthorTicket(
            r["id"], r["user_id"], r["username"], r["full_name"],
            r["message_text"], r["author_chat_message_id"], r["reply_text"],
            r["replied_at"], r["created_at"],
        )

    def create_ticket(self, uid: int, username: str | None, full_name: str, text: str) -> AuthorTicket:
        now = _utc_now()
        cur = self._conn.execute(
            "INSERT INTO author_messages (user_id, username, full_name, message_text, created_at) VALUES (?,?,?,?,?)",
            (uid, username, full_name, text, now),
        )
        self._conn.commit()
        return AuthorTicket(int(cur.lastrowid), uid, username, full_name, text, None, None, None, now)

    def set_ticket_msg_id(self, tid: int, mid: int) -> None:
        self._conn.execute("UPDATE author_messages SET author_chat_message_id=? WHERE id=?", (mid, tid))
        self._conn.commit()

    def get_ticket(self, *, tid: int | None = None, author_msg_id: int | None = None) -> AuthorTicket | None:
        q, arg = (
            ("SELECT * FROM author_messages WHERE id=?", tid)
            if tid is not None
            else ("SELECT * FROM author_messages WHERE author_chat_message_id=?", author_msg_id)
        )
        r = self._conn.execute(q, (arg,)).fetchone() if arg is not None else None
        return self._to_ticket(r) if r else None

    def list_tickets(self, limit: int = 8, offset: int = 0) -> tuple[list[AuthorTicket], int]:
        total = int(self._conn.execute("SELECT COUNT(*) FROM author_messages").fetchone()[0])
        rows = self._conn.execute(
            "SELECT * FROM author_messages ORDER BY (reply_text IS NOT NULL) ASC, id DESC LIMIT ? OFFSET ?",
            (limit, offset),
        ).fetchall()
        return [self._to_ticket(r) for r in rows], total

    def list_user_tickets(self, uid: int) -> list[AuthorTicket]:
        rows = self._conn.execute("SELECT * FROM author_messages WHERE user_id=? ORDER BY id DESC", (uid,)).fetchall()
        return [self._to_ticket(r) for r in rows]

    def record_reply(self, tid: int, reply: str) -> None:
        self._conn.execute(
            "UPDATE author_messages SET reply_text=?, replied_at=? WHERE id=?",
            (reply, _utc_now(), tid),
        )
        self._conn.commit()

    def get_admin_stats(self, bot_id: int | None = None) -> dict[str, Any]:
        users_total = int(self._conn.execute("SELECT COUNT(*) FROM users").fetchone()[0])
        games_rows = self._conn.execute(
            "SELECT chapter, current_scene, outcome, asked_questions_json, clues_json FROM games"
        ).fetchall()
        games_total = len(games_rows)
        ch1 = sum(1 for r in games_rows if r["chapter"] == 1)
        ch2 = sum(1 for r in games_rows if r["chapter"] >= 2)
        wins = sum(1 for r in games_rows if r["outcome"] == "win")
        losses = sum(1 for r in games_rows if r["outcome"] == "lose")
        in_progress = sum(1 for r in games_rows if r["outcome"] is None)

        scene_counts: dict[str, int] = {}
        clue_counts: dict[str, int] = {}
        total_q = 0
        for r in games_rows:
            scene_counts[r["current_scene"]] = scene_counts.get(r["current_scene"], 0) + 1
            total_q += len(json.loads(r["asked_questions_json"]))
            for c in json.loads(r["clues_json"]):
                clue_counts[c] = clue_counts.get(c, 0) + 1

        top_scenes = sorted(scene_counts.items(), key=lambda x: (-x[1], x[0]))[:6]
        top_clues = sorted(clue_counts.items(), key=lambda x: (-x[1], x[0]))[:6]

        rev_total = int(self._conn.execute("SELECT COUNT(*) FROM reviews").fetchone()[0])
        rev_anon = int(self._conn.execute("SELECT COUNT(*) FROM reviews WHERE is_anonymous=1").fetchone()[0])
        t_total = int(self._conn.execute("SELECT COUNT(*) FROM author_messages").fetchone()[0])
        t_open = int(self._conn.execute("SELECT COUNT(*) FROM author_messages WHERE reply_text IS NULL").fetchone()[0])
        admins_count = int(self._conn.execute("SELECT COUNT(*) FROM admin_sessions").fetchone()[0])
        cached_media = self.count_media_cache(bot_id) if bot_id is not None else 0

        return {
            "users_total": users_total,
            "games_total": games_total,
            "ch1": ch1,
            "ch2": ch2,
            "wins": wins,
            "losses": losses,
            "in_progress": in_progress,
            "avg_questions": round(total_q / games_total, 1) if games_total else 0.0,
            "top_scenes": top_scenes,
            "top_clues": top_clues,
            "rev_total": rev_total,
            "rev_anon": rev_anon,
            "rev_named": rev_total - rev_anon,
            "tickets_total": t_total,
            "tickets_open": t_open,
            "tickets_closed": t_total - t_open,
            "admins_count": admins_count,
            "cached_media": cached_media,
        }


# ======================== 3. КОНТЕНТ И МЕДИА-КЭШ (file_id) ========================

@dataclass(frozen=True)
class MediaSpec:
    key: str
    media_type: str
    path: str
    excel_title: str


class ContentRepo:
    def __init__(self, base_dir: Path, scenario_path: Path) -> None:
        self.base_dir = Path(base_dir).resolve()
        self.scenario_path = Path(scenario_path).resolve()
        self.scenario: dict[str, Any] = {}
        self.reload()

    def reload(self) -> None:
        self.scenario = json.loads(self.scenario_path.read_text(encoding="utf-8"))

    def _p(self, rel: str) -> Path:
        p = Path(rel)
        return p if p.is_absolute() else self.base_dir / p

    def read_text(self, rel: str | None, fb: str = "текст") -> str:
        if not rel:
            return f"[{fb}]"
        p = self._p(rel)
        if not p.is_file():
            logger.warning("Отсутствует TXT: %s", p)
            return f"[Отсутствует текстовый файл: {rel}]"
        return p.read_text(encoding="utf-8").strip() or f"[Пустой текстовый файл: {rel}]"

    def read_ui(self, key: str) -> str:
        return self.read_text(self.scenario.get("ui_texts", {}).get(key), f"UI:{key}")

    def read_lines(self, rel: str) -> list[str]:
        p = self._p(rel)
        if not p.is_file():
            logger.warning("Отсутствует файл реплик: %s", p)
            return [f"[Отсутствует текстовый файл: {rel}]"]
        lines = [ln.strip() for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]
        return lines or [f"[Пустой файл: {rel}]"]

    def get_media(self, key: str) -> MediaSpec | None:
        raw = self.scenario.get("media", {}).get(key)
        return MediaSpec(key, raw["type"], raw["path"], raw.get("excel_title", key)) if raw else None

    def list_media(self) -> list[MediaSpec]:
        return [
            MediaSpec(k, v["type"], v["path"], v.get("excel_title", k))
            for k, v in self.scenario.get("media", {}).items()
        ]

    def find_media(self, spec: MediaSpec) -> tuple[Path | None, str]:
        exact = self._p(spec.path)
        if exact.is_file():
            return exact, spec.path
        for ext in (IMG_EXTS if spec.media_type == "photo" else VID_EXTS):
            cand = exact.parent / f"{exact.stem}{ext}"
            if cand.is_file():
                return cand, cand.relative_to(self.base_dir).as_posix()
        return None, spec.path


class InvalidFileIdError(Exception):
    pass


class MediaGateway(Protocol):
    async def get_bot_id(self) -> int: ...
    async def send_message(self, chat_id: int, text: str, reply_markup: Any = None) -> int: ...
    async def send_media_by_id(
        self, chat_id: int, media_type: str, file_id: str, caption: str | None = None, reply_markup: Any = None
    ) -> str: ...
    async def send_media_file(
        self, chat_id: int, media_type: str, file_path: Path, caption: str | None = None, reply_markup: Any = None
    ) -> str: ...


@dataclass
class SendOutcome:
    mode: str
    file_id: str | None = None
    missing_path: str | None = None


@dataclass
class PreloadReport:
    uploaded: list[str] = field(default_factory=list)
    cached: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)

    def format_ru(self) -> str:
        def fmt(title: str, xs: list[str]) -> str:
            return f"{title}: 0" if not xs else f"{title} ({len(xs)}):\n" + "\n".join(f"  - {x}" for x in xs)

        return "\n\n".join([
            "Результат предварительной загрузки медиа:",
            fmt("Загружено сейчас", self.uploaded),
            fmt("Уже были в кэше", self.cached),
            fmt("Отсутствуют на диске", self.missing),
            fmt("Завершились ошибкой", self.failed),
        ])


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for ch in iter(lambda: f.read(65536), b""):
            h.update(ch)
    return h.hexdigest()


class MediaService:
    def __init__(self, db: Database, content: ContentRepo, gw: MediaGateway) -> None:
        self.db, self.content, self.gw = db, content, gw
        self._bid: int | None = None

    async def bot_id(self) -> int:
        if self._bid is None:
            self._bid = await self.gw.get_bot_id()
        return self._bid

    async def inspect_status(self) -> dict[str, list[str]]:
        bid = await self.bot_id()
        status: dict[str, list[str]] = {"cached": [], "not_cached_yet": [], "outdated": [], "missing": []}
        for spec in self.content.list_media():
            path, rel = self.content.find_media(spec)
            label = f"{spec.key} ({rel})"
            if not path:
                status["missing"].append(label)
                continue
            digest = sha256_file(path)
            cached = self.db.get_media_cache(bid, spec.key, spec.media_type)
            if not cached:
                status["not_cached_yet"].append(label)
            elif cached.file_hash != digest:
                status["outdated"].append(label)
            else:
                status["cached"].append(label)
        return status

    async def send_content(
        self, chat_id: int, text: str, media_key: str | None = None, reply_markup: Any = None
    ) -> SendOutcome:
        if not media_key:
            await self.gw.send_message(chat_id, text, reply_markup)
            return SendOutcome("text_only")
        spec = self.content.get_media(media_key)
        if not spec:
            await self.gw.send_message(chat_id, text or "Медиафайл недоступен.", reply_markup)
            return SendOutcome("text_only", missing_path=media_key)
        path, rel = self.content.find_media(spec)
        if not path:
            logger.warning("Отсутствует медиафайл [%s / %s]: %s", spec.key, spec.excel_title, rel)
            await self.gw.send_message(chat_id, text or "Медиафайл недоступен.", reply_markup)
            return SendOutcome("text_only", missing_path=rel)

        bid, digest = await self.bot_id(), sha256_file(path)
        split = len(text) > CAPTION_LIMIT
        cap, mk = (None, None) if split else (text or None, reply_markup)
        cached = self.db.get_media_cache(bid, spec.key, spec.media_type)
        if cached and cached.file_hash == digest:
            try:
                fid = await self.gw.send_media_by_id(chat_id, spec.media_type, cached.file_id, cap, mk)
                mode = "cached_file_id"
            except InvalidFileIdError as exc:
                logger.warning("Невалидный file_id для %s: %s — перезагружаю %s", spec.key, exc, rel)
                fid = await self._upload(bid, chat_id, spec, path, rel, digest, cap, mk)
                mode = "reuploaded_after_invalid_id"
        else:
            fid = await self._upload(bid, chat_id, spec, path, rel, digest, cap, mk)
            mode = "uploaded_file"

        if split:
            await self.gw.send_message(chat_id, text, reply_markup)
        return SendOutcome(mode, file_id=fid)

    async def preload_all(self, service_chat_id: int) -> PreloadReport:
        bid, rep = await self.bot_id(), PreloadReport()
        for spec in self.content.list_media():
            path, rel = self.content.find_media(spec)
            label = f"{spec.key} ({rel})"
            if not path:
                rep.missing.append(label)
                continue
            try:
                digest = sha256_file(path)
                cached = self.db.get_media_cache(bid, spec.key, spec.media_type)
                if cached and cached.file_hash == digest:
                    rep.cached.append(label)
                    continue
                caption = None if spec.media_type == "video" else f"[preload] {spec.key}"
                await self._upload(bid, service_chat_id, spec, path, rel, digest, caption, None)
                rep.uploaded.append(label)
            except Exception as exc:
                logger.exception("Preload error %s: %s", rel, exc)
                rep.failed.append(f"{label}: {exc}")
        return rep

    async def _upload(
        self, bid: int, chat_id: int, spec: MediaSpec, path: Path, rel: str,
        digest: str, cap: str | None, mk: Any
    ) -> str:
        fid = await self.gw.send_media_file(chat_id, spec.media_type, path, cap, mk)
        self.db.upsert_media_cache(bid, spec.key, spec.media_type, rel, digest, fid)
        return fid


# ======================== 4. ИГРОВОЙ ДВИЖОК ========================

_DASH_RE = re.compile(r"[\u2010\u2011\u2012\u2013\u2014\u2015\u2212_-]+")
_SPACE_RE = re.compile(r"\s+")


def norm_phrase(s: str) -> str:
    s = _DASH_RE.sub("-", s.strip().lower().replace("ё", "е"))
    return _SPACE_RE.sub(" ", re.sub(r"\s*-\s*", "-", s))


def norm_culprit(s: str) -> str:
    return re.sub(r"[\s-]+", "", norm_phrase(s))


@dataclass
class RenderPacket:
    text: str
    media_key: str | None = None
    reply_buttons: list[str] = field(default_factory=list)
    open_main_menu: bool = False


class QuestEngine:
    def __init__(self, db: Database, content: ContentRepo, rng: random.Random | None = None) -> None:
        self.db, self.content, self.rng = db, content, rng or random.Random()

    @property
    def scenes(self) -> dict[str, Any]:
        return self.content.scenario["scenes"]

    def start_new_game(self, uid: int) -> tuple[GameRecord, RenderPacket]:
        g = self.db.create_game(uid)
        return g, self.render(g)

    def resume_game(self, uid: int, gid: int) -> tuple[GameRecord | None, RenderPacket | None]:
        g = self.db.get_user_game(uid, gid)
        if not g:
            return None, None
        self.db.set_user_mode(uid, "game", g.id)
        if g.current_scene == "ch1_menu":
            return g, self._enter(g, "ch1_map")
        return g, self.render(g)

    def _scene_available(self, g: GameRecord, sid: str) -> bool:
        scene = self.scenes[sid]
        if scene["kind"] == "interrogation":
            return not g.flags.get(scene.get("lock_flag")) and any(
                question["id"] not in g.asked_questions for question in scene["questions"]
            )
        if scene.get("explore_once"):
            return not g.flags.get(f"explored:{sid}") and scene.get("grants_clue") not in g.clues
        return True

    def _available_scene_buttons(self, g: GameRecord, scene: dict[str, Any]) -> list[dict[str, Any]]:
        buttons = []
        for button in scene.get("buttons", []):
            target = button.get("target", "")
            if button.get("enters_location") or self.scenes.get(target, {}).get("kind") == "interrogation":
                if not self._scene_available(g, target):
                    if not (room_label := button.get("room_label")):
                        continue
                    button = {**button, "label": room_label}
            buttons.append(button)
        return buttons

    def buttons(self, g: GameRecord, sid: str | None = None) -> list[str]:
        sc = self.scenes[sid or g.current_scene]
        k = sc["kind"]
        if k in ("standard", "finale_input"):
            return [b["label"] for b in self._available_scene_buttons(g, sc)]
        if k == "interrogation":
            qs = [
                self.content.read_text(q["question_text"], q["id"])
                for q in sc["questions"]
                if q["id"] not in g.asked_questions
            ]
            return qs + [sc.get("exit_label", "Уйти")]
        if k == "bar":
            return [v["label"] for v in sc["visitors"]] + [sc.get("exit_label", "Уйти")]
        return []

    def render(self, g: GameRecord, sid: str | None = None) -> RenderPacket:
        s = sid or g.current_scene
        sc = self.scenes[s]
        presentation = sc
        if (after := sc.get("after_interrogation")) and not self._scene_available(g, after["scene"]):
            presentation = after
        text_path = presentation.get("text", "")
        text = self.content.read_text(text_path, s) if text_path is not None else ""
        return RenderPacket(text, presentation.get("media", sc.get("media")), self.buttons(g, s))

    def handle_input(self, uid: int, raw: str) -> RenderPacket | None:
        st = self.db.get_user_state(uid)
        if st.ui_mode != "game" or st.active_game_id is None:
            return None
        g = self.db.get_user_game(uid, st.active_game_id)
        if not g:
            return None
        norm, sc = norm_phrase(raw), self.scenes[g.current_scene]
        k = sc["kind"]

        if (cp := self._try_secret(g, norm)) is not None:
            return cp

        if k == "finale_input":
            for b in self._available_scene_buttons(g, sc):
                if norm_phrase(b["label"]) == norm:
                    return self._click(g, b)
            return self._check_finale(g, raw)

        if k == "standard":
            for b in self._available_scene_buttons(g, sc):
                if norm_phrase(b["label"]) == norm:
                    return self._click(g, b)
        elif k == "interrogation":
            if norm_phrase(sc.get("exit_label", "Уйти")) == norm:
                return self._pop_or_enter(g, sc.get("exit_action") == "pop_return", sc["exit_target"])
            for q in sc["questions"]:
                if q["id"] not in g.asked_questions and norm_phrase(self.content.read_text(q["question_text"], q["id"])) == norm:
                    return self._answer_q(g, q)
        elif k == "bar":
            if norm_phrase(sc.get("exit_label", "Уйти")) == norm:
                return self._enter(g, sc["exit_target"])
            for v in sc["visitors"]:
                if norm_phrase(v["label"]) == norm:
                    return RenderPacket(self.rng.choice(self.content.read_lines(sc["replies_file"])), None, self.buttons(g))

        return RenderPacket("Выберите вариант на клавиатуре или введите верную секретную команду.", None, self.buttons(g))

    def _enter(
        self, g: GameRecord, tid: str, *, set_chapter: int | None = None,
        push_return: bool = False, clue: str | None = None
    ) -> RenderPacket:
        if tid == "ch1_menu":
            tid = "ch1_map"
        sc = self.scenes[tid]
        if g.flags.get("chapter1_closed") and sc.get("chapter") == 1 and tid != "ch1_beth_q3_event":
            tid, sc = "ch2_menu", self.scenes["ch2_menu"]
        if (lf := sc.get("lock_flag")) and g.flags.get(lf):
            fb = sc.get("locked_fallback_scene", g.current_scene)
            g.current_scene = fb
            self.db.update_game(g)
            return RenderPacket(self.content.read_text(sc.get("locked_text"), "Допрос закрыт"), None, self.buttons(g, fb))
        if push_return:
            g.return_stack.append(g.current_scene)
        if sc.get("clear_return_stack"):
            g.return_stack = []
        if set_chapter is not None:
            g.chapter = set_chapter
        elif not sc.get("keep_chapter"):
            g.chapter = max(g.chapter, int(sc.get("chapter", g.chapter)))
        c = clue or sc.get("grants_clue")
        if c and c not in g.clues:
            g.clues.append(c)
        if self.scenes[g.current_scene].get("explore_once"):
            g.flags[f"explored:{g.current_scene}"] = True
        if sc.get("explore_once"):
            g.flags[f"explored:{tid}"] = True
        g.current_scene = tid
        self.db.update_game(g)
        return self.render(g)

    def _pop_or_enter(
        self, g: GameRecord, pop: bool, fb: str, *, skip_scene: str | None = None,
    ) -> RenderPacket:
        while pop and g.return_stack and g.return_stack[-1] == skip_scene:
            g.return_stack.pop()
        t = g.return_stack.pop() if (pop and g.return_stack) else fb
        return self._enter(g, t)

    def _click(self, g: GameRecord, b: dict[str, Any]) -> RenderPacket:
        act = b.get("action")
        if act == "main_menu":
            self.db.set_user_mode(g.user_id, "menu", g.id)
            return RenderPacket("", open_main_menu=True)
        if act == "pop_return":
            return self._pop_or_enter(
                g, True, b.get("fallback_target", "ch2_menu"), skip_scene=b.get("skip_return_scene"),
            )
        packet = self._enter(g, b["target"], set_chapter=b.get("set_chapter"), push_return=bool(b.get("push_return")))
        if b.get("text") and g.current_scene == b["target"]:
            packet.text = self.content.read_text(b["text"])
        return packet

    def _answer_q(self, g: GameRecord, q: dict[str, Any]) -> RenderPacket:
        if q["id"] not in g.asked_questions:
            g.asked_questions.append(q["id"])
        if q.get("close_chapter_1"):
            g.flags["chapter1_closed"] = True
            self.db.update_game(g)
            return self._enter(g, q["transition_scene"])
        txt, med = self.content.read_text(q.get("answer_text"), q["id"]), q.get("answer_media")
        if q.get("interrupt_to"):
            if q.get("set_flag"):
                g.flags[q["set_flag"]] = True
            g.current_scene = q["interrupt_to"]
            self.db.update_game(g)
            return RenderPacket(txt, med, self.buttons(g, g.current_scene))
        self.db.update_game(g)
        return RenderPacket(txt, med, self.buttons(g))

    def _try_secret(self, g: GameRecord, norm: str) -> RenderPacket | None:
        for cfg in self.content.scenario.get("secret_commands", {}).values():
            if norm not in [norm_phrase(p) for p in cfg.get("phrases", [])]:
                continue
            if cfg.get("allowed_chapters") is not None and g.chapter not in cfg["allowed_chapters"]:
                return None
            if cfg.get("allowed_scenes") is not None and g.current_scene not in cfg["allowed_scenes"]:
                return None
            if g.current_scene in (cfg.get("excluded_scenes") or []):
                return None
            if any(c not in g.clues for c in (cfg.get("required_clues") or [])):
                return None
            target = cfg["target_scene"]
            if not self._scene_available(g, target):
                return RenderPacket("Это место уже исследовано.", None, self.buttons(g))
            if target == g.current_scene:
                return self.render(g)
            return self._enter(
                g, target,
                push_return=bool(cfg.get("push_return_scene")),
                clue=cfg.get("grants_clue"),
            )
        return None

    def _check_finale(self, g: GameRecord, raw: str) -> RenderPacket:
        fin = self.content.scenario["finale"]
        ok = norm_culprit(raw) in {norm_culprit(a) for a in fin["accepted_answers"]}
        g.outcome = "win" if ok else "lose"
        self.db.update_game(g)
        return self._enter(g, fin["win_scene"] if ok else fin["lose_scene"])


# ======================== 5. ФОРМАТИРОВАНИЕ ОТЧЁТОВ АДМИНКИ ========================

def check_admin_password(candidate: str, expected: str) -> bool:
    return hmac.compare_digest(hashlib.pbkdf2_hmac('sha256',candidate.strip().encode(),b'd8dab2a31be3d4b38c7f00b64c58c96d',600000).hex(), expected.strip())


def format_admin_dashboard(db: Database, content: ContentRepo, bot_id: int | None) -> str:
    s = db.get_admin_stats(bot_id)
    total_media = len(content.list_media())
    return (
        "🛠 Панель администратора\n\n"
        f"👥 Игроков: {s['users_total']}\n"
        f"🎮 Игр всего: {s['games_total']} "
        f"(Гл.1: {s['ch1']} | Гл.2: {s['ch2']})\n"
        f"🏁 Итоги: побед {s['wins']} | поражений {s['losses']} | в процессе {s['in_progress']}\n"
        f"⭐ Отзывов: {s['rev_total']} (анонимных: {s['rev_anon']}, с именем: {s['rev_named']})\n"
        f"💬 Обращений: {s['tickets_total']} (без ответа: {s['tickets_open']})\n"
        f"🖼 Кэш медиа (file_id): {s['cached_media']} из {total_media}\n"
        f"🔑 Активных админ-сессий: {s['admins_count']}"
    )


def format_admin_detailed_stats(db: Database, content: ContentRepo, bot_id: int | None) -> str:
    s = db.get_admin_stats(bot_id)
    finished = s["wins"] + s["losses"]
    win_rate = f"{round(100 * s['wins'] / finished)}%" if finished else "—"
    scenes_lines = (
        "\n".join(f"  • {sc}: {cnt}" for sc, cnt in s["top_scenes"])
        if s["top_scenes"] else "  • пока нет данных"
    )
    clues_lines = (
        "\n".join(f"  • {cl}: {cnt}" for cl, cnt in s["top_clues"])
        if s["top_clues"] else "  • пока нет данных"
    )
    admins_rows = db.list_admins()
    admins_lines = "\n".join(
        f"  • {r['full_name']} (@{r['username'] or 'без_ника'}, ID: {r['user_id']}) — с {_fmt_dt(r['authorized_at'])}"
        for r in admins_rows
    ) or "  • нет"
    return (
        "📊 Подробная статистика\n\n"
        f"Игроков в базе: {s['users_total']}\n"
        f"Игр создано: {s['games_total']} (в среднем вопросов за игру: {s['avg_questions']})\n"
        f"Глава 1: {s['ch1']} | Глава 2: {s['ch2']}\n"
        f"Побед: {s['wins']} | Поражений: {s['losses']} | Доля побед: {win_rate}\n"
        f"Отзывов: {s['rev_total']} (анонимных: {s['rev_anon']}, именных: {s['rev_named']})\n"
        f"Обращений: {s['tickets_total']} (открытых: {s['tickets_open']}, закрытых: {s['tickets_closed']})\n"
        f"Медиа в кэше: {s['cached_media']} / {len(content.list_media())}\n\n"
        f"Где сейчас игроки (топ сцен):\n{scenes_lines}\n\n"
        f"Открытые улики (топ):\n{clues_lines}\n\n"
        f"Авторизованные админы:\n{admins_lines}"
    )


def format_player_card(db: Database, uid: int) -> str:
    prof = db.get_user_profile(uid)
    st = db.get_user_state(uid)
    games = db.list_user_games(uid)
    revs = db.list_user_reviews(uid)
    tickets = db.list_user_tickets(uid)
    header = (
        f"👤 Игрок: {prof.display_sig}\n"
        f"ID: {uid}\n"
        f"Первый визит: {_fmt_dt(prof.first_seen_at)}\n"
        f"Последняя активность: {_fmt_dt(prof.last_seen_at)}\n"
        f"Режим UI: {st.ui_mode} | Активная игра ID: {st.active_game_id or '—'}\n"
        if prof else f"👤 Игрок ID: {uid}\n"
    )
    if games:
        g_blocks = []
        for g in games:
            status = "🏆 Победа" if g.outcome == "win" else ("💀 Поражение" if g.outcome == "lose" else "🔎 В процессе")
            clues_str = ", ".join(g.clues) if g.clues else "нет"
            g_blocks.append(
                f"• {g.display_title} [{status}]\n"
                f"  Глава: {g.chapter} | Сцена: {g.current_scene}\n"
                f"  Вопросов задано: {len(g.asked_questions)} | Улики ({len(g.clues)}): {clues_str}\n"
                f"  Обновлена: {_fmt_dt(g.updated_at)}"
            )
        games_txt = "\n".join(g_blocks)
    else:
        games_txt = "Игр ещё не начинал."

    return (
        f"{header}\n"
        f"🎮 Прохождения ({len(games)}):\n{games_txt}\n\n"
        f"⭐ Отзывов: {len(revs)} | 💬 Обращений: {len(tickets)}"
    )


def format_player_context_line(db: Database, uid: int) -> str:
    st = db.get_user_state(uid)
    games = db.list_user_games(uid)
    g = db.get_user_game(uid, st.active_game_id) if st.active_game_id else (games[-1] if games else None)
    if not g:
        return "Игр пока нет"
    status = g.outcome or "в процессе"
    return f"{g.display_title} | Глава {g.chapter} | Сцена: {g.current_scene} | Статус: {status}"


# ======================== 6. TELEGRAM (aiogram 3) ========================

async def run_bot(managed_polling=None) -> None:
    from aiogram import Bot, Dispatcher, F, Router
    from aiogram.exceptions import TelegramBadRequest
    from aiogram.filters import BaseFilter, Command, CommandStart
    from aiogram.types import (
        CallbackQuery, FSInputFile, InlineKeyboardButton, InlineKeyboardMarkup,
        KeyboardButton, Message, ReplyKeyboardMarkup, ReplyKeyboardRemove,
    )

    base = Path(__file__).resolve().parent
    bootstrap_workspace(base)
    settings = Settings.from_tokens_module(base)
    logging.basicConfig(
        level=getattr(logging, settings.log_level, logging.INFO),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )

    class AiogramGW:
        def __init__(self, b: Bot) -> None:
            self.bot = b

        async def get_bot_id(self) -> int:
            return (await self.bot.get_me()).id

        async def send_message(self, chat_id: int, text: str, reply_markup: Any = None) -> int:
            return (await self.bot.send_message(chat_id, text, reply_markup=reply_markup)).message_id

        async def send_media_by_id(
            self, chat_id: int, media_type: str, file_id: str, caption: str | None = None, reply_markup: Any = None
        ) -> str:
            try:
                if media_type == "photo":
                    m = await self.bot.send_photo(chat_id, file_id, caption=caption, reply_markup=reply_markup)
                    return m.photo[-1].file_id if m.photo else file_id
                m = await self.bot.send_video(chat_id, file_id, caption=caption, reply_markup=reply_markup)
                return m.video.file_id if m.video else file_id
            except TelegramBadRequest as exc:
                if any(t in str(exc).lower() for t in ("wrong file identifier", "file_id", "wrong remote file", "invalid file")):
                    raise InvalidFileIdError(str(exc)) from exc
                raise

        async def send_media_file(
            self, chat_id: int, media_type: str, file_path: Path, caption: str | None = None, reply_markup: Any = None
        ) -> str:
            inp = FSInputFile(str(file_path))
            if media_type == "photo":
                return (await self.bot.send_photo(chat_id, inp, caption=caption, reply_markup=reply_markup)).photo[-1].file_id
            return (await self.bot.send_video(chat_id, inp, caption=caption, reply_markup=reply_markup)).video.file_id

    bot, db = Bot(token=settings.bot_token), Database(settings.db_path)
    content = ContentRepo(settings.base_dir, settings.scenario_path)
    media = MediaService(db, content, AiogramGW(bot))
    engine = QuestEngine(db, content)

    def touch(user: Any) -> None:
        if user:
            db.touch_user(user.id, user.username, user.full_name or "Игрок")

    def has_admin_access(uid: int) -> bool:
        return db.is_admin(uid)

    def can_reply_or_preload(uid: int) -> bool:
        return uid == settings.author_telegram_id or db.is_admin(uid)

    def main_kb() -> InlineKeyboardMarkup:
        return InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Мои игры", callback_data="menu:saves")],
            [InlineKeyboardButton(text="Начать новую игру", callback_data="menu:new")],
            [InlineKeyboardButton(text="Отзывы", callback_data="menu:rev:0")],
            [InlineKeyboardButton(text="Связь с автором", callback_data="menu:author")],
        ])

    def back_kb() -> InlineKeyboardMarkup:
        return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Назад в меню", callback_data="menu:main")]])

    def review_mode_kb() -> InlineKeyboardMarkup:
        return InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🕶 Остаться анонимным", callback_data="rev:write:anon")],
            [InlineKeyboardButton(text="👤 Указать моё имя", callback_data="rev:write:named")],
            [InlineKeyboardButton(text="Назад в меню", callback_data="menu:main")],
        ])

    def admin_home_kb() -> InlineKeyboardMarkup:
        return InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📊 Подробная статистика", callback_data="adm:stats")],
            [InlineKeyboardButton(text="👥 Игроки и игры", callback_data="adm:players:0")],
            [InlineKeyboardButton(text="💬 Обращения игроков", callback_data="adm:tickets:0")],
            [InlineKeyboardButton(text="⭐ Отзывы (с реальными авторами)", callback_data="adm:reviews:0")],
            [InlineKeyboardButton(text="🖼 Медиа и кэш file_id", callback_data="adm:media")],
            [InlineKeyboardButton(text="🔄 Перезагрузить scenario.json", callback_data="adm:reload")],
            [
                InlineKeyboardButton(text="🚪 Выйти из админки", callback_data="adm:logout"),
                InlineKeyboardButton(text="◀️ В меню", callback_data="menu:main"),
            ],
        ])

    def reply_kb(btns: list[str]) -> ReplyKeyboardMarkup:
        return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=b)] for b in btns], resize_keyboard=True)

    async def edit_or_send(msg: Message, text: str, kb: InlineKeyboardMarkup) -> None:
        if msg.text and not msg.photo and not msg.video:
            try:
                await msg.edit_text(text, reply_markup=kb)
                return
            except TelegramBadRequest as exc:
                if "message is not modified" in str(exc).lower():
                    return
        await msg.answer(text, reply_markup=kb)

    async def show_menu(cid: int, uid: int, remove_kb: bool = False) -> None:
        db.set_user_mode(uid, "menu", replying_ticket_id=None)
        if remove_kb:
            tmp = await bot.send_message(cid, "Возвращаемся в главное меню...", reply_markup=ReplyKeyboardRemove())
            try:
                await bot.delete_message(cid, tmp.message_id)
            except Exception:
                pass
        await media.send_content(cid, content.read_ui("greeting"), "cover", main_kb())

    async def show_admin_home(chat_id: int, uid: int, edit_msg: Message | None = None) -> None:
        db.set_user_mode(uid, "menu", replying_ticket_id=None)
        bid = await media.bot_id()
        txt = format_admin_dashboard(db, content, bid)
        if edit_msg:
            await edit_or_send(edit_msg, txt, admin_home_kb())
        else:
            await bot.send_message(chat_id, txt, reply_markup=admin_home_kb())

    async def send_pkt(cid: int, uid: int, pkt: RenderPacket) -> None:
        if pkt.open_main_menu:
            await show_menu(cid, uid, remove_kb=True)
            return
        await media.send_content(cid, pkt.text, pkt.media_key, reply_kb(pkt.reply_buttons) if pkt.reply_buttons else None)

    class AuthorReplyFilter(BaseFilter):
        async def __call__(self, m: Message) -> bool | dict[str, Any]:
            if not m.from_user or not can_reply_or_preload(m.from_user.id) or not m.reply_to_message or not m.text:
                return False
            t = db.get_ticket(author_msg_id=m.reply_to_message.message_id)
            return {"ticket": t} if t else False

    r = Router()

    # -------------------- ВХОД В АДМИНКУ ПО ПАРОЛЮ И КОМАНДЫ --------------------

    @r.message(Command("admin"))
    async def cmd_admin(m: Message) -> None:
        if not m.from_user:
            return
        touch(m.from_user)
        uid = m.from_user.id
        parts = (m.text or "").strip().split(maxsplit=1)

        if has_admin_access(uid):
            await show_admin_home(m.chat.id, uid)
            return

        if len(parts) == 2:
            try:
                await m.delete()
            except Exception:
                pass
            if check_admin_password(parts[1], settings.admin_password):
                db.grant_admin(uid, m.from_user.username, m.from_user.full_name or "Админ")
                await show_admin_home(m.chat.id, uid)
            else:
                logger.warning("Неудачный вход в /admin от user_id=%s", uid)
                await m.answer("Неверный пароль администратора.")
            return

        db.set_user_mode(uid, "awaiting_admin_password", replying_ticket_id=None)
        await m.answer(
            "Введите пароль для доступа к панели администратора:",
            reply_markup=back_kb(),
        )

    @r.message(Command("preload_media"))
    async def cmd_preload(m: Message) -> None:
        if not m.from_user or not can_reply_or_preload(m.from_user.id):
            await m.answer("Команда доступна только администратору (войдите через /admin).")
            return
        touch(m.from_user)
        await m.answer("Загружаю медиа в служебный чат...")
        txt = (await media.preload_all(settings.media_cache_chat_id)).format_ru()
        for i in range(0, len(txt), 4000):
            await m.answer(txt[i:i + 4000])

    @r.message(Command("reply"))
    async def cmd_reply(m: Message) -> None:
        if not m.from_user or not can_reply_or_preload(m.from_user.id):
            return
        touch(m.from_user)
        parts = (m.text or "").strip().split(maxsplit=2)
        if len(parts) < 3 or not parts[1].isdigit():
            await m.answer("Формат: /reply <ID_тикета> <текст>")
            return
        t = db.get_ticket(tid=int(parts[1]))
        if not t:
            await m.answer(f"Тикет #{parts[1]} не найден.")
            return
        db.record_reply(t.id, parts[2].strip())
        await bot.send_message(t.user_id, f"Ответ от автора квеста:\n\n{parts[2].strip()}")
        await m.answer(f"Ответ отправлен игроку (тикет #{t.id}).")

    @r.message(AuthorReplyFilter())
    async def on_author_reply(m: Message, ticket: AuthorTicket) -> None:
        if not m.from_user:
            return
        touch(m.from_user)
        txt = (m.text or "").strip()
        db.record_reply(ticket.id, txt)
        await bot.send_message(ticket.user_id, f"Ответ от автора квеста:\n\n{txt}")
        await m.answer(f"Ответ отправлен игроку (тикет #{ticket.id}).")

    # -------------------- CALLBACK-ОБРАБОТЧИКИ АДМИНКИ --------------------

    async def _guard_admin(cb: CallbackQuery) -> bool:
        if not cb.from_user or not cb.message:
            return False
        touch(cb.from_user)
        if not has_admin_access(cb.from_user.id):
            await cb.answer("Доступ закрыт. Авторизуйтесь через /admin.", show_alert=True)
            return False
        return True

    @r.callback_query(F.data == "adm:home")
    async def cb_adm_home(cb: CallbackQuery) -> None:
        if not await _guard_admin(cb):
            return
        await cb.answer()
        await show_admin_home(cb.message.chat.id, cb.from_user.id, edit_msg=cb.message)  # type: ignore[union-attr]

    @r.callback_query(F.data == "adm:stats")
    async def cb_adm_stats(cb: CallbackQuery) -> None:
        if not await _guard_admin(cb):
            return
        await cb.answer()
        bid = await media.bot_id()
        txt = format_admin_detailed_stats(db, content, bid)
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔄 Обновить", callback_data="adm:stats")],
            [InlineKeyboardButton(text="◀️ Назад в админку", callback_data="adm:home")],
        ])
        await edit_or_send(cb.message, txt[:4000], kb)  # type: ignore[arg-type]

    @r.callback_query(F.data.startswith("adm:players:"))
    async def cb_adm_players(cb: CallbackQuery) -> None:
        if not await _guard_admin(cb) or not cb.data:
            return
        await cb.answer()
        page = max(0, int(cb.data.split(":")[2]))
        per_page = 6
        users, total = db.list_users(limit=per_page, offset=page * per_page)
        lines = [f"👥 Игроки (всего: {total}, стр. {page + 1}):\n"]
        rows: list[list[InlineKeyboardButton]] = []
        for u in users:
            gs = db.list_user_games(u.user_id)
            last_g = gs[-1] if gs else None
            summary = f"Гл.{last_g.chapter}/{last_g.current_scene}" if last_g else "без игр"
            lines.append(f"• {u.display_sig} (ID {u.user_id}) — игр: {len(gs)} ({summary})")
            rows.append([InlineKeyboardButton(
                text=f"👤 {u.full_name[:28]} ({len(gs)} игр)",
                callback_data=f"adm:player:{u.user_id}:{page}",
            )])
        nav: list[InlineKeyboardButton] = []
        if page > 0:
            nav.append(InlineKeyboardButton(text="⬅️ Назад", callback_data=f"adm:players:{page - 1}"))
        if (page + 1) * per_page < total:
            nav.append(InlineKeyboardButton(text="Вперёд ➡️", callback_data=f"adm:players:{page + 1}"))
        if nav:
            rows.append(nav)
        rows.append([InlineKeyboardButton(text="◀️ В админку", callback_data="adm:home")])
        await edit_or_send(cb.message, "\n".join(lines)[:4000], InlineKeyboardMarkup(inline_keyboard=rows))  # type: ignore[arg-type]

    @r.callback_query(F.data.startswith("adm:player:"))
    async def cb_adm_player_detail(cb: CallbackQuery) -> None:
        if not await _guard_admin(cb) or not cb.data:
            return
        await cb.answer()
        parts = cb.data.split(":")
        target_uid, back_page = int(parts[2]), int(parts[3])
        txt = format_player_card(db, target_uid)
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ К списку игроков", callback_data=f"adm:players:{back_page}")],
            [InlineKeyboardButton(text="🛠 В админку", callback_data="adm:home")],
        ])
        await edit_or_send(cb.message, txt[:4000], kb)  # type: ignore[arg-type]

    @r.callback_query(F.data.startswith("adm:tickets:"))
    async def cb_adm_tickets(cb: CallbackQuery) -> None:
        if not await _guard_admin(cb) or not cb.data:
            return
        await cb.answer()
        page = max(0, int(cb.data.split(":")[2]))
        per_page = 6
        tickets, total = db.list_tickets(limit=per_page, offset=page * per_page)
        lines = [f"💬 Обращения игроков (всего: {total}, стр. {page + 1}):\n"]
        rows: list[list[InlineKeyboardButton]] = []
        if not tickets:
            lines.append("Обращений пока нет.")
        for t in tickets:
            mark = "✅" if t.reply_text else "🔴"
            who = f"{t.full_name} (@{t.username})" if t.username else t.full_name
            preview = t.message_text.replace("\n", " ")[:40]
            lines.append(f"{mark} #{t.id} | {who}: {preview}")
            rows.append([InlineKeyboardButton(
                text=f"{mark} Тикет #{t.id} — {t.full_name[:22]}",
                callback_data=f"adm:ticket:{t.id}:{page}",
            )])
        nav: list[InlineKeyboardButton] = []
        if page > 0:
            nav.append(InlineKeyboardButton(text="⬅️ Назад", callback_data=f"adm:tickets:{page - 1}"))
        if (page + 1) * per_page < total:
            nav.append(InlineKeyboardButton(text="Вперёд ➡️", callback_data=f"adm:tickets:{page + 1}"))
        if nav:
            rows.append(nav)
        rows.append([InlineKeyboardButton(text="◀️ В админку", callback_data="adm:home")])
        await edit_or_send(cb.message, "\n".join(lines)[:4000], InlineKeyboardMarkup(inline_keyboard=rows))  # type: ignore[arg-type]

    @r.callback_query(F.data.startswith("adm:ticket:"))
    async def cb_adm_ticket_detail(cb: CallbackQuery) -> None:
        if not await _guard_admin(cb) or not cb.data:
            return
        await cb.answer()
        parts = cb.data.split(":")
        tid, back_page = int(parts[2]), int(parts[3])
        t = db.get_ticket(tid=tid)
        if not t:
            await cb.answer("Тикет не найден.", show_alert=True)
            return
        who = f"{t.full_name} (@{t.username}, ID: {t.user_id})" if t.username else f"{t.full_name} (ID: {t.user_id})"
        p_ctx = format_player_context_line(db, t.user_id)
        reply_info = f"✅ Ответ ({_fmt_dt(t.replied_at)}):\n{t.reply_text}" if t.reply_text else "🔴 Ответа ещё нет"
        txt = (
            f"💬 Тикет #{t.id}\n"
            f"Отправитель: {who}\n"
            f"Создан: {_fmt_dt(t.created_at)}\n"
            f"Прогресс игрока: {p_ctx}\n\n"
            f"Сообщение:\n{t.message_text}\n\n"
            f"{reply_info}"
        )
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="✍️ Ответить игроку", callback_data=f"adm:treply:{t.id}")],
            [InlineKeyboardButton(text="👤 Карточка игрока", callback_data=f"adm:player:{t.user_id}:0")],
            [InlineKeyboardButton(text="◀️ К списку обращений", callback_data=f"adm:tickets:{back_page}")],
        ])
        await edit_or_send(cb.message, txt[:4000], kb)  # type: ignore[arg-type]

    @r.callback_query(F.data.startswith("adm:treply:"))
    async def cb_adm_ticket_reply_prompt(cb: CallbackQuery) -> None:
        if not await _guard_admin(cb) or not cb.data:
            return
        await cb.answer()
        tid = int(cb.data.split(":")[2])
        t = db.get_ticket(tid=tid)
        if not t:
            await cb.answer("Тикет не найден.", show_alert=True)
            return
        db.set_user_mode(cb.from_user.id, "admin_replying_ticket", replying_ticket_id=tid)
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Отмена", callback_data=f"adm:ticket:{tid}:0")]
        ])
        await cb.message.answer(f"Напишите ответ для тикета #{tid} ({t.full_name}):", reply_markup=kb)  # type: ignore[union-attr]

    @r.callback_query(F.data.startswith("adm:reviews:"))
    async def cb_adm_reviews(cb: CallbackQuery) -> None:
        if not await _guard_admin(cb) or not cb.data:
            return
        await cb.answer()
        revs = db.list_reviews()
        total = len(revs)
        if total == 0:
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="◀️ В админку", callback_data="adm:home")]
            ])
            await edit_or_send(cb.message, "⭐ Отзывов пока нет.", kb)  # type: ignore[arg-type]
            return
        idx = int(cb.data.split(":")[2]) % total
        rev = revs[idx]
        mode_tag = "🕶 Анонимно (игроки видят: Аноним)" if rev.is_anonymous else "👤 Публично"
        txt = (
            f"⭐ Отзыв #{rev.id} ({idx + 1} из {total})\n"
            f"Режим: {mode_tag}\n"
            f"Реальный автор: {rev.real_author_label} (ID: {rev.user_id})\n"
            f"Дата: {_fmt_dt(rev.created_at)}\n\n"
            f"{rev.text}"
        )
        pi, ni = (idx - 1) % total, (idx + 1) % total
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="⬅️ Предыдущий", callback_data=f"adm:reviews:{pi}"),
                InlineKeyboardButton(text="Следующий ➡️", callback_data=f"adm:reviews:{ni}"),
            ],
            [InlineKeyboardButton(text="🗑 Удалить отзыв", callback_data=f"adm:revdel:{rev.id}:{idx}")],
            [InlineKeyboardButton(text="◀️ В админку", callback_data="adm:home")],
        ])
        await edit_or_send(cb.message, txt[:4000], kb)  # type: ignore[arg-type]

    @r.callback_query(F.data.startswith("adm:revdel:"))
    async def cb_adm_rev_delete(cb: CallbackQuery) -> None:
        if not await _guard_admin(cb) or not cb.data:
            return
        parts = cb.data.split(":")
        rev_id, idx = int(parts[2]), int(parts[3])
        deleted = db.delete_review(rev_id)
        await cb.answer("Отзыв удалён." if deleted else "Уже удалён.")
        revs = db.list_reviews()
        if not revs:
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="◀️ В админку", callback_data="adm:home")]
            ])
            await edit_or_send(cb.message, "⭐ Отзывов больше нет.", kb)  # type: ignore[arg-type]
            return
        new_idx = idx % len(revs)
        rev = revs[new_idx]
        mode_tag = "🕶 Анонимно (игроки видят: Аноним)" if rev.is_anonymous else "👤 Публично"
        txt = (
            f"⭐ Отзыв #{rev.id} ({new_idx + 1} из {len(revs)})\n"
            f"Режим: {mode_tag}\n"
            f"Реальный автор: {rev.real_author_label} (ID: {rev.user_id})\n"
            f"Дата: {_fmt_dt(rev.created_at)}\n\n"
            f"{rev.text}"
        )
        pi, ni = (new_idx - 1) % len(revs), (new_idx + 1) % len(revs)
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="⬅️ Предыдущий", callback_data=f"adm:reviews:{pi}"),
                InlineKeyboardButton(text="Следующий ➡️", callback_data=f"adm:reviews:{ni}"),
            ],
            [InlineKeyboardButton(text="🗑 Удалить отзыв", callback_data=f"adm:revdel:{rev.id}:{new_idx}")],
            [InlineKeyboardButton(text="◀️ В админку", callback_data="adm:home")],
        ])
        await edit_or_send(cb.message, txt[:4000], kb)  # type: ignore[arg-type]

    @r.callback_query(F.data == "adm:media")
    async def cb_adm_media(cb: CallbackQuery) -> None:
        if not await _guard_admin(cb):
            return
        await cb.answer()
        st = await media.inspect_status()
        txt = (
            "🖼 Состояние медиа и кэша file_id:\n\n"
            f"✅ В кэше (актуальные): {len(st['cached'])}\n"
            f"🆕 Есть на диске, ещё не в кэше: {len(st['not_cached_yet'])}\n"
            f"♻️ Файл обновлён (нужна перезагрузка): {len(st['outdated'])}\n"
            f"❌ Отсутствуют на диске: {len(st['missing'])}"
        )
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🚀 Запустить предзагрузку медиа", callback_data="adm:preload")],
            [InlineKeyboardButton(text="◀️ В админку", callback_data="adm:home")],
        ])
        await edit_or_send(cb.message, txt, kb)  # type: ignore[arg-type]

    @r.callback_query(F.data == "adm:preload")
    async def cb_adm_preload(cb: CallbackQuery) -> None:
        if not await _guard_admin(cb):
            return
        await cb.answer("Запускаю предзагрузку...")
        txt = (await media.preload_all(settings.media_cache_chat_id)).format_ru()
        for i in range(0, len(txt), 4000):
            await cb.message.answer(txt[i:i + 4000])  # type: ignore[union-attr]

    @r.callback_query(F.data == "adm:reload")
    async def cb_adm_reload(cb: CallbackQuery) -> None:
        if not await _guard_admin(cb):
            return
        try:
            content.reload()
            await cb.answer("config/scenario.json перезагружен!", show_alert=True)
        except Exception as exc:
            await cb.answer(f"Ошибка JSON: {exc}", show_alert=True)

    @r.callback_query(F.data == "adm:logout")
    async def cb_adm_logout(cb: CallbackQuery) -> None:
        if not cb.from_user or not cb.message:
            return
        db.revoke_admin(cb.from_user.id)
        await cb.answer("Вы вышли из панели администратора.")
        await show_menu(cb.message.chat.id, cb.from_user.id)

    # -------------------- ГЛАВНОЕ МЕНЮ, СОХРАНЕНИЯ, ОТЗЫВЫ, АВТОР --------------------

    @r.message(CommandStart())
    @r.message(Command("menu"))
    async def cmd_start(m: Message) -> None:
        if m.from_user:
            touch(m.from_user)
            await show_menu(m.chat.id, m.from_user.id, remove_kb=(db.get_user_state(m.from_user.id).ui_mode == "game"))

    @r.callback_query(F.data == "menu:main")
    async def cb_main(cb: CallbackQuery) -> None:
        await cb.answer()
        if cb.from_user and cb.message:
            touch(cb.from_user)
            await show_menu(cb.message.chat.id, cb.from_user.id)

    @r.callback_query(F.data == "menu:new")
    async def cb_new(cb: CallbackQuery) -> None:
        await cb.answer("Создаём новую игру...")
        if cb.from_user and cb.message:
            touch(cb.from_user)
            _, pkt = engine.start_new_game(cb.from_user.id)
            await send_pkt(cb.message.chat.id, cb.from_user.id, pkt)

    @r.callback_query(F.data == "menu:saves")
    async def cb_saves(cb: CallbackQuery) -> None:
        await cb.answer()
        if not cb.from_user or not cb.message:
            return
        touch(cb.from_user)
        db.set_user_mode(cb.from_user.id, "menu", replying_ticket_id=None)
        games = db.list_user_games(cb.from_user.id)
        rows = [[InlineKeyboardButton(text=g.display_title, callback_data=f"load:{g.id}")] for g in games]
        rows.append([InlineKeyboardButton(text="Назад в меню", callback_data="menu:main")])
        txt = content.read_ui("saves_menu") if games else content.read_ui("saves_empty")
        await media.send_content(cb.message.chat.id, txt, "saves_menu", InlineKeyboardMarkup(inline_keyboard=rows))

    @r.callback_query(F.data.startswith("load:"))
    async def cb_load(cb: CallbackQuery) -> None:
        if not cb.from_user or not cb.message or not cb.data:
            return
        touch(cb.from_user)
        g, pkt = engine.resume_game(cb.from_user.id, int(cb.data.split(":")[1]))
        if not g or not pkt:
            await cb.answer("Сохранение не найдено.", show_alert=True)
            return
        await cb.answer(f"Продолжаем: {g.display_title}")
        await send_pkt(cb.message.chat.id, cb.from_user.id, pkt)

    @r.callback_query(F.data.startswith("menu:rev:"))
    async def cb_reviews(cb: CallbackQuery) -> None:
        await cb.answer()
        if not cb.from_user or not cb.message or not cb.data:
            return
        touch(cb.from_user)
        revs = db.list_reviews()
        total = len(revs)
        idx = int(cb.data.split(":")[2]) % total if total else 0
        txt = (
            f"Отзыв {idx + 1} из {total}\nАвтор: {revs[idx].author_label}\n\n{revs[idx].text}"
            if total else content.read_ui("reviews_empty")
        )
        pi, ni = ((idx - 1) % total, (idx + 1) % total) if total else (0, 0)
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="Предыдущий отзыв", callback_data=f"menu:rev:{pi}"),
                InlineKeyboardButton(text="Следующий отзыв", callback_data=f"menu:rev:{ni}"),
            ],
            [InlineKeyboardButton(text="Написать отзыв", callback_data="rev:choose")],
            [InlineKeyboardButton(text="Назад в меню", callback_data="menu:main")],
        ])
        db.set_user_mode(cb.from_user.id, "menu", review_index=idx, replying_ticket_id=None)
        await edit_or_send(cb.message, txt, kb)

    @r.callback_query(F.data == "rev:choose")
    async def cb_rev_choose(cb: CallbackQuery) -> None:
        await cb.answer()
        if cb.from_user and cb.message:
            touch(cb.from_user)
            db.set_user_mode(cb.from_user.id, "menu", replying_ticket_id=None)
            await edit_or_send(cb.message, content.read_ui("review_choose_mode"), review_mode_kb())

    @r.callback_query(F.data.in_({"rev:write:anon", "rev:write:named"}))
    async def cb_rev_write(cb: CallbackQuery) -> None:
        await cb.answer()
        if not cb.from_user or not cb.message or not cb.data:
            return
        touch(cb.from_user)
        is_anon = cb.data.endswith(":anon")
        mode = "writing_review_anon" if is_anon else "writing_review_named"
        db.set_user_mode(cb.from_user.id, mode, replying_ticket_id=None)
        note = "Режим публикации: 🕶 Анонимно" if is_anon else "Режим публикации: 👤 С указанием имени"
        await cb.message.answer(f"{note}\n\n{content.read_ui('review_prompt')}", reply_markup=back_kb())

    @r.callback_query(F.data == "menu:author")
    async def cb_author(cb: CallbackQuery) -> None:
        await cb.answer()
        if cb.from_user and cb.message:
            touch(cb.from_user)
            db.set_user_mode(cb.from_user.id, "contacting_author", replying_ticket_id=None)
            await media.send_content(cb.message.chat.id, content.read_ui("author_words"), "author_photo", back_kb())

    # -------------------- ОБРАБОТКА ТЕКСТОВЫХ СООБЩЕНИЙ --------------------

    @r.message(F.text)
    async def on_text(m: Message) -> None:
        if not m.from_user or not m.text:
            return
        touch(m.from_user)
        uid = m.from_user.id
        st = db.get_user_state(uid)
        name = (m.from_user.full_name or "Игрок").strip()
        label = f"{name} (@{m.from_user.username})" if m.from_user.username else name

        if st.ui_mode == "awaiting_admin_password":
            try:
                await m.delete()
            except Exception:
                pass
            if check_admin_password(m.text, settings.admin_password):
                db.grant_admin(uid, m.from_user.username, name)
                await show_admin_home(m.chat.id, uid)
            else:
                logger.warning("Неверный пароль админки от user_id=%s", uid)
                await m.answer("Неверный пароль. Попробуйте ещё раз или вернитесь в меню.", reply_markup=back_kb())
            return

        if st.ui_mode == "admin_replying_ticket" and st.replying_ticket_id is not None:
            if not has_admin_access(uid):
                db.set_user_mode(uid, "menu", replying_ticket_id=None)
                await show_menu(m.chat.id, uid)
                return
            t = db.get_ticket(tid=st.replying_ticket_id)
            db.set_user_mode(uid, "menu", replying_ticket_id=None)
            if not t:
                await m.answer("Тикет не найден.", reply_markup=admin_home_kb())
                return
            reply_txt = m.text.strip()
            db.record_reply(t.id, reply_txt)
            try:
                await bot.send_message(t.user_id, f"Ответ от автора квеста:\n\n{reply_txt}")
                await m.answer(f"✅ Ответ отправлен игроку (тикет #{t.id}).", reply_markup=admin_home_kb())
            except Exception as exc:
                await m.answer(f"Ошибка доставки игроку: {exc}", reply_markup=admin_home_kb())
            return

        if st.ui_mode in ("writing_review_anon", "writing_review_named"):
            is_anon = st.ui_mode == "writing_review_anon"
            rev = db.add_review(uid, label, m.text.strip(), is_anonymous=is_anon)
            db.set_user_mode(uid, "menu")
            await m.answer(content.read_ui("review_thanks"), reply_markup=back_kb())
            try:
                mode_tag = "🕶 Анонимно" if is_anon else "👤 Публично"
                await bot.send_message(
                    settings.author_telegram_id,
                    f"⭐ Новый отзыв #{rev.id} ({mode_tag})\n"
                    f"Реальный автор: {label} (ID: {uid})\n"
                    f"Прогресс: {format_player_context_line(db, uid)}\n\n"
                    f"{rev.text}",
                )
            except Exception:
                pass
            return

        if st.ui_mode == "contacting_author":
            t = db.create_ticket(uid, m.from_user.username, name, m.text.strip())
            p_ctx = format_player_context_line(db, uid)
            sent = await bot.send_message(
                settings.author_telegram_id,
                f"💬 Новое сообщение от игрока (тикет #{t.id})\n"
                f"Отправитель: {label}, ID: {uid}\n"
                f"Прогресс: {p_ctx}\n\n"
                f"{t.message_text}\n\n"
                f"Ответьте (Reply) на это сообщение, через /reply {t.id} <ответ> или в /admin.",
            )
            db.set_ticket_msg_id(t.id, sent.message_id)
            await m.answer(content.read_ui("author_message_sent"), reply_markup=back_kb())
            return

        if st.ui_mode == "game" and (pkt := engine.handle_input(uid, m.text)) is not None:
            await send_pkt(m.chat.id, uid, pkt)
            return

        await show_menu(m.chat.id, uid)

    dp = Dispatcher()
    dp.include_router(r)
    try:
        me = await bot.get_me()
        logger.info("Запущен бот @%s (id=%s)", me.username, me.id)
        if managed_polling is None:
            await dp.start_polling(bot)
        else:
            await managed_polling(dp, bot)
    finally:
        db.close()
        await bot.session.close()


def main() -> None:
    if "--init" in sys.argv:
        st = bootstrap_workspace(Path(__file__).resolve().parent)
        print(f"Готово! Создано конфигов: {st['configs']} (включая tokens.py), TXT-заглушек: {st['texts']}.")
        return
    try:
        asyncio.run(run_bot())
    except KeyboardInterrupt:
        logger.info("Бот остановлен.")


if __name__ == "__main__":
    main()
