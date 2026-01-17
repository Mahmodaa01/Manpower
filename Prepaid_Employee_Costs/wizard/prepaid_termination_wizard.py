# -*- coding: utf-8 -*-

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class PrepaidTerminationWizard(models.TransientModel):
    _name = 'prepaid.termination.wizard'
    _description = 'Prepaid Termination Wizard'

    # Keep the original field for backward compatibility
    prepaid_record_id = fields.Many2one(
        'prepaid.employee.record',
        string='Employee Prepaid Record',
        readonly=True
    )
    
    # Add new field for non-employee records
    prepaid_non_employee_record_id = fields.Many2one(
        'prepaid.non.employee.record',
        string='Non-Employee Prepaid Record',
        readonly=True
    )
    termination_date = fields.Date(
        string='Termination Date',
        required=True,
        default=fields.Date.context_today,
        help="Date when the recognition should be stopped"
    )
    termination_reason = fields.Text(
        string='Termination Reason',
        required=True,
        help="Reason for stopping the recognition early"
    )
    
    # Computed fields
    remaining_amount = fields.Monetary(
        string='Remaining Amount',
        compute='_compute_remaining_amount',
        readonly=True
    )
    currency_id = fields.Many2one(
        'res.currency',
        compute='_compute_currency_id',
        readonly=True
    )
    
    @api.depends('prepaid_record_id', 'prepaid_non_employee_record_id')
    def _compute_remaining_amount(self):
        """Compute remaining amount from the active record"""
        for wizard in self:
            if wizard.prepaid_record_id:
                wizard.remaining_amount = wizard.prepaid_record_id.remaining_amount
            elif wizard.prepaid_non_employee_record_id:
                wizard.remaining_amount = wizard.prepaid_non_employee_record_id.remaining_amount
            else:
                wizard.remaining_amount = 0.0
    
    @api.depends('prepaid_record_id', 'prepaid_non_employee_record_id')
    def _compute_currency_id(self):
        """Compute currency from the active record"""
        for wizard in self:
            if wizard.prepaid_record_id:
                wizard.currency_id = wizard.prepaid_record_id.currency_id
            elif wizard.prepaid_non_employee_record_id:
                wizard.currency_id = wizard.prepaid_non_employee_record_id.currency_id
            else:
                wizard.currency_id = False

    @api.constrains('termination_date')
    def _check_termination_date(self):
        for wizard in self:
            start_date = None
            if wizard.prepaid_record_id:
                start_date = wizard.prepaid_record_id.start_date
            elif wizard.prepaid_non_employee_record_id:
                start_date = wizard.prepaid_non_employee_record_id.start_date
            
            if start_date and wizard.termination_date < start_date:
                raise ValidationError(_('Termination date cannot be before the start date.'))

    def action_terminate(self):
        """Execute the termination"""
        self.ensure_one()
        
        record = None
        res_model = None
        
        if self.prepaid_record_id:
            record = self.prepaid_record_id
            res_model = 'prepaid.employee.record'
        elif self.prepaid_non_employee_record_id:
            record = self.prepaid_non_employee_record_id
            res_model = 'prepaid.non.employee.record'
        else:
            raise UserError(_('No prepaid record selected.'))
        
        # Recognize remaining amount immediately AND cancel all unposted entries
        if record.remaining_amount > 0:
            record._create_recognition_entry(record.remaining_amount, self.termination_reason)
        
        # Cancel all unposted (draft) recognition entries
        draft_moves = record.recognition_move_ids.filtered(
            lambda m: m.state == 'draft' and m.move_type == 'entry' and 'Prepaid Recognition' in m.ref
        )
        if draft_moves:
            draft_moves.unlink()
            record.message_post(
                body=_('Cancelled %d unposted recognition entries.', len(draft_moves)),
                message_type='notification'
            )
        
        # Update the record
        record.write({
            'state': 'stopped',
            'early_termination': True,
            'termination_date': self.termination_date,
            'termination_reason': self.termination_reason,
        })
        
        # Post message
        record.message_post(
            body=_('Recognition stopped early on %s. Reason: %s', 
                   self.termination_date, self.termination_reason),
            message_type='notification'
        )
        
        return {
            'type': 'ir.actions.act_window',
            'res_model': res_model,
            'res_id': record.id,
            'view_mode': 'form',
            'target': 'current',
        }

