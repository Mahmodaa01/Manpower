from odoo import models, fields, api

class ResPartner(models.Model):
    _inherit = 'res.partner'

    assigned_employees_count = fields.Integer(string='Assigned Employees', compute='_compute_assigned_employees_count', store=True)
    active_assignments = fields.One2many('employee.assignment', 'partner_id', string='Active Assignments', domain=[('state', '=', 'confirmed')])

    @api.depends('active_assignments')
    def _compute_assigned_employees_count(self):
        for rec in self:
            rec.assigned_employees_count = len(rec.active_assignments) 