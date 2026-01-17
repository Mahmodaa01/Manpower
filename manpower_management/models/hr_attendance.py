from odoo import models, fields, api

class HrAttendance(models.Model):
    _inherit = 'hr.attendance'

    @api.model
    def create(self, vals):
        attendance = super().create(vals)
        attendance._update_assignment_lines()
        return attendance

    def write(self, vals):
        result = super().write(vals)
        self._update_assignment_lines()
        return result

    def _update_assignment_lines(self):
        for attendance in self:
            assignment_lines = self.env['employee.assignment.line'].search([
                ('employee_id', '=', attendance.employee_id.id),
                ('assignment_id.start_date', '<=', attendance.check_out),
                ('assignment_id.end_date', '>=', attendance.check_in),
            ])
            for line in assignment_lines:
                line._compute_hours()
                
    def unlink(self):
            # Store affected assignment lines before deletion
            affected_lines = self.env['employee.assignment.line']
            for attendance in self:
                assignment_lines = self.env['employee.assignment.line'].search([
                    ('employee_id', '=', attendance.employee_id.id),
                    ('assignment_id.start_date', '<=', attendance.check_out),
                    ('assignment_id.end_date', '>=', attendance.check_in),
                ])
                affected_lines |= assignment_lines

            result = super().unlink()

            # Recompute after attendance deletion
            for line in affected_lines:
                line._compute_hours()
                line.write({
                    'attended_hours': line.attended_hours,
                    'overtime_hours': line.overtime_hours,
                })

            return result

