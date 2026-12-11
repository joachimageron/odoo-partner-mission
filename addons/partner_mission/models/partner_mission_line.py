from odoo import api, fields, models
from odoo.exceptions import ValidationError


class PartnerMissionLine(models.Model):
    _name = 'partner.mission.line'
    _description = "Ligne d'intervention (CRA)"
    _order = 'date asc, id asc'
    _check_company_auto = True

    _days_spent_positive = models.Constraint(
        'CHECK(days_spent > 0)',
        "Le temps saisi doit être strictement positif.",
    )

    mission_id = fields.Many2one(
        'partner.mission',
        string='Mission',
        required=True,
        ondelete='cascade',
        index=True,
    )
    company_id = fields.Many2one(
        related='mission_id.company_id',
        string='Société',
        store=True,
        readonly=True,
        index=True,
    )
    date = fields.Date(
        string='Date',
        required=True,
        default=fields.Date.context_today,
    )
    ticket_ref = fields.Char(
        string='Ticket / PR',
        help="Référence côté partenaire (ex. PR #42, ODOO-128).",
    )
    name = fields.Char(
        string='Intervention réalisée',
        required=True,
    )
    category = fields.Selection(
        [
            ('python', 'Module Python / ORM'),
            ('api', 'Connecteur API / Import'),
            ('qweb', 'Rapport QWeb PDF'),
            ('owl', 'Front-end OWL'),
            ('migration', 'Migration de version'),
            ('infra', 'Infra / Déploiement'),
        ],
        string='Domaine',
        required=True,
        default='python',
    )
    days_spent = fields.Float(
        string='Jours',
        required=True,
        default=0.5,
        digits=(6, 2),
    )
    billable = fields.Boolean(
        string='Facturable',
        default=True,
    )

    @api.constrains('days_spent')
    def _check_days_spent(self):
        for line in self:
            if line.days_spent <= 0:
                raise ValidationError("Le temps saisi doit être strictement positif.")
            if line.days_spent > 2.0:
                raise ValidationError(
                    "Une ligne d'intervention journalière ne peut pas dépasser 2 jours."
                )
