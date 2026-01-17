# -*- coding: utf-8 -*-

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class PrepaidCostModel(models.Model):
    _name = 'prepaid.cost.model'
    _description = 'Prepaid Cost Model'
    _order = 'name'
    _rec_name = 'name'

    name = fields.Char(
        string='Model Name',
        required=True,
        help="Name of the prepaid cost model (e.g., 'Salary Prepaid', 'Training Costs')"
    )
    cost_type = fields.Selection(
        selection=[
            ('employee', 'Employee Costs'),
            ('non_employee', 'Non-Employee Costs'),
            ('both', 'Both Employee and Non-Employee'),
        ],
        string='Cost Type',
        default='both',
        required=True,
        help="Type of costs this model can be used for"
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        required=True,
        default=lambda self: self.env.company
    )
    active = fields.Boolean(
        string='Active',
        default=True,
        help="Uncheck to archive this model"
    )
    
    # Account Configuration
    prepaid_account_id = fields.Many2one(
        'account.account',
        string='Prepaid Account',
        required=True,
        help="Asset account where prepaid costs are recorded"
    )
    expense_account_id = fields.Many2one(
        'account.account',
        string='Expense Account',
        required=True,
        help="Expense account where monthly recognition is posted"
    )
    
    # Recognition Configuration
    recognition_method = fields.Selection(
        selection=[
            ('straight_line', 'Straight Line (Monthly)'),
        ],
        string='Recognition Method',
        default='straight_line',
        required=True,
        help="Method used to recognize expenses over time"
    )
    duration_months = fields.Integer(
        string='Duration (Months)',
        required=True,
        default=12,
        help="Number of months over which the cost should be recognized"
    )
    
    # Analytic Configuration removed for now
    
    # Journal Configuration
    journal_id = fields.Many2one(
        'account.journal',
        string='Journal',
        required=True,
        help="Journal used for expense recognition entries"
    )
    
    # Related Records
    prepaid_employee_record_ids = fields.One2many(
        'prepaid.employee.record',
        'model_id',
        string='Employee Prepaid Records',
        readonly=True
    )
    prepaid_non_employee_record_ids = fields.One2many(
        'prepaid.non.employee.record',
        'model_id',
        string='Non-Employee Prepaid Records',
        readonly=True
    )
    prepaid_employee_record_count = fields.Integer(
        string='Employee Records Count',
        compute='_compute_prepaid_record_counts'
    )
    prepaid_non_employee_record_count = fields.Integer(
        string='Non-Employee Records Count',
        compute='_compute_prepaid_record_counts'
    )
    total_prepaid_record_count = fields.Integer(
        string='Total Records Count',
        compute='_compute_prepaid_record_counts'
    )
    
    # Description
    description = fields.Text(
        string='Description',
        help="Additional information about this prepaid cost model"
    )

    @api.depends('prepaid_employee_record_ids', 'prepaid_non_employee_record_ids')
    def _compute_prepaid_record_counts(self):
        for record in self:
            record.prepaid_employee_record_count = len(record.prepaid_employee_record_ids)
            record.prepaid_non_employee_record_count = len(record.prepaid_non_employee_record_ids)
            record.total_prepaid_record_count = record.prepaid_employee_record_count + record.prepaid_non_employee_record_count

    @api.constrains('duration_months')
    def _check_duration_months(self):
        for record in self:
            if record.duration_months <= 0:
                raise ValidationError(_('Duration must be greater than 0 months.'))

    @api.constrains('prepaid_account_id', 'expense_account_id')
    def _check_accounts(self):
        for record in self:
            if record.prepaid_account_id == record.expense_account_id:
                raise ValidationError(_('Prepaid Account and Expense Account must be different.'))

    def action_view_prepaid_employee_records(self):
        """Action to view related prepaid employee records"""
        self.ensure_one()
        return {
            'name': _('Employee Prepaid Records'),
            'type': 'ir.actions.act_window',
            'res_model': 'prepaid.employee.record',
            'view_mode': 'list,form',
            'domain': [('model_id', '=', self.id)],
            'context': {'default_model_id': self.id},
        }

    def action_view_prepaid_non_employee_records(self):
        """Action to view related prepaid non-employee records"""
        self.ensure_one()
        return {
            'name': _('Non-Employee Prepaid Records'),
            'type': 'ir.actions.act_window',
            'res_model': 'prepaid.non.employee.record',
            'view_mode': 'list,form',
            'domain': [('model_id', '=', self.id)],
            'context': {'default_model_id': self.id},
        }

    def action_view_all_prepaid_records(self):
        """Action to view all related prepaid records"""
        self.ensure_one()
        return {
            'name': _('All Prepaid Records'),
            'type': 'ir.actions.act_window',
            'res_model': 'prepaid.employee.record',
            'view_mode': 'list,form',
            'domain': ['|', ('model_id', '=', self.id), ('model_id', '=', self.id)],
            'context': {'default_model_id': self.id},
        }

    def name_get(self):
        """Custom name_get to show company in multi-company environments"""
        result = []
        for record in self:
            name = record.name
            if len(self.env.companies) > 1:
                name = f"{name} ({record.company_id.name})"
            result.append((record.id, name))
        return result
