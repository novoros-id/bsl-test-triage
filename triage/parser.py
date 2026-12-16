"""Разбор текстов BSL-модулей: экспортные функции и их тела."""
import re

FUNC_RE = re.compile(r'^\s*(?:Функция|Процедура)\s+([\w]+)\s*\(([^)]*)\)(.*)$', re.M)
END_RE = re.compile(r'^\s*(?:КонецФункции|КонецПроцедуры)', re.M)
BRANCH_RE = re.compile(r'\b(Если|ИначеЕсли|Для |Для Каждого|Пока |Выбор)\b')
CALL_RE = re.compile(r'([\w]+)\s*\(')


def parse_functions(text: str):
    """Возвращает список функций: имя, параметры, экспортность, тело, диапазон строк."""
    funcs = []
    for m in FUNC_RE.finditer(text):
        name, params, tail = m.group(1), m.group(2), m.group(3)
        exported = 'Экспорт' in tail
        start = m.start()
        end_m = END_RE.search(text, m.end())
        body = text[m.end():end_m.start()] if end_m else ''
        funcs.append({
            'name': name,
            'params': [p.strip() for p in params.split(',') if p.strip()],
            'exported': exported,
            'body': body,
            'body_lines': len([l for l in body.splitlines() if l.strip()]),
            'start_line': text[:start].count('\n') + 1,
        })
    return funcs


def body_metrics(body: str, cfg: dict) -> dict:
    """Метрики тела функции: ветвления, вызовы, БД, внешние вызовы."""
    branches = len(BRANCH_RE.findall(body))
    calls = CALL_RE.findall(body)
    db_hits = [k for k in cfg['classifier']['db_keywords'] if k in body]
    ext_hits = [k for k in cfg['classifier']['external_keywords'] if k in body]
    return {
        'branches': branches,
        'call_count': len(calls),
        'distinct_calls': len(set(calls)),
        'db_hits': db_hits,
        'external_hits': ext_hits,
    }
