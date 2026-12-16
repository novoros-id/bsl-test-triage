"""Публикация отчёта комментарием в GitLab MR. Все параметры — из env (см. triage.yml)."""
import os
import requests


def publish(markdown: str, cfg: dict):
    env = cfg['report']
    api = os.environ.get(env['gitlab_api_env'])
    project = os.environ.get(env['project_id_env'])
    iid = os.environ.get(env['mr_iid_env'])
    token = os.environ.get(env['token_env'])
    if not all([api, project, iid, token]):
        missing = [k for k, v in {'CI_API_V4_URL': api, 'CI_PROJECT_ID': project,
                                  'CI_MERGE_REQUEST_IID': iid, env['token_env']: token}.items() if not v]
        raise RuntimeError(f'Нет переменных окружения GitLab: {", ".join(missing)}. '
                           'Джоба должна запускаться в контексте merge request.')
    url = f'{api}/projects/{project}/merge_requests/{iid}/notes'
    r = requests.post(url, headers={'PRIVATE-TOKEN': token},
                      json={'body': markdown}, timeout=30)
    r.raise_for_status()
    return r.json().get('id')
