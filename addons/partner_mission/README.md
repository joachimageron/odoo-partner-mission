# partner_mission — Missions de sous-traitance & CRA (Odoo 20)

Module Odoo 20 Community (licence `LGPL-3`) pour suivre des missions techniques en sous-traitance (partenaires Odoo, agences, cabinets) et produire un **Compte-rendu d'activité (CRA)** au format PDF.

## Ce que montre ce module

- **ORM & contraintes** (`models/partner_mission.py`, `models/partner_mission_line.py`) : héritage `mail.thread` et `mail.activity.mixin`, séquences `ir.sequence`, champs calculés stockés (`logged_days`, `remaining_days`, `consumption_rate`, `amount_total`), contraintes SQL (`models.Constraint`) et Python (`@api.constrains`), workflow d'états avec garde-fous.
- **Sécurité & multi-sociétés** (`security/partner_mission_security.xml`, `security/ir.access.csv`) : privilège dédié (`res.groups.privilege`), deux niveaux de droits (Consultant : ses missions uniquement / Responsable : toutes les missions), isolation multi-sociétés (`_check_company_auto = True`, `check_company=True`, restriction globale `company_ids`).
- **Rapport QWeb PDF** (`report/mission_cra_report.xml`, `report/mission_cra_templates.xml`) : document PDF complet sur `web.external_layout`, synthèse budgétaire, détail des interventions facturables et non facturables, zone de validation.
- **Front-end OWL 3** (`static/src/components/budget_gauge/`) : widget de champ `mission_budget_gauge` (jauge dynamique vert/orange/rouge avec bascule réactive Jours / Montant HT via `proxy` et `useProps`).
- **Tests automatisés** (`tests/test_partner_mission.py`) : suite `TransactionCase` couvrant calculs, workflow, contraintes, isolation utilisateur (`AccessError`), isolation multi-sociétés et rendu HTML/PDF du rapport QWeb.

## Lancer les tests

```sh
odoo -d test_db -i partner_mission --test-tags /partner_mission --stop-after-init --no-http
```

## Licence

`LGPL-3` — AGERON Joachim EI.
