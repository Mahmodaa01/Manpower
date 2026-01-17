# Prepaid Employee Costs Module

## Overview

The Prepaid Employee Costs module for Odoo 18 provides comprehensive management of prepaid employee costs such as salaries, allowances, and training fees. It automatically spreads these costs as expenses over time, similar to Fixed Assets/Deferred Expenses but specifically designed for employee-related costs.

## Features

### Core Functionality

- **Prepaid Cost Models**: Define recognition parameters (duration, accounts, recognition method)
- **Employee-Specific Tracking**: Link prepaid costs to specific employees and departments
- **Automatic Recognition**: Monthly cron job creates expense recognition journal entries
- **Vendor Bill Integration**: Seamless integration with vendor bills for prepaid cost creation
- **Analytic Account Support**: Full analytic accounting integration for project/contract tracking

### Workflow Management

- **Status Tracking**: Draft → Running → Paused/Completed/Stopped/Cancelled
- **Progress Monitoring**: Real-time progress tracking with percentage completion
- **Early Termination**: Handle employee departures with immediate recognition or cancellation
- **Dashboard Views**: Comprehensive dashboard with graphs, pivots, and kanban views

### Reporting

- **Individual Reports**: Detailed reports for each prepaid employee record
- **Summary Reports**: Consolidated reports with filtering by employee, department, analytic account
- **Export Capabilities**: PDF reports with comprehensive data

## Installation

1. Copy the module to your Odoo addons directory
2. Update the apps list
3. Install the "Prepaid Employee Costs" module

## Configuration

### 1. Create Prepaid Cost Models

Navigate to **Accounting → Prepaid Employee Costs → Configuration → Prepaid Cost Models**

Create models for different types of prepaid costs:

- **Salary Prepaid**: 12-month recognition
- **Training Costs**: 6-month recognition
- **Employee Allowances**: 3-month recognition

Each model defines:

- Prepaid Account (Asset)
- Expense Account
- Recognition Method (Straight-line)
- Duration (months)
- Default Analytic Account (optional)

### 2. Configure Chart of Accounts

Ensure you have appropriate accounts:

- **Asset Account**: For prepaid costs (e.g., "Prepaid Employee Costs")
- **Expense Account**: For monthly recognition (e.g., "Employee Expenses")

## Usage

### Creating Prepaid Employee Costs

1. **Create Vendor Bill**:

   - Check "Is Prepaid Employee Cost"
   - Select Employee
   - Select Prepaid Cost Model
   - Fill in vendor and amounts

2. **Post the Bill**:

   - System automatically creates Prepaid Employee Record
   - Links to vendor bill for traceability

3. **Start Recognition**:
   - Click "Start Recognition" on the prepaid record
   - System creates first monthly recognition entry

### Managing Recognition

- **Automatic Recognition**: Monthly cron job creates recognition entries
- **Manual Control**: Pause, resume, or stop recognition as needed
- **Early Termination**: Use "Stop Recognition" button for employee departures

### Monitoring Progress

- **Dashboard**: View all records with status and progress
- **Kanban View**: Visual status tracking
- **Reports**: Generate detailed reports for analysis

## Technical Details

### Models

- `prepaid.cost.model`: Configuration models for recognition parameters
- `prepaid.employee.record`: Individual prepaid cost records
- `prepaid.termination.wizard`: Wizard for early termination handling

### Automation

- **Cron Job**: `ir_cron_monthly_recognition` runs monthly to create recognition entries
- **Journal Entries**: Automatic creation of expense recognition entries
- **State Management**: Comprehensive state tracking and transitions

### Security

- **Access Rights**: User and manager level access controls
- **Record Rules**: Company-based access restrictions
- **HR Integration**: HR manager access for employee-related records

## Dependencies

- `base`: Core Odoo functionality
- `account`: Accounting and journal entries
- `hr`: Employee management
- `analytic`: Analytic accounting
- `mail`: Messaging and notifications

## Support

For technical support or feature requests, please contact IH Solutions.

## License

LGPL-3


