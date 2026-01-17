from odoo import models, fields, api

class HREmployee(models.Model):
    _inherit = 'hr.employee'

    current_project_id = fields.Many2one('manpower.project', string='Current Project', readonly=True)
    available = fields.Boolean(string='Available', compute='_compute_available', store=True)
    is_assigned = fields.Boolean(string='Is Assigned', compute='_compute_is_assigned', store=True)

    @api.depends('current_project_id', 'current_project_id.state')
    def _compute_available(self):
        for rec in self:
            rec.available = not rec.current_project_id or rec.current_project_id.state in ['draft', 'completed', 'cancelled']
    
    @api.depends('current_project_id', 'current_project_id.state')
    def _compute_is_assigned(self):
        for rec in self:
            rec.is_assigned = rec.current_project_id and rec.current_project_id.state == 'active'