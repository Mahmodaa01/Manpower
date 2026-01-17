from odoo import models, fields, api, _
import html


class ManpowerDashboard(models.TransientModel):
    _name = 'manpower.dashboard'
    _description = 'Manpower Management Dashboard'
    
    @api.model
    def default_get(self, fields_list):
        """Load dashboard data when form is opened"""
        res = super().default_get(fields_list)
        
        # Compute dashboard data directly without creating a record
        dashboard_data = self._compute_dashboard_data()
        
        # Copy the computed values to the result
        for field in fields_list:
            if field in dashboard_data:
                res[field] = dashboard_data[field]
        return res

    @api.model
    def _compute_dashboard_data(self):
        """Compute dashboard data without creating a record"""
        data = {}
        
        # Top assigned employees (top 5)
        assignment_data = self.env['employee.assignment.line'].read_group(
            [('assignment_id.state', 'in', ['confirmed', 'done'])],
            ['employee_id'],
            ['employee_id']
        )
        
        if assignment_data:
            # Sort by count and get top 5
            sorted_employees = sorted(assignment_data, key=lambda x: x['employee_id_count'], reverse=True)[:5]
            employees_data = []
            for emp in sorted_employees:
                if emp['employee_id']:
                    employee = self.env['hr.employee'].browse(emp['employee_id'][0])
                    employees_data.append({
                        'id': employee.id,
                        'name': employee.name,
                        'count': emp['employee_id_count']
                    })
            data['top_employees_data'] = str(employees_data)
            data['top_employees_display'] = self._generate_employees_display(employees_data)
        
        # Top assigned job titles (top 5)
        # Get all assignment lines with confirmed/done assignments
        assignment_lines = self.env['employee.assignment.line'].search([
            ('assignment_id.state', 'in', ['confirmed', 'done'])
        ])
        
        if assignment_lines:
            # Count job titles manually
            job_title_count = {}
            for line in assignment_lines:
                if line.employee_id.job_id:
                    job_title = line.employee_id.job_id.name
                    job_title_count[job_title] = job_title_count.get(job_title, 0) + 1
            
            if job_title_count:
                # Sort by count and get top 5
                sorted_job_titles = sorted(job_title_count.items(), key=lambda x: x[1], reverse=True)[:5]
                job_titles_data = []
                for job_title, count in sorted_job_titles:
                    job_titles_data.append({
                        'title': job_title,
                        'count': count
                    })
                data['top_job_titles_data'] = str(job_titles_data)
            data['top_job_titles_display'] = self._generate_job_titles_display(job_titles_data)
        
        # Top clients with assignments (top 5)
        client_data = self.env['employee.assignment'].read_group(
            [('state', 'in', ['confirmed', 'done'])],
            ['partner_id'],
            ['partner_id']
        )
        
        if client_data:
            # Sort by count and get top 5
            sorted_clients = sorted(client_data, key=lambda x: x['partner_id_count'], reverse=True)[:5]
            clients_data = []
            for client in sorted_clients:
                if client['partner_id']:
                    partner = self.env['res.partner'].browse(client['partner_id'][0])
                    clients_data.append({
                        'id': partner.id,
                        'name': partner.name,
                        'count': client['partner_id_count']
                    })
            data['top_clients_data'] = str(clients_data)
            data['top_clients_display'] = self._generate_clients_display(clients_data)
        
        # Total statistics
        data['total_employees'] = self.env['hr.employee'].search_count([('is_assigned', '=', True)])
        data['total_assignments'] = self.env['employee.assignment'].search_count([])
        data['total_projects'] = self.env['manpower.project'].search_count([])
        data['total_clients'] = self.env['res.partner'].search_count([('is_company', '=', True), ('assigned_employees_count', '>', 0)])
        
        # Assignment status statistics
        data['active_assignments'] = self.env['employee.assignment'].search_count([('state', '=', 'confirmed')])
        data['completed_assignments'] = self.env['employee.assignment'].search_count([('state', '=', 'done')])
        data['draft_assignments'] = self.env['employee.assignment'].search_count([('state', '=', 'draft')])
        
        return data

    def _generate_employees_display(self, employees_data):
        """Generate styled text display for employees list"""
        if not employees_data:
            return '<div class="text-muted">No data available</div>'
        
        display = '<div class="list-group">'
        for index, emp in enumerate(employees_data):
            display += f'''
            <div class="list-group-item d-flex justify-content-between align-items-center">
                <div>
                    <strong>{index + 1}. {html.escape(str(emp['name']))}</strong>
                </div>
                <span class="badge bg-primary rounded-pill">{emp['count']}</span>
            </div>
            '''
        display += '</div>'
        return display

    def _generate_job_titles_display(self, job_titles_data):
        """Generate styled text display for job titles list"""
        if not job_titles_data:
            return '<div class="text-muted">No data available</div>'
        
        display = '<div class="list-group">'
        for index, job in enumerate(job_titles_data):
            display += f'''
            <div class="list-group-item d-flex justify-content-between align-items-center">
                <div>
                    <strong>{index + 1}. {html.escape(str(job['title']))}</strong>
                </div>
                <span class="badge bg-success rounded-pill">{job['count']}</span>
            </div>
            '''
        display += '</div>'
        return display

    def _generate_clients_display(self, clients_data):
        """Generate styled text display for clients list"""
        if not clients_data:
            return '<div class="text-muted">No data available</div>'
        
        display = '<div class="list-group">'
        for index, client in enumerate(clients_data):
            display += f'''
            <div class="list-group-item d-flex justify-content-between align-items-center">
                <div>
                    <strong>{index + 1}. {html.escape(str(client['name']))}</strong>
                </div>
                <span class="badge bg-info rounded-pill">{client['count']}</span>
            </div>
            '''
        display += '</div>'
        return display

    # Top assigned employees (top 5)
    top_employees_data = fields.Text(string='Top Employees Data', readonly=True)
    top_employees_display = fields.Html(string='Top Employees Display', readonly=True)
    
    # Top job titles assigned (top 5)
    top_job_titles_data = fields.Text(string='Top Job Titles Data', readonly=True)
    top_job_titles_display = fields.Html(string='Top Job Titles Display', readonly=True)
    
    # Top clients with assignments (top 5)
    top_clients_data = fields.Text(string='Top Clients Data', readonly=True)
    top_clients_display = fields.Html(string='Top Clients Display', readonly=True)
    
    # Total statistics
    total_employees = fields.Integer(string='Total Employees', readonly=True)
    total_assignments = fields.Integer(string='Total Assignments', readonly=True)
    total_projects = fields.Integer(string='Total Projects', readonly=True)
    total_clients = fields.Integer(string='Total Clients', readonly=True)
    
    # Additional statistics
    active_assignments = fields.Integer(string='Active Assignments', readonly=True)
    completed_assignments = fields.Integer(string='Completed Assignments', readonly=True)
    draft_assignments = fields.Integer(string='Draft Assignments', readonly=True)

    def get_dashboard_data(self):
        """Compute all dashboard statistics"""
        self.ensure_one()
        
        # Get computed data
        dashboard_data = self._compute_dashboard_data()
        
        # Update the record with computed values
        for field, value in dashboard_data.items():
            if field in self._fields:
                self[field] = value
        
        return True

    def get_top_employees(self):
        """Get parsed top employees data"""
        if self.top_employees_data:
            import ast
            try:
                return ast.literal_eval(self.top_employees_data)
            except:
                return []
        return []

    def get_top_job_titles(self):
        """Get parsed top job titles data"""
        if self.top_job_titles_data:
            import ast
            try:
                return ast.literal_eval(self.top_job_titles_data)
            except:
                return []
        return []

    def get_top_clients(self):
        """Get parsed top clients data"""
        if self.top_clients_data:
            import ast
            try:
                return ast.literal_eval(self.top_clients_data)
            except:
                return []
        return []

    def action_view_employee_assignments(self, employee_id):
        """Action to view assignments for a specific employee"""
        return {
            'name': 'Employee Assignments',
            'type': 'ir.actions.act_window',
            'res_model': 'employee.assignment',
            'view_mode': 'list,form',
            'domain': [('assignment_lines.employee_id', '=', employee_id)],
            'context': {'search_default_employee_id': employee_id},
        }

    def action_view_assignments_by_job_title(self, job_title):
        """Action to view assignments for a specific job title"""
        return {
            'name': f'Assignments - {job_title}',
            'type': 'ir.actions.act_window',
            'res_model': 'employee.assignment',
            'view_mode': 'list,form',
            'domain': [('assignment_lines.employee_id.job_id.name', '=', job_title)],
        }

    def action_view_client_assignments(self, client_id):
        """Action to view assignments for a specific client"""
        return {
            'name': 'Client Assignments',
            'type': 'ir.actions.act_window',
            'res_model': 'employee.assignment',
            'view_mode': 'list,form',
            'domain': [('partner_id', '=', client_id)],
            'context': {'search_default_partner_id': client_id},
        }

    def action_view_all_assignments(self):
        """Action to view all assignments"""
        return {
            'name': 'All Assignments',
            'type': 'ir.actions.act_window',
            'res_model': 'employee.assignment',
            'view_mode': 'list,form',
        }

    def action_view_draft_assignments(self):
        """Action to view draft assignments"""
        return {
            'name': 'Draft Assignments',
            'type': 'ir.actions.act_window',
            'res_model': 'employee.assignment',
            'view_mode': 'list,form',
            'domain': [('state', '=', 'draft')],
        }

    def action_view_active_assignments(self):
        """Action to view active assignments"""
        return {
            'name': 'Active Assignments',
            'type': 'ir.actions.act_window',
            'res_model': 'employee.assignment',
            'view_mode': 'list,form',
            'domain': [('state', '=', 'confirmed')],
        }

    def action_view_completed_assignments(self):
        """Action to view completed assignments"""
        return {
            'name': 'Completed Assignments',
            'type': 'ir.actions.act_window',
            'res_model': 'employee.assignment',
            'view_mode': 'list,form',
            'domain': [('state', '=', 'done')],
        }

    def action_refresh_dashboard(self):
        """Refresh dashboard data"""
        self.get_dashboard_data()
        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }