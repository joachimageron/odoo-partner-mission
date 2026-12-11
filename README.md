# odoo-partner-mission

[![CI](https://github.com/joachimageron/odoo-partner-mission/actions/workflows/ci.yml/badge.svg)](https://github.com/joachimageron/odoo-partner-mission/actions/workflows/ci.yml)

Dépôt de démonstration technique **Odoo 20** (licence `LGPL-3`) regroupant :

1. **Un module Odoo complet** (`addons/partner_mission/`) : suivi de missions de sous-traitance technique et génération de **Comptes-rendus d'activité (CRA)** en PDF.
2. **Un client TypeScript sans dépendance** (`connectors/json2-client/`) pour l'API `/json/2/` d'Odoo 19/20, avec rotation automatique de clé API.

---

## Architecture du dépôt

```text
.
├── addons/
│   └── partner_mission/
│       ├── data/          # Séquence ir.sequence (MIS/AAAA/0001)
│       ├── models/        # partner.mission & partner.mission.line (ORM, contraintes, workflow)
│       ├── report/        # Rapport QWeb PDF CRA (web.external_layout)
│       ├── security/      # res.groups.privilege + ir.access.csv (rôles + multi-sociétés)
│       ├── static/src/    # Widget front-end OWL 3 (mission_budget_gauge)
│       ├── tests/         # Suite TransactionCase (calculs, droits, multi-sociétés, QWeb)
│       └── views/         # Vues list, kanban, form, search et menus
├── connectors/
│   └── json2-client/      # Client TypeScript (Node 24, 0 dépendance) API /json/2/ + tests
├── compose.yml            # Stack locale Odoo 20 + PostgreSQL 17
└── .github/workflows/     # CI GitHub Actions (tests Odoo 20 + tests client TypeScript)
```

---

## Ce que montre `partner_mission`

- **Modèles & ORM** (`models/partner_mission.py`, `models/partner_mission_line.py`) : héritage `mail.thread` et `mail.activity.mixin`, séquences automatiques, champs calculés stockés (`logged_days`, `billable_days`, `remaining_days`, `consumption_rate`, `amount_total` en régie ou au forfait), contraintes SQL (`models.Constraint`) et Python (`@api.constrains`), garde-fous de workflow et de suppression (`@api.ondelete`).
- **Sécurité & multi-sociétés** (`security/partner_mission_security.xml`, `security/ir.access.csv`) : privilège dédié (`res.groups.privilege`), séparation *Consultant (ses missions uniquement)* / *Responsable (toutes)*, `_check_company_auto = True`, `check_company=True` et restriction globale `company_ids`.
- **Rapport QWeb PDF** (`report/mission_cra_report.xml`, `report/mission_cra_templates.xml`) : document CRA basé sur `web.external_layout`, détail des interventions facturables/offertes, récapitulatif HT et zone de validation.
- **Front-end OWL 3** (`static/src/components/budget_gauge/`) : widget `mission_budget_gauge` enregistré dans `registry.category("fields")`, avec jauge dynamique vert / orange / rouge et bascule réactive *Jours / €* via `proxy` et `useProps`.
- **Tests automatisés** (`tests/test_partner_mission.py`) : suite `TransactionCase` vérifiant calculs, transitions d'état, contraintes SQL/ORM, isolation utilisateur (`AccessError`), isolation multi-sociétés (`check_company=True` + accès inter-sociétés) et rendu QWeb du CRA.

### Aperçu du rapport QWeb PDF généré (CRA)

<p align="center">
  <img src="docs/cra-pdf.png" alt="Compte-rendu d'activité PDF généré par Odoo 20" width="680"/>
</p>

## Ce que montre `connectors/json2-client`

- Appels `POST /json/2/<modèle>/<méthode>` en `Bearer` avec `X-Odoo-Database`, timeout `AbortSignal.timeout`, et erreur typée `ErreurOdoo`.
- Rotation automatique de clé API (`res.users.apikeys.generate` + écriture atomique en mode `0600` + révocation de l'ancienne clé via `revoke`).
- Zéro dépendance runtime (exécutable directement sous Node 24) avec tests `node:test`.

---

## Démarrage rapide (local)

### Lancer l'instance Odoo 20 de démo

```sh
docker compose up
# ou : podman compose up
```

Odoo est accessible sur `http://localhost:8069`. Installer le module **Missions sous-traitance (CRA)** depuis les Applications (ou via `-i partner_mission`).

### Lancer les tests Odoo 20 (`TransactionCase`)

```sh
docker compose run --rm odoo \
  odoo -d test_partner_mission \
       --addons-path=/usr/lib/python3/dist-packages/odoo/addons,/mnt/extra-addons \
       -i partner_mission --test-tags /partner_mission --stop-after-init --no-http
```

### Lancer les tests du client TypeScript `/json/2/`

```sh
cd connectors/json2-client
npm test
```

---

## Auteur & licence

**Joachim Ageron** — développeur fullstack & technique Odoo (Lyon / remote) · [ageronjoachim.com](https://ageronjoachim.com) · [LinkedIn](https://www.linkedin.com/in/joachim-ageron-dit-blanc)

Licence : **LGPL-3.0** (voir [LICENSE](LICENSE)).
