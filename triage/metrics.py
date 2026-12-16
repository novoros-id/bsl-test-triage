"""Метрики функции + детерминированный классификатор по правилам из triage.yml."""
import re
from .parser import body_metrics

DOC_REGION_RE = re.compile(r'^\s*(//.*)?$', re.M)


def enrich(func: dict, cfg: dict) -> dict:
    cfg_cls = cfg['classifier']
    m = body_metrics(func['body'], cfg)
    m.update({
        'name': func['name'],
        'module': func['module'],
        'exported': func['exported'],
        'lines': func['body_lines'],
    })

    # Обёртка: мало строк, один уникальный вызов, нет ветвлений и обращений к БД
    w = cfg_cls['wrapper']
    m['is_wrapper'] = (m['lines'] <= w['max_lines']
                       and m['distinct_calls'] <= w['max_calls']
                       and m['branches'] == 0
                       and not m['db_hits']
                       and not m['external_hits'])

    m['cyclomatic'] = m['branches'] + 1
    func['metrics'] = m
    return func


def classify(func: dict, cfg: dict, coverage: set | None = None) -> tuple[str, list[str]]:
    """Возвращает (категория, причины). Правила применяются по порядку."""
    cfg_cls = cfg['classifier']
    m = func['metrics']
    reasons = []

    if coverage and f"{func['module']}.{func['name']}" in coverage:
        return 'covered', ['в тестовых модулях уже есть вызов этой функции',
                           'из отчёта исключена, чтобы не предлагать тест дважды']

    if m['is_wrapper']:
        return 'skip_wrapper', [
            f"обёртка: {m['lines']} строк(ы), {m['distinct_calls']} уникальный(ых) вызов(ов), нет ветвлений",
            'тест на обёртку проверяет язык платформы, а не нашу логику']

    if any(mk in func['body'] for mk in cfg_cls['non_unit_markers']):
        return 'non_unit', [
            'функция завязана на клиент/события формы',
            'рекомендация: сценарий Vanessa (E2E), а не юнит-тест']

    if m['db_hits']:
        return 'integration', [
            'обращения к БД: ' + ', '.join(m['db_hits']),
            'юнит-тест потребует моков запросов — надёжнее интеграционный тест на контролируемых данных']

    if m['external_hits']:
        return 'nondeterministic', [
            'недетерминированность: ' + ', '.join(m['external_hits']),
            'рекомендация: вынести внешние зависимости в параметры и покрыть юнитом чистую часть']

    if m['cyclomatic'] < cfg_cls['low_complexity'] and not func['exported']:
        return 'low_priority', [
            f"цикломатическая сложность {m['cyclomatic']} ниже порога {cfg_cls['low_complexity']}",
            'не экспортная — внутренняя деталь модуля']

    return 'unit_test', [
        f"цикломатическая сложность {m['cyclomatic']}, {m['lines']} строк чистой логики",
        'экспортная функция без зависимостей от БД и внешнего мира — идеальный кандидат на юнит-тест']


CATEGORY_TITLES = {
    'covered': 'Уже покрыто',
    'unit_test': 'Покрыть юнит-тестом (приоритет)',
    'integration': 'Покрыть интеграционным тестом',
    'non_unit': 'Не юнит — нужен E2E-сценарий (Vanessa)',
    'nondeterministic': 'Недетерминированная — сначала рефакторинг',
    'skip_wrapper': 'Не покрывать (обёртка)',
    'low_priority': 'Низкий приоритет',
}
