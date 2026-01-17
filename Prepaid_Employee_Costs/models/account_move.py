# -*- coding: utf-8 -*-

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class AccountMove(models.Model):
    _inherit = 'account.move'

    # Prepaid Cost Fields
    is_prepaid_cost = fields.Boolean(
        string='Is Prepaid Cost',
        default=False,
        help="Indicates if this bill is for prepaid costs"
    )
    is_employee_prepaid = fields.Boolean(
        string='Is Employee Prepaid',
        default=False,
        help="Indicates if this is an employee prepaid cost"
    )
    is_terminated = fields.Boolean(
        string='Is Terminated Entry',
        default=False,
        help="Indicates if this journal entry was created from termination wizard"
    )
    prepaid_employee_id = fields.Many2one(
        'hr.employee',
        string='Employee',
        help="Employee for whom this prepaid cost is recorded"
    )
    prepaid_partner_id = fields.Many2one(
        'res.partner',
        string='Partner',
        help="Partner for whom this prepaid cost is recorded"
    )
    prepaid_cost_model_id = fields.Many2one(
        'prepaid.cost.model',
        string='Prepaid Cost Model',
        help="Model defining the recognition parameters"
    )
    prepaid_employee_record_id = fields.Many2one(
        'prepaid.employee.record',
        string='Prepaid Employee Record',
        readonly=True,
        help="Prepaid employee record created from this bill"
    )
    prepaid_non_employee_record_id = fields.Many2one(
        'prepaid.non.employee.record',
        string='Prepaid Non-Employee Record',
        readonly=True,
        help="Prepaid non-employee record created from this bill"
    )
    has_prepaid_record = fields.Boolean(
        string='Has Prepaid Record',
        compute='_compute_has_prepaid_record',
        store=False,
        help="Indicates if a prepaid record exists for this bill"
    )
    
    # Computed fields
    prepaid_amount = fields.Monetary(
        string='Prepaid Amount',
        compute='_compute_prepaid_amount',
        store=True,
        help="Total amount to be recognized as prepaid cost"
    )

    @api.depends('line_ids', 'is_prepaid_cost')
    def _compute_prepaid_amount(self):
        for move in self:
            if move.is_prepaid_cost:
                # Sum all lines that are not tax lines and have positive amounts (without taxes)
                prepaid_amount = sum(
                    line.price_subtotal for line in move.line_ids
                    if not line.tax_line_id and line.price_subtotal > 0
                )
                move.prepaid_amount = prepaid_amount
            else:
                move.prepaid_amount = 0.0

    def _compute_has_prepaid_record(self):
        """Compute if a prepaid record exists for this bill"""
        for move in self:
            if move.prepaid_employee_record_id or move.prepaid_non_employee_record_id:
                move.has_prepaid_record = True
            elif move.is_prepaid_cost and move.id:
                # Check if a prepaid record exists by searching for vendor_bill_id
                prepaid_employee_record = self.env['prepaid.employee.record'].search([
                    ('vendor_bill_id', '=', move.id)
                ], limit=1)
                prepaid_non_employee_record = self.env['prepaid.non.employee.record'].search([
                    ('vendor_bill_id', '=', move.id)
                ], limit=1)
                
                move.has_prepaid_record = bool(prepaid_employee_record or prepaid_non_employee_record)
                
                if prepaid_employee_record and not move.prepaid_employee_record_id:
                    # Update the field for future reference
                    move.prepaid_employee_record_id = prepaid_employee_record.id
                if prepaid_non_employee_record and not move.prepaid_non_employee_record_id:
                    # Update the field for future reference
                    move.prepaid_non_employee_record_id = prepaid_non_employee_record.id
            else:
                move.has_prepaid_record = False

    @api.onchange('is_prepaid_cost')
    def _onchange_is_prepaid_cost(self):
        """Reset related fields when prepaid cost is disabled"""
        if not self.is_prepaid_cost:
            self.is_employee_prepaid = False
            self.prepaid_employee_id = False
            self.prepaid_partner_id = False
            self.prepaid_cost_model_id = False

    @api.onchange('is_employee_prepaid')
    def _onchange_is_employee_prepaid(self):
        """Handle employee prepaid changes"""
        if not self.is_employee_prepaid:
            self.prepaid_employee_id = False
            # For non-employee costs, clear the partner field as it should not be used
            self.prepaid_partner_id = False
        else:
            # For employee costs, automatically set the partner from the vendor
            if self.partner_id:
                self.prepaid_partner_id = self.partner_id.id
            else:
                self.prepaid_partner_id = False
        
        # Clear prepaid cost model if it's not compatible with the new selection
        if self.prepaid_cost_model_id:
            if self.is_employee_prepaid and self.prepaid_cost_model_id.cost_type == 'non_employee':
                self.prepaid_cost_model_id = False
            elif not self.is_employee_prepaid and self.prepaid_cost_model_id.cost_type == 'employee':
                self.prepaid_cost_model_id = False

    @api.onchange('prepaid_employee_id')
    def _onchange_prepaid_employee_id(self):
        """Handle prepaid employee changes"""
        # Simplified version without analytic account logic
        pass

    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        """Handle vendor changes - auto-update prepaid_partner_id for employee costs"""
        # If this is an employee prepaid cost, automatically set the partner from the vendor
        if self.is_prepaid_cost and self.is_employee_prepaid and self.partner_id:
            self.prepaid_partner_id = self.partner_id.id

    @api.onchange('prepaid_cost_model_id')
    def _onchange_prepaid_cost_model_id(self):
        """Handle prepaid cost model changes"""
        # No automatic account updates - let user set accounts manually
        pass

    @api.onchange('line_ids')
    def _onchange_line_ids_prepaid_validation(self):
        """Validate line count for prepaid costs"""
        if self.is_prepaid_cost:
            # Count product lines (excluding tax lines)
            product_lines = self.line_ids.filtered(
                lambda line: not line.tax_line_id and line.price_total > 0
            )
            
            if len(product_lines) > 1:
                return {
                    'warning': {
                        'title': _('Too Many Product Lines'),
                        'message': _(
                            'Prepaid Cost bills can only have 1 product line. '
                            'Please remove extra lines or split into separate bills.'
                        )
                    }
                }

    @api.constrains('is_prepaid_cost', 'line_ids', 'prepaid_cost_model_id', 'is_employee_prepaid', 'prepaid_employee_id')
    def _check_prepaid_cost_validation(self):
        """Validate prepaid cost bills"""
        for move in self:
            if move.is_prepaid_cost:
                # Check 1: Must specify employee for employee prepaid costs
                if move.is_employee_prepaid and not move.prepaid_employee_id:
                    raise ValidationError(_(
                        'Employee must be selected for employee prepaid costs.'
                    ))
                # Note: For non-employee prepaid costs, we don't require a partner field
                # as the vendor (partner_id) serves as the partner
                
                # Check 2: Limit to only 1 product line
                product_lines = move.line_ids.filtered(
                    lambda line: not line.tax_line_id and line.price_total > 0
                )
                
                if len(product_lines) > 1:
                    raise ValidationError(_(
                        'Prepaid Cost bills can only have 1 product line. '
                        'Please remove extra lines or split into separate bills.'
                    ))
                
                # Check 3: Validate cost type compatibility
                if move.prepaid_cost_model_id:
                    model = move.prepaid_cost_model_id
                    if move.is_employee_prepaid and model.cost_type == 'non_employee':
                        raise ValidationError(_(
                            'Prepaid Cost Model "%s" is configured for non-employee costs only. '
                            'Please select a model that supports employee costs.'
                        ) % model.name)
                    elif not move.is_employee_prepaid and model.cost_type == 'employee':
                        raise ValidationError(_(
                            'Prepaid Cost Model "%s" is configured for employee costs only. '
                            'Please select a model that supports non-employee costs.'
                        ) % model.name)
                
                # Check 4: Validate account matches prepaid model account
                if move.prepaid_cost_model_id and product_lines:
                    expected_account = move.prepaid_cost_model_id.prepaid_account_id
                    if not expected_account:
                        raise ValidationError(_(
                            'Prepaid Cost Model "%s" does not have a prepaid account configured. '
                            'Please configure the prepaid account in the model.'
                        ) % move.prepaid_cost_model_id.name)
                    
                    for line in product_lines:
                        if line.account_id != expected_account:
                            raise ValidationError(_(
                                'Product line "%s" uses account "%s" but Prepaid Cost Model "%s" '
                                'requires account "%s". Please change the product line account to "%s".'
                            ) % (
                                line.name or line.product_id.name or 'Line',
                                line.account_id.name,
                                move.prepaid_cost_model_id.name,
                                expected_account.name,
                                expected_account.name
                            ))

    def _post(self, soft=True):
        """Override to create prepaid record when posting"""
        result = super()._post(soft)
        
        # Create prepaid record for posted bills
        for move in self:
            if (move.is_prepaid_cost and 
                move.prepaid_cost_model_id and 
                not move.prepaid_employee_record_id and 
                not move.prepaid_non_employee_record_id):
                
                if move.is_employee_prepaid and move.prepaid_employee_id:
                    move._create_prepaid_employee_record()
                elif not move.is_employee_prepaid and move.partner_id:
                    move._create_prepaid_non_employee_record()
        
        return result

    def button_draft(self):
        """Override to handle prepaid cost cleanup when resetting to draft"""
        import logging
        _logger = logging.getLogger(__name__)
        
        _logger.info("=== BUTTON_DRAFT STARTED ===")
        _logger.info(f"Processing {len(self)} move(s) for reset to draft")
        
        result = super().button_draft()
        
        # Handle prepaid cost cleanup for bills being reset to draft
        for move in self:
            _logger.info(f"Processing move: {move.name} (ID: {move.id})")
            _logger.info(f"Move type: {move.move_type}, State: {move.state}")
            _logger.info(f"Is prepaid cost: {move.is_prepaid_cost}")
            _logger.info(f"Is employee prepaid: {move.is_employee_prepaid}")
            _logger.info(f"Has employee record: {bool(move.prepaid_employee_record_id)}")
            _logger.info(f"Has non-employee record: {bool(move.prepaid_non_employee_record_id)}")
            
            if move.is_prepaid_cost and (move.prepaid_employee_record_id or move.prepaid_non_employee_record_id):
                _logger.info(f"=== CLEANING UP PREPAID RECORDS FOR {move.name} ===")
                move._cleanup_prepaid_records()
                _logger.info(f"=== CLEANUP COMPLETED FOR {move.name} ===")
            else:
                _logger.info(f"No prepaid cleanup needed for {move.name}")
        
        _logger.info("=== BUTTON_DRAFT COMPLETED ===")
        return result

    def _cleanup_prepaid_records(self):
        """Clean up prepaid records and their journal entries when resetting to draft"""
        import logging
        _logger = logging.getLogger(__name__)
        
        self.ensure_one()
        _logger.info(f"=== _CLEANUP_PREPAID_RECORDS STARTED FOR {self.name} ===")
        
        # Handle employee prepaid records
        if self.prepaid_employee_record_id:
            prepaid_record = self.prepaid_employee_record_id
            _logger.info(f"Processing EMPLOYEE prepaid record: {prepaid_record.name} (ID: {prepaid_record.id})")
            
            # Check if record still exists (might have been deleted elsewhere)
            if not prepaid_record.exists():
                _logger.warning(f"Employee prepaid record {prepaid_record.id} no longer exists, clearing reference")
                self.prepaid_employee_record_id = False
                return
            
            # Count total recognition moves
            total_moves = prepaid_record.recognition_move_ids
            _logger.info(f"Total recognition moves found: {len(total_moves)}")
            
            # 1. Cancel posted journal entries (reset to draft first, then delete)
            posted_moves = prepaid_record.recognition_move_ids.filtered(
                lambda m: m.state == 'posted' and m.move_type == 'entry' and 'Prepaid Recognition' in m.ref
            )
            _logger.info(f"Posted recognition moves found: {len(posted_moves)}")
            
            if posted_moves:
                _logger.info(f"Resetting {len(posted_moves)} posted moves to draft")
                # Reset posted moves to draft first
                posted_moves.button_draft()
                _logger.info("Posted moves reset to draft successfully")
                
                _logger.info(f"Deleting {len(posted_moves)} moves")
                # Then delete them
                posted_moves.unlink()
                _logger.info("Posted moves deleted successfully")
                
                self.message_post(
                    body=_('Cancelled and deleted %d posted recognition entries.', len(posted_moves)),
                    message_type='notification'
                )
            
            # 2. Delete draft journal entries
            draft_moves = prepaid_record.recognition_move_ids.filtered(
                lambda m: m.state == 'draft' and m.move_type == 'entry' and 'Prepaid Recognition' in m.ref
            )
            _logger.info(f"Draft recognition moves found: {len(draft_moves)}")
            
            if draft_moves:
                _logger.info(f"Deleting {len(draft_moves)} draft moves")
                draft_moves.unlink()
                _logger.info("Draft moves deleted successfully")
                
                self.message_post(
                    body=_('Deleted %d draft recognition entries.', len(draft_moves)),
                    message_type='notification'
                )
            
            # 3. Store record name before deletion for logging
            record_name = prepaid_record.name
            
            # 4. Clear the reference first to avoid access issues
            self.prepaid_employee_record_id = False
            _logger.info("Employee prepaid record reference cleared")
            
            # 5. Remove the prepaid record
            _logger.info(f"Deleting prepaid employee record: {record_name}")
            prepaid_record.unlink()
            _logger.info("Prepaid employee record deleted successfully")
            
            self.message_post(
                body=_('Removed prepaid employee record: %s', record_name),
                message_type='notification'
            )
        
        # Handle non-employee prepaid records
        elif self.prepaid_non_employee_record_id:
            prepaid_record = self.prepaid_non_employee_record_id
            _logger.info(f"Processing NON-EMPLOYEE prepaid record: {prepaid_record.name} (ID: {prepaid_record.id})")
            
            # Check if record still exists (might have been deleted elsewhere)
            if not prepaid_record.exists():
                _logger.warning(f"Non-employee prepaid record {prepaid_record.id} no longer exists, clearing reference")
                self.prepaid_non_employee_record_id = False
                return
            
            # Count total recognition moves
            total_moves = prepaid_record.recognition_move_ids
            _logger.info(f"Total recognition moves found: {len(total_moves)}")
            
            # 1. Cancel posted journal entries (reset to draft first, then delete)
            posted_moves = prepaid_record.recognition_move_ids.filtered(
                lambda m: m.state == 'posted' and m.move_type == 'entry' and 'Prepaid Recognition' in m.ref
            )
            _logger.info(f"Posted recognition moves found: {len(posted_moves)}")
            
            if posted_moves:
                _logger.info(f"Resetting {len(posted_moves)} posted moves to draft")
                # Reset posted moves to draft first
                posted_moves.button_draft()
                _logger.info("Posted moves reset to draft successfully")
                
                _logger.info(f"Deleting {len(posted_moves)} moves")
                # Then delete them
                posted_moves.unlink()
                _logger.info("Posted moves deleted successfully")
                
                self.message_post(
                    body=_('Cancelled and deleted %d posted recognition entries.', len(posted_moves)),
                    message_type='notification'
                )
            
            # 2. Delete draft journal entries
            draft_moves = prepaid_record.recognition_move_ids.filtered(
                lambda m: m.state == 'draft' and m.move_type == 'entry' and 'Prepaid Recognition' in m.ref
            )
            _logger.info(f"Draft recognition moves found: {len(draft_moves)}")
            
            if draft_moves:
                _logger.info(f"Deleting {len(draft_moves)} draft moves")
                draft_moves.unlink()
                _logger.info("Draft moves deleted successfully")
                
                self.message_post(
                    body=_('Deleted %d draft recognition entries.', len(draft_moves)),
                    message_type='notification'
                )
            
            # 3. Store record name before deletion for logging
            record_name = prepaid_record.name
            
            # 4. Clear the reference first to avoid access issues
            self.prepaid_non_employee_record_id = False
            _logger.info("Non-employee prepaid record reference cleared")
            
            # 5. Remove the prepaid record
            _logger.info(f"Deleting prepaid non-employee record: {record_name}")
            prepaid_record.unlink()
            _logger.info("Prepaid non-employee record deleted successfully")
            
            self.message_post(
                body=_('Removed prepaid non-employee record: %s', record_name),
                message_type='notification'
            )
        else:
            _logger.info(f"No prepaid records found for {self.name} - nothing to clean up")
        
        _logger.info(f"=== _CLEANUP_PREPAID_RECORDS COMPLETED FOR {self.name} ===")

    def _create_prepaid_employee_record(self):
        """Create prepaid employee record from vendor bill"""
        self.ensure_one()
        
        if not self.is_prepaid_cost or not self.is_employee_prepaid:
            return False
        
        if not self.prepaid_employee_id or not self.prepaid_cost_model_id:
            raise UserError(_('Employee and Prepaid Cost Model are required for prepaid employee costs.'))
        
        # Create prepaid employee record
        start_date = self.invoice_date or fields.Date.context_today(self)
        record_vals = {
            'employee_id': self.prepaid_employee_id.id,
            'model_id': self.prepaid_cost_model_id.id,
            'vendor_id': self.partner_id.id,
            'vendor_bill_id': self.id,
            'total_amount': self.prepaid_amount,
            'start_date': start_date,
            'last_recognition_date': start_date,  # Set initial recognition date
            'state': 'draft',  # Start as draft, will be started immediately
        }
        
        prepaid_record = self.env['prepaid.employee.record'].create(record_vals)
        
        # Automatically start the recognition process and create journal entries
        try:
            prepaid_record.action_start_recognition()
            
            # Trigger cron job to post any entries that should be posted today
            prepaid_record._cron_monthly_recognition()
            
            self.message_post(
                body=_('Prepaid employee record created and started: %s. All journal entries have been created and posted.', prepaid_record.name),
                message_type='notification'
            )
        except Exception as e:
            # If starting fails, still create the record but log the error
            self.message_post(
                body=_('Prepaid employee record created: %s. Failed to start recognition: %s', prepaid_record.name, str(e)),
                message_type='notification'
            )
        
        return prepaid_record

    def _create_prepaid_non_employee_record(self):
        """Create prepaid non-employee record from vendor bill"""
        self.ensure_one()
        
        if not self.is_prepaid_cost or self.is_employee_prepaid:
            return False
        
        if not self.partner_id or not self.prepaid_cost_model_id:
            raise UserError(_('Vendor and Prepaid Cost Model are required for prepaid non-employee costs.'))
        
        # Create prepaid non-employee record
        start_date = self.invoice_date or fields.Date.context_today(self)
        record_vals = {
            'partner_id': self.partner_id.id,  # Use vendor as the partner
            'model_id': self.prepaid_cost_model_id.id,
            'vendor_id': self.partner_id.id,
            'vendor_bill_id': self.id,
            'total_amount': self.prepaid_amount,
            'start_date': start_date,
            'last_recognition_date': start_date,  # Set initial recognition date
            'state': 'draft',  # Start as draft, will be started immediately
        }
        
        prepaid_record = self.env['prepaid.non.employee.record'].create(record_vals)
        
        # Automatically start the recognition process and create journal entries
        try:
            prepaid_record.action_start_recognition()
            
            # Trigger cron job to post any entries that should be posted today
            prepaid_record._cron_monthly_recognition()
            
            self.message_post(
                body=_('Prepaid non-employee record created and started: %s. All journal entries have been created and posted.', prepaid_record.name),
                message_type='notification'
            )
        except Exception as e:
            # If starting fails, still create the record but log the error
            self.message_post(
                body=_('Prepaid non-employee record created: %s. Failed to start recognition: %s', prepaid_record.name, str(e)),
                message_type='notification'
            )
        
        return prepaid_record

    def action_create_prepaid_record(self):
        """Manual action to create prepaid record"""
        self.ensure_one()
        
        if not self.is_prepaid_cost:
            raise UserError(_('This bill is not marked as a prepaid cost.'))
        
        if self.prepaid_employee_record_id or self.prepaid_non_employee_record_id:
            raise UserError(_('A prepaid record already exists for this bill.'))
        
        if self.is_employee_prepaid:
            record = self._create_prepaid_employee_record()
            return {
                'name': _('Prepaid Employee Record'),
                'type': 'ir.actions.act_window',
                'res_model': 'prepaid.employee.record',
                'res_id': record.id,
                'view_mode': 'form',
                'target': 'current',
            }
        else:
            record = self._create_prepaid_non_employee_record()
            return {
                'name': _('Prepaid Non-Employee Record'),
                'type': 'ir.actions.act_window',
                'res_model': 'prepaid.non.employee.record',
                'res_id': record.id,
                'view_mode': 'form',
                'target': 'current',
            }

    def action_view_prepaid_record(self):
        """View the associated prepaid record"""
        self.ensure_one()
        
        if self.prepaid_employee_record_id:
            return {
                'name': _('Prepaid Employee Record'),
                'type': 'ir.actions.act_window',
                'res_model': 'prepaid.employee.record',
                'res_id': self.prepaid_employee_record_id.id,
                'view_mode': 'form',
                'target': 'current',
            }
        elif self.prepaid_non_employee_record_id:
            return {
                'name': _('Prepaid Non-Employee Record'),
                'type': 'ir.actions.act_window',
                'res_model': 'prepaid.non.employee.record',
                'res_id': self.prepaid_non_employee_record_id.id,
                'view_mode': 'form',
                'target': 'current',
            }
        else:
            # Try to find the record by vendor bill ID
            prepaid_employee_record = self.env['prepaid.employee.record'].search([
                ('vendor_bill_id', '=', self.id)
            ], limit=1)
            prepaid_non_employee_record = self.env['prepaid.non.employee.record'].search([
                ('vendor_bill_id', '=', self.id)
            ], limit=1)
            
            if prepaid_employee_record:
                # Update the field
                self.prepaid_employee_record_id = prepaid_employee_record.id
                return {
                    'name': _('Prepaid Employee Record'),
                    'type': 'ir.actions.act_window',
                    'res_model': 'prepaid.employee.record',
                    'res_id': prepaid_employee_record.id,
                    'view_mode': 'form',
                    'target': 'current',
                }
            elif prepaid_non_employee_record:
                # Update the field
                self.prepaid_non_employee_record_id = prepaid_non_employee_record.id
                return {
                    'name': _('Prepaid Non-Employee Record'),
                    'type': 'ir.actions.act_window',
                    'res_model': 'prepaid.non.employee.record',
                    'res_id': prepaid_non_employee_record.id,
                    'view_mode': 'form',
                    'target': 'current',
                }
            else:
                raise UserError(_('No prepaid record found for this bill.'))


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    # Override to handle prepaid employee cost lines
    @api.onchange('account_id')
    def _onchange_account_id(self):
        """Override to handle prepaid cost account changes"""
        # No need to call super() as the parent method doesn't exist
        # Simplified version without analytic account logic for now
        pass
