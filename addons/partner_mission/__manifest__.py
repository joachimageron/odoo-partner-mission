{
    'name': 'Missions sous-traitance (CRA)',
    'version': '20.0.1.0.0',
    'category': 'Services',
    'summary': "Suivi des missions de sous-traitance technique : multi-sociétés, CRA PDF QWeb et jauge OWL",
    'description': """
Suivi de missions techniques en sous-traitance (partenaires Odoo / clients) :

* Fiches mission multi-sociétés (`company_id`, `_check_company_auto = True`, `check_company=True`).
* Sécurité par rôles (Consultant : ses missions uniquement / Responsable : toutes les missions)
  et isolation multi-sociétés via `security/ir.access.csv`.
* Imputations journalières (CRA) avec calcul automatique des jours consommés, du reste à faire,
  du taux de consommation et du montant HT facturable.
* Rapport QWeb PDF « Compte-rendu d'activité (CRA) » utilisant `web.external_layout`.
* Widget front-end OWL 3 (`mission_budget_gauge`) avec bascule réactive Jours / Montant HT.
* Suite de tests `TransactionCase` couvrant logique métier, droits d'accès, multi-sociétés et PDF.
""",
    'author': 'AGERON Joachim EI',
    'website': 'https://ageronjoachim.com',
    'license': 'LGPL-3',
    'depends': ['mail'],
    'data': [
        'security/partner_mission_security.xml',
        'security/ir.access.csv',
        'data/ir_sequence_data.xml',
        'report/mission_cra_report.xml',
        'report/mission_cra_templates.xml',
        'views/partner_mission_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'partner_mission/static/src/components/budget_gauge/budget_gauge_field.scss',
            'partner_mission/static/src/components/budget_gauge/budget_gauge_field.xml',
            'partner_mission/static/src/components/budget_gauge/budget_gauge_field.js',
        ],
    },
    'application': True,
    'installable': True,
}
