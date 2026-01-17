# Manpower Management Module

A comprehensive Odoo 18 module for managing employee outsourcing operations, tracking assignments, and automating invoicing processes.

## Features

### Core Functionality
- **Employee Assignment Management**: Track employee assignments to clients with start/end dates
- **Billing Automation**: Support for hourly, daily, and monthly billing types
- **Invoice Generation**: Automated invoice creation for completed assignments
- **Availability Tracking**: Real-time employee availability status
- **Client Management**: Track client assignments and employee counts

### Key Models

#### Employee Assignment (`employee.assignment`)
- Links employees to clients with specific time periods
- Supports multiple billing types (hourly/daily/monthly)
- Automatic state management (draft → confirmed → done)
- Integrated invoice generation

#### Employee Extension (`hr.employee`)
- Tracks current assignment status
- Computed availability field
- Integration with existing HR module

#### Partner Extension (`res.partner`)
- Shows assigned employee count
- Lists active assignments per client

### Business Logic

#### Assignment Workflow
1. **Draft**: Initial assignment creation
2. **Confirmed**: Employee is assigned and unavailable for other assignments
3. **Done**: Assignment completed, employee becomes available again

#### Invoice Generation
- Automatic calculation based on billing type and duration
- Support for manual invoice generation per assignment
- Bulk invoice generation wizard for multiple assignments

### Security Groups

- **HR Manager**: Full access to employees and assignments
- **Sales Manager**: Can view assignments and create invoices
- **Regular User**: Read-only access to assignments

### Menu Structure

```
Manpower Management
├── Employees
├── Clients  
├── Assignments
├── Invoices
└── Generate Invoices (Wizard)
```

## Installation

1. Place the module in your Odoo addons directory
2. Update the addons list in Odoo
3. Install the "Manpower Management" module
4. Configure service products for different job roles

## Usage

### Creating an Assignment
1. Navigate to Manpower Management → Assignments
2. Click "Create" to add a new assignment
3. Select employee, client, and service product
4. Set start/end dates and billing type
5. Click "Confirm" to activate the assignment

### Generating Invoices
1. Use the "Generate Invoices" wizard for bulk processing
2. Or generate individual invoices from assignment forms
3. Invoices are automatically created with proper line items

### Tracking Employee Availability
- View employee list to see availability status
- Filter by available/unavailable employees
- Track current assignments per employee

## Configuration

### Service Products
The module includes default service products for common roles:
- Software Developer Service
- Project Manager Service  
- QA Engineer Service
- UI/UX Designer Service
- DevOps Engineer Service

### Billing Types
- **Hourly**: Billed per hour worked
- **Daily**: Billed per day (8 hours assumed)
- **Monthly**: Billed per month (30 days assumed)

## Technical Details

### Dependencies
- `hr`: Employee management
- `account`: Invoice generation
- `sale`: Sales functionality
- `product`: Service products
- `base`: Core functionality

### Key Methods
- `action_confirm()`: Confirms assignment and updates employee status
- `action_done()`: Marks assignment complete
- `generate_invoice()`: Creates invoice for assignment
- `_compute_available()`: Calculates employee availability

## Support

For issues or questions, please refer to the module documentation or contact the development team. 