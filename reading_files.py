import pandas as pd
import ollama
import pandas as pd
import json
import PyMuPDF
import easyocr
import re
from pathlib import Path
from json_repair import repair_json
import ollama
from datetime import datetime


df = pd.read_excel('МАТРИЦА ТРЕБОВАНИЙ обновленный.xlsx', sheet_name=0)
text = df.to_string()

prompt = f"Извлеки основную информацию и представь в виде Excel таблицы, количество, цену из: {text}. Верни JSON."

response = ollama.chat(
    model='llama3.2:1b',
    messages=[{'role': 'user', 'content': prompt}],
    options={'temperature': 0.1}
)
pd.to_excel(response)
print(response['message']['content'])