from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class Project(models.Model):
    _name = 'manpower.project'
    _description = 'Manpower Project'
    _order = 'name'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Project Name', required=True, tracking=True)
    customer_id = fields.Many2one('res.partner', string='Customer', required=True, domain=[('is_company', '=', True)], tracking=True)
    po_number_id = fields.Char(string='PO Number', tracking=True)
    po_expiration_date = fields.Date(string='PO Expiration Date', tracking=True)
    analytic_account_id = fields.Many2one('account.analytic.account', string='Analytic Account', tracking=True)
    assignment_ids = fields.One2many('employee.assignment', 'project_id', string='Assignments')
    # Project interface fields    
    state = fields.Selection([
        ('draft', 'Draft'),
        ('active', 'Active'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled')
    ], string='Status', default='draft', required=True, tracking=True)
    
    # Computed fields
    days_to_expiration = fields.Integer(string='Days to Expiration', compute='_compute_days_to_expiration')
    assignment_count = fields.Integer(string='Assignment Count', compute='_compute_assignment_count')
    

    
    @api.depends('po_expiration_date')
    def _compute_days_to_expiration(self):
        for project in self:
            if project.po_expiration_date:
                delta = project.po_expiration_date - fields.Date.today()
                project.days_to_expiration = delta.days
            else:
                project.days_to_expiration = 0
    
    @api.depends('assignment_ids')
    def _compute_assignment_count(self):
        for project in self:
            project.assignment_count = len(project.assignment_ids)
    
    @api.constrains('state')
    def _check_state_transitions(self):
        """Validate state transitions"""
        pass  # No specific constraints needed without start/end dates
    
    def write(self, vals):
        """
        Override write method to prevent changes to critical fields when project is active or completed.
        """
        import logging
        _logger = logging.getLogger(__name__)
        
        # Log the values being written for debugging
        _logger.info(f"Project write called with vals: {vals}")
        
        # Prevent changes to critical fields when project is active or completed
        for rec in self:
            if rec.state in ['active', 'completed']:
                # List of fields that cannot be changed once active or completed
                protected_fields = [
                    'name', 'customer_id', 'po_number_id', 'po_expiration_date', 
                    'analytic_account_id'
                ]
                
                # Check if any protected field is being changed
                changed_protected_fields = [field for field in protected_fields if field in vals]
                
                if changed_protected_fields:
                    _logger.warning(f"Attempted to modify protected fields {changed_protected_fields} on project {rec.name} in state {rec.state}")
                    raise ValidationError(
                        _('Cannot modify %s when project is in %s state. '
                            'Please reset to draft first.') % (
                            ', '.join(changed_protected_fields), 
                            rec.state.title()
                        )
                    )
        
        # Log the analytic account value before and after
        for rec in self:
            if 'analytic_account_id' in vals:
                old_analytic = rec.analytic_account_id.name if rec.analytic_account_id else 'None'
                new_analytic = vals.get('analytic_account_id')
                _logger.info(f"Project {rec.name}: Changing analytic account from {old_analytic} to {new_analytic}")
        
        result = super().write(vals)
        
        # Log the final state
        for rec in self:
            final_analytic = rec.analytic_account_id.name if rec.analytic_account_id else 'None'
            _logger.info(f"Project {rec.name}: Final analytic account is {final_analytic}")
        
        return result
    
    @api.model
    def create(self, vals):
        """Override create method to ensure analytic account is set"""
        import logging
        _logger = logging.getLogger(__name__)
        
        _logger.info(f"Creating project with vals: {vals}")
        
        # If no analytic account is provided, create one automatically
        if not vals.get('analytic_account_id'):
            analytic_account = self._create_default_analytic_account(vals.get('name', 'New Project'))
            if analytic_account:
                vals['analytic_account_id'] = analytic_account.id
                _logger.info(f"Created default analytic account: {analytic_account.name}")
        
        return super().create(vals)
    
    def _create_default_analytic_account(self, project_name):
        """Create a default analytic account for the project"""
        if not project_name:
            return False
            
        try:
            # Create analytic account with project name
            analytic_account = self.env['account.analytic.account'].create({
                'name': f"{project_name} - Analytic",
                'code': f"PROJ-{project_name[:10].upper().replace(' ', '-')}",
                'plan_id': self.env.ref('analytic.analytic_plan_default').id,
            })
            return analytic_account
        except Exception as e:
            import logging
            _logger = logging.getLogger(__name__)
            _logger.error(f"Failed to create analytic account for project {project_name}: {e}")
            return False
    
    @api.onchange('name')
    def _onchange_name(self):
        """Suggest analytic account when project name changes"""
        if self.name and not self.analytic_account_id:
            # Look for existing analytic account with similar name
            existing_account = self.env['account.analytic.account'].search([
                ('name', 'ilike', self.name)
            ], limit=1)
            
            if existing_account:
                self.analytic_account_id = existing_account
            else:
                # Suggest creating a new one
                suggested_name = f"{self.name} - Analytic"
                self.analytic_account_id = False  # Clear to show suggestion
    
    def can_transition_to(self, target_state):
        """Check if project can transition to target state"""
        valid_transitions = {
            'draft': ['active', 'cancelled'],
            'active': ['completed', 'cancelled'],
            'completed': [],  # Terminal state
            'cancelled': ['draft']  # Can be reset
        }
        return target_state in valid_transitions.get(self.state, [])
    
    def action_open(self):
        """Action for the 'Open' button in kanban view - shows assignments for this project"""
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'employee.assignment',
            'view_mode': 'list,form',
            'domain': [('project_id', '=', self.id)],
            'context': {
                'default_project_id': self.id,
                'default_partner_id': self.customer_id.id,
            },
            'name': f'Assignments - {self.name}',
            'target': 'current',
        }
    
    def action_set_active(self):
        """Set project status to Active"""
        for project in self:
            if project.can_transition_to('active'):
                project.state = 'active'
                return {
                    'type': 'ir.actions.client',
                    'tag': 'reload',
                }

            else:
                raise ValidationError(_('Cannot activate project "%s" from current state "%s".') % (project.name, project.state))
        return True
    
    def action_set_completed(self):
        """Set project status to Completed"""
        for project in self:
            if project.can_transition_to('completed'):
                project.state = 'completed'
                return {
                    'type': 'ir.actions.client',
                    'tag': 'reload',
                }
            else:
                raise ValidationError(_('Cannot complete project "%s" from current state "%s".') % (project.name, project.state))
        return True
    
    def action_set_cancelled(self):
        """Set project status to Cancelled"""
        for project in self:
            if project.can_transition_to('cancelled'):
                project.state = 'cancelled'
                return {
                    'type': 'ir.actions.client',
                    'tag': 'reload',
                }
            else:
                raise ValidationError(_('Cannot cancel project "%s" from current state "%s".') % (project.name, project.state))
        return True
    
    def action_set_draft(self):
        """Reset project status to Draft"""
        for project in self:
            if project.can_transition_to('draft'):
                project.state = 'draft'
                return {
                    'type': 'ir.actions.client',
                    'tag': 'reload',
                }
            else:
                raise ValidationError(_('Cannot reset project "%s" from current state "%s".') % (project.name, project.state))
        return True


class ProjectTag(models.Model):
    _name = 'project.tag'
    _description = 'Project Tag'
    _order = 'name'

    name = fields.Char(string='Tag Name', required=True)
    color = fields.Integer(string='Color Index', default=0)
    
    _sql_constraints = [
        ('unique_tag_name', 'unique(name)', 'Tag name must be unique!')
    ]





