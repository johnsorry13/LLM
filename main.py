import pandas as pd
import json
import pymupdf  # Если будет ошибка, замените на: import fitz as pymupdf
import easyocr
import re
from pathlib import Path
from json_repair import repair_json
import ollama
from datetime import datetime

# =========================== КОНФИГУРАЦИЯ ===========================
MODEL = 'gemma3:1b'  # Русская модель ⚡
reader = easyocr.Reader(['ru', 'en'])


# =========================== НАДЕЖНЫЙ JSON ПАРСЕР ===========================
def robust_json_parse(text):
    """Парсит любой JSON от LLM, очищая от маркдауна"""
    # Убираем блоки кода ```json ... ```
    json_str = re.sub(r'```json\s*|\s*```', '', text)
    # Пытаемся вырезать только объект JSON, если вокруг есть текст
    match = re.search(r'\{.*\}', json_str, flags=re.DOTALL)
    if match:
        json_str = match.group(0)

    try:
        # Пытаемся исправить частые ошибки в JSON (кавычки, запятые)
        fixed = repair_json(json_str)
        return json.loads(fixed)
    except Exception as e:
        print(f"⚠️ Ошибка парсинга JSON: {e}")
        return {'raw_text': text, 'parse_error': True}


# =========================== ОБРАБОТКА ФАЙЛОВ ===========================
def load_and_extract_text(filepath):
    """Загружает Excel/PDF/JPEG → текст для LLM"""
    ext = Path(filepath).suffix.lower()

    if ext == '.xlsx':
        df = pd.read_excel(filepath)
        print(df)
        # ВАЖНО: Берем всю таблицу, а не только head(10)
        # Ограничиваем размер только если файл огромный (15000 символов)
        text = f"Таблица Excel ({len(df)} строк):\n{df.to_string()}"

    elif ext == '.pdf':
        doc = pymupdf.open(filepath)
        text = "".join(page.get_text() for page in doc)
        text = text[:15000]  # Лимит контекста
        doc.close()
    elif ext in ['.jpg', '.jpeg', '.png']:
        results = reader.readtext(filepath)
        text = " ".join([detection[1] for detection in results])
    else:
        with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
            text = f.read()[:15000]

    return text


# =========================== LLM ИЗВЛЕЧЕНИЕ ===========================
def llm_extract_structured(filepath_or_text):
    """LLM → структурированный JSON"""
    if isinstance(filepath_or_text, str) and Path(filepath_or_text).exists():
        text = load_and_extract_text(filepath_or_text)
    else:
        text = filepath_or_text

    # Улучшенный промпт: требуем список всех позиций
    prompt = f"""Ты — парсер таблиц навыков и требований. 
    Извлеки ВСЕ непустые строки из таблицы в формате строгого JSON.

    Правила:
    1. Пропускай строки, где все поля пустые или содержат только "ничего", "|", пробелы.
    2. Каждая строка таблицы = один объект в массиве "items".
    3. Сохраняй иерархию: Сфера → Навык → Требование.
    4. Если в поле "Портфолио" есть "*" или "+" — добавь поле "priority": true.
    5. Если в "Что сделать?" есть задача — добавь поле "action": "текст задачи".
    6. Числа в "Что сделать?" в скобках (например, "(10)") — это приоритет/вес, извлеки как "weight": 10.

    Структура ответа:
    {{
      "document_type": "skills_matrix",
      "items": [
        {{
          "domain": "Data Engineering",
          "skill": "SQL",
          "requirement": "Агрегации, оконные функции, CTE, JOIN",
          "portfolio_marker": "*",
          "priority": true,
          "action": "оконные функции(10), оптимизация запросов(10), EXPLAIN ANALYZE(10)",
          "weight": 10,
          "done": "ничего"
        }}
      ]
    }}

    Таблица для обработки:
    {text}
    """

    try:
        response = ollama.chat(
            model=MODEL,
            messages=[{'role': 'user', 'content': prompt}],
            format='json'
        )
        return robust_json_parse(response['message']['content'])
    except Exception as e:
        print(f"⚠️ Ошибка вызова LLM: {e}")
        return {'raw_text': text, 'parse_error': True}


# =========================== JSON → DataFrame + Excel ===========================
def save_json_to_df_excel(data, filename=None):
    """Динамически сохраняет JSON → Excel с разворотом вложенных списков"""
    if 'parse_error' in data:
        df = pd.DataFrame({'raw_text': [data.get('raw_text', '')]})
        print("⚠️ Парсинг не удался")
    else:
        # ГЛАВНОЕ ИСПРАВЛЕНИЕ:
        # Если есть список товаров (items), разворачиваем его в строки
        if 'items' in data and isinstance(data['items'], list):
            items = data.pop('items')  # Забираем список товаров
            # Создаем датафрейм из товаров
            df = pd.DataFrame(items)
            # Добавляем общую информацию (поставщик, дата) в каждую строку
            for key, value in data.items():
                df[key] = value
            print(f"✅ Извлечено {len(df)} строк (товаров/записей)")
        else:
            # Если структуры items нет, нормализуем как обычно (будет 1 строка)
            df = pd.json_normalize(data)
            print(f"✅ Извлечено {len(df)} записей")

    df['load_time'] = datetime.now()

    if filename is None:
        filename = f"parsed_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"

    # Сохраняем, убирая сложные индексы
    df.to_excel(filename, index=False)
    print(f"💾 Сохранено: {filename}")
    return df


# =========================== ОСНОВНОЙ ИНТЕРФЕЙС ===========================
def process_file(filepath):
    """Один файл → чистый DataFrame"""
    print(f"🔄 Обрабатываю: {filepath}")
    data = llm_extract_structured(filepath)
    df = save_json_to_df_excel(data)
    return df


def process_text(text):
    """Один текст → чистый DataFrame"""
    data = llm_extract_structured(text)
    df = save_json_to_df_excel(data)
    return df


# =========================== USAGE ===========================
if __name__ == "__main__":
    # Пример использования
    # Замените имя файла на ваше
    df_result = process_file("МАТРИЦА ТРЕБОВАНИЙ обновленный.xlsx")
    print(df_result.head())

    # Или текст напрямую
    # df_result = process_text("ООО Ромашка счёт 150000р 15.03")