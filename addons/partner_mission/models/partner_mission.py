from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class PartnerMission(models.Model):
    _name = 'partner.mission'
    _description = 'Mission de sous-traitance technique'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date_start desc, id desc'
    _check_company_auto = True

    _name_company_uniq = models.Constraint(
        'UNIQUE(name, company_id)',
        "La référence de mission doit être unique par société.",
    )
    _daily_rate_non_negative = models.Constraint(
        'CHECK(daily_rate >= 0)',
        "Le TJM HT doit être positif ou nul.",
    )
    _budget_days_positive = models.Constraint(
        'CHECK(budget_days > 0)',
        "Le volume vendu (en jours) doit être strictement positif.",
    )

    name = fields.Char(
        string='Référence',
        required=True,
        copy=False,
        readonly=True,
        default='Nouveau',
        index='trigram',
    )
    title = fields.Char(
        string='Objet de la mission',
        required=True,
        tracking=True,
    )
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        'res.company',
        string='Société',
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    currency_id = fields.Many2one(
        related='company_id.currency_id',
        string='Devise',
        store=True,
        readonly=True,
    )
    partner_id = fields.Many2one(
        'res.partner',
        string='Partenaire / Donneur d’ordre',
        required=True,
        check_company=True,
        tracking=True,
        index=True,
    )
    end_client_name = fields.Char(
        string='Client final (marque blanche)',
        help="Facultatif : nom du client final si tu interviens en marque blanche pour un partenaire Odoo.",
    )
    user_id = fields.Many2one(
        'res.users',
        string='Consultant technique',
        required=True,
        default=lambda self: self.env.user,
        tracking=True,
        index=True,
    )
    odoo_version = fields.Selection(
        [
            ('16', 'Odoo 16'),
            ('17', 'Odoo 17'),
            ('18', 'Odoo 18'),
            ('19', 'Odoo 19'),
            ('20', 'Odoo 20'),
        ],
        string='Version Odoo',
        required=True,
        default='19',
        tracking=True,
    )
    billing_mode = fields.Selection(
        [
            ('time_material', 'Régie (à la journée)'),
            ('fixed', 'Forfait'),
        ],
        string='Facturation',
        required=True,
        default='time_material',
        tracking=True,
    )
    state = fields.Selection(
        [
            ('draft', 'Brouillon'),
            ('in_progress', 'En cours'),
            ('done', 'Terminée'),
            ('invoiced', 'Facturée'),
            ('cancel', 'Annulée'),
        ],
        string='Statut',
        required=True,
        default='draft',
        copy=False,
        tracking=True,
        index=True,
    )
    date_start = fields.Date(
        string='Date de début',
        default=fields.Date.context_today,
        tracking=True,
    )
    date_end = fields.Date(
        string='Date de fin prévue',
        tracking=True,
    )
    daily_rate = fields.Monetary(
        string='TJM HT',
        currency_field='currency_id',
        required=True,
        default=400.0,
        tracking=True,
    )
    budget_days = fields.Float(
        string='Jours vendus',
        required=True,
        default=2.0,
        digits=(6, 2),
        tracking=True,
    )
    line_ids = fields.One2many(
        'partner.mission.line',
        'mission_id',
        string='Interventions (CRA)',
        copy=False,
    )
    logged_days = fields.Float(
        string='Jours saisis',
        compute='_compute_budget_metrics',
        store=True,
        digits=(6, 2),
    )
    billable_days = fields.Float(
        string='Jours facturables',
        compute='_compute_budget_metrics',
        store=True,
        digits=(6, 2),
    )
    remaining_days = fields.Float(
        string='Reste à faire (j)',
        compute='_compute_budget_metrics',
        store=True,
        digits=(6, 2),
    )
    consumption_rate = fields.Float(
        string='Consommation (%)',
        compute='_compute_budget_metrics',
        store=True,
        digits=(6, 1),
    )
    amount_total = fields.Monetary(
        string='Montant HT',
        currency_field='currency_id',
        compute='_compute_budget_metrics',
        store=True,
    )
    notes = fields.Text(string='Périmètre & livrables')

    @api.depends(
        'billing_mode',
        'daily_rate',
        'budget_days',
        'line_ids.days_spent',
        'line_ids.billable',
    )
    def _compute_budget_metrics(self):
        for mission in self:
            logged = sum(mission.line_ids.mapped('days_spent'))
            billable = sum(
                line.days_spent for line in mission.line_ids if line.billable
            )
            mission.logged_days = logged
            mission.billable_days = billable
            mission.remaining_days = mission.budget_days - logged
            mission.consumption_rate = (
                round((logged / mission.budget_days) * 100.0, 1)
                if mission.budget_days
                else 0.0
            )
            billed_days = (
                mission.budget_days
                if mission.billing_mode == 'fixed'
                else billable
            )
            mission.amount_total = billed_days * mission.daily_rate

    @api.constrains('daily_rate', 'budget_days', 'date_start', 'date_end')
    def _check_mission_values(self):
        for mission in self:
            if mission.daily_rate < 0:
                raise ValidationError("Le TJM HT ne peut pas être négatif.")
            if mission.budget_days <= 0:
                raise ValidationError(
                    "Le nombre de jours vendus doit être strictement positif."
                )
            if (
                mission.date_start
                and mission.date_end
                and mission.date_end < mission.date_start
            ):
                raise ValidationError(
                    "La date de fin prévue ne peut pas être antérieure à la date de début."
                )

    @api.model_create_multi
    def create(self, vals_list):
        seq = self.env['ir.sequence']
        for vals in vals_list:
            if vals.get('name', 'Nouveau') == 'Nouveau':
                vals['name'] = seq.next_by_code('partner.mission') or 'Nouveau'
        return super().create(vals_list)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_active_or_invoiced(self):
        locked = self.filtered(lambda m: m.state not in ('draft', 'cancel'))
        if locked:
            raise UserError(
                "Impossible de supprimer une mission en cours, terminée ou facturée : "
                "annule-la d'abord ou archive-la."
            )

    def _compute_display_name(self):
        for mission in self:
            if mission.title:
                mission.display_name = f"{mission.name} — {mission.title}"
            else:
                mission.display_name = mission.name

    # ------------------------------------------------------------
    # Workflow
    # ------------------------------------------------------------

    def action_start(self):
        for mission in self:
            if mission.state != 'draft':
                raise UserError("Seule une mission en brouillon peut être démarrée.")
            mission.state = 'in_progress'

    def action_done(self):
        for mission in self:
            if mission.state != 'in_progress':
                raise UserError("Seule une mission en cours peut être clôturée.")
            if not mission.line_ids:
                raise UserError(
                    "Saisis au moins une ligne d'intervention (CRA) avant de clôturer la mission."
                )
            mission.state = 'done'

    def action_mark_invoiced(self):
        for mission in self:
            if mission.state != 'done':
                raise UserError("La mission doit être terminée avant d'être marquée facturée.")
            mission.state = 'invoiced'

    def action_cancel(self):
        for mission in self:
            if mission.state == 'invoiced':
                raise UserError("Impossible d'annuler une mission déjà facturée.")
            mission.state = 'cancel'

    def action_reset_draft(self):
        for mission in self:
            if mission.state not in ('cancel', 'done'):
                raise UserError("Seule une mission annulée ou terminée peut repasser en brouillon.")
            mission.state = 'draft'

    def action_print_cra(self):
        self.ensure_one()
        return self.env.ref('partner_mission.action_report_mission_cra').report_action(self)
