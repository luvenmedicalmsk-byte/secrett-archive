"""Бесплатный срез снимка стран (P0 этап 0, 29.11.2026). Один источник правды для
сборки Pages (pages_build_site.py) и для конвейера (build_free_snapshot.py): те же поля,
что Worker отдаёт бесплатному тарифу. Перенесено из pages_build_site.py без изменений."""

BASE = ['country', 'country_name', 'risk_score', 'domain_index', 'ews_score', 'cri_score',
        'gri_delta_7d', 'gri_shown_delta_7d', 'gri_shown_delta_1d', 'ews_delta_7d', 'cri_delta_7d',
        'dominant_domain', 'escalation_level', 'delta']


def free_snapshot(d):
    out = []
    for c in d.get('countries') or []:
        b = {k: c.get(k) for k in BASE}
        if c.get('domain_scores'):
            b['domain_scores'] = c['domain_scores']
        if c.get('drivers'):
            b['drivers'] = [{'name': x.get('name'), 'domain': x.get('domain'), 'severity': x.get('severity')}
                            for x in c['drivers']]
        f7 = c.get('forecast_7d')
        if isinstance(f7, dict):
            b['forecast_7d'] = {'direction': f7.get('direction')}
        out.append(b)
    return {'date': d.get('date'), 'generated_at': d.get('generated_at'), 'tier': 'free', 'countries': out}
