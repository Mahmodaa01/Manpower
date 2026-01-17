# -*- coding: utf-8 -*-

from datetime import datetime, timedelta
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_compare, float_is_zero
import logging

_logger = logging.getLogger(__name__)


class PrepaidNonEmployeeRecord(models.Model):
    _name = 'prepaid.non.employee.record'
    _description = 'Prepaid Non-Employee Record'
    _order = 'create_date desc'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(
        string='Record Name',
        compute='_compute_name',
        store=True,
        readonly=True,
        help="Auto-generated name for the prepaid record"
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        required=True,
        default=lambda self: self.env.company
    )
    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        related='company_id.currency_id',
        store=True
    )
    
    # Non-Employee Information
    partner_id = fields.Many2one(
        'res.partner',
        string='Partner',
        required=True,
        help="Partner for whom this prepaid cost is recorded"
    )
    
    # Model and Configuration
    model_id = fields.Many2one(
        'prepaid.cost.model',
        string='Prepaid Cost Model',
        required=True,
        help="Model defining the recognition parameters"
    )
    
    # Vendor Information
    vendor_id = fields.Many2one(
        'res.partner',
        string='Vendor',
        required=True,
        help="Vendor who provided the service/product"
    )
    vendor_bill_id = fields.Many2one(
        'account.move',
        string='Vendor Bill',
        readonly=True,
        help="Original vendor bill that created this prepaid record"
    )
    
    # Financial Information
    total_amount = fields.Monetary(
        string='Total Amount',
        required=True,
        help="Total prepaid amount to be recognized over time"
    )
    monthly_amount = fields.Monetary(
        string='Monthly Recognition',
        compute='_compute_monthly_amount',
        store=True,
        help="Amount to be recognized each month"
    )
    recognized_amount = fields.Monetary(
        string='Recognized Amount',
        compute='_compute_recognized_amount',
        store=True,
        help="Total amount already recognized as expenses"
    )
    remaining_amount = fields.Monetary(
        string='Remaining Amount',
        compute='_compute_remaining_amount',
        store=True,
        help="Amount still to be recognized"
    )
    
    # Dates
    start_date = fields.Date(
        string='Start Date',
        required=True,
        default=fields.Date.context_today,
        help="Date when expense recognition begins"
    )
    end_date = fields.Date(
        string='End Date',
        compute='_compute_end_date',
        store=True,
        help="Expected end date for expense recognition"
    )
    last_recognition_date = fields.Date(
        string='Last Recognition Date',
        readonly=True,
        help="Date of the last expense recognition"
    )
    
    # Status and State
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('running', 'Running'),
            ('completed', 'Completed'),
            ('stopped', 'Stopped'),
            ('cancelled', 'Cancelled'),
        ],
        string='Status',
        default='draft',
        readonly=True,
        tracking=True,
        help="Current status of the prepaid record"
    )
    
    # Recognition Entries
    recognition_move_ids = fields.One2many(
        'account.move',
        'prepaid_non_employee_record_id',
        string='Recognition Entries',
        readonly=True
    )
    filtered_recognition_move_ids = fields.One2many(
        'account.move',
        'prepaid_non_employee_record_id',
        string='Recognition Entries (Filtered)',
        compute='_compute_filtered_recognition_move_ids',
        readonly=True,
        help="Recognition entries excluding vendor bills"
    )
    recognition_count = fields.Integer(
        string='Recognition Count',
        compute='_compute_recognition_count'
    )
    
    # Analytic Information
    analytic_account_id = fields.Many2one(
        'account.analytic.account',
        string='Analytic Account',
        help="Analytic account for project/contract tracking"
    )
    
    # Early Termination
    early_termination = fields.Boolean(
        string='Early Termination',
        default=False,
        help="Indicates if recognition was stopped early"
    )
    termination_date = fields.Date(
        string='Termination Date',
        readonly=True,
        help="Date when recognition was stopped early"
    )
    termination_reason = fields.Text(
        string='Termination Reason',
        readonly=True,
        help="Reason for early termination"
    )
    
    # Progress Information
    progress_percentage = fields.Float(
        string='Progress (%)',
        compute='_compute_progress_percentage',
        store=True,
        help="Percentage of total amount recognized"
    )
    months_remaining = fields.Integer(
        string='Months Remaining',
        compute='_compute_months_remaining',
        help="Number of months remaining for recognition"
    )

    @api.depends('partner_id', 'model_id', 'vendor_id', 'total_amount')
    def _compute_name(self):
        for record in self:
            if record.partner_id and record.model_id and record.vendor_id:
                record.name = f"{record.partner_id.name} - {record.model_id.name} - {record.vendor_id.name}"
            else:
                record.name = "New Prepaid Record"

    @api.depends('total_amount', 'model_id.duration_months')
    def _compute_monthly_amount(self):
        for record in self:
            if record.model_id and record.model_id.duration_months > 0:
                record.monthly_amount = record.total_amount / record.model_id.duration_months
            else:
                record.monthly_amount = 0.0

    @api.depends('filtered_recognition_move_ids', 'filtered_recognition_move_ids.state')
    def _compute_recognized_amount(self):
        for record in self:
            recognized = sum(
                record.filtered_recognition_move_ids.filtered(
                    lambda m: m.state == 'posted'
                ).line_ids.filtered(
                    lambda l: l.debit > 0  # Only count debit lines (expense lines)
                ).mapped('debit')
            )
            record.recognized_amount = recognized

    @api.depends('total_amount', 'recognized_amount')
    def _compute_remaining_amount(self):
        for record in self:
            record.remaining_amount = record.total_amount - record.recognized_amount

    @api.depends('start_date', 'model_id.duration_months')
    def _compute_end_date(self):
        for record in self:
            if record.start_date and record.model_id:
                record.end_date = record.start_date + relativedelta(months=record.model_id.duration_months)
            else:
                record.end_date = False

    @api.depends('recognition_move_ids')
    def _compute_filtered_recognition_move_ids(self):
        """Compute recognition entries excluding vendor bills"""
        for record in self:
            # Filter out vendor bills (move_type = 'in_invoice' or 'in_receipt')
            filtered_moves = record.recognition_move_ids.filtered(
                lambda m: m.move_type not in ['in_invoice', 'in_receipt']
            )
            record.filtered_recognition_move_ids = filtered_moves

    @api.depends('filtered_recognition_move_ids')
    def _compute_recognition_count(self):
        for record in self:
            record.recognition_count = len(record.filtered_recognition_move_ids)

    @api.depends('total_amount', 'recognized_amount')
    def _compute_progress_percentage(self):
        for record in self:
            if record.total_amount > 0:
                record.progress_percentage = (record.recognized_amount / record.total_amount) * 100
            else:
                record.progress_percentage = 0.0

    @api.depends('state', 'end_date', 'last_recognition_date')
    def _compute_months_remaining(self):
        for record in self:
            if record.state in ['completed', 'stopped', 'cancelled']:
                record.months_remaining = 0
            elif record.end_date and record.last_recognition_date:
                today = fields.Date.context_today(self)
                if record.last_recognition_date < today:
                    # Calculate months from last recognition to end date
                    delta = relativedelta(record.end_date, record.last_recognition_date)
                    record.months_remaining = delta.months + (delta.years * 12)
                else:
                    record.months_remaining = 0
            else:
                record.months_remaining = record.model_id.duration_months if record.model_id else 0

    @api.constrains('total_amount')
    def _check_total_amount(self):
        for record in self:
            if float_compare(record.total_amount, 0.0, precision_digits=2) <= 0:
                raise ValidationError(_('Total amount must be greater than 0.'))

    @api.constrains('start_date', 'end_date')
    def _check_dates(self):
        for record in self:
            if record.start_date and record.end_date and record.start_date >= record.end_date:
                raise ValidationError(_('Start date must be before end date.'))

    def action_start_recognition(self):
        """Start the expense recognition process"""
        self.ensure_one()
        _logger.info(f"Starting recognition for record {self.name} (ID: {self.id})")
        
        if self.state != 'draft':
            _logger.warning(f"Cannot start recognition for record {self.name} - current state: {self.state}")
            raise UserError(_('Only draft records can be started.'))
        
        _logger.info(f"Updating record {self.name} state to 'running'")
        self.write({
            'state': 'running',
            'last_recognition_date': self.start_date - relativedelta(days=1)
        })
        
        # Create all recognition entries (draft entries with scheduled dates)
        _logger.info(f"Creating all recognition entries for record {self.name}")
        result = self._create_all_recognition_entries()
        
        if result:
            _logger.info(f"Successfully started recognition for record {self.name}")
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Success',
                    'message': f'Recognition started successfully! Created {len(result)} monthly entries.',
                    'type': 'success',
                }
            }
        else:
            _logger.error(f"Failed to create recognition entries for record {self.name}")
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Error',
                    'message': 'Failed to create recognition entries. Check configuration.',
                    'type': 'danger',
                }
            }

    def action_pause_recognition(self):
        """Pause the expense recognition process"""
        self.ensure_one()
        _logger.info(f"Pausing recognition for record {self.name} (ID: {self.id})")
        
        if self.state != 'running':
            _logger.warning(f"Cannot pause record {self.name} - current state: {self.state}")
            raise UserError(_('Only running records can be paused.'))
        
        _logger.info(f"Updating record {self.name} state to 'paused'")
        self.write({'state': 'paused'})
        _logger.info(f"Successfully paused recognition for record {self.name}")
        return True

    def action_resume_recognition(self):
        """Resume the expense recognition process"""
        self.ensure_one()
        _logger.info(f"Resuming recognition for record {self.name} (ID: {self.id})")
        
        if self.state != 'paused':
            _logger.warning(f"Cannot resume record {self.name} - current state: {self.state}")
            raise UserError(_('Only paused records can be resumed.'))
        
        _logger.info(f"Updating record {self.name} state to 'running'")
        self.write({'state': 'running'})
        _logger.info(f"Successfully resumed recognition for record {self.name}")
        return True

    def action_stop_recognition(self):
        """Stop the expense recognition process early"""
        self.ensure_one()
        if self.state not in ['running', 'paused']:
            raise UserError(_('Only running or paused records can be stopped.'))
        
        # Open wizard for termination details
        return {
            'name': _('Stop Recognition'),
            'type': 'ir.actions.act_window',
            'res_model': 'prepaid.termination.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_prepaid_non_employee_record_id': self.id},
        }

    def action_complete_recognition(self):
        """Mark the record as completed"""
        self.ensure_one()
        _logger.info(f"Completing recognition for record {self.name} (ID: {self.id})")
        _logger.info(f"Current state: {self.state}, Remaining amount: {self.remaining_amount}")
        
        if self.state not in ['running', 'paused']:
            _logger.warning(f"Cannot complete record {self.name} - current state: {self.state}")
            raise UserError(_('Only running or paused records can be completed.'))
        
        # Recognize any remaining amount
        if float_compare(self.remaining_amount, 0.0, precision_digits=2) > 0:
            _logger.info(f"Recognizing remaining amount {self.remaining_amount} for record {self.name}")
            self._create_recognition_entry(self.remaining_amount)
        
        _logger.info(f"Updating record {self.name} state to 'completed'")
        self.write({
            'state': 'completed',
            'last_recognition_date': fields.Date.context_today(self)
        })
        _logger.info(f"Successfully completed recognition for record {self.name}")
        return True

    def action_cancel(self):
        """Cancel the prepaid record"""
        self.ensure_one()
        if self.state == 'completed':
            raise UserError(_('Completed records cannot be cancelled.'))
        
        # Cancel all recognition moves
        self.recognition_move_ids.filtered(lambda m: m.state == 'draft').button_cancel()
        
        self.write({'state': 'cancelled'})
        return True

    def _create_all_recognition_entries(self):
        """Create all recognition entries at once (like assets do)"""
        self.ensure_one()
        _logger.info(f"Creating all recognition entries for record {self.name} (ID: {self.id})")
        _logger.info(f"Total amount: {self.total_amount}, Duration: {self.model_id.duration_months} months, Monthly amount: {self.monthly_amount}")
        
        if not self.model_id.journal_id:
            _logger.error(f"Cannot create recognition entries for record {self.name}: Journal not configured")
            self.message_post(
                body=_('Cannot create recognition entries: Journal not configured in prepaid cost model.'),
                message_type='notification'
            )
            return False
            
        if not self.model_id.expense_account_id:
            _logger.error(f"Cannot create recognition entries for record {self.name}: Expense account not configured")
            self.message_post(
                body=_('Cannot create recognition entries: Expense account not configured in prepaid cost model.'),
                message_type='notification'
            )
            return False
            
        if not self.model_id.prepaid_account_id:
            _logger.error(f"Cannot create recognition entries for record {self.name}: Prepaid account not configured")
            self.message_post(
                body=_('Cannot create recognition entries: Prepaid account not configured in prepaid cost model.'),
                message_type='notification'
            )
            return False
        
        # Delete existing draft recognition moves (not vendor bills)
        existing_draft_moves = self.recognition_move_ids.filtered(
            lambda m: m.state == 'draft' and m.move_type == 'entry' and 'Prepaid Recognition' in m.ref
        )
        if existing_draft_moves:
            _logger.info(f"Deleting {len(existing_draft_moves)} existing draft recognition moves for record {self.name}")
            existing_draft_moves.unlink()
        
        # If there are posted recognition moves (not vendor bills), we need to handle them carefully
        posted_recognition_moves = self.recognition_move_ids.filtered(
            lambda m: m.state == 'posted' and m.move_type == 'entry' and 'Prepaid Recognition' in m.ref
        )
        if posted_recognition_moves:
            _logger.warning(f"Found {len(posted_recognition_moves)} existing posted recognition entries for record {self.name}. Cannot recreate entries.")
            self.message_post(
                body=_('Found existing posted recognition entries. Cannot recreate entries.'),
                message_type='notification'
            )
            return False
        
        # Create all recognition moves
        moves_to_create = []
        current_date = self.start_date
        remaining_amount = self.total_amount
        
        _logger.info(f"Creating {self.model_id.duration_months} recognition entries starting from {current_date}")
        
        for month in range(self.model_id.duration_months):
            # Calculate amount for this month
            if month == self.model_id.duration_months - 1:
                # Last month: use remaining amount to avoid rounding errors
                amount = remaining_amount
            else:
                amount = self.monthly_amount
                remaining_amount -= amount
            
            if float_is_zero(amount, precision_digits=2):
                _logger.info(f"Skipping month {month + 1} for record {self.name}: amount is zero")
                continue
                
            # Calculate recognition date (end of month)
            if month == 0:
                recognition_date = current_date
            else:
                recognition_date = current_date + relativedelta(months=month)
            
            _logger.info(f"Creating entry for month {month + 1}: Amount {amount}, Date {recognition_date}")
            
            # Get analytic account for expense line if configured
            analytic_distribution = {}
            if self.analytic_account_id:
                analytic_distribution = {str(self.analytic_account_id.id): 100.0}
                _logger.info(f"Assigning analytic account {self.analytic_account_id.name} to entry for {recognition_date}")
            
            move_vals = {
                'move_type': 'entry',
                'date': recognition_date,
                'journal_id': self.model_id.journal_id.id,
                'ref': f"Prepaid Recognition: {self.name} - Month {month + 1}",
                'prepaid_non_employee_record_id': self.id,
                'company_id': self.company_id.id,
                'state': 'draft',  # Create as draft first
                'line_ids': [
                    (0, 0, {
                        'name': f"Prepaid Recognition: {self.name} - Month {month + 1}",
                        'account_id': self.model_id.expense_account_id.id,
                        'debit': amount,
                        'credit': 0.0,
                        'analytic_distribution': analytic_distribution,
                    }),
                    (0, 0, {
                        'name': f"Prepaid Recognition: {self.name} - Month {month + 1}",
                        'account_id': self.model_id.prepaid_account_id.id,
                        'debit': 0.0,
                        'credit': amount,
                    }),
                ],
                'is_terminated': False,  # Regular recognition entry
            }
            moves_to_create.append(move_vals)
        
        try:
            _logger.info(f"Creating {len(moves_to_create)} recognition moves for record {self.name}")
            # Create all moves as DRAFT
            moves = self.env['account.move'].create(moves_to_create)
            
            _logger.info(f"Successfully created {len(moves)} DRAFT recognition entries for record {self.name}")
            _logger.info(f"All entries are scheduled for future posting. Cron job will post them on their scheduled dates.")
            
            self.message_post(
                body=_('Created %d recognition entries as DRAFT. They will be posted automatically on their scheduled dates.', len(moves)),
                message_type='notification'
            )
            
            return moves
            
        except Exception as e:
            self.message_post(
                body=_('Error creating recognition entries: %s', str(e)),
                message_type='notification'
            )
            return False

    def _create_recognition_entry(self, amount=None, termination_reason=None):
        """Create a single monthly recognition journal entry (for manual use)"""
        self.ensure_one()
        
        if not amount:
            amount = self.monthly_amount
        
        if float_is_zero(amount, precision_digits=2):
            self.message_post(
                body=_('Cannot create recognition entry: amount is zero.'),
                message_type='notification'
            )
            return False
        
        # Check if required fields are set
        if not self.model_id.journal_id:
            self.message_post(
                body=_('Cannot create recognition entry: Journal not configured in prepaid cost model.'),
                message_type='notification'
            )
            return False
            
        if not self.model_id.expense_account_id:
            self.message_post(
                body=_('Cannot create recognition entry: Expense account not configured in prepaid cost model.'),
                message_type='notification'
            )
            return False
            
        if not self.model_id.prepaid_account_id:
            self.message_post(
                body=_('Cannot create recognition entry: Prepaid account not configured in prepaid cost model.'),
                message_type='notification'
            )
            return False
        
        # Prepare journal entry
        ref_text = f"Prepaid Recognition: {self.name}"
        if termination_reason:
            ref_text += f" - Termination: {termination_reason}"
        
        # Get analytic account for expense line if configured
        analytic_distribution = {}
        if self.analytic_account_id:
            analytic_distribution = {str(self.analytic_account_id.id): 100.0}
            _logger.info(f"Using analytic account {self.analytic_account_id.name} for entry")
        
        move_vals = {
            'move_type': 'entry',
            'date': fields.Date.context_today(self),
            'journal_id': self.model_id.journal_id.id,
            'ref': ref_text,
            'prepaid_non_employee_record_id': self.id,
            'company_id': self.company_id.id,
            'line_ids': [
                (0, 0, {
                    'name': ref_text,
                    'account_id': self.model_id.expense_account_id.id,
                    'debit': amount,
                    'credit': 0.0,
                    'analytic_distribution': analytic_distribution,
                }),
                (0, 0, {
                    'name': ref_text,
                    'account_id': self.model_id.prepaid_account_id.id,
                    'debit': 0.0,
                    'credit': amount,
                }),
            ],
            'is_terminated': bool(termination_reason),  # Set to True if this is a termination entry
        }
        
        try:
            move = self.env['account.move'].create(move_vals)
            move.action_post()
            
            # Update last recognition date
            self.last_recognition_date = move.date
            
            self.message_post(
                body=_('Recognition entry created successfully: %s', move.name),
                message_type='notification'
            )
            
        except Exception as e:
            self.message_post(
                body=_('Error creating recognition entry: %s', str(e)),
                message_type='notification'
            )
            return False
        
        # Check if completed
        if float_compare(self.remaining_amount, 0.0, precision_digits=2) <= 0:
            self.state = 'completed'
        
        return move

    def action_view_recognition_entries(self):
        """View recognition journal entries"""
        self.ensure_one()
        return {
            'name': _('Recognition Entries'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [
                ('prepaid_non_employee_record_id', '=', self.id),
                ('move_type', 'not in', ['in_invoice', 'in_receipt'])
            ],
            'context': {'default_prepaid_non_employee_record_id': self.id},
        }

    @api.model
    def _cron_monthly_recognition(self):
        """Cron job to post monthly recognition entries"""
        today = fields.Date.context_today(self)
        
        # Find records that need recognition
        records = self.search([
            ('state', '=', 'running'),
            ('end_date', '>=', today),
        ])
        
        for record in records:
            # Find draft moves that should be posted today
            moves_to_post = record.recognition_move_ids.filtered(
                lambda m: m.state == 'draft' and m.date <= today
            )
            
            if moves_to_post:
                moves_to_post.action_post()
                record.last_recognition_date = max(moves_to_post.mapped('date'))
                
                # Log the activity
                record.message_post(
                    body=_('Posted %d recognition entries automatically.', len(moves_to_post)),
                    message_type='notification'
                )
                
                # Check if completed
                if float_compare(record.remaining_amount, 0.0, precision_digits=2) <= 0:
                    record.state = 'completed'
                    record.message_post(
                        body=_('Prepaid recognition completed automatically.'),
                        message_type='notification'
                    )
