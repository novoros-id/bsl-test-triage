"""LLM-слой: объяснения причин, пограничные случаи, наброски юнит-тестов.

Endpoint OpenAI-compatible (z.ai: https://api.z.ai/api/paas/v4).
Ключ читается ТОЛЬКО из переменной окружения, имя переменной — в triage.yml.
"""
import json
import os
import sys
import requests

SYSTEM_PROMPT = (
    'Ты — старший инженер по автотестированию 1С. Отвечай кратко, по-русски, без воды. '
    'Формат ответа строго JSON: {"functions": {"ИмяФункции": "объяснение 1-2 предложения"}, '
    '"tests": {"ИмяФункции": "код юнит-теста YAxUnit"}} '
    'Для функций категорий skip_wrapper/low_priority поле tests не заполняй, '
    'в functions объясни, почему тест не нужен.\n'
    'ЮНИТ-ТЕСТ ПИШИ ТОЛЬКО ЭТИМ РЕАЛЬНЫМ API YAxUnit (другие вызовы запрещены):\n'
    'Процедура ИсполняемыеСценарии() Экспорт\n'
    '  ЮТТесты.ДобавитьТестовыйНабор("Группа").ДобавитьТест("ИмяТеста", "Описание")\n'
    '    .СПараметрами(арг1, арг2, ожидание);   // для параметризованных\n'
    'КонецПроцедуры\n'
    'Процедура ИмяТеста(Параметр1, Параметр2, Ожидание) Экспорт\n'
    '  Результат = ИмяМодуля.ИмяФункции(Параметр1, Параметр2);\n'
    '  ЮТест.ОжидаетЧто(Результат).Равно(Ожидание);\n'
    'КонецПроцедуры\n'
    'Исключения: ЮТест.ОжидаетЧто(ИмяМодуля).Метод("Имя", ЮТКоллекции.ЗначениеВМассиве(args)).ВыбрасываетИсключение("текст").'
)


def build_functions_block(funcs):
    blocks = []
    for i, f in enumerate(funcs):
        m = f['metrics']
        code = f['body'][:1200]
        blocks.append(
            f"[{i}] {f['module']}.{f['name']} (категория: {f['category']})\n"
            f"метрики: строк={m['lines']}, ветвлений={m['branches']}, вызовов={m['call_count']}, "
            f"БД={m['db_hits'] or 'нет'}, внешнее={m['external_hits'] or 'нет'}\n"
            f"причины правил: {'; '.join(f['reasons'])}\n"
            f"код:\n{code}"
        )
    return '\n\n'.join(blocks)


def explain(funcs, cfg) -> dict | None:
    llm = cfg['llm']
    key = os.environ.get(llm['api_key_env'], '')
    if not key:
        if llm.get('required', True):
            raise RuntimeError(
                f"Нет ключа LLM: задай переменную окружения {llm['api_key_env']} "
                f"(или поставь llm.required: false в triage.yml для режима без LLM)")
        return None
    if not funcs:
        return None

    batch_size = llm.get('batch_size', 6)
    merged = {'functions': {}, 'tests': {}}
    for i in range(0, len(funcs), batch_size):
        chunk = funcs[i:i + batch_size]
        part = _call_llm(chunk, llm, key)
        if part:
            merged['functions'].update(part.get('functions') or {})
            merged['tests'].update(part.get('tests') or {})
        merged.setdefault('intro', part.get('intro', '') if part else '')
    return merged


def _call_llm(funcs, llm, key):
    payload = {
        'model': llm['model'],
        'temperature': llm.get('temperature', 0.2),
        'max_tokens': llm.get('max_tokens', 800),
        'messages': [
            {'role': 'system', 'content': SYSTEM_PROMPT},
            {'role': 'user', 'content': build_functions_block(funcs)},
        ],
    }
    if llm.get('thinking_disabled'):
        payload['thinking'] = {'type': 'disabled'}
    r = requests.post(
        f"{llm['base_url'].rstrip('/')}/chat/completions",
        headers={'Authorization': f'Bearer {key}'},
        json=payload, timeout=llm.get('timeout_sec', 60))
    r.raise_for_status()
    import json
    msg = r.json()['choices'][0]['message']
    content = (msg.get('content') or '').strip()
    # reasoning-модели иногда оборачивают JSON в ```json — срезаем
    if content.startswith('```'):
        content = content.strip('`').lstrip('json').strip()
    if not content:
        # reasoning съел бюджет — берём как «недоступна» и падаем в шаблонные причины
        print('ПРЕДУПРЕЖДЕНИЕ: LLM вернула пустой ответ (reasoning съел max_tokens?)', file=sys.stderr)
        return None
    try:
        return json.loads(content)
    except json.JSONDecodeError as e:
        # ответ мог оборваться (лимит токенов): срезаем до последней полной пары ключ-значение
        import re as _re
        m = _re.search(r'\{.*\}', content, _re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except json.JSONDecodeError:
                pass
        print(f'ПРЕДУПРЕЖДЕНИЕ: часть ответа LLM не разобрана ({e})', file=sys.stderr)
        return None
