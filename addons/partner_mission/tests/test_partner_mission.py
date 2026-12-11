from datetime import date
from psycopg2 import IntegrityError

from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger


@tagged('post_install', '-at_install')
class TestPartnerMission(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.env.company
        cls.company_b = cls.env['res.company'].create({'name': 'Société B'})

        cls.partner_a = cls.env['res.partner'].create({
            'name': 'Partenaire AURA',
            'company_id': cls.company_a.id,
        })
        cls.partner_b = cls.env['res.partner'].create({
            'name': 'Partenaire Société B',
            'company_id': cls.company_b.id,
        })

        group_user = cls.env.ref('partner_mission.group_partner_mission_user')
        group_manager = cls.env.ref('partner_mission.group_partner_mission_manager')

        cls.consultant_1 = cls.env['res.users'].create({
            'name': 'Consultant 1',
            'login': 'consultant1_pm',
            'email': 'consultant1@example.com',
            'company_id': cls.company_a.id,
            'company_ids': [Command.set([cls.company_a.id])],
            'group_ids': [Command.link(group_user.id)],
        })
        cls.consultant_2 = cls.env['res.users'].create({
            'name': 'Consultant 2',
            'login': 'consultant2_pm',
            'email': 'consultant2@example.com',
            'company_id': cls.company_a.id,
            'company_ids': [Command.set([cls.company_a.id])],
            'group_ids': [Command.link(group_user.id)],
        })
        cls.manager_a = cls.env['res.users'].create({
            'name': 'Responsable A',
            'login': 'manager_a_pm',
            'email': 'manager_a@example.com',
            'company_id': cls.company_a.id,
            'company_ids': [Command.set([cls.company_a.id])],
            'group_ids': [Command.link(group_manager.id)],
        })
        cls.manager_b = cls.env['res.users'].create({
            'name': 'Responsable B',
            'login': 'manager_b_pm',
            'email': 'manager_b@example.com',
            'company_id': cls.company_b.id,
            'company_ids': [Command.set([cls.company_b.id])],
            'group_ids': [Command.link(group_manager.id)],
        })

    def _create_mission(self, **kwargs):
        vals = {
            'title': 'Connecteur API facturation',
            'partner_id': self.partner_a.id,
            'user_id': self.consultant_1.id,
            'company_id': self.company_a.id,
            'daily_rate': 400.0,
            'budget_days': 2.0,
            'billing_mode': 'time_material',
            'odoo_version': '19',
        }
        vals.update(kwargs)
        return self.env['partner.mission'].create(vals)

    def test_01_sequence_and_budget_metrics(self):
        mission = self._create_mission()
        self.assertTrue(mission.name.startswith('MIS/'))
        self.assertIn('Connecteur API facturation', mission.display_name)

        mission.write({
            'line_ids': [
                Command.create({
                    'date': date(2026, 12, 10),
                    'ticket_ref': 'PR #12',
                    'category': 'api',
                    'name': 'Client /json/2/ et gestion des retries',
                    'days_spent': 1.0,
                    'billable': True,
                }),
                Command.create({
                    'date': date(2026, 12, 11),
                    'ticket_ref': 'PR #14',
                    'category': 'qweb',
                    'name': 'Ajustement mise en page CRA (offert)',
                    'days_spent': 0.5,
                    'billable': False,
                }),
            ],
        })

        self.assertAlmostEqual(mission.logged_days, 1.5)
        self.assertAlmostEqual(mission.billable_days, 1.0)
        self.assertAlmostEqual(mission.remaining_days, 0.5)
        self.assertAlmostEqual(mission.consumption_rate, 75.0)
        # Régie : seuls les jours facturables comptent (1.0 * 400 €)
        self.assertAlmostEqual(mission.amount_total, 400.0)

        # Passage au forfait : budget vendu * TJM (2.0 * 400 €)
        mission.billing_mode = 'fixed'
        self.assertAlmostEqual(mission.amount_total, 800.0)

    def test_02_workflow_and_unlink_guards(self):
        mission = self._create_mission()
        mission.action_start()
        self.assertEqual(mission.state, 'in_progress')

        # Impossible de clôturer sans ligne CRA
        with self.assertRaises(UserError):
            mission.action_done()

        # Impossible de supprimer une mission en cours
        with self.assertRaises(UserError):
            mission.unlink()

        mission.write({
            'line_ids': [Command.create({
                'name': 'Développement module sécurité',
                'days_spent': 1.0,
            })],
        })
        mission.action_done()
        self.assertEqual(mission.state, 'done')

        mission.action_mark_invoiced()
        self.assertEqual(mission.state, 'invoiced')

        # Impossible d'annuler une mission déjà facturée
        with self.assertRaises(UserError):
            mission.action_cancel()

    def test_03_constraints(self):
        # Contraintes SQL (models.Constraint) : levées dès l'INSERT PostgreSQL
        with self.cr.savepoint(), self.assertRaises(IntegrityError), mute_logger('odoo.sql_db'):
            self._create_mission(daily_rate=-50.0)
        with self.cr.savepoint(), self.assertRaises(IntegrityError), mute_logger('odoo.sql_db'):
            self._create_mission(budget_days=0.0)

        # Contrainte Python (@api.constrains) : cohérence des dates
        with self.assertRaises(ValidationError):
            self._create_mission(
                date_start=date(2026, 12, 15),
                date_end=date(2026, 12, 10),
            )

        mission = self._create_mission()
        with self.cr.savepoint(), self.assertRaises(IntegrityError), mute_logger('odoo.sql_db'):
            self.env['partner.mission.line'].create({
                'mission_id': mission.id,
                'name': 'Temps invalide (<= 0)',
                'days_spent': 0.0,
            })
        with self.assertRaises(ValidationError):
            self.env['partner.mission.line'].create({
                'mission_id': mission.id,
                'name': 'Temps journalier excessif (> 2 j)',
                'days_spent': 2.5,
            })

    def test_04_user_security_isolation(self):
        m1 = self._create_mission(user_id=self.consultant_1.id, title='Mission C1')
        m2 = self._create_mission(user_id=self.consultant_2.id, title='Mission C2')

        # Consultant 1 ne voit que sa mission
        seen_by_c1 = self.env['partner.mission'].with_user(self.consultant_1).search([])
        self.assertIn(m1, seen_by_c1)
        self.assertNotIn(m2, seen_by_c1)

        # Consultant 1 ne peut pas lire ni modifier la mission de Consultant 2
        with self.assertRaises(AccessError):
            m2.with_user(self.consultant_1).read(['title'])
        with self.assertRaises(AccessError):
            m2.with_user(self.consultant_1).write({'title': 'Hack'})

        # Consultant 1 n'a pas le droit de supprimer sa propre mission (cru uniquement)
        with self.assertRaises(AccessError):
            m1.with_user(self.consultant_1).unlink()

        # Le responsable de Société A voit les deux missions et peut supprimer un brouillon
        seen_by_mgr = self.env['partner.mission'].with_user(self.manager_a).search([])
        self.assertIn(m1, seen_by_mgr)
        self.assertIn(m2, seen_by_mgr)
        m2.with_user(self.manager_a).unlink()
        self.assertFalse(m2.exists())

    def test_05_multi_company_isolation_and_check_company(self):
        mission_a = self._create_mission(
            company_id=self.company_a.id,
            partner_id=self.partner_a.id,
            user_id=self.manager_a.id,
        )

        # check_company=True empêche de lier un partenaire de Société B sur une mission Société A
        with self.assertRaises(UserError):
            self._create_mission(
                company_id=self.company_a.id,
                partner_id=self.partner_b.id,
            )

        # Le responsable de Société B ne voit pas la mission de Société A
        seen_by_b = self.env['partner.mission'].with_user(self.manager_b).with_company(
            self.company_b
        ).search([])
        self.assertNotIn(mission_a, seen_by_b)
        with self.assertRaises(AccessError):
            mission_a.with_user(self.manager_b).with_company(self.company_b).read(['title'])

    def test_06_qweb_cra_report_rendering(self):
        mission = self._create_mission(
            title='Refonte QWeb & widget OWL',
            end_client_name='PME Industrielle Lyon',
            notes='Livraison via PR sur Odoo.sh staging.',
        )
        mission.write({
            'line_ids': [
                Command.create({
                    'date': date(2026, 12, 11),
                    'ticket_ref': 'ODOO-42',
                    'category': 'owl',
                    'name': 'Widget OWL jauge budget',
                    'days_spent': 1.5,
                    'billable': True,
                }),
            ],
        })

        report_model = self.env['ir.actions.report']
        html_bytes, _ = report_model._render_qweb_html(
            'partner_mission.report_mission_cra', [mission.id]
        )
        html_text = html_bytes.decode('utf-8')
        self.assertIn(mission.name, html_text)
        self.assertIn('Refonte QWeb &amp; widget OWL', html_text)
        self.assertIn('Partenaire AURA', html_text)
        self.assertIn('PME Industrielle Lyon', html_text)
        self.assertIn('ODOO-42', html_text)
        self.assertIn('Widget OWL jauge budget', html_text)

        # En mode test (single-worker), Odoo replie volontairement _render_qweb_pdf
        # sur le rendu HTML pour éviter un deadlock HTTP avec wkhtmltopdf.
        rendered, fmt = report_model._render_qweb_pdf(
            'partner_mission.report_mission_cra', [mission.id]
        )
        self.assertEqual(fmt, 'html')
        self.assertIn(mission.name.encode('utf-8'), rendered)

        # Une fois la mise en page société configurée, le bouton retourne directement l'action PDF
        self.company_a.external_report_layout_id = self.env.ref('web.external_layout_standard')
        action = mission.action_print_cra()
        self.assertEqual(action['type'], 'ir.actions.report')
        self.assertEqual(action['report_type'], 'qweb-pdf')
        self.assertEqual(action['report_name'], 'partner_mission.report_mission_cra')
