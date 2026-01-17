# -*- coding: utf-8 -*-

from datetime import datetime, timedelta
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_compare, float_is_zero
import logging

_logger = logging.getLogger(__name__)


class PrepaidEmployeeRecord(models.Model):
    _name = 'prepaid.employee.record'
    _description = 'Prepaid Employee Record'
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
    
    # Employee Information
    employee_id = fields.Many2one(
        'hr.employee',
        string='Employee',
        required=True,
        help="Employee for whom this prepaid cost is recorded"
    )
    department_id = fields.Many2one(
        'hr.department',
        string='Department',
        related='employee_id.department_id',
        store=True,
        readonly=True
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
        'prepaid_employee_record_id',
        string='Recognition Entries',
        readonly=True
    )
    filtered_recognition_move_ids = fields.One2many(
        'account.move',
        'prepaid_employee_record_id',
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

    @api.depends('employee_id', 'model_id', 'vendor_id', 'total_amount')
    def _compute_name(self):
        for record in self:
            if record.employee_id and record.model_id and record.vendor_id:
                record.name = f"{record.employee_id.name} - {record.model_id.name} - {record.vendor_id.name}"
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

    def _get_employee_project_analytic_account(self):
        """Get the analytic account from the employee's current project"""
        self.ensure_one()
        _logger.info(f"Getting analytic account for employee {self.employee_id.name if self.employee_id else 'None'}")
        
        if not self.employee_id:
            _logger.warning("No employee found")
            return False
            
        # Check if employee has current_project_id field
        if not hasattr(self.employee_id, 'current_project_id'):
            _logger.warning(f"Employee {self.employee_id.name} does not have current_project_id field")
            return False
            
        # Check if employee has a current project
        if not self.employee_id.current_project_id:
            _logger.warning(f"Employee {self.employee_id.name} does not have a current project assigned")
            return False
            
        current_project = self.employee_id.current_project_id
        _logger.info(f"Employee {self.employee_id.name} has current project: {current_project.name}")
        
        # Check if project has analytic account
        if not current_project.analytic_account_id:
            _logger.warning(f"Project {current_project.name} does not have an analytic account")
            return False
            
        analytic_account = current_project.analytic_account_id
        _logger.info(f"Found analytic account: {analytic_account.name} (ID: {analytic_account.id})")
        return analytic_account

    def _get_employee_active_assignment_analytic_account(self):
        """
        Get analytic account from employee's active assignment
        Searches for confirmed or done assignments that overlap with prepaid record dates
        """
        self.ensure_one()
        if not self.employee_id:
            return False
        
        _logger.info(f"Searching for active assignments for employee {self.employee_id.name} (ID: {self.employee_id.id})")
        
        # Search for active assignments for this employee
        active_assignments = self.env['employee.assignment'].search([
            ('assignment_lines.employee_id', '=', self.employee_id.id),
            ('state', 'in', ['confirmed', 'done']),
            ('start_date', '<=', self.end_date or fields.Date.context_today()),
            ('end_date', '>=', self.start_date or fields.Date.context_today()),
        ])
        
        _logger.info(f"Found {len(active_assignments)} active assignments for employee {self.employee_id.name}")
        
        if not active_assignments:
            _logger.info(f"No active assignments found for employee {self.employee_id.name}")
            return False
        
        # Get the most recent assignment (by start_date)
        latest_assignment = active_assignments.sorted('start_date', reverse=True)[0]
        
        if not latest_assignment.project_id or not latest_assignment.project_id.analytic_account_id:
            _logger.info(f"No analytic account found for assignment {latest_assignment.name}")
            return False
        
        analytic_account = latest_assignment.project_id.analytic_account_id
        _logger.info(f"Found analytic account {analytic_account.name} (ID: {analytic_account.id}) from assignment {latest_assignment.name}")
        
        return analytic_account

    def _get_employee_active_assignment_analytic_account_with_dates(self):
        """
        Get analytic account from employee's active assignment along with assignment date range
        Returns: (analytic_account, start_date, end_date) or (False, False, False)
        """
        self.ensure_one()
        if not self.employee_id:
            return False, False, False
        
        _logger.info(f"Searching for active assignments with dates for employee {self.employee_id.name} (ID: {self.employee_id.id})")
        
        # Search for active assignments for this employee
        active_assignments = self.env['employee.assignment'].search([
            ('assignment_lines.employee_id', '=', self.employee_id.id),
            ('state', 'in', ['confirmed', 'done']),
            ('start_date', '<=', self.end_date or fields.Date.context_today()),
            ('end_date', '>=', self.start_date or fields.Date.context_today()),
        ])
        
        _logger.info(f"Found {len(active_assignments)} active assignments for employee {self.employee_id.name}")
        
        if not active_assignments:
            _logger.info(f"No active assignments found for employee {self.employee_id.name}")
            return False, False, False
        
        # Get the most recent assignment (by start_date)
        latest_assignment = active_assignments.sorted('start_date', reverse=True)[0]
        
        if not latest_assignment.project_id or not latest_assignment.project_id.analytic_account_id:
            _logger.info(f"No analytic account found for assignment {latest_assignment.name}")
            return False, False, False
        
        analytic_account = latest_assignment.project_id.analytic_account_id
        assignment_start_date = latest_assignment.start_date
        assignment_end_date = latest_assignment.end_date
        
        _logger.info(f"Found analytic account {analytic_account.name} (ID: {analytic_account.id}) from assignment {latest_assignment.name}")
        _logger.info(f"Assignment date range: {assignment_start_date} to {assignment_end_date}")
        
        return analytic_account, assignment_start_date, assignment_end_date

    def action_fix_termination_entries(self):
        """Fix existing termination entries that don't have is_terminated field set"""
        self.ensure_one()
        
        _logger.info(f"Fixing termination entries for prepaid record: {self.name}")
        
        # Find all recognition moves that contain "Termination" in their ref
        termination_moves = self.recognition_move_ids.filtered(
            lambda m: m.move_type == 'entry' and 'Termination' in m.ref
        )
        
        updated_moves = 0
        for move in termination_moves:
            _logger.info(f"Processing termination move: {move.name}")
            
            # Check if the field exists and update the move to set is_terminated = True
            try:
                current_value = move.is_terminated
                _logger.info(f"Current is_terminated value for {move.name}: {current_value}")
                
                if not move.is_terminated:
                    move.write({'is_terminated': True})
                    updated_moves += 1
                    _logger.info(f"Set is_terminated=True for move {move.name}")
                else:
                    _logger.info(f"Move {move.name} already has is_terminated=True")
                    
            except AttributeError as e:
                _logger.error(f"is_terminated field does not exist on account.move: {e}")
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': _('Error'),
                        'message': _('is_terminated field does not exist on account.move model. Please update the module.'),
                        'type': 'error',
                    }
                }
        
        if updated_moves > 0:
            self.message_post(
                body=_('Fixed %d termination entries to exclude them from analytic account updates.', updated_moves),
                message_type='notification'
            )
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Success'),
                    'message': _('Fixed %d termination entries.', updated_moves),
                    'type': 'success',
                }
            }
        else:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Info'),
                    'message': _('No termination entries needed fixing.'),
                    'type': 'info',
                }
            }

    def action_remove_termination_analytic(self):
        """Manually remove analytic accounts from termination entries"""
        self.ensure_one()
        
        _logger.info(f"Manually removing analytic accounts from termination entries for prepaid record: {self.name}")
        
        # Find all recognition moves that contain "Termination" in their ref
        termination_moves = self.recognition_move_ids.filtered(
            lambda m: m.move_type == 'entry' and 'Termination' in m.ref
        )
        
        updated_lines = 0
        for move in termination_moves:
            _logger.info(f"Processing termination move: {move.name}")
            
            # Remove analytic accounts from all lines in this termination move
            lines_with_analytic = move.line_ids.filtered(
                lambda line: line.analytic_distribution
            )
            
            for line in lines_with_analytic:
                try:
                    _logger.info(f"Removing analytic account from termination line {line.name}")
                    line.write({'analytic_distribution': {}})
                    updated_lines += 1
                    _logger.info(f"Removed analytic account from termination line {line.name}")
                except Exception as e:
                    _logger.error(f"Failed to remove analytic account from termination line {line.name}: {e}")
        
        if updated_lines > 0:
            self.message_post(
                body=_('Manually removed analytic accounts from %d termination entry lines.', updated_lines),
                message_type='notification'
            )
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Success'),
                    'message': _('Removed analytic accounts from %d termination entry lines.', updated_lines),
                    'type': 'success',
                }
            }
        else:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Info'),
                    'message': _('No analytic accounts found in termination entries.'),
                    'type': 'info',
                }
            }


    @api.model
    def create(self, vals):
        """Override create to automatically assign analytic account from active assignments"""
        _logger.info(f"Creating prepaid record with vals: {vals}")
        
        # Create the record first
        record = super().create(vals)
        
        # Try to assign analytic account from active assignments
        try:
            analytic_account, assignment_start_date, assignment_end_date = record._get_employee_active_assignment_analytic_account_with_dates()
            if analytic_account:
                record.write({'analytic_account_id': analytic_account.id})
                _logger.info(f"Auto-assigned analytic account {analytic_account.name} to prepaid record {record.name}")
                
                # Also update existing journal entries if any exist, but only for dates within assignment range
                if record.recognition_move_ids:
                    updated_lines = record._update_journal_entries_with_analytic_account(
                        analytic_account, 
                        project_start_date=assignment_start_date, 
                        project_end_date=assignment_end_date
                    )
                    _logger.info(f"Updated {updated_lines} journal entry lines with analytic account for assignment date range {assignment_start_date} to {assignment_end_date}")
            else:
                _logger.info(f"No active assignment found for employee {record.employee_id.name}, no analytic account assigned")
        except Exception as e:
            _logger.error(f"Error auto-assigning analytic account to prepaid record {record.name}: {e}")
        
        return record

    @api.onchange('employee_id')
    def _onchange_employee_id(self):
        """Set analytic account when employee is selected"""
        if self.employee_id:
            # First try to get from active assignments
            assignment_analytic_account = self._get_employee_active_assignment_analytic_account()
            if assignment_analytic_account:
                self.analytic_account_id = assignment_analytic_account
            else:
                # Fallback to current project
                project_analytic_account = self._get_employee_project_analytic_account()
                if project_analytic_account:
                    self.analytic_account_id = project_analytic_account
                else:
                    self.analytic_account_id = False

    def update_existing_journal_entries_analytic_accounts(self):
        """Update existing journal entries (both draft and posted) with analytic accounts"""
        self.ensure_one()
        
        _logger.info(f"Updating journal entries for prepaid record: {self.name}")
        
        # Try to get analytic account from active assignments with date range
        analytic_account, assignment_start_date, assignment_end_date = self._get_employee_active_assignment_analytic_account_with_dates()
        
        if not analytic_account:
            # Fallback to project analytic account
            analytic_account = self._get_employee_project_analytic_account()
            assignment_start_date = None
            assignment_end_date = None
            
        if not analytic_account:
            error_message = _('No analytic account found for employee %s. Please ensure:') % self.employee_id.name
            error_message += '\n1. Employee has an active assignment'
            error_message += '\n2. The assignment project has an analytic account configured'
            error_message += '\n3. The assignment is confirmed or done'
            
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('No Project Analytic Account'),
                    'message': error_message,
                    'type': 'warning',
                }
            }
        
        # Find all recognition moves (excluding vendor bills)
        recognition_moves = self.filtered_recognition_move_ids
        
        if not recognition_moves:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('No Recognition Entries'),
                    'message': _('No recognition entries found for this prepaid record'),
                    'type': 'info',
                }
            }
        
        # Use the direct method to update journal entries with date filtering
        updated_count = self._update_journal_entries_with_analytic_account(
            analytic_account, 
            project_start_date=assignment_start_date, 
            project_end_date=assignment_end_date
        )
        
        # Verify the updates were actually applied
        verification_count = self._verify_analytic_account_updates(analytic_account)
        
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Analytic Account Updated'),
                'message': _('Successfully updated %d journal entry lines with analytic account %s. Verified: %d lines have analytic accounts.') % 
                          (updated_count, analytic_account.name, verification_count),
                'type': 'success',
            }
        }

    @api.model
    def action_update_all_analytic_accounts(self):
        """Update analytic accounts for all prepaid records"""
        _logger.info("Starting update of all analytic accounts for prepaid records")
        records = self.search([])
        _logger.info(f"Found {len(records)} total records to check")
        updated_count = 0

        for record in records:
            _logger.info(f"Checking record {record.name} (ID: {record.id})")
            # Update analytic account from employee's current project
            project_analytic_account = record._get_employee_project_analytic_account()
            if project_analytic_account and record.analytic_account_id != project_analytic_account:
                record.write({'analytic_account_id': project_analytic_account.id})
                updated_count += 1
                _logger.info(f"Updated analytic account for record {record.name}")

        _logger.info(f"Update all analytic accounts completed. Updated {updated_count} records")
        # Show result
        if updated_count > 0:
            raise UserError(f'Updated {updated_count} records with analytic accounts. Please refresh the records to see the changes.')
        else:
            raise UserError('No records needed analytic account updates.')

    @api.model
    def update_prepaid_records_for_assignment(self, employee_ids, project_id, start_date, end_date, action_type='assign'):
        """
        Update prepaid records for employees based on assignment dates
        Called from manpower management when assignments are created or completed
        
        Args:
            employee_ids: List of employee IDs
            project_id: Project ID (for getting analytic account)
            start_date: Assignment start date
            end_date: Assignment end date
            action_type: 'assign' or 'unassign'
        """
        _logger.info(f"Updating prepaid records for assignment: employees={employee_ids}, project={project_id}, dates={start_date} to {end_date}, action={action_type}")
        
        if not employee_ids or not project_id:
            _logger.warning("No employee IDs or project ID provided for prepaid record update")
            return 0
        
        # Get the project's analytic account
        project = self.env['manpower.project'].browse(project_id)
        if not project:
            _logger.warning(f"Project {project_id} not found")
            return 0
            
        if not project.analytic_account_id:
            _logger.warning(f"No analytic account found for project {project.name} (ID: {project_id})")
            return 0
        
        analytic_account = project.analytic_account_id
        _logger.info(f"Using analytic account: {analytic_account.name} (ID: {analytic_account.id})")
        
        # Debug: Check what prepaid records exist for these employees
        all_prepaid_records = self.search([('employee_id', 'in', employee_ids)])
        _logger.info(f"Total prepaid records for employees {employee_ids}: {len(all_prepaid_records)}")
        
        for record in all_prepaid_records:
            _logger.info(f"Prepaid record {record.name}: employee={record.employee_id.id}, state={record.state}, dates={record.start_date} to {record.end_date}")
        
        # Find prepaid records for these employees that overlap with assignment dates
        prepaid_records = self.search([
            ('employee_id', 'in', employee_ids),
            ('state', 'in', ['running', 'paused', 'completed' , 'stopped']),  # Active and completed records
            ('start_date', '<=', end_date),  # Prepaid record starts before assignment ends
            ('end_date', '>=', start_date),  # Prepaid record ends after assignment starts
        ])
        
        _logger.info(f"Found {len(prepaid_records)} prepaid records to update (after filtering by state and dates)")
        
        updated_count = 0
        for record in prepaid_records:
            _logger.info(f"Processing prepaid record: {record.name} (ID: {record.id})")
            
            # Update the analytic account on the record
            if record.analytic_account_id != analytic_account:
                record.write({'analytic_account_id': analytic_account.id})
                _logger.info(f"Updated analytic account for record {record.name}")
            
            # Update existing journal entries with analytic account (only within project date range)
            try:
                # Directly update journal entries with the provided analytic account
                updated_lines = record._update_journal_entries_with_analytic_account(
                    analytic_account, 
                    project_start_date=start_date, 
                    project_end_date=end_date
                )
                if updated_lines > 0:
                    updated_count += 1
                    _logger.info(f"Updated {updated_lines} journal entry lines for record {record.name}")
            except Exception as e:
                _logger.error(f"Error updating journal entries for record {record.name}: {e}")
        
        _logger.info(f"Completed updating {updated_count} prepaid records for assignment")
        return updated_count

    def _update_journal_entries_with_analytic_account(self, analytic_account, project_start_date=None, project_end_date=None):
        """
        Update journal entries with a specific analytic account
        This method directly updates journal entries without relying on employee's current project
        Only updates entries within the project date range if provided
        """
        self.ensure_one()
        
        # Find all recognition moves (excluding vendor bills) - use base field instead of computed
        recognition_moves = self.recognition_move_ids.filtered(
            lambda m: m.move_type not in ['in_invoice', 'in_receipt']
        )
        
        # Filter by project date range if provided
        if project_start_date and project_end_date:
            recognition_moves = recognition_moves.filtered(
                lambda m: project_start_date <= m.date <= project_end_date
            )
            _logger.info(f"Filtered to {len(recognition_moves)} recognition moves within project date range {project_start_date} to {project_end_date}")
        
        # Exclude terminated moves
        non_terminated_moves = recognition_moves.filtered(lambda m: not m.is_terminated)
        terminated_moves = recognition_moves.filtered(lambda m: m.is_terminated)
        
        if terminated_moves:
            _logger.info(f"Found {len(terminated_moves)} terminated moves - these will be excluded from updates")
            for move in terminated_moves:
                _logger.info(f"Excluded terminated move: {move.name} (ref: {move.ref})")
        
        _logger.info(f"Found {len(non_terminated_moves)} non-terminated recognition moves for prepaid record {self.name}")
        
        if not non_terminated_moves:
            _logger.info(f"No non-terminated recognition entries found for prepaid record {self.name}")
            return 0
        
        updated_lines = 0
        analytic_distribution = {str(analytic_account.id): 100.0}
        
        for move in non_terminated_moves:
            _logger.info(f"Processing move {move.name} (state: {move.state}, date: {move.date}, is_terminated: {move.is_terminated})")
            
            # Update expense lines (debit > 0) with analytic account
            expense_lines = move.line_ids.filtered(
                lambda line: line.debit > 0 and line.account_id == self.model_id.expense_account_id
            )
            
            _logger.info(f"Found {len(expense_lines)} expense lines in move {move.name}")
            
            for line in expense_lines:
                try:
                    _logger.info(f"Updating line {line.name} with analytic account {analytic_account.name}")
                    line.write({'analytic_distribution': analytic_distribution})
                    updated_lines += 1
                    _logger.info(
                        f"Updated analytic account for line {line.name} in move {move.name} "
                        f"(state: {move.state}) for prepaid record {self.name}"
                    )
                except Exception as e:
                    _logger.error(
                        f"Failed to update analytic account for line {line.name} in move {move.name}: {e}"
                    )
        
        _logger.info(
            f"Updated {updated_lines} journal entry lines with analytic account "
            f"{analytic_account.name} for prepaid record {self.name}"
        )
        
        return updated_lines

    def _verify_analytic_account_updates(self, analytic_account):
        """
        Verify that analytic accounts were actually applied to journal entries
        """
        self.ensure_one()
        
        # Find all recognition moves (excluding vendor bills)
        recognition_moves = self.filtered_recognition_move_ids
        
        if not recognition_moves:
            return 0
        
        verified_count = 0
        analytic_account_id_str = str(analytic_account.id)
        
        for move in recognition_moves:
            # Check expense lines (debit > 0) for analytic account
            expense_lines = move.line_ids.filtered(
                lambda line: line.debit > 0 and line.account_id == self.model_id.expense_account_id
            )
            
            for line in expense_lines:
                if (line.analytic_distribution and 
                    analytic_account_id_str in line.analytic_distribution):
                    verified_count += 1
                    _logger.info(
                        f"VERIFIED: Line {line.name} in move {move.name} has analytic account {analytic_account.name}"
                    )
                else:
                    _logger.warning(
                        f"NOT VERIFIED: Line {line.name} in move {move.name} does not have analytic account {analytic_account.name}. "
                        f"Current distribution: {line.analytic_distribution}"
                    )
        
        _logger.info(f"Verification complete: {verified_count} lines verified with analytic account {analytic_account.name}")
        return verified_count

    def _remove_analytic_account_from_journal_entries(self):
        """
        Remove analytic accounts from journal entries
        This method removes analytic accounts from all journal entry lines
        """
        self.ensure_one()
        
        _logger.info(f"Removing analytic accounts from journal entries for prepaid record: {self.name}")
        
        # Find all recognition moves (excluding vendor bills)
        recognition_moves = self.filtered_recognition_move_ids
        
        if not recognition_moves:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('No Recognition Entries'),
                    'message': _('No recognition entries found for this prepaid record'),
                    'type': 'info',
                }
            }
        
        updated_lines = 0
        
        for move in recognition_moves:
            # Remove analytic accounts from all lines
            lines_with_analytic = move.line_ids.filtered(
                lambda line: line.analytic_distribution
            )
            
            for line in lines_with_analytic:
                try:
                    line.write({'analytic_distribution': {}})
                    updated_lines += 1
                    _logger.info(
                        f"Removed analytic account from line {line.name} in move {move.name} "
                        f"(state: {move.state}) for prepaid record {self.name}"
                    )
                except Exception as e:
                    _logger.error(
                        f"Failed to remove analytic account from line {line.name} in move {move.name}: {e}"
                    )
        
        _logger.info(
            f"Removed analytic accounts from {updated_lines} journal entry lines "
            f"for prepaid record {self.name}"
        )
        
        # Clear the analytic account on the record
        if self.analytic_account_id:
            self.write({'analytic_account_id': False})
        
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Analytic Accounts Removed'),
                'message': _('Successfully removed analytic accounts from %d journal entry lines') % updated_lines,
                'type': 'success',
            }
        }

    def _remove_analytic_account_from_journal_entries_internal(self, project_start_date=None, project_end_date=None):
        """
        Internal method to remove analytic accounts from journal entries (returns count)
        Only removes from entries within the project date range if provided
        """
        self.ensure_one()
        
        _logger.info(f"Removing analytic accounts from journal entries for prepaid record: {self.name}")
        
        # Find all recognition moves (excluding vendor bills) - use base field instead of computed
        recognition_moves = self.recognition_move_ids.filtered(
            lambda m: m.move_type not in ['in_invoice', 'in_receipt']
        )
        
        # Filter by project date range if provided
        if project_start_date and project_end_date:
            recognition_moves = recognition_moves.filtered(
                lambda m: project_start_date <= m.date <= project_end_date
            )
            _logger.info(f"Filtered to {len(recognition_moves)} recognition moves within project date range {project_start_date} to {project_end_date}")
        
        # Exclude terminated moves
        non_terminated_moves = recognition_moves.filtered(lambda m: not m.is_terminated)
        terminated_moves = recognition_moves.filtered(lambda m: m.is_terminated)
        
        if terminated_moves:
            _logger.info(f"Found {len(terminated_moves)} terminated moves - these will be excluded from removal")
            for move in terminated_moves:
                _logger.info(f"Excluded terminated move: {move.name} (ref: {move.ref})")
        
        _logger.info(f"Found {len(non_terminated_moves)} non-terminated recognition moves for prepaid record {self.name}")
        
        if not non_terminated_moves:
            _logger.info(f"No non-terminated recognition entries found for prepaid record {self.name}")
            return 0
        
        updated_lines = 0
        
        for move in non_terminated_moves:
            _logger.info(f"Processing move {move.name} (state: {move.state}, date: {move.date}, is_terminated: {move.is_terminated})")
            
            # Remove analytic accounts from all lines
            lines_with_analytic = move.line_ids.filtered(
                lambda line: line.analytic_distribution
            )
            
            _logger.info(f"Found {len(lines_with_analytic)} lines with analytic accounts in move {move.name}")
            
            for line in lines_with_analytic:
                try:
                    _logger.info(f"Removing analytic account from line {line.name}")
                    line.write({'analytic_distribution': {}})
                    updated_lines += 1
                    _logger.info(
                        f"Removed analytic account from line {line.name} in move {move.name} "
                        f"(state: {move.state}) for prepaid record {self.name}"
                    )
                except Exception as e:
                    _logger.error(
                        f"Failed to remove analytic account from line {line.name} in move {move.name}: {e}"
                    )
        
        _logger.info(
            f"Removed analytic accounts from {updated_lines} journal entry lines "
            f"for prepaid record {self.name}"
        )
        
        # Clear the analytic account on the record
        if self.analytic_account_id:
            _logger.info(f"Clearing analytic account from prepaid record {self.name}")
            self.write({'analytic_account_id': False})
        
        return updated_lines

    def action_remove_analytic_accounts(self):
        """Public method to remove analytic accounts from journal entries"""
        return self._remove_analytic_account_from_journal_entries()

    def action_view_journal_entries_with_analytic(self):
        """View journal entries with their analytic account details"""
        self.ensure_one()
        
        # Find all recognition moves (excluding vendor bills)
        recognition_moves = self.filtered_recognition_move_ids
        
        if not recognition_moves:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('No Recognition Entries'),
                    'message': _('No recognition entries found for this prepaid record'),
                    'type': 'info',
                }
            }
        
        # Create a detailed view of journal entries with analytic accounts
        analytic_details = []
        for move in recognition_moves:
            for line in move.line_ids:
                if line.debit > 0:  # Expense lines
                    analytic_info = "None"
                    if line.analytic_distribution:
                        analytic_accounts = []
                        for analytic_id, percentage in line.analytic_distribution.items():
                            analytic_account = self.env['account.analytic.account'].browse(int(analytic_id))
                            analytic_accounts.append(f"{analytic_account.name} ({percentage}%)")
                        analytic_info = ", ".join(analytic_accounts)
                    
                    analytic_details.append({
                        'move_name': move.name,
                        'line_name': line.name,
                        'account': line.account_id.name,
                        'debit': line.debit,
                        'analytic_accounts': analytic_info,
                        'move_state': move.state,
                        'move_date': move.date,
                    })
        
        # Show the details in a notification
        if analytic_details:
            message = "Journal Entry Analytic Account Details:\n\n"
            for detail in analytic_details:
                message += f"Move: {detail['move_name']} ({detail['move_state']})\n"
                message += f"Line: {detail['line_name']}\n"
                message += f"Account: {detail['account']}\n"
                message += f"Debit: {detail['debit']}\n"
                message += f"Analytic Accounts: {detail['analytic_accounts']}\n"
                message += f"Date: {detail['move_date']}\n\n"
            
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Journal Entry Analytic Details'),
                    'message': message,
                    'type': 'info',
                }
            }
        else:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('No Expense Lines'),
                    'message': _('No expense lines found in recognition entries'),
                    'type': 'info',
                }
            }

    @api.model
    def remove_prepaid_records_analytic_accounts(self, employee_ids, start_date, end_date):
        """
        Remove analytic accounts from prepaid records for employees
        Called from manpower management when assignments are reset to draft
        
        Args:
            employee_ids: List of employee IDs
            start_date: Assignment start date
            end_date: Assignment end date
        """
        _logger.info(f"Removing analytic accounts from prepaid records: employees={employee_ids}, dates={start_date} to {end_date}")
        
        if not employee_ids:
            _logger.warning("No employee IDs provided for prepaid record update")
            return 0
        
        # Debug: Check what prepaid records exist for these employees
        all_prepaid_records = self.search([('employee_id', 'in', employee_ids)])
        _logger.info(f"Total prepaid records for employees {employee_ids}: {len(all_prepaid_records)}")
        
        for record in all_prepaid_records:
            _logger.info(f"Prepaid record {record.name}: employee={record.employee_id.id}, state={record.state}, dates={record.start_date} to {record.end_date}")
        
        # Find prepaid records for these employees that overlap with assignment dates
        prepaid_records = self.search([
            ('employee_id', 'in', employee_ids),
            ('state', 'in', ['running', 'stopped', 'completed']),  # Active and completed records
            ('start_date', '<=', end_date),  # Prepaid record starts before assignment ends
            ('end_date', '>=', start_date),  # Prepaid record ends after assignment starts
        ])
        
        _logger.info(f"Found {len(prepaid_records)} prepaid records to update (after filtering by state and dates)")
        
        updated_count = 0
        for record in prepaid_records:
            _logger.info(f"Processing prepaid record: {record.name} (ID: {record.id})")
            
            # Clear the analytic account on the record
            if record.analytic_account_id:
                record.write({'analytic_account_id': False})
                _logger.info(f"Cleared analytic account for record {record.name}")
            
            # Remove analytic accounts from existing journal entries (only within project date range)
            try:
                # Use the internal method that returns a count
                updated_lines = record._remove_analytic_account_from_journal_entries_internal(
                    project_start_date=start_date,
                    project_end_date=end_date
                )
                if updated_lines > 0:
                    updated_count += 1
                    _logger.info(f"Removed analytic accounts from {updated_lines} journal entry lines for record {record.name}")
            except Exception as e:
                _logger.error(f"Error removing analytic accounts from journal entries for record {record.name}: {e}")
        
        _logger.info(f"Completed removing analytic accounts from {updated_count} prepaid records")
        return updated_count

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
            'context': {'default_prepaid_record_id': self.id},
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
            
            # Get analytic account for expense line - only if within assignment date range
            analytic_distribution = {}
            
            # Check if this entry date falls within any active assignment
            analytic_account, assignment_start_date, assignment_end_date = self._get_employee_active_assignment_analytic_account_with_dates()
            
            if analytic_account and assignment_start_date and assignment_end_date:
                # Only assign analytic account if the entry date falls within assignment range
                if assignment_start_date <= recognition_date <= assignment_end_date:
                    analytic_distribution = {str(analytic_account.id): 100.0}
                    _logger.info(f"Assigning analytic account {analytic_account.name} to entry for {recognition_date} (within assignment range {assignment_start_date} to {assignment_end_date})")
                else:
                    _logger.info(f"Entry date {recognition_date} is outside assignment range {assignment_start_date} to {assignment_end_date} - no analytic account assigned")
            else:
                # Fallback to project analytic account if no assignment found
                project_analytic_account = self._get_employee_project_analytic_account()
                if project_analytic_account:
                    analytic_distribution = {str(project_analytic_account.id): 100.0}
                    _logger.info(f"Using fallback project analytic account {project_analytic_account.name} for entry {recognition_date}")
            
            move_vals = {
                'move_type': 'entry',
                'date': recognition_date,
                'journal_id': self.model_id.journal_id.id,
                'ref': f"Prepaid Recognition: {self.name} - Month {month + 1}",
                'prepaid_employee_record_id': self.id,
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
        
        # Get analytic account for expense line - only if within assignment date range
        analytic_distribution = {}
        entry_date = fields.Date.context_today(self)
        
        # Check if this entry date falls within any active assignment
        analytic_account, assignment_start_date, assignment_end_date = self._get_employee_active_assignment_analytic_account_with_dates()
        
        if analytic_account and assignment_start_date and assignment_end_date:
            # Only assign analytic account if the entry date falls within assignment range
            if assignment_start_date <= entry_date <= assignment_end_date:
                analytic_distribution = {str(analytic_account.id): 100.0}
                _logger.info(f"Assigning analytic account {analytic_account.name} to entry for {entry_date} (within assignment range {assignment_start_date} to {assignment_end_date})")
            else:
                _logger.info(f"Entry date {entry_date} is outside assignment range {assignment_start_date} to {assignment_end_date} - no analytic account assigned")
        else:
            # Fallback to project analytic account if no assignment found
            project_analytic_account = self._get_employee_project_analytic_account()
            if project_analytic_account:
                analytic_distribution = {str(project_analytic_account.id): 100.0}
                _logger.info(f"Using fallback project analytic account {project_analytic_account.name} for entry {entry_date}")
        
        move_vals = {
            'move_type': 'entry',
            'date': fields.Date.context_today(self),
            'journal_id': self.model_id.journal_id.id,
            'ref': ref_text,
            'prepaid_employee_record_id': self.id,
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
                ('prepaid_employee_record_id', '=', self.id),
                ('move_type', 'not in', ['in_invoice', 'in_receipt'])
            ],
            'context': {'default_prepaid_record_id': self.id},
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

    def action_test_recognition(self):
        """Manual test method to create recognition entry"""
        self.ensure_one()
        if self.state == 'running':
            self._create_recognition_entry()
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Success',
                    'message': 'Recognition entry created successfully.',
                    'type': 'success',
                }
            }
        else:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Warning',
                    'message': 'Cannot create recognition entry. Record must be in running state.',
                    'type': 'warning',
                }
            }

    def action_post_future_entries(self):
        """Manual method to post all future recognition entries"""
        self.ensure_one()
        if self.state != 'running':
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Warning',
                    'message': 'Record must be in running state.',
                    'type': 'warning',
                }
            }
        
        # Post all draft moves
        draft_moves = self.recognition_move_ids.filtered(lambda m: m.state == 'draft')
        if draft_moves:
            draft_moves.action_post()
            self.last_recognition_date = max(draft_moves.mapped('date'))
            
            # Check if completed
            if float_compare(self.remaining_amount, 0.0, precision_digits=2) <= 0:
                self.state = 'completed'
            
            self.message_post(
                body=_('Posted %d future recognition entries.', len(draft_moves)),
                message_type='notification'
            )
            
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Success',
                    'message': f'Posted {len(draft_moves)} recognition entries.',
                    'type': 'success',
                }
            }
        else:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Info',
                    'message': 'No draft entries to post.',
                    'type': 'info',
                }
            }

    def action_reset_recognition_entries(self):
        """Reset recognition entries for records with over-recognition issues"""
        self.ensure_one()
        if self.state in ['completed', 'cancelled']:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Warning',
                    'message': 'Cannot reset completed or cancelled records.',
                    'type': 'warning',
                }
            }
        
        # Cancel all draft moves
        draft_moves = self.recognition_move_ids.filtered(lambda m: m.state == 'draft')
        if draft_moves:
            draft_moves.button_cancel()
        
        # Reset recognition tracking
        self.last_recognition_date = False
        
        self.message_post(
            body=_('Reset recognition entries. Ready to recreate.'),
            message_type='notification'
        )
        
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Success',
                'message': 'Recognition entries reset successfully.',
                'type': 'success',
            }
        }

    def action_recreate_recognition_entries(self):
        """Recreate recognition entries for existing records"""
        self.ensure_one()
        if self.state in ['completed', 'cancelled']:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Warning',
                    'message': 'Cannot recreate entries for completed or cancelled records.',
                    'type': 'warning',
                }
            }
        
        # First reset existing entries
        self.action_reset_recognition_entries()
        
        # Then create new ones
        result = self._create_all_recognition_entries()
        
        if result:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Success',
                    'message': 'Recognition entries recreated successfully.',
                    'type': 'success',
                }
            }
        else:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Error',
                    'message': 'Failed to recreate recognition entries. Check configuration.',
                    'type': 'danger',
                }
            }

    def action_fix_over_recognition(self):
        """Simple method to fix over-recognition issues"""
        self.ensure_one()
        _logger.info(f"Fixing over-recognition for record {self.name} (ID: {self.id})")
        _logger.info(f"Current state: {self.state}, Recognized: {self.recognized_amount}, Total: {self.total_amount}")
        
        if self.state == 'cancelled':
            _logger.warning(f"Cannot fix cancelled record {self.name}")
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Warning',
                    'message': 'Cannot fix cancelled records.',
                    'type': 'warning',
                }
            }
        
        # Check if there's an over-recognition issue
        if self.recognized_amount > self.total_amount:
            _logger.info(f"Over-recognition detected for record {self.name}. Resetting entries...")
            # Reset and recreate entries
            self.action_reset_recognition_entries()
            _logger.info(f"Creating new recognition entries for record {self.name}")
            result = self._create_all_recognition_entries()
            
            if result:
                _logger.info(f"Successfully fixed over-recognition for record {self.name}")
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': 'Success',
                        'message': 'Over-recognition issue fixed successfully!',
                        'type': 'success',
                    }
                }
            else:
                _logger.error(f"Failed to fix over-recognition for record {self.name}")
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': 'Error',
                        'message': 'Failed to fix over-recognition. Check configuration.',
                        'type': 'danger',
                    }
                }
        else:
            _logger.info(f"No over-recognition issue found for record {self.name}")
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Info',
                    'message': 'No over-recognition issue found.',
                    'type': 'info',
                }
            }

    @api.model
    def action_test_cron_recognition(self):
        """Manual test method to run the cron recognition logic"""
        self._cron_monthly_recognition()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Success',
                'message': 'Cron recognition job executed successfully.',
                'type': 'success',
            }
        }

    @api.model
    def action_fix_all_over_recognition(self):
        """Fix all over-recognition issues across all records"""
        _logger.info("Starting fix all over-recognition process")
        records = self.search([])
        _logger.info(f"Found {len(records)} total records to check")
        fixed_count = 0

        for record in records:
            _logger.info(f"Checking record {record.name} (ID: {record.id}) - Recognized: {record.recognized_amount}, Total: {record.total_amount}")
            # Check if there's over-recognition
            if record.recognized_amount > record.total_amount:
                _logger.info(f"Over-recognition found in record {record.name}. Fixing...")
                # Cancel draft moves
                draft_moves = record.recognition_move_ids.filtered(lambda m: m.state == 'draft')
                if draft_moves:
                    _logger.info(f"Cancelling {len(draft_moves)} draft moves for record {record.name}")
                    draft_moves.button_cancel()
                
                # Reset tracking
                record.last_recognition_date = False
                fixed_count += 1
                _logger.info(f"Fixed record {record.name}")

        _logger.info(f"Fix all over-recognition completed. Fixed {fixed_count} records")
        # Show result
        if fixed_count > 0:
            raise UserError(f'Fixed {fixed_count} records with over-recognition issues. Please refresh the records to see the changes.')
        else:
            raise UserError('No over-recognition issues found.')

