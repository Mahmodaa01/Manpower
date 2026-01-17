import logging
_logger = logging.getLogger(__name__)
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError

class EmployeeAssignment(models.Model):
    _name = 'employee.assignment'
    _description = 'Employee Assignment'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'start_date desc'
    _rec_name = 'name'

    name = fields.Char(string='Assignment Name', required=True, copy=False, readonly=True, default=lambda self: _('New'), tracking=True)
    partner_id = fields.Many2one('res.partner', string='Client', required=True, readonly=True, domain=[('is_company', '=', True)], tracking=True)
    project_id = fields.Many2one('manpower.project', string='Project', readonly=True,domain=[('state', 'in', ['draft', 'active'])], tracking=True)
    product_id = fields.Many2one('product.product', string='Service Product', domain=[('type', '=', 'service')], required=True, tracking=True)
    overtime_product_id = fields.Many2one('product.product', string='Overtime Product', domain=[('type', '=', 'service')], required=True, tracking=True)
    start_date = fields.Date(string='Start Date', required=True, default=fields.Date.today, tracking=True)
    end_date = fields.Date(string='End Date', required=True, tracking=True)

    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Confirmed'),
        ('done', 'Done')
    ], string='Status', default='draft', required=True, tracking=True)
    invoice_id = fields.Many2one('account.move', string='Invoice', readonly=True, tracking=True)
    invoice_created = fields.Boolean(string='Invoice Created', default=False, tracking=True)
    assignment_lines = fields.One2many('employee.assignment.line', 'assignment_id', string='Assignment Lines')
    
    # Computed fields
    duration_days = fields.Integer(string='Duration (Days)', compute='_compute_duration', store=True, tracking=True)
    attended_amount = fields.Monetary(string='Attended Amount', compute='_compute_attended_amount', store=True, tracking=True)
    overtime_amount = fields.Monetary(string='Overtime Amount', compute='_compute_overtime_amount', store=True, tracking=True)
    total_amount = fields.Monetary(string='Total Amount', compute='_compute_total_amount', store=True, tracking=True)
    currency_id = fields.Many2one('res.currency', string='Currency', default=lambda self: self.env.company.currency_id)
    
    total_attended_hours = fields.Float(string='Total Attended Hours', compute='_compute_total_hours', store=True)
    total_overtime_hours = fields.Float(string='Total Overtime Hours', compute='_compute_total_hours', store=True)
    
    
    
    
    @api.depends('assignment_lines.attended_hours', 'assignment_lines.overtime_hours')
    def _compute_total_hours(self):
        for rec in self:
            rec.total_attended_hours = sum(line.attended_hours for line in rec.assignment_lines)
            rec.total_overtime_hours = sum(line.overtime_hours for line in rec.assignment_lines)
    
    @api.model
    def create(self, vals):
        if vals.get('name', _('New')) == _('New'):
            vals['name'] = self.env['ir.sequence'].next_by_code('project.assignment.sequence') or _('New')
        return super(EmployeeAssignment, self).create(vals)

    def unlink(self):
        for rec in self:
            if rec.state in ['confirmed', 'done']:
                raise ValidationError(_('Cannot delete assignment "%s" with active state "%s".') % (rec.name, rec.state))
        return super().unlink()
    
    @api.depends('start_date', 'end_date')
    def _compute_duration(self):
        for rec in self:
            if rec.start_date and rec.end_date:
                delta = rec.end_date - rec.start_date
                rec.duration_days = delta.days + 1
            else:
                rec.duration_days = 0

    @api.depends('total_attended_hours', 'product_id')
    def _compute_attended_amount(self):
        for rec in self:
            hours = fields.float_round(rec.total_attended_hours, precision_digits=2)
            price = rec.product_id.list_price or 0.0
            rec.attended_amount = fields.float_round(hours * price, precision_digits=2)
            # rec.attended_amount = rec.total_attended_hours * rec.product_id.list_price    

    @api.depends('total_overtime_hours', 'overtime_product_id')
    def _compute_overtime_amount(self):
        for rec in self:
            overtime_hours = fields.float_round(rec.total_overtime_hours, precision_digits=2)
            overtime_price = rec.overtime_product_id.list_price or 0.0
            rec.overtime_amount = fields.float_round(overtime_hours * overtime_price, precision_digits=2)
            # rec.overtime_amount = rec.total_overtime_hours * rec.overtime_product_id.list_price

    @api.depends('assignment_lines.attended_hours', 'assignment_lines.overtime_hours', 'currency_id', 'attended_amount', 'overtime_amount')
    def _compute_total_amount(self):
        for rec in self:
            rec.total_amount = rec.attended_amount + rec.overtime_amount

    @api.constrains('start_date', 'end_date')
    def _check_dates(self):
        for rec in self:
            if rec.start_date and rec.end_date:
                if rec.start_date > rec.end_date:
                    raise ValidationError(_('Start date cannot be after end date.'))
    
    def action_confirm(self):
        """Confirm the assignment and update employee status"""
        for rec in self:
            if rec.state == 'draft':
                try:
                    # First, update the state
                    rec.write({'state': 'confirmed'})
                    
                    # Update employee assignments
                    rec._update_employee_assignments()
                    
                    # Update prepaid employee cost records with analytic account
                    try:
                        rec._update_prepaid_records_for_assignment()
                    except Exception as e:
                        _logger.error(f"Error updating prepaid records for assignment {rec.name}: {e}")
                        # Continue with confirmation even if prepaid records update fails
                    
                    # Update deferred expense journal entries with analytic accounts
                    try:
                        rec._update_deferred_expense_analytic_accounts()
                    except Exception as e:
                        _logger.error(f"Error updating deferred expenses for assignment {rec.name}: {e}")
                        # Continue with confirmation even if deferred expense update fails
                        
                except Exception as e:
                    _logger.error(f"Error confirming assignment {rec.name}: {e}")
                    # Rollback the state change if there was an error
                    try:
                        rec.write({'state': 'draft'})
                    except:
                        pass
                    raise ValidationError(_('Error confirming assignment: %s') % str(e))
    
    def _update_employee_assignments(self):
        """Update employee current project assignments after state change"""
        for rec in self:
            try:
                if hasattr(rec, 'assignment_lines') and rec.assignment_lines:
                    for line in rec.assignment_lines:
                        if line.employee_id and rec.project_id:
                            line.employee_id.write({'current_project_id': rec.project_id.id})
            except Exception as e:
                _logger.error(f"Error updating employee assignments for assignment {rec.name}: {e}")
    
    def _clear_employee_assignments(self):
        """Clear employee current project assignments"""
        for rec in self:
            try:
                if hasattr(rec, 'assignment_lines') and rec.assignment_lines:
                    for line in rec.assignment_lines:
                        if line.employee_id:
                            line.employee_id.write({'current_project_id': False})
            except Exception as e:
                _logger.error(f"Error clearing employee assignments for assignment {rec.name}: {e}")

    def _update_prepaid_records_for_assignment(self):
        """Update prepaid employee cost records when assignment is confirmed"""
        import logging
        logger = logging.getLogger(__name__)
        
        for rec in self:
            logger.info(f"=== UPDATING PREPAID RECORDS FOR ASSIGNMENT {rec.name} ===")
            try:
                logger.info(f"Project ID exists: {bool(rec.project_id)}")
                logger.info(f"Assignment lines exist: {hasattr(rec, 'assignment_lines')}")
                logger.info(f"Assignment lines count: {len(rec.assignment_lines) if rec.assignment_lines else 0}")
                
                if rec.project_id and hasattr(rec, 'assignment_lines') and rec.assignment_lines:
                    # Get employee IDs from assignment lines
                    employee_ids = [line.employee_id.id for line in rec.assignment_lines if line.employee_id]
                    logger.info(f"Employee IDs: {employee_ids}")
                    
                    if employee_ids:
                        logger.info(f"Updating prepaid records for assignment {rec.name}: employees={employee_ids}, project={rec.project_id.id}")
                        logger.info(f"Assignment dates: {rec.start_date} to {rec.end_date}")
                        
                        # Call the prepaid record update method
                        prepaid_model = self.env['prepaid.employee.record']
                        logger.info(f"Calling prepaid_model.update_prepaid_records_for_assignment...")
                        updated_count = prepaid_model.update_prepaid_records_for_assignment(
                            employee_ids=employee_ids,
                            project_id=rec.project_id.id,
                            start_date=rec.start_date,
                            end_date=rec.end_date,
                            action_type='assign'
                        )
                        
                        logger.info(f"Updated {updated_count} prepaid records for assignment {rec.name}")
                    else:
                        logger.warning(f"No employee IDs found for assignment {rec.name}")
                else:
                    logger.warning(f"Missing required data for assignment {rec.name}: project_id={bool(rec.project_id)}, assignment_lines={hasattr(rec, 'assignment_lines')}")
                        
            except Exception as e:
                logger.error(f"Error updating prepaid records for assignment {rec.name}: {e}")
                import traceback
                logger.error(f"Traceback: {traceback.format_exc()}")
                # Don't raise the error to avoid breaking the assignment confirmation

    def _remove_prepaid_records_analytic_accounts(self):
        """Remove analytic accounts from prepaid employee cost records when assignment is reset to draft"""
        import logging
        logger = logging.getLogger(__name__)
        
        for rec in self:
            logger.info(f"=== REMOVING ANALYTIC ACCOUNTS FOR ASSIGNMENT {rec.name} ===")
            try:
                logger.info(f"Assignment lines exist: {hasattr(rec, 'assignment_lines')}")
                logger.info(f"Assignment lines count: {len(rec.assignment_lines) if rec.assignment_lines else 0}")
                
                if hasattr(rec, 'assignment_lines') and rec.assignment_lines:
                    # Get employee IDs from assignment lines
                    employee_ids = [line.employee_id.id for line in rec.assignment_lines if line.employee_id]
                    logger.info(f"Employee IDs: {employee_ids}")
                    
                    if employee_ids:
                        logger.info(f"Removing analytic accounts from prepaid records for assignment {rec.name}: employees={employee_ids}")
                        logger.info(f"Assignment dates: {rec.start_date} to {rec.end_date}")
                        
                        # Call the prepaid record removal method
                        prepaid_model = self.env['prepaid.employee.record']
                        logger.info(f"Calling prepaid_model.remove_prepaid_records_analytic_accounts...")
                        updated_count = prepaid_model.remove_prepaid_records_analytic_accounts(
                            employee_ids=employee_ids,
                            start_date=rec.start_date,
                            end_date=rec.end_date
                        )
                        
                        logger.info(f"Removed analytic accounts from {updated_count} prepaid records for assignment {rec.name}")
                    else:
                        logger.warning(f"No employee IDs found for assignment {rec.name}")
                else:
                    logger.warning(f"No assignment lines found for assignment {rec.name}")
                        
            except Exception as e:
                logger.error(f"Error removing analytic accounts from prepaid records for assignment {rec.name}: {e}")
                import traceback
                logger.error(f"Traceback: {traceback.format_exc()}")
                # Don't raise the error to avoid breaking the assignment reset

    def action_done(self):
        """Mark assignment as done and update employee status"""
        for rec in self:
            if rec.state == 'confirmed':
                # First, update the state
                rec.write({'state': 'done'})
                
                # Clear employee assignments
                rec._clear_employee_assignments()
                
                # Update prepaid records for assignment completion
                rec._update_prepaid_records_for_assignment()

    def action_draft(self):
        """Reset to draft state"""
        for rec in self:
            if rec.state in ['confirmed', 'done']:
                # First, update the state
                rec.write({'state': 'draft'})
                
                # Clear employee assignments if they were assigned to this project
                try:
                    if hasattr(rec, 'assignment_lines') and rec.assignment_lines:
                        for line in rec.assignment_lines:
                            if line.employee_id and line.employee_id.current_project_id == rec.project_id:
                                line.employee_id.write({'current_project_id': False})
                except Exception as e:
                    _logger.error(f"Error resetting employee assignments for assignment {rec.name}: {e}")
                
                # Remove analytic accounts from prepaid records when resetting to draft
                try:
                    rec._remove_prepaid_records_analytic_accounts()
                except Exception as e:
                    _logger.error(f"Error removing analytic accounts from prepaid records for assignment {rec.name}: {e}")
                
                # Remove analytic accounts from deferred expense journal entries
                try:
                    rec._remove_deferred_expense_analytic_accounts()
                except Exception as e:
                    _logger.error(f"Error removing analytic accounts from deferred expenses for assignment {rec.name}: {e}")

    # def generate_invoice(self):
    #     """Generate invoice for the assignment"""
    #     for rec in self:
    #         if rec.state == 'confirmed' and not rec.invoice_created:
    #             # Validate required fields for invoice creation
    #             if not rec.project_id or not rec.project_id.po_number_id:
    #                 raise ValidationError(_('Project and PO Number are required to generate an invoice.'))
    #             # Prepare invoice line with analytic account
    #             invoice_line_vals = {
    #                 'product_id': rec.product_id.id,
    #                 # 'quantity': rec.quantity or rec.duration_days,
    #                 'price_unit': rec.product_id.list_price,
    #             }
                
    #             # Add analytic account from project if available
    #             if rec.project_id and rec.project_id.analytic_account_id:
    #                 invoice_line_vals['analytic_distribution'] = {
    #                     rec.project_id.analytic_account_id.id: 100.0
    #                 }
                
    #             # Create invoice
    #             invoice_vals = {
    #                 'partner_id': rec.partner_id.id,
    #                 'move_type': 'out_invoice',
    #                 'invoice_line_ids': [(0, 0, invoice_line_vals)],
    #             }
                
    #             # Add PO number, expiration date, and project information from manpower management
    #             try:
    #                 if rec.project_id:
    #                     if rec.project_id.po_number_id:
    #                         invoice_vals['po_number'] = rec.project_id.po_number_id
    #                     if rec.project_id.po_expiration_date:
    #                         invoice_vals['po_expire_date'] = rec.project_id.po_expiration_date
    #                     invoice_vals['project_id'] = rec.project_id.name
    #                 else:
    #                     # Set default values if no project is associated
    #                     invoice_vals['project_id'] = 'No Project'
    #             except Exception as e:
    #                 _logger.warning(f"Could not set PO number fields: {e}")
    #                 # Continue without PO number fields if there's an issue
                
    #             # Add service description
                
    #             # Log the invoice creation for debugging
    #             _logger = logging.getLogger(__name__)
    #             _logger.info(f"Creating invoice with values: {invoice_vals}")
                
    #             invoice = self.env['account.move'].create(invoice_vals)
    #             rec.write({
    #                 'invoice_id': invoice.id,
    #                 'invoice_created': True
    #             })
                
    #             return {
    #                 'type': 'ir.actions.act_window',
    #                 'res_model': 'account.move',
    #                 'res_id': invoice.id,
    #                 'view_mode': 'form',
    #                 'target': 'current',
    #             }

    def generate_invoice(self):
        """Generate invoice for the assignment and all employees in the lines"""
        for assignment in self:
            if assignment.state == 'confirmed' and not assignment.invoice_created:
                # Validate required fields for invoice creation
                if not assignment.project_id or not assignment.project_id.po_number_id:
                    raise ValidationError(_('Project and PO Number are required to generate an invoice.'))
                
                invoice_lines = []
            
            # Add a line for attended hours if there are any
            if assignment.total_attended_hours > 0:
                line_vals = {
                            'product_id': assignment.product_id.id,
                            'quantity': assignment.total_attended_hours,
                            'price_unit': assignment.product_id.list_price,
                            'name': _('Attended Hours - %s') % assignment.name,
                        }
                    
                # Add analytic account from project if available
                if assignment.project_id and assignment.project_id.analytic_account_id:
                    line_vals['analytic_distribution'] = {
                        assignment.project_id.analytic_account_id.id: 100.0
                    }
                    
                invoice_lines.append((0, 0, line_vals))

            # Add a line for overtime hours if there are any
            if assignment.total_overtime_hours > 0:
                line_vals = {
                    'product_id': assignment.overtime_product_id.id,
                    'quantity': assignment.total_overtime_hours,
                    'price_unit': assignment.overtime_product_id.list_price,
                    'name': _('Overtime Hours - %s') % assignment.name,
                }
                
                # Add analytic account from project if available
                if assignment.project_id and assignment.project_id.analytic_account_id:
                    line_vals['analytic_distribution'] = {
                        assignment.project_id.analytic_account_id.id: 100.0
                    }
                    
                invoice_lines.append((0, 0, line_vals))
                
            if not invoice_lines:
                raise UserError(_('No hours or overtime to invoice for this assignment.'))
            
            invoice_vals = {
                'move_type': 'out_invoice',
                'partner_id': assignment.partner_id.id,
                'invoice_line_ids': invoice_lines,
                'invoice_date': fields.Date.today(),
                'invoice_origin': assignment.name,
            }
                
            # Add PO number, expiration date, and project information
            try:
                if assignment.project_id:
                    if assignment.project_id.po_number_id:
                        invoice_vals['po_number'] = assignment.project_id.po_number_id
                    if assignment.project_id.po_expiration_date:
                        invoice_vals['po_expire_date'] = assignment.project_id.po_expiration_date
                    invoice_vals['project_id'] = assignment.project_id.name
                else:
                    # Set default values if no project is associated
                    invoice_vals['project_id'] = 'No Project'
            except Exception as e:
                _logger.warning(f"Could not set PO number fields: {e}")
                # Continue without PO number fields if there's an issue
            
            # Log the invoice creation for debugging
            _logger.info(f"Creating invoice with values: {invoice_vals}")
            
            invoice = self.env['account.move'].create(invoice_vals)
            assignment.write({
                'invoice_id': invoice.id,
                'invoice_created': True
            })
            
            return {
                'type': 'ir.actions.act_window',
                'res_model': 'account.move',
                'res_id': invoice.id,
                'view_mode': 'form',
                'target': 'current',
            }

    def action_recreate_invoice(self):
        for assignment in self:
            # Check if an invoice already exists for the assignment
            if assignment.invoice_id:
                # Cancel the existing invoice first (or delete it, based on your logic)
                if assignment.invoice_id.state not in ('draft', 'cancel'):
                    raise UserError(_('The existing invoice is already confirmed and cannot be canceled.'))
                
                # Cancel and delete the old invoice
                assignment.invoice_id.button_cancel()
                assignment.invoice_id.unlink()

            # Recreate the invoice
            invoice_lines = []
            
            # Add a line for attended hours if there are any
            if assignment.total_attended_hours > 0:
                line_vals = {
                            'product_id': assignment.product_id.id,
                            'quantity': assignment.total_attended_hours,
                            'price_unit': assignment.product_id.list_price,
                            'name': _('Attended Hours - %s') % assignment.name,
                        }
                    
                # Add analytic account from project if available
                if assignment.project_id and assignment.project_id.analytic_account_id:
                    line_vals['analytic_distribution'] = {
                        assignment.project_id.analytic_account_id.id: 100.0
                    }
                    
                invoice_lines.append((0, 0, line_vals))

            # Add a line for overtime hours if there are any
            if assignment.total_overtime_hours > 0:
                line_vals = {
                    'product_id': assignment.overtime_product_id.id,
                    'quantity': assignment.total_overtime_hours,
                    'price_unit': assignment.overtime_product_id.list_price,
                    'name': _('Overtime Hours - %s') % assignment.name,
                }
                
                # Add analytic account from project if available
                if assignment.project_id and assignment.project_id.analytic_account_id:
                    line_vals['analytic_distribution'] = {
                        assignment.project_id.analytic_account_id.id: 100.0
                    }
                    
                invoice_lines.append((0, 0, line_vals))
                
            if not invoice_lines:
                raise UserError(_('No hours or overtime to invoice for this assignment.'))
            
            invoice_vals = {
                'move_type': 'out_invoice',
                'partner_id': assignment.partner_id.id,
                'invoice_line_ids': invoice_lines,
                'invoice_date': fields.Date.today(),
                'invoice_origin': assignment.name,
            }
            
        # Add PO number, expiration date, and project information
            try:
                if assignment.project_id:
                    invoice_vals['project_id'] = assignment.project_id.name
                    if assignment.project_id.po_number_id:
                        invoice_vals['po_number'] = assignment.project_id.po_number_id
                    if assignment.project_id.po_expiration_date:
                        invoice_vals['po_expire_date'] = assignment.project_id.po_expiration_date
                else:
                    # Set default values if no project is associated
                    invoice_vals['project_id'] = 'No Project'
            except Exception as e:
                _logger.warning(f"Could not set PO number fields: {e}")
                # Continue without PO number fields if there's an issue
            
            # Log the invoice creation for debugging
            _logger.info(f"Creating invoice with values: {invoice_vals}")
            
            invoice = self.env['account.move'].create(invoice_vals)
            assignment.write({
                'invoice_id': invoice.id,
                'invoice_created': True
            })

        return {
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'res_id': invoice.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def _update_deferred_expense_analytic_accounts(self):
        """
        Update deferred expense journal entries with analytic accounts when an employee is assigned to a project.
        This method finds all deferred expense journal entries that fall within the assignment duration
        and adds the project's analytic account with 100% distribution to the expense account lines.
        Works for both draft and posted moves.
        """
        self.ensure_one()
        
        if not self.project_id or not self.project_id.analytic_account_id:
            return
            
        # Find deferred expense journal entries that fall within the assignment duration
        deferred_moves = self._find_deferred_expense_moves()
        
        if not deferred_moves:
            _logger.info(
                f"No deferred expense moves found for assignment {self.name} "
                f"in period {self.start_date} to {self.end_date}"
            )
            return
        
        # Log the moves found
        _logger.info(
            f"Found {len(deferred_moves)} deferred expense moves for assignment {self.name}: "
            f"{', '.join([f'{move.name} ({move.state})' for move in deferred_moves])}"
        )
        
        updated_count = 0
        validated_count = 0
        for move in deferred_moves:
            if self._add_analytic_account_to_move(move):
                updated_count += 1
                # Validate the placement after update
                if self._validate_analytic_account_placement(move):
                    validated_count += 1
        
        _logger.info(
            f"Successfully updated {updated_count} out of {len(deferred_moves)} "
            f"deferred expense moves for assignment {self.name}. "
            f"Validation passed for {validated_count} moves."
        )
    
    def _find_deferred_expense_moves(self):
        """
        Find deferred expense journal entries that fall within the assignment duration.
        These are moves that:
        1. Are in draft or posted state
        2. Have a date within the assignment period
        3. Are linked to deferred expense accounts
        4. Are created from bills to the employee's contact or asset depreciation
        """
        # Get the deferred expense account from company settings
        deferred_expense_account = self.env.company.deferred_expense_account_id
        if not deferred_expense_account:
            _logger.warning(
                f"No deferred expense account configured for company {self.env.company.name}"
            )
            return self.env['account.move']
        
        _logger.info(
            f"Searching for deferred expense moves with account: {deferred_expense_account.name} "
            f"for period: {self.start_date} to {self.end_date}"
        )
        
        # Find moves that:
        # 1. Are in draft or posted state (can be either)
        # 2. Have date within assignment period
        # 3. Have lines with deferred expense account
        # 4. Are linked to bills for the employee's contact OR are asset depreciation OR are deferral entries
        
        # First, find vendor bills to the employee's contact
        vendor_bills_domain = [
            ('state', 'in', ['draft', 'posted']),  # Both draft and posted
            ('date', '>=', self.start_date),
            ('date', '<=', self.end_date),
            ('line_ids.account_id', '=', deferred_expense_account.id),
            ('partner_id', '=', self.partner_id.id),  # Employee's contact
            ('move_type', 'in', ['in_invoice', 'in_receipt']),  # Vendor bills
        ]
        
        vendor_bills = self.env['account.move'].search(vendor_bills_domain)
        _logger.info(f"Found {len(vendor_bills)} vendor bills matching criteria")
        
        # Second, find asset depreciation entries that might be deferred expenses
        asset_depreciation_domain = [
            ('state', 'in', ['draft', 'posted']),  # Both draft and posted
            ('date', '>=', self.start_date),
            ('date', '<=', self.end_date),
            ('line_ids.account_id', '=', deferred_expense_account.id),
            ('asset_id', '!=', False),  # Linked to an asset
            ('asset_move_type', '=', 'depreciation'),  # Asset depreciation entries
        ]
        
        asset_depreciation_moves = self.env['account.move'].search(asset_depreciation_domain)
        _logger.info(f"Found {len(asset_depreciation_moves)} asset depreciation moves matching criteria")
        
        # Third, find deferral entries (these are the monthly distribution entries)
        deferral_domain = [
            ('state', 'in', ['draft', 'posted']),
            ('date', '>=', self.start_date),
            ('date', '<=', self.end_date),
            ('line_ids.account_id', '=', deferred_expense_account.id),
            ('move_type', '=', 'entry'),  # General journal entries
            ('ref', 'ilike', 'Deferral%'),  # Reference contains "Deferral"
        ]
        
        deferral_moves = self.env['account.move'].search(deferral_domain)
        _logger.info(f"Found {len(deferral_moves)} deferral moves matching criteria")
        
        # Also try a broader search for any moves with deferred expense account in the period
        broader_domain = [
            ('state', 'in', ['draft', 'posted']),
            ('date', '>=', self.start_date),
            ('date', '<=', self.end_date),
            ('line_ids.account_id', '=', deferred_expense_account.id),
        ]
        broader_search = self.env['account.move'].search(broader_domain)
        _logger.info(f"Found {len(broader_search)} total moves with deferred expense account in period")
        
        # Log details about the broader search results
        for move in broader_search:
            _logger.info(f"Move: {move.name} - Type: {move.move_type} - State: {move.state} - Date: {move.date} - Partner: {move.partner_id.name if move.partner_id else 'None'} - Ref: {move.ref}")
            _logger.info(f"  ALL LINES in move {move.name}:")
            for line in move.line_ids:
                _logger.info(f"    Line: {line.name} - Account: {line.account_id.name} - Debit: {line.debit} - Credit: {line.credit} - Analytic: {line.analytic_distribution}")
            _logger.info(f"  DEFERRED EXPENSE LINES in move {move.name}:")
            for line in move.line_ids.filtered(lambda l: l.account_id == deferred_expense_account):
                _logger.info(f"    Line: {line.name} - Account: {line.account_id.name} - Debit: {line.debit} - Credit: {line.credit} - Analytic: {line.analytic_distribution}")
        
        # Combine all types of moves
        all_moves = vendor_bills | asset_depreciation_moves | deferral_moves
        
        # If we found moves with the broader search but not with specific criteria,
        # let's include them and filter later
        if len(broader_search) > 0 and len(all_moves) == 0:
            _logger.info("Found moves with broader search but not with specific criteria. Including them for processing.")
            all_moves = broader_search
        
        _logger.info(f"Returning {len(all_moves)} moves for processing")
        return all_moves
    
    
    
    def _add_analytic_account_to_move(self, move):
        """
        Add analytic account to the specified move line.
        This method adds the project's analytic account with 100% distribution
        to the expense lines only in the deferred expense journal entry.
        Works for both draft and posted moves.
        """
        if not self.project_id.analytic_account_id:
            return False
            
        updated_lines = 0
        
        # For deferred expense entries, we add analytic accounts to debit lines that don't already have analytic distribution
        # This includes expense accounts, COGS accounts, and other debit accounts
        # We do NOT add analytic accounts to credit lines (deferred expense lines) as they represent asset reduction
        
        # Find debit lines that don't already have analytic distribution
        debit_lines = move.line_ids.filtered(
            lambda line: line.debit > 0 and 
                        not line.analytic_distribution
        )
        
        _logger.info(f"Found {len(debit_lines)} debit lines without analytic distribution in move {move.name}")
        
        # Update debit lines
        for line in debit_lines:
            try:
                analytic_distribution = self._get_analytic_distribution_for_line(line)
                if analytic_distribution:
                    line.write({'analytic_distribution': analytic_distribution})
                    updated_lines += 1
                    
                    _logger.info(
                        f"Added analytic account {self.project_id.analytic_account_id.name} "
                        f"to EXPENSE line {line.name} (debit: {line.debit}) in move {move.name} "
                        f"(state: {move.state}) for employee assignment {self.name}"
                    )
            except Exception as e:
                _logger.error(
                    f"Failed to update analytic account for expense line {line.name} in move {move.name}: {e}"
                )
        
        return updated_lines > 0
    
    def _validate_analytic_account_placement(self, move):
        """
        Validate that analytic accounts are properly placed on expense lines only.
        This method checks that the analytic account is applied to expense lines
        for proper cost allocation and reporting.
        """
        if not self.project_id or not self.project_id.analytic_account_id:
            return False
            
        # Check if expense lines have the analytic account
        expense_lines = move.line_ids.filtered(
            lambda line: line.account_id.internal_group == 'expense' and line.debit > 0
        )
        
        # Validate that expense lines have analytic accounts
        expense_lines_with_analytic = expense_lines.filtered(
            lambda line: line.analytic_distribution and 
                        self.project_id.analytic_account_id.id in line.analytic_distribution
        )
        
        # Log validation results
        _logger.info(
            f"Analytic account validation for move {move.name}: "
            f"Expense lines: {len(expense_lines_with_analytic)}/{len(expense_lines)} with analytic account"
        )
        
        # Only validate expense lines - deferred expense lines don't need analytic accounts
        return len(expense_lines_with_analytic) == len(expense_lines)
    
    def _get_analytic_distribution_for_line(self, line):
        """
        Get the appropriate analytic distribution for a specific line.
        This method applies the analytic account to debit lines (expense, COGS, etc.)
        but not to credit lines (deferred expense lines).
        """
        if not self.project_id or not self.project_id.analytic_account_id:
            return {}
            
        # For debit lines (expense, COGS, etc.), we want 100% to the project
        if line.debit > 0:
            return {str(self.project_id.analytic_account_id.id): 100.0}
            
        # For credit lines (deferred expense lines), no analytic distribution
        # Credit lines represent asset reduction and don't need analytic tracking
        return {}
    
    def update_existing_deferred_expense_entries(self):
        """
        Update all existing deferred expense entries for this assignment.
        This method can be called manually to update entries that were already posted.
        Works for both draft and posted moves.
        """
        self.ensure_one()
        
        if not self.project_id or not self.project_id.analytic_account_id:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('No Project Analytic Account'),
                    'message': _('No analytic account found for project %s') % self.project_id.name,
                    'type': 'warning',
                }
            }
            
        # Find all deferred expense moves for this assignment period
        deferred_moves = self._find_deferred_expense_moves()
        
        if not deferred_moves:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('No Deferred Expense Entries'),
                    'message': _('No deferred expense entries found for the assignment period %s to %s') % 
                              (self.start_date, self.end_date),
                    'type': 'info',
                }
            }
        
        updated_count = 0
        for move in deferred_moves:
            if self._add_analytic_account_to_move(move):
                updated_count += 1
        
        # Log the results
        _logger.info(
            f"Updated {updated_count} deferred expense entries with analytic account "
            f"{self.project_id.analytic_account_id.name} for assignment {self.name}"
        )
        
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Analytic Account Updated'),
                'message': _('Successfully updated %d deferred expense entries with analytic account %s') % 
                          (updated_count, self.project_id.analytic_account_id.name),
                'type': 'success',
            }
        }
    
    def refresh_deferred_expense_analytic_accounts(self):
        """
        Refresh analytic accounts for all deferred expense entries related to this assignment.
        This method can be called to update entries that might have been created after the assignment.
        Useful for both draft and posted moves.
        """
        self.ensure_one()
        
        if not self.project_id or not self.project_id.analytic_account_id:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('No Project Analytic Account'),
                    'message': _('No analytic account found for project %s') % self.project_id.name,
                    'type': 'warning',
                }
            }
        
        # Force refresh by calling the update method
        return self.update_existing_deferred_expense_entries()
    
    
    def force_update_deferred_expenses(self):
        """
        Force update of deferred expense entries for this assignment.
        This method can be called manually to trigger the update process.
        """
        self.ensure_one()
        
        _logger.info(f"=== FORCE UPDATING DEFERRED EXPENSES FOR ASSIGNMENT {self.name} ===")
        
        # Call the update method
        result = self._update_deferred_expense_analytic_accounts()
        
        # Return a notification
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Update Complete'),
                'message': _('Deferred expense update process completed. Check logs for details.'),
                'type': 'success',
            }
        }

    def _remove_deferred_expense_analytic_accounts(self):
        """
        Remove analytic accounts from deferred expense journal entries when assignment is reset to draft.
        This method finds all deferred expense journal entries that were updated by this assignment
        and removes the project's analytic account from the expense account lines.
        """
        self.ensure_one()
        
        if not self.project_id or not self.project_id.analytic_account_id:
            return
            
        # Find deferred expense journal entries that fall within the assignment duration
        deferred_moves = self._find_deferred_expense_moves()
        
        if not deferred_moves:
            _logger.info(
                f"No deferred expense moves found to clean up for assignment {self.name} "
                f"in period {self.start_date} to {self.end_date}"
            )
            return
        
        # Log the moves found
        _logger.info(
            f"Found {len(deferred_moves)} deferred expense moves to clean up for assignment {self.name}: "
            f"{', '.join([f'{move.name} ({move.state})' for move in deferred_moves])}"
        )
        
        updated_count = 0
        for move in deferred_moves:
            if self._remove_analytic_account_from_move(move):
                updated_count += 1
        
        _logger.info(
            f"Successfully removed analytic accounts from {updated_count} out of {len(deferred_moves)} "
            f"deferred expense moves for assignment {self.name}."
        )
    
    def _remove_analytic_account_from_move(self, move):
        """
        Remove analytic account from the specified move line.
        This method removes the project's analytic account from expense lines
        in the deferred expense journal entry.
        """
        if not self.project_id.analytic_account_id:
            return False
            
        updated_lines = 0
        
        _logger.info(f"Processing move {move.name} for analytic account removal")
        _logger.info(f"Looking for project analytic account ID: {self.project_id.analytic_account_id.id}")
        
        # Find all lines that have analytic distribution
        lines_with_analytic = move.line_ids.filtered(
            lambda line: line.analytic_distribution and
                        str(self.project_id.analytic_account_id.id) in line.analytic_distribution
        )
        
        _logger.info(f"Found {len(lines_with_analytic)} lines with the project's analytic account in move {move.name}")
        
        # Log details about each line with analytic distribution
        for line in lines_with_analytic:
            _logger.info(f"Line: {line.name} - Account: {line.account_id.name} - Account Group: {line.account_id.internal_group} - Debit: {line.debit} - Credit: {line.credit} - Analytic: {line.analytic_distribution}")
        
        # Find DEBIT lines that have the project's analytic account
        # Only process debit lines, not credit lines (deferred expense lines)
        lines_with_project_analytic = move.line_ids.filtered(
            lambda line: line.debit > 0 and
                        line.analytic_distribution and
                        str(self.project_id.analytic_account_id.id) in line.analytic_distribution
        )
        
        _logger.info(f"Found {len(lines_with_project_analytic)} DEBIT lines with the project's analytic account")
        
        # Remove analytic account from debit lines that have it
        for line in lines_with_project_analytic:
            try:
                _logger.info(f"Processing line: {line.name} - Current analytic distribution: {line.analytic_distribution}")
                
                # Remove the project's analytic account from the distribution
                if line.analytic_distribution:
                    analytic_distribution = line.analytic_distribution.copy()
                    if str(self.project_id.analytic_account_id.id) in analytic_distribution:
                        del analytic_distribution[str(self.project_id.analytic_account_id.id)]
                        
                        # If no analytic accounts remain, set to empty dict
                        if not analytic_distribution:
                            analytic_distribution = {}
                        
                        line.write({'analytic_distribution': analytic_distribution})
                        updated_lines += 1
                        
                        _logger.info(
                            f"Successfully removed analytic account {self.project_id.analytic_account_id.name} "
                            f"from line {line.name} (debit: {line.debit}, credit: {line.credit}) in move {move.name} "
                            f"(state: {move.state}) for assignment {self.name}"
                        )
                    else:
                        _logger.warning(f"Project analytic account not found in line {line.name} distribution: {line.analytic_distribution}")
            except Exception as e:
                _logger.error(
                    f"Failed to remove analytic account from line {line.name} in move {move.name}: {e}"
                )
        
        _logger.info(f"Updated {updated_lines} lines in move {move.name}")
        return updated_lines > 0



    def write(self, vals):
        """
        Override write method to update deferred expense entries when assignment details change.
        """
        # Prevent changes to critical fields when assignment is confirmed or done
        for rec in self:
            if rec.state in ['confirmed', 'done']:
                # List of fields that cannot be changed once confirmed or done
                protected_fields = [
                    'project_id', 'partner_id', 'product_id', 'start_date', 
                    'end_date', 'assignment_lines'
                    #  'billing_type','quantity',
                ]
                
                # Check if any protected field is being changed
                changed_protected_fields = [field for field in protected_fields if field in vals]
                
                if changed_protected_fields:
                    raise ValidationError(
                        _('Cannot modify %s when assignment is in %s state. '
                          'Please reset to draft first.') % (
                            ', '.join(changed_protected_fields), 
                            rec.state.title()
                        )
                    )
        
        result = super().write(vals)
        
        # Check if assignment dates or project changed, and update prepaid records accordingly
        if any(field in vals for field in ['start_date', 'end_date', 'project_id', 'state']):
            for rec in self:
                if rec.state == 'confirmed' and rec.project_id:
                    rec._update_prepaid_records_for_assignment()
        
        # Check if assignment dates or project changed, and update deferred expense entries accordingly
        if any(field in vals for field in ['start_date', 'end_date', 'project_id', 'state']):
            for rec in self:
                if rec.state == 'confirmed' and rec.project_id and rec.project_id.analytic_account_id:
                    rec._update_deferred_expense_analytic_accounts()
        
        return result


class EmployeeAssignmentLine(models.Model):
    _name = 'employee.assignment.line'
    _description = 'Employee Assignment Line'
    _sql_constraints = [
        ('unique_employee_per_assignment', 'unique(employee_id, assignment_id)',
        'An employee can only appear once per assignment.')
        ]
    
    assignment_id = fields.Many2one('employee.assignment', string='Assignment', required=True)
    employee_id = fields.Many2one('hr.employee', string='Employee', required=True)
    attended_hours = fields.Float(string='Attended Hours', compute='_compute_hours', store=True)
    overtime_hours = fields.Float(string='Overtime Hours', compute='_compute_hours', store=True)
        
    @api.depends('employee_id', 'assignment_id.start_date', 'assignment_id.end_date')
    def _compute_hours(self):
        for rec in self:
            assignment= rec.assignment_id
            if rec.employee_id and assignment.start_date and assignment.end_date:
                attendance = rec.env['hr.attendance'].search([
                    ('employee_id', '=', rec.employee_id.id),
                    ('check_in', '>=', assignment.start_date),
                    ('check_out', '<=', assignment.end_date),
                ])
                
                if attendance:
                    rec.overtime_hours = sum(hours for hours in attendance.mapped('overtime_hours') if hours > 0)
                    rec.attended_hours = sum(attendance.mapped('worked_hours')) - rec.overtime_hours
                else:
                    rec.attended_hours = 0.0
                    rec.overtime_hours = 0.0
    
    @api.constrains('employee_id', 'assignment_id')
    def _check_employee_availability(self):
        for line in self:
            assignment = line.assignment_id

            if not assignment or not assignment.start_date or not assignment.end_date:
                continue

            # Search for other assignment lines with the same employee but different assignment
            overlapping_lines = self.search([
                ('employee_id', '=', line.employee_id.id),
                ('id', '!=', line.id),
                ('assignment_id.state', '=', 'confirmed'),
                ('assignment_id.start_date', '<=', assignment.end_date),
                ('assignment_id.end_date', '>=', assignment.start_date),
            ])

            if overlapping_lines:
                raise ValidationError(_(
                    'Employee "%s" is already assigned to another confirmed assignment with overlapping dates.'
                ) % line.employee_id.name)
            